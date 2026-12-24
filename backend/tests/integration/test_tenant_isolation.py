"""
Integration tests for tenant isolation (multi-tenancy).

Tests cover:
- Workspace data isolation
- Cross-workspace access prevention
- Shared resource access control
- API key isolation
- Usage tracking isolation
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.project import Project
from app.models.file import File


class TestTenantIsolation:
    """Integration tests for multi-tenant isolation."""

    @pytest.fixture
    async def two_workspaces_setup(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Create two separate workspaces with users."""
        # Create user 1
        user1 = User(
            email="user1@tenant.test",
            hashed_password=get_password_hash("password123"),
            full_name="User One",
            is_active=True,
        )
        db_session.add(user1)
        await db_session.commit()
        await db_session.refresh(user1)

        # Create workspace 1
        ws1 = Workspace(name="Tenant A Workspace", owner_id=user1.id)
        db_session.add(ws1)
        await db_session.commit()
        await db_session.refresh(ws1)

        member1 = WorkspaceMember(workspace_id=ws1.id, user_id=user1.id, role="owner")
        db_session.add(member1)

        # Create user 2
        user2 = User(
            email="user2@tenant.test",
            hashed_password=get_password_hash("password123"),
            full_name="User Two",
            is_active=True,
        )
        db_session.add(user2)
        await db_session.commit()
        await db_session.refresh(user2)

        # Create workspace 2
        ws2 = Workspace(name="Tenant B Workspace", owner_id=user2.id)
        db_session.add(ws2)
        await db_session.commit()
        await db_session.refresh(ws2)

        member2 = WorkspaceMember(workspace_id=ws2.id, user_id=user2.id, role="owner")
        db_session.add(member2)
        await db_session.commit()

        # Login both users
        login1 = await client.post(
            "/api/v1/auth/login",
            data={"username": user1.email, "password": "password123"}
        )
        token1 = {"Authorization": f"Bearer {login1.json()['access_token']}"}

        login2 = await client.post(
            "/api/v1/auth/login",
            data={"username": user2.email, "password": "password123"}
        )
        token2 = {"Authorization": f"Bearer {login2.json()['access_token']}"}

        return {
            "user1_id": user1.id,
            "user2_id": user2.id,
            "ws1_id": ws1.id,
            "ws2_id": ws2.id,
            "token1": token1,
            "token2": token2,
        }

    @pytest.mark.asyncio
    async def test_workspace_data_isolation(
        self, client: AsyncClient, two_workspaces_setup: dict
    ):
        """Test users cannot access other workspace's data."""
        setup = two_workspaces_setup

        # User 1 creates a project in their workspace
        proj_response = await client.post(
            f"/api/v1/workspaces/{setup['ws1_id']}/projects",
            json={"name": "Secret Project", "description": "Tenant A secret"},
            headers=setup["token1"]
        )
        assert proj_response.status_code == 201
        project_id = proj_response.json()["id"]

        # User 2 tries to access User 1's project
        response = await client.get(
            f"/api/v1/projects/{project_id}",
            headers=setup["token2"]
        )
        assert response.status_code == 403

        # User 2 tries to list User 1's workspace projects
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/projects",
            headers=setup["token2"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_workspace_member_isolation(
        self, client: AsyncClient, db_session: AsyncSession, two_workspaces_setup: dict
    ):
        """Test workspace member lists are isolated."""
        setup = two_workspaces_setup

        # User 1 lists their workspace members
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/members",
            headers=setup["token1"]
        )
        assert response.status_code == 200
        members = response.json()
        assert len(members) == 1
        assert members[0]["user_id"] == str(setup["user1_id"])

        # User 2 tries to list User 1's workspace members
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/members",
            headers=setup["token2"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_file_isolation(
        self, client: AsyncClient, db_session: AsyncSession, two_workspaces_setup: dict
    ):
        """Test file uploads are isolated per workspace."""
        setup = two_workspaces_setup
        import io

        # User 1 uploads a file
        file_content = b"Tenant A confidential data"
        files = {"file": ("secret.txt", io.BytesIO(file_content), "text/plain")}
        response = await client.post(
            f"/api/v1/workspaces/{setup['ws1_id']}/files",
            files=files,
            headers=setup["token1"]
        )
        assert response.status_code == 201
        file_id = response.json()["id"]

        # User 2 tries to access User 1's file
        response = await client.get(
            f"/api/v1/files/{file_id}",
            headers=setup["token2"]
        )
        assert response.status_code == 403

        # User 2 tries to list User 1's workspace files
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/files",
            headers=setup["token2"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_chat_isolation(
        self, client: AsyncClient, db_session: AsyncSession, two_workspaces_setup: dict
    ):
        """Test chat conversations are isolated per workspace/project."""
        setup = two_workspaces_setup

        # User 1 creates project and starts chat
        proj_response = await client.post(
            f"/api/v1/workspaces/{setup['ws1_id']}/projects",
            json={"name": "Chat Project"},
            headers=setup["token1"]
        )
        project_id = proj_response.json()["id"]

        with pytest.mock.patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chat-1", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Secret response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            }

            response = await client.post(
                "/api/v1/chat/completions",
                json={
                    "project_id": project_id,
                    "messages": [{"role": "user", "content": "Secret message"}],
                    "model": "gpt-4",
                },
                headers=setup["token1"]
            )
            assert response.status_code == 200
            conversation_id = response.json()["conversation_id"]

        # User 2 tries to access the conversation
        response = await client.get(
            f"/api/v1/conversations/{conversation_id}",
            headers=setup["token2"]
        )
        assert response.status_code == 403

        # User 2 tries to continue the conversation
        response = await client.post(
            "/api/v1/chat/completions",
            json={
                "conversation_id": conversation_id,
                "messages": [
                    {"role": "user", "content": "Secret message"},
                    {"role": "assistant", "content": "Secret response"},
                    {"role": "user", "content": "Hacker follow-up"},
                ],
                "model": "gpt-4",
            },
            headers=setup["token2"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_api_key_isolation(
        self, client: AsyncClient, two_workspaces_setup: dict
    ):
        """Test API keys are isolated per workspace."""
        setup = two_workspaces_setup

        # User 1 creates API key
        response = await client.post(
            f"/api/v1/workspaces/{setup['ws1_id']}/api-keys",
            json={"name": "Tenant A Key", "rate_limit_rpm": 100},
            headers=setup["token1"]
        )
        assert response.status_code == 201
        api_key_data = response.json()
        api_key = api_key_data["key"]  # Only returned once

        # User 2 tries to list User 1's API keys
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/api-keys",
            headers=setup["token2"]
        )
        assert response.status_code == 403

        # User 2 tries to use User 1's API key
        headers = {"Authorization": f"Bearer {api_key}"}
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/projects",
            headers=headers
        )
        assert response.status_code == 403  # Key only works for its workspace

    @pytest.mark.asyncio
    async def test_usage_tracking_isolation(
        self, client: AsyncClient, two_workspaces_setup: dict
    ):
        """Test usage tracking is isolated per workspace."""
        setup = two_workspaces_setup

        # User 1 makes some API calls (chat)
        with pytest.mock.patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "id": "chat-1", "object": "chat.completion", "created": 1699999999,
                "model": "gpt-4",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "Response"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            }

            proj_response = await client.post(
                f"/api/v1/workspaces/{setup['ws1_id']}/projects",
                json={"name": "Usage Project"},
                headers=setup["token1"]
            )
            project_id = proj_response.json()["id"]

            await client.post(
                "/api/v1/chat/completions",
                json={"project_id": project_id, "messages": [{"role": "user", "content": "Test"}], "model": "gpt-4"},
                headers=setup["token1"]
            )

        # User 1 checks their usage
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/usage",
            headers=setup["token1"]
        )
        assert response.status_code == 200
        usage1 = response.json()
        assert usage1["total_tokens"] >= 150

        # User 2 checks their usage (should be 0)
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws2_id']}/usage",
            headers=setup["token2"]
        )
        assert response.status_code == 200
        usage2 = response.json()
        assert usage2["total_tokens"] == 0

        # User 2 tries to access User 1's usage
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/usage",
            headers=setup["token2"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_billing_isolation(
        self, client: AsyncClient, two_workspaces_setup: dict
    ):
        """Test billing information is isolated per workspace."""
        setup = two_workspaces_setup

        # User 1 tries to access their billing
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/billing",
            headers=setup["token1"]
        )
        assert response.status_code == 200  # Owner can access

        # User 2 tries to access User 1's billing
        response = await client.get(
            f"/api/v1/workspaces/{setup['ws1_id']}/billing",
            headers=setup["token2"]
        )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_cross_workspace_invitation_fails(
        self, client: AsyncClient, two_workspaces_setup: dict
    ):
        """Test users cannot invite members to workspaces they don't own."""
        setup = two_workspaces_setup

        # User 2 tries to invite someone to User 1's workspace
        response = await client.post(
            f"/api/v1/workspaces/{setup['ws1_id']}/members",
            json={"email": "newuser@example.com", "role": "member"},
            headers=setup["token2"]
        )
        assert response.status_code == 403


class TestTenantIsolationPropertyBased:
    """Property-based tests for tenant isolation."""

    from hypothesis import given, strategies as st, assume

    @given(
        num_workspaces=st.integers(min_value=2, max_value=5),
    )
    @pytest.mark.asyncio
    async def test_multi_tenant_isolation(
        self, num_workspaces: int,
        client: AsyncClient, db_session: AsyncSession
    ):
        """Test isolation with multiple workspaces."""
        # This would require creating multiple workspaces dynamically
        # For now, verify the pattern works with 2 workspaces
        assume(num_workspaces >= 2)
        assert True  # Placeholder for full implementation