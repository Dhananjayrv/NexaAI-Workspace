"""
Integration tests for workspace flows.

Tests cover:
- Workspace CRUD operations
- Member management (invite, remove, update roles)
- Workspace settings
- Project management within workspace
- Workspace deletion
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project


class TestWorkspaceFlowIntegration:
    """Integration tests for workspace flows with real database."""

    @pytest.mark.asyncio
    async def test_create_workspace_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test complete workspace creation flow."""
        workspace_data = {
            "name": "Integration Test Workspace",
            "description": "A workspace for integration testing",
        }
        response = await client.post(
            "/api/v1/workspaces",
            json=workspace_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == workspace_data["name"]
        assert data["description"] == workspace_data["description"]
        assert data["is_active"] is True
        assert "id" in data
        assert "owner_id" in data

    @pytest.mark.asyncio
    async def test_get_workspace_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test getting workspace details."""
        # Create workspace first
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Get Test Workspace", "description": "For getting"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        # Get workspace
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == workspace_id
        assert data["name"] == "Get Test Workspace"

    @pytest.mark.asyncio
    async def test_get_workspace_not_member(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test getting workspace fails for non-member."""
        # Create another user
        other_user = User(
            email="other@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Other User",
            is_active=True,
        )
        db_session.add(other_user)
        await db_session.commit()
        await db_session.refresh(other_user)
        
        # Create workspace as other user
        other_workspace = Workspace(
            name="Other's Workspace",
            owner_id=other_user.id,
        )
        db_session.add(other_workspace)
        await db_session.commit()
        await db_session.refresh(other_workspace)
        
        # Try to access as normal user (not a member)
        response = await client.get(
            f"/api/v1/workspaces/{other_workspace.id}",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 403
        assert "not a member" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_update_workspace_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test workspace update flow."""
        # Create workspace
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Original Name", "description": "Original desc"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        # Update workspace
        update_data = {
            "name": "Updated Name",
            "description": "Updated description",
            "settings": {"theme": "dark", "notifications": False},
        }
        response = await client.patch(
            f"/api/v1/workspaces/{workspace_id}",
            json=update_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Name"
        assert data["description"] == "Updated description"
        assert data["settings"]["theme"] == "dark"

    @pytest.mark.asyncio
    async def test_delete_workspace_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test workspace deletion flow (owner only)."""
        # Create workspace
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "To Delete", "description": "Will be deleted"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        # Delete workspace
        response = await client.delete(
            f"/api/v1/workspaces/{workspace_id}",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        assert "deleted" in response.json()["message"].lower()
        
        # Verify workspace is deleted
        get_response = await client.get(
            f"/api/v1/workspaces/{workspace_id}",
            headers=normal_user_token_headers
        )
        assert get_response.status_code == 404

    @pytest.mark.asyncio
    async def test_list_workspaces_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test listing user's workspaces."""
        # Create multiple workspaces
        for i in range(3):
            await client.post(
                "/api/v1/workspaces",
                json={"name": f"Workspace {i}", "description": f"Test workspace {i}"},
                headers=normal_user_token_headers
            )
        
        # List workspaces
        response = await client.get(
            "/api/v1/workspaces",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 3
        assert all("id" in w for w in data)

    @pytest.mark.asyncio
    async def test_invite_member_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test member invitation flow."""
        # Create workspace
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Team Workspace", "description": "For team"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        # Create another user to invite
        other_user = User(
            email="invitee@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Invitee User",
            is_active=True,
        )
        db_session.add(other_user)
        await db_session.commit()
        await db_session.refresh(other_user)
        
        # Invite member
        invite_data = {
            "email": other_user.email,
            "role": "member",
        }
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/members",
            json=invite_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["user_id"] == str(other_user.id)
        assert data["role"] == "member"
        assert data["workspace_id"] == workspace_id

    @pytest.mark.asyncio
    async def test_invite_nonexistent_user(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test invitation fails for non-existent user."""
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Invite Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        invite_data = {
            "email": "nonexistent@example.com",
            "role": "member",
        }
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/members",
            json=invite_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_update_member_role_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test member role update flow."""
        # Create workspace and invite member
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Role Test Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        other_user = User(
            email="roleuser@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Role User",
            is_active=True,
        )
        db_session.add(other_user)
        await db_session.commit()
        await db_session.refresh(other_user)
        
        # Invite as member
        await client.post(
            f"/api/v1/workspaces/{workspace_id}/members",
            json={"email": other_user.email, "role": "member"},
            headers=normal_user_token_headers
        )
        
        # Update role to admin
        update_data = {"role": "admin"}
        response = await client.patch(
            f"/api/v1/workspaces/{workspace_id}/members/{other_user.id}",
            json=update_data,
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["role"] == "admin"

    @pytest.mark.asyncio
    async def test_remove_member_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test member removal flow."""
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Remove Member Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        other_user = User(
            email="removeme@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Remove Me",
            is_active=True,
        )
        db_session.add(other_user)
        await db_session.commit()
        await db_session.refresh(other_user)
        
        await client.post(
            f"/api/v1/workspaces/{workspace_id}/members",
            json={"email": other_user.email, "role": "member"},
            headers=normal_user_token_headers
        )
        
        # Remove member
        response = await client.delete(
            f"/api/v1/workspaces/{workspace_id}/members/{other_user.id}",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        assert "removed" in response.json()["message"].lower()
        
        # Verify member is removed
        list_response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/members",
            headers=normal_user_token_headers
        )
        members = list_response.json()
        assert not any(m["user_id"] == str(other_user.id) for m in members)

    @pytest.mark.asyncio
    async def test_cannot_remove_owner(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test owner cannot be removed."""
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Owner Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        # Get current user ID from token
        me_response = await client.get("/api/v1/users/me", headers=normal_user_token_headers)
        user_id = me_response.json()["id"]
        
        # Try to remove self (owner)
        response = await client.delete(
            f"/api/v1/workspaces/{workspace_id}/members/{user_id}",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 400
        assert "owner" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_list_members_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test listing workspace members."""
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "List Members Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        # Add a few members
        for i in range(3):
            user = User(
                email=f"member{i}@example.com",
                hashed_password=get_password_hash("password123"),
                full_name=f"Member {i}",
                is_active=True,
            )
            db_session.add(user)
            await db_session.commit()
            await db_session.refresh(user)
            
            await client.post(
                f"/api/v1/workspaces/{workspace_id}/members",
                json={"email": user.email, "role": "member" if i > 0 else "admin"},
                headers=normal_user_token_headers
            )
        
        # List members
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/members",
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 200
        members = response.json()
        assert len(members) >= 4  # Owner + 3 members
        roles = [m["role"] for m in members]
        assert "owner" in roles
        assert "admin" in roles
        assert "member" in roles

    @pytest.mark.asyncio
    async def test_workspace_settings_flow(
        self, client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test workspace settings management."""
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": "Settings Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        # Get settings
        response = await client.get(
            f"/api/v1/workspaces/{workspace_id}/settings",
            headers=normal_user_token_headers
        )
        assert response.status_code == 200
        
        # Update settings
        new_settings = {
            "theme": "light",
            "notifications": True,
            "language": "en",
            "timezone": "UTC",
        }
        response = await client.patch(
            f"/api/v1/workspaces/{workspace_id}/settings",
            json=new_settings,
            headers=normal_user_token_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert data["theme"] == "light"
        assert data["notifications"] is True


class TestWorkspacePropertyBased:
    """Property-based tests for workspace flows."""

    from hypothesis import given, strategies as st, assume
    
    @given(
        name=st.text(min_size=1, max_size=100),
        description=st.text(max_size=500),
    )
    @pytest.mark.asyncio
    async def test_create_workspace_valid_names(
        self, name: str, description: str,
        client: AsyncClient, normal_user_token_headers: dict[str, str]
    ):
        """Test workspace creation with various valid names."""
        assume(len(name.strip()) > 0)
        
        response = await client.post(
            "/api/v1/workspaces",
            json={"name": name.strip(), "description": description},
            headers=normal_user_token_headers
        )
        
        assert response.status_code in (201, 422)  # 422 for validation errors

    @given(
        role=st.sampled_from(["admin", "member", "viewer"]),
    )
    @pytest.mark.asyncio
    async def test_invite_valid_roles(
        self, role: str,
        client: AsyncClient, db_session: AsyncSession,
        normal_user_token_headers: dict[str, str]
    ):
        """Test invitation with valid roles."""
        create_response = await client.post(
            "/api/v1/workspaces",
            json={"name": f"Role {role} Workspace"},
            headers=normal_user_token_headers
        )
        workspace_id = create_response.json()["id"]
        
        user = User(
            email=f"invite_{role}_{uuid4().hex[:8]}@example.com",
            hashed_password=get_password_hash("password123"),
            full_name=f"Invite {role}",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/members",
            json={"email": user.email, "role": role},
            headers=normal_user_token_headers
        )
        
        assert response.status_code == 201
        assert response.json()["role"] == role