"""
Integration tests for RBAC (Role-Based Access Control).

Tests cover:
- Role permissions (owner, admin, member, viewer)
- Resource access control
- Cross-workspace isolation
- API key permissions
- Admin vs user permissions
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project


class TestRBACIntegration:
    """Integration tests for RBAC with real database."""

    @pytest.fixture
    async def rbac_setup(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Set up workspace with users of different roles."""
        # Create owner
        owner = User(
            email="owner@rbac.test",
            hashed_password=get_password_hash("password123"),
            full_name="Owner User",
            is_active=True,
        )
        db_session.add(owner)
        await db_session.commit()
        await db_session.refresh(owner)
        
        # Create workspace owned by owner
        workspace = Workspace(
            name="RBAC Test Workspace",
            owner_id=owner.id,
        )
        db_session.add(workspace)
        await db_session.commit()
        await db_session.refresh(workspace)
        
        # Add owner as member
        owner_member = WorkspaceMember(
            workspace_id=workspace.id,
            user_id=owner.id,
            role="owner",
        )
        db_session.add(owner_member)
        
        # Create users with different roles
        roles = ["admin", "member", "viewer"]
        users = {}
        for role in roles:
            user = User(
                email=f"{role}@rbac.test",
                hashed_password=get_password_hash("password123"),
                full_name=f"{role.capitalize()} User",
                is_active=True,
            )
            db_session.add(user)
            await db_session.flush()
            users[role] = user
            
            member = WorkspaceMember(
                workspace_id=workspace.id,
                user_id=user.id,
                role=role,
            )
            db_session.add(member)
        
        await db_session.commit()
        
        # Get tokens for each user
        tokens = {}
        for role, user in users.items():
            login_response = await client.post(
                "/api/v1/auth/login",
                data={"username": user.email, "password": "password123"}
            )
            tokens[role] = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        # Owner token
        owner_login = await client.post(
            "/api/v1/auth/login",
            data={"username": owner.email, "password": "password123"}
        )
        tokens["owner"] = {"Authorization": f"Bearer {owner_login.json()['access_token']}"}
        
        return {
            "workspace_id": workspace.id,
            "owner_id": owner.id,
            "user_ids": {role: u.id for role, u in users.items()},
            "tokens": tokens,
        }

    @pytest.mark.asyncio
    async def test_owner_permissions(
        self, client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test owner has all permissions."""
        tokens = rbac_setup["tokens"]
        workspace_id = rbac_setup["workspace_id"]
        
        # Owner can delete workspace
        response = await client.delete(
            f"/api/v1/workspaces/{workspace_id}",
            headers=tokens["owner"]
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_admin_permissions(
        self, client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test admin permissions."""
        tokens = rbac_setup["tokens"]
        workspace_id = rbac_setup["workspace_id"]
        member_id = rbac_setup["user_ids"]["member"]
        
        # Admin can invite members
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/members",
            json={"email": "newmember@example.com", "role": "member"},
            headers=tokens["admin"]
        )
        # Would be 201 if user exists, 404 if not - either way not 403
        assert response.status_code != 403
        
        # Admin can update member roles
        response = await client.patch(
            f"/api/v1/workspaces/{workspace_id}/members/{member_id}",
            json={"role": "admin"},
            headers=tokens["admin"]
        )
        assert response.status_code != 403
        
        # Admin cannot delete workspace
        response = await client.delete(
            f"/api/v1/workspaces/{workspace_id}",
            headers=tokens["admin"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_member_permissions(
        self, client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test member permissions."""
        tokens = rbac_setup["tokens"]
        workspace_id = rbac_setup["workspace_id"]
        viewer_id = rbac_setup["user_ids"]["viewer"]
        
        # Member can create projects
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/projects",
            json={"name": "Member Project"},
            headers=tokens["member"]
        )
        assert response.status_code != 403
        
        # Member cannot invite members
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/members",
            json={"email": "new@example.com", "role": "member"},
            headers=tokens["member"]
        )
        assert response.status_code == 403
        
        # Member cannot update member roles
        response = await client.patch(
            f"/api/v1/workspaces/{workspace_id}/members/{viewer_id}",
            json={"role": "member"},
            headers=tokens["member"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_viewer_permissions(
        self, client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test viewer permissions (read-only)."""
        tokens = rbac_setup["tokens"]
        workspace_id = rbac_setup["workspace_id"]
        
        # Viewer can list workspaces
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}",
            headers=tokens["viewer"]
        )
        assert response.status_code == 200
        
        # Viewer can list projects
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/projects",
            headers=tokens["viewer"]
        )
        assert response.status_code == 200
        
        # Viewer cannot create projects
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/projects",
            json={"name": "Viewer Project"},
            headers=tokens["viewer"]
        )
        assert response.status_code == 403
        
        # Viewer cannot update workspace
        response = await client.patch(
            f"/api/v1/workspaces/{workspace_id}",
            json={"name": "Hacked"},
            headers=tokens["viewer"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_cross_workspace_isolation(
        self, client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test users cannot access workspaces they're not members of."""
        tokens = rbac_setup["tokens"]
        
        # Create another workspace
        other_owner = User(
            email="otherowner@rbac.test",
            hashed_password=get_password_hash("password123"),
            full_name="Other Owner",
            is_active=True,
        )
        db_session.add(other_owner)
        await db_session.commit()
        await db_session.refresh(other_owner)
        
        other_workspace = Workspace(
            name="Other Workspace",
            owner_id=other_owner.id,
        )
        db_session.add(other_workspace)
        await db_session.commit()
        await db_session.refresh(other_workspace)
        
        # Admin from first workspace cannot access second
        response = await client.get(
            f"/api/v1/workspaces/{other_workspace.id}",
            headers=tokens["admin"]
        )
        assert response.status_code == 403
        
        # Member from first workspace cannot access second
        response = await client.get(
            f"/api/v1/workspaces/{other_workspace.id}",
            headers=tokens["member"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_project_level_rbac(
        self, client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test RBAC at project level."""
        tokens = rbac_setup["tokens"]
        workspace_id = rbac_setup["workspace_id"]
        
        # Owner creates project
        proj_response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/projects",
            json={"name": "Owner Project"},
            headers=tokens["owner"]
        )
        project_id = proj_response.json()["id"]
        
        # Member can access project
        response = await client.get(
            f"/api/v1/projects/{project_id}",
            headers=tokens["member"]
        )
        assert response.status_code == 200
        
        # Viewer can view project
        response = await client.get(
            f"/api/v1/projects/{project_id}",
            headers=tokens["viewer"]
        )
        assert response.status_code == 200
        
        # Member can update project
        response = await client.patch(
            f"/api/v1/projects/{project_id}",
            json={"description": "Updated by member"},
            headers=tokens["member"]
        )
        assert response.status_code != 403
        
        # Viewer cannot update project
        response = await client.patch(
            f"/api/v1/projects/{project_id}",
            json={"description": "Hacked by viewer"},
            headers=tokens["viewer"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_api_key_rbac(
        self, client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test API key permissions respect RBAC."""
        tokens = rbac_setup["tokens"]
        workspace_id = rbac_setup["workspace_id"]
        
        # Admin creates API key
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/api-keys",
            json={"name": "Admin Key", "rate_limit_rpm": 100},
            headers=tokens["admin"]
        )
        assert response.status_code == 201
        api_key = response.json()["key"]  # Only returned once
        
        # Member cannot create API key
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/api-keys",
            json={"name": "Member Key"},
            headers=tokens["member"]
        )
        assert response.status_code == 403
        
        # Viewer cannot list API keys
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/api-keys",
            headers=tokens["viewer"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_billing_rbac(
        self, client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test billing permissions."""
        tokens = rbac_setup["tokens"]
        workspace_id = rbac_setup["workspace_id"]
        
        # Admin can access billing
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/billing",
            headers=tokens["admin"]
        )
        assert response.status_code != 403
        
        # Member cannot access billing
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/billing",
            headers=tokens["member"]
        )
        assert response.status_code == 403
        
        # Viewer cannot access billing
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/billing",
            headers=tokens["viewer"]
        )
        assert response.status_code == 403


class TestRBACPropertyBased:
    """Property-based tests for RBAC."""

    from hypothesis import given, strategies as st, assume
    
    @given(
        role=st.sampled_from(["owner", "admin", "member", "viewer"]),
        action=st.sampled_from([
            "delete_workspace", "manage_members", "manage_billing",
            "manage_projects", "create_project", "view_projects",
            "view_analytics", "manage_settings", "create_api_key",
        ]),
    )
    @pytest.mark.asyncio
    async def test_permission_matrix(
        self, role: str, action: str,
        client: AsyncClient, db_session: AsyncSession, rbac_setup: dict
    ):
        """Test permission matrix for all role/action combinations."""
        tokens = rbac_setup["tokens"]
        
        # Define expected permissions (same as unit test)
        permissions = {
            "owner": ["delete_workspace", "manage_members", "manage_billing",
                      "manage_projects", "create_project", "view_projects",
                      "view_analytics", "manage_settings", "create_api_key"],
            "admin": ["manage_members", "manage_billing",
                      "manage_projects", "create_project", "view_projects",
                      "view_analytics", "manage_settings", "create_api_key"],
            "member": ["create_project", "view_projects", "view_analytics"],
            "viewer": ["view_projects", "view_analytics"],
        }
        
        expected = action in permissions.get(role, [])
        
        # Map action to API endpoint
        action_endpoints = {
            "delete_workspace": ("DELETE", f"/api/v1/workspaces/{rbac_setup['workspace_id']}", None),
            "manage_members": ("POST", f"/api/v1/workspaces/{rbac_setup['workspace_id']}/members", {"email": "test@test.com", "role": "member"}),
            "manage_billing": ("GET", f"/api/v1/workspaces/{rbac_setup['workspace_id']}/billing", None),
            "manage_projects": ("PATCH", f"/api/v1/projects/{rbac_setup.get('project_id', 'fake')}", {"description": "test"}),
            "create_project": ("POST", f"/api/v1/workspaces/{rbac_setup['workspace_id']}/projects", {"name": "Test Project"}),
            "view_projects": ("GET", f"/api/v1/workspaces/{rbac_setup['workspace_id']}/projects", None),
            "view_analytics": ("GET", f"/api/v1/workspaces/{rbac_setup['workspace_id']}/analytics", None),
            "manage_settings": ("PATCH", f"/api/v1/workspaces/{rbac_setup['workspace_id']}/settings", {"theme": "dark"}),
            "create_api_key": ("POST", f"/api/v1/workspaces/{rbac_setup['workspace_id']}/api-keys", {"name": "Test Key"}),
        }
        
        method, url, json_data = action_endpoints.get(action, ("GET", "/", None))
        
        if method == "GET":
            response = await client.get(url, headers=tokens[role])
        elif method == "POST":
            response = await client.post(url, json=json_data, headers=tokens[role])
        elif method == "PATCH":
            response = await client.patch(url, json=json_data, headers=tokens[role])
        elif method == "DELETE":
            response = await client.delete(url, headers=tokens[role])
        
        # 403 means forbidden, 404 might mean resource not found (which is OK for permissions test)
        # 2xx means allowed
        is_allowed = response.status_code < 400 or response.status_code == 404
        
        # For actions that require existing resources, 404 might be expected
        if action in ["manage_projects"]:
            assume(False)  # Skip - requires existing project
        
        assert is_allowed == expected, f"Role {role} action {action}: expected {expected}, got {is_allowed} (status {response.status_code})"