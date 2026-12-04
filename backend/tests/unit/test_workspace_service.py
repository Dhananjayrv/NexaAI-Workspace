"""
Unit tests for WorkspaceService.

Tests cover:
- Workspace CRUD operations
- Member management (invite, remove, update role)
- Workspace settings
- Workspace deletion
- Member permissions
"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.models.workspace import Workspace, WorkspaceMember, WorkspaceCreate, WorkspaceUpdate
from app.models.user import User
from app.schemas.workspace import (
    WorkspaceCreate as WorkspaceCreateSchema,
    WorkspaceUpdate as WorkspaceUpdateSchema,
    WorkspaceMemberInvite,
    WorkspaceMemberUpdate,
)
from app.services.workspace_service import WorkspaceService
from app.services.user_service import UserService
from tests.utils.utils import random_lower_string


class TestWorkspaceServiceUnit:
    """Unit tests for WorkspaceService with mocked dependencies."""

    @pytest.fixture
    def mock_user_service(self) -> MagicMock:
        """Create a mock UserService."""
        service = MagicMock(spec=UserService)
        service.get_by_email = AsyncMock()
        service.get_by_id = AsyncMock()
        return service

    @pytest.fixture
    def mock_workspace_repo(self) -> MagicMock:
        """Create a mock workspace repository."""
        repo = MagicMock()
        repo.create = AsyncMock()
        repo.get = AsyncMock()
        repo.get_by_id = AsyncMock()
        repo.get_by_owner = AsyncMock()
        repo.get_user_workspaces = AsyncMock()
        repo.update = AsyncMock()
        repo.delete = AsyncMock()
        repo.add_member = AsyncMock()
        repo.get_member = AsyncMock()
        repo.get_members = AsyncMock()
        repo.update_member = AsyncMock()
        repo.remove_member = AsyncMock()
        repo.is_member = AsyncMock()
        repo.get_member_role = AsyncMock()
        return repo

    @pytest.fixture
    def workspace_service(
        self, mock_workspace_repo: MagicMock, mock_user_service: MagicMock
    ) -> WorkspaceService:
        """Create WorkspaceService with mocked dependencies."""
        return WorkspaceService(
            workspace_repo=mock_workspace_repo,
            user_service=mock_user_service,
        )

    @pytest.fixture
    def sample_user(self) -> User:
        """Create a sample user."""
        return User(
            id=uuid4(),
            email="owner@example.com",
            hashed_password="hashed",
            full_name="Owner User",
            is_active=True,
            is_superuser=False,
        )

    @pytest.fixture
    def sample_workspace(self, sample_user: User) -> Workspace:
        """Create a sample workspace."""
        return Workspace(
            id=uuid4(),
            name="Test Workspace",
            description="A test workspace",
            owner_id=sample_user.id,
            settings={"theme": "dark", "notifications": True},
            is_active=True,
        )

    @pytest.fixture
    def sample_member(self, sample_workspace: Workspace, sample_user: User) -> WorkspaceMember:
        """Create a sample workspace member."""
        return WorkspaceMember(
            id=uuid4(),
            workspace_id=sample_workspace.id,
            user_id=sample_user.id,
            role="owner",
            joined_at=datetime.utcnow(),
        )

    # --- Workspace CRUD Tests ---

    @pytest.mark.asyncio
    async def test_create_workspace_success(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_user: User
    ):
        """Test successful workspace creation."""
        workspace_data = WorkspaceCreateSchema(
            name="New Workspace",
            description="A new workspace",
        )
        created_workspace = Workspace(
            id=uuid4(),
            name=workspace_data.name,
            description=workspace_data.description,
            owner_id=sample_user.id,
            settings={},
            is_active=True,
        )
        mock_workspace_repo.create.return_value = created_workspace
        
        workspace = await workspace_service.create_workspace(sample_user.id, workspace_data)
        
        assert workspace.name == "New Workspace"
        assert workspace.owner_id == sample_user.id
        assert workspace.is_active is True
        mock_workspace_repo.create.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_workspace_success(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test successful workspace retrieval."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "owner"
        
        workspace = await workspace_service.get_workspace(
            sample_workspace.id, sample_member.user_id
        )
        
        assert workspace.id == sample_workspace.id
        assert workspace.name == sample_workspace.name
        mock_workspace_repo.get_by_id.assert_called_once_with(sample_workspace.id)

    @pytest.mark.asyncio
    async def test_get_workspace_not_member(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_user: User
    ):
        """Test workspace retrieval fails for non-member."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = False
        
        with pytest.raises(PermissionError, match="Not a member of this workspace"):
            await workspace_service.get_workspace(sample_workspace.id, sample_user.id)

    @pytest.mark.asyncio
    async def test_get_workspace_not_found(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_user: User
    ):
        """Test workspace retrieval fails for non-existent workspace."""
        mock_workspace_repo.get_by_id.return_value = None
        mock_workspace_repo.is_member.return_value = False
        
        with pytest.raises(ValueError, match="Workspace not found"):
            await workspace_service.get_workspace(uuid4(), sample_user.id)

    @pytest.mark.asyncio
    async def test_update_workspace_success(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test successful workspace update."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "admin"
        
        update_data = WorkspaceUpdateSchema(
            name="Updated Workspace",
            description="Updated description",
            settings={"theme": "light", "notifications": False},
        )
        updated_workspace = Workspace(
            **sample_workspace.model_dump(),
            name=update_data.name,
            description=update_data.description,
            settings=update_data.settings,
        )
        mock_workspace_repo.update.return_value = updated_workspace
        
        workspace = await workspace_service.update_workspace(
            sample_workspace.id, sample_member.user_id, update_data
        )
        
        assert workspace.name == "Updated Workspace"
        assert workspace.settings == {"theme": "light", "notifications": False}
        mock_workspace_repo.update.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_workspace_insufficient_permissions(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test workspace update fails for member without admin/owner role."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "viewer"
        
        update_data = WorkspaceUpdateSchema(name="New Name")
        
        with pytest.raises(PermissionError, match="Insufficient permissions"):
            await workspace_service.update_workspace(
                sample_workspace.id, sample_member.user_id, update_data
            )

    @pytest.mark.asyncio
    async def test_delete_workspace_success(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test successful workspace deletion (owner only)."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "owner"
        
        result = await workspace_service.delete_workspace(
            sample_workspace.id, sample_member.user_id
        )
        
        assert result == {"message": "Workspace deleted successfully"}
        mock_workspace_repo.delete.assert_called_once_with(sample_workspace.id)

    @pytest.mark.asyncio
    async def test_delete_workspace_not_owner(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test workspace deletion fails for non-owner."""
        sample_member.role = "admin"
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "admin"
        
        with pytest.raises(PermissionError, match="Only workspace owner can delete"):
            await workspace_service.delete_workspace(
                sample_workspace.id, sample_member.user_id
            )

    @pytest.mark.asyncio
    async def test_list_user_workspaces(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_user: User, sample_workspace: Workspace
    ):
        """Test listing user's workspaces."""
        workspaces = [sample_workspace]
        mock_workspace_repo.get_user_workspaces.return_value = workspaces
        
        result = await workspace_service.list_user_workspaces(sample_user.id)
        
        assert len(result) == 1
        assert result[0].id == sample_workspace.id
        mock_workspace_repo.get_user_workspaces.assert_called_once_with(sample_user.id)

    # --- Member Management Tests ---

    @pytest.mark.asyncio
    async def test_invite_member_success(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        mock_user_service: MagicMock, sample_workspace: Workspace, sample_user: User
    ):
        """Test successful member invitation."""
        invited_user = User(
            id=uuid4(),
            email="invited@example.com",
            hashed_password="hashed",
            full_name="Invited User",
            is_active=True,
        )
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "admin"
        mock_user_service.get_by_email.return_value = invited_user
        mock_workspace_repo.get_member.return_value = None  # Not already a member
        
        new_member = WorkspaceMember(
            id=uuid4(),
            workspace_id=sample_workspace.id,
            user_id=invited_user.id,
            role="member",
            joined_at=datetime.utcnow(),
        )
        mock_workspace_repo.add_member.return_value = new_member
        
        invite = WorkspaceMemberInvite(email="invited@example.com", role="member")
        member = await workspace_service.invite_member(
            sample_workspace.id, sample_user.id, invite
        )
        
        assert member.user_id == invited_user.id
        assert member.role == "member"
        mock_workspace_repo.add_member.assert_called_once()

    @pytest.mark.asyncio
    async def test_invite_member_already_member(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        mock_user_service: MagicMock, sample_workspace: Workspace, sample_user: User,
        sample_member: WorkspaceMember
    ):
        """Test invitation fails for existing member."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "admin"
        mock_user_service.get_by_email.return_value = sample_user
        mock_workspace_repo.get_member.return_value = sample_member  # Already a member
        
        invite = WorkspaceMemberInvite(email=sample_user.email, role="member")
        
        with pytest.raises(ValueError, match="User is already a member"):
            await workspace_service.invite_member(
                sample_workspace.id, sample_user.id, invite
            )

    @pytest.mark.asyncio
    async def test_invite_member_user_not_found(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        mock_user_service: MagicMock, sample_workspace: Workspace, sample_user: User
    ):
        """Test invitation fails for non-existent user."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "admin"
        mock_user_service.get_by_email.return_value = None
        
        invite = WorkspaceMemberInvite(email="nonexistent@example.com", role="member")
        
        with pytest.raises(ValueError, match="User not found"):
            await workspace_service.invite_member(
                sample_workspace.id, sample_user.id, invite
            )

    @pytest.mark.asyncio
    async def test_invite_member_insufficient_permissions(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_user: User
    ):
        """Test invitation fails for member without admin/owner role."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "member"
        
        invite = WorkspaceMemberInvite(email="new@example.com", role="member")
        
        with pytest.raises(PermissionError, match="Insufficient permissions"):
            await workspace_service.invite_member(
                sample_workspace.id, sample_user.id, invite
            )

    @pytest.mark.asyncio
    async def test_update_member_role_success(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_user: User
    ):
        """Test successful member role update."""
        target_user = User(id=uuid4(), email="target@example.com", hashed_password="h", full_name="T", is_active=True)
        target_member = WorkspaceMember(
            id=uuid4(),
            workspace_id=sample_workspace.id,
            user_id=target_user.id,
            role="member",
            joined_at=datetime.utcnow(),
        )
        
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "owner"
        mock_workspace_repo.get_member.return_value = target_member
        
        updated_member = WorkspaceMember(
            **target_member.model_dump(),
            role="admin",
        )
        mock_workspace_repo.update_member.return_value = updated_member
        
        update = WorkspaceMemberUpdate(role="admin")
        member = await workspace_service.update_member_role(
            sample_workspace.id, sample_user.id, target_user.id, update
        )
        
        assert member.role == "admin"
        mock_workspace_repo.update_member.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_member_role_cannot_change_owner(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_user: User
    ):
        """Test cannot change owner role."""
        target_user = User(id=uuid4(), email="target@example.com", hashed_password="h", full_name="T", is_active=True)
        target_member = WorkspaceMember(
            id=uuid4(),
            workspace_id=sample_workspace.id,
            user_id=target_user.id,
            role="owner",
            joined_at=datetime.utcnow(),
        )
        
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "owner"
        mock_workspace_repo.get_member.return_value = target_member
        
        update = WorkspaceMemberUpdate(role="member")
        
        with pytest.raises(ValueError, match="Cannot change owner role"):
            await workspace_service.update_member_role(
                sample_workspace.id, sample_user.id, target_user.id, update
            )

    @pytest.mark.asyncio
    async def test_remove_member_success(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_user: User
    ):
        """Test successful member removal."""
        target_user = User(id=uuid4(), email="target@example.com", hashed_password="h", full_name="T", is_active=True)
        target_member = WorkspaceMember(
            id=uuid4(),
            workspace_id=sample_workspace.id,
            user_id=target_user.id,
            role="member",
            joined_at=datetime.utcnow(),
        )
        
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "owner"
        mock_workspace_repo.get_member.return_value = target_member
        
        result = await workspace_service.remove_member(
            sample_workspace.id, sample_user.id, target_user.id
        )
        
        assert result == {"message": "Member removed successfully"}
        mock_workspace_repo.remove_member.assert_called_once_with(
            sample_workspace.id, target_user.id
        )

    @pytest.mark.asyncio
    async def test_remove_member_cannot_remove_owner(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_user: User
    ):
        """Test cannot remove workspace owner."""
        target_member = WorkspaceMember(
            id=uuid4(),
            workspace_id=sample_workspace.id,
            user_id=sample_user.id,
            role="owner",
            joined_at=datetime.utcnow(),
        )
        
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "owner"
        mock_workspace_repo.get_member.return_value = target_member
        
        with pytest.raises(ValueError, match="Cannot remove workspace owner"):
            await workspace_service.remove_member(
                sample_workspace.id, sample_user.id, sample_user.id
            )

    @pytest.mark.asyncio
    async def test_list_members(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_user: User, sample_member: WorkspaceMember
    ):
        """Test listing workspace members."""
        members = [sample_member]
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_members.return_value = members
        
        result = await workspace_service.list_members(sample_workspace.id, sample_user.id)
        
        assert len(result) == 1
        assert result[0].user_id == sample_user.id
        mock_workspace_repo.get_members.assert_called_once_with(sample_workspace.id)

    # --- Permission Tests ---

    @pytest.mark.asyncio
    async def test_check_permission_owner(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test permission check for owner."""
        mock_workspace_repo.get_member_role.return_value = "owner"
        
        # Owner has all permissions
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "delete_workspace"
        ) is True
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "manage_members"
        ) is True
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "manage_billing"
        ) is True

    @pytest.mark.asyncio
    async def test_check_permission_admin(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test permission check for admin."""
        sample_member.role = "admin"
        mock_workspace_repo.get_member_role.return_value = "admin"
        
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "manage_members"
        ) is True
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "manage_projects"
        ) is True
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "delete_workspace"
        ) is False  # Admin cannot delete workspace

    @pytest.mark.asyncio
    async def test_check_permission_member(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test permission check for member."""
        sample_member.role = "member"
        mock_workspace_repo.get_member_role.return_value = "member"
        
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "create_project"
        ) is True
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "view_analytics"
        ) is True
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "manage_members"
        ) is False

    @pytest.mark.asyncio
    async def test_check_permission_viewer(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test permission check for viewer."""
        sample_member.role = "viewer"
        mock_workspace_repo.get_member_role.return_value = "viewer"
        
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "view_projects"
        ) is True
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "create_project"
        ) is False
        assert await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, "manage_members"
        ) is False

    # --- Settings Tests ---

    @pytest.mark.asyncio
    async def test_update_settings_success(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test successful settings update."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        mock_workspace_repo.get_member_role.return_value = "admin"
        
        new_settings = {"theme": "light", "notifications": False, "language": "en"}
        updated_workspace = Workspace(
            **sample_workspace.model_dump(),
            settings=new_settings,
        )
        mock_workspace_repo.update.return_value = updated_workspace
        
        workspace = await workspace_service.update_settings(
            sample_workspace.id, sample_member.user_id, new_settings
        )
        
        assert workspace.settings == new_settings
        mock_workspace_repo.update.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_settings(
        self, workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test getting workspace settings."""
        mock_workspace_repo.get_by_id.return_value = sample_workspace
        mock_workspace_repo.is_member.return_value = True
        
        settings = await workspace_service.get_settings(sample_workspace.id, sample_member.user_id)
        
        assert settings == sample_workspace.settings
        mock_workspace_repo.get_by_id.assert_called_once_with(sample_workspace.id)


# Property-based tests
from hypothesis import given, strategies as st

class TestWorkspaceServicePropertyBased:
    """Property-based tests for WorkspaceService."""

    @given(
        name=st.text(min_size=1, max_size=100),
        description=st.text(max_size=500),
    )
    @pytest.mark.asyncio
    async def test_create_workspace_valid_names(
        self, name: str, description: str,
        workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_user: User
    ):
        """Test workspace creation with various valid names."""
        assume = __import__("hypothesis").assume
        assume(len(name.strip()) > 0)
        
        workspace_data = WorkspaceCreateSchema(name=name.strip(), description=description)
        created_workspace = Workspace(
            id=uuid4(),
            name=workspace_data.name,
            description=workspace_data.description,
            owner_id=sample_user.id,
            settings={},
            is_active=True,
        )
        mock_workspace_repo.create.return_value = created_workspace
        
        workspace = await workspace_service.create_workspace(sample_user.id, workspace_data)
        
        assert workspace.name == name.strip()

    @given(
        role=st.sampled_from(["owner", "admin", "member", "viewer"]),
        permission=st.sampled_from([
            "delete_workspace", "manage_members", "manage_billing",
            "manage_projects", "create_project", "view_projects",
            "view_analytics", "manage_settings"
        ])
    )
    @pytest.mark.asyncio
    async def test_permission_matrix(
        self, role: str, permission: str,
        workspace_service: WorkspaceService, mock_workspace_repo: MagicMock,
        sample_workspace: Workspace, sample_member: WorkspaceMember
    ):
        """Test permission matrix for all role/permission combinations."""
        sample_member.role = role
        mock_workspace_repo.get_member_role.return_value = role
        
        # Define expected permissions per role
        permissions = {
            "owner": [
                "delete_workspace", "manage_members", "manage_billing",
                "manage_projects", "create_project", "view_projects",
                "view_analytics", "manage_settings"
            ],
            "admin": [
                "manage_members", "manage_billing",
                "manage_projects", "create_project", "view_projects",
                "view_analytics", "manage_settings"
            ],
            "member": [
                "create_project", "view_projects", "view_analytics"
            ],
            "viewer": [
                "view_projects", "view_analytics"
            ],
        }
        
        expected = permission in permissions.get(role, [])
        result = await workspace_service.check_permission(
            sample_workspace.id, sample_member.user_id, permission
        )
        
        assert result == expected