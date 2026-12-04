"""
API contract tests for moderation endpoints.

Tests cover:
- Content moderation endpoints
- Rule management endpoints
- Appeal endpoints
- Moderation statistics
"""
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4
from unittest.mock import patch, AsyncMock, MagicMock

from app.core.security import get_password_hash
from app.models.user import User
from app.models.workspace import Workspace, WorkspaceMember
from app.models.moderation import ModerationRule, ModerationLog


class TestModerationAPIContract:
    """API contract tests for moderation endpoints."""

    @pytest.fixture
    async def moderation_setup(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Set up test user, workspace, and moderation rules."""
        # Create admin user
        admin = User(
            email="modadmin@test.com",
            hashed_password=get_password_hash("password123"),
            full_name="Mod Admin",
            is_active=True,
            is_superuser=True,
        )
        db_session.add(admin)
        await db_session.commit()
        await db_session.refresh(admin)

        # Create regular user
        user = User(
            email="moduser@test.com",
            hashed_password=get_password_hash("password123"),
            full_name="Mod User",
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        # Create workspace
        workspace = Workspace(name="Mod Workspace", owner_id=admin.id)
        db_session.add(workspace)
        await db_session.commit()
        await db_session.refresh(workspace)

        member_admin = WorkspaceMember(workspace_id=workspace.id, user_id=admin.id, role="owner")
        member_user = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="member")
        db_session.add_all([member_admin, member_user])

        # Create moderation rule
        rule = ModerationRule(
            name="No Hate Speech",
            description="Detect hate speech content",
            category="hate_speech",
            severity="high",
            pattern=r"(?i)(hate|racist|discriminat)",
            action="block",
            is_active=True,
            created_by_id=admin.id,
        )
        db_session.add(rule)
        await db_session.commit()

        # Login users
        admin_login = await client.post(
            "/api/v1/auth/login",
            data={"username": admin.email, "password": "password123"}
        )
        admin_token = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        user_login = await client.post(
            "/api/v1/auth/login",
            data={"username": user.email, "password": "password123"}
        )
        user_token = {"Authorization": f"Bearer {user_login.json()['access_token']}"}

        return {
            "admin_id": admin.id,
            "user_id": user.id,
            "workspace_id": workspace.id,
            "rule_id": rule.id,
            "admin_token": admin_token,
            "user_token": user_token,
        }

    @pytest.mark.asyncio
    async def test_moderate_content_endpoint_schema(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test POST /api/v1/moderation/moderate request/response schema."""
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "choices": [{
                    "message": {"content": '{"flagged": false, "categories": {}}'},
                }],
                "usage": {"total_tokens": 10},
            }
            
            response = await client.post(
                "/api/v1/moderation/moderate",
                json={
                    "content": "Hello, how are you?",
                    "content_type": "text",
                },
                headers=moderation_setup["user_token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response schema
        assert "flagged" in data
        assert "action" in data
        assert "results" in data
        assert "query" in data
        assert isinstance(data["flagged"], bool)
        assert isinstance(data["results"], list)
        assert data["action"] in ["allow", "flag", "block"]

    @pytest.mark.asyncio
    async def test_moderate_content_flagged(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test moderation flags inappropriate content."""
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "choices": [{
                    "message": {"content": '{"flagged": true, "categories": {"hate_speech": true}}'},
                }],
                "usage": {"total_tokens": 15},
            }
            
            response = await client.post(
                "/api/v1/moderation/moderate",
                json={
                    "content": "I hate this group of people!",
                    "content_type": "text",
                },
                headers=moderation_setup["user_token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["flagged"] is True
        assert data["action"] == "block"
        assert len(data["results"]) >= 1
        assert any(r["category"] == "hate_speech" for r in data["results"])

    @pytest.mark.asyncio
    async def test_moderate_content_with_rule_match(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test moderation catches rule violations."""
        response = await client.post(
            "/api/v1/moderation/moderate",
            json={
                "content": "This is hateful content!",
                "content_type": "text",
            },
            headers=moderation_setup["user_token"]
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["flagged"] is True
        assert data["action"] == "block"

    @pytest.mark.asyncio
    async def test_moderate_image_content(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test image content moderation."""
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock_chat:
            mock_chat.return_value = {
                "choices": [{
                    "message": {"content": '{"flagged": true, "categories": {"violence": true}}'},
                }],
                "usage": {"total_tokens": 50},
            }
            
            response = await client.post(
                "/api/v1/moderation/moderate",
                json={
                    "content": "https://example.com/violent-image.jpg",
                    "content_type": "image",
                },
                headers=moderation_setup["user_token"]
            )
        
        assert response.status_code == 200
        data = response.json()
        assert data["flagged"] is True
        assert any(r["category"] == "violence" for r in data["results"])

    @pytest.mark.asyncio
    async def test_moderation_rule_crud(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test moderation rule CRUD operations."""
        # Create rule (admin only)
        response = await client.post(
            "/api/v1/moderation/rules",
            json={
                "name": "No Spam",
                "description": "Detect spam content",
                "category": "spam",
                "severity": "medium",
                "pattern": r"(?i)(buy now|click here|limited offer)",
                "action": "flag",
            },
            headers=moderation_setup["admin_token"]
        )
        assert response.status_code == 201
        created_rule = response.json()
        rule_id = created_rule["id"]
        
        # List rules
        response = await client.get("/api/v1/moderation/rules", headers=moderation_setup["admin_token"])
        assert response.status_code == 200
        rules = response.json()
        assert len(rules) >= 2
        
        # Get rule
        response = await client.get(f"/api/v1/moderation/rules/{rule_id}", headers=moderation_setup["admin_token"])
        assert response.status_code == 200
        rule = response.json()
        assert rule["name"] == "No Spam"
        
        # Update rule
        response = await client.patch(
            f"/api/v1/moderation/rules/{rule_id}",
            json={"severity": "high", "action": "block"},
            headers=moderation_setup["admin_token"]
        )
        assert response.status_code == 200
        updated = response.json()
        assert updated["severity"] == "high"
        assert updated["action"] == "block"
        
        # Delete rule
        response = await client.delete(f"/api/v1/moderation/rules/{rule_id}", headers=moderation_setup["admin_token"])
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_moderation_rule_validation(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test moderation rule validation."""
        # Missing required fields
        response = await client.post(
            "/api/v1/moderation/rules",
            json={},
            headers=moderation_setup["admin_token"]
        )
        assert response.status_code == 422
        
        # Invalid regex pattern
        response = await client.post(
            "/api/v1/moderation/rules",
            json={
                "name": "Invalid Regex",
                "category": "test",
                "severity": "low",
                "pattern": "[invalid",
                "action": "flag",
            },
            headers=moderation_setup["admin_token"]
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_appeal_submission(
        self, client: AsyncClient, db_session: AsyncSession, moderation_setup: dict
    ):
        """Test moderation appeal submission."""
        # Create a moderation log first
        log = ModerationLog(
            content_id=uuid4(),
            content_type="message",
            user_id=moderation_setup["user_id"],
            workspace_id=moderation_setup["workspace_id"],
            rule_id=moderation_setup["rule_id"],
            action="block",
            reason="Hate speech detected",
            confidence=0.95,
        )
        db_session.add(log)
        await db_session.commit()
        await db_session.refresh(log)

        # Submit appeal
        response = await client.post(
            "/api/v1/moderation/appeals",
            json={
                "log_id": str(log.id),
                "reason": "This was a false positive, I was quoting a book.",
            },
            headers=moderation_setup["user_token"]
        )
        
        assert response.status_code == 201
        appeal = response.json()
        assert appeal["log_id"] == str(log.id)
        assert appeal["status"] == "pending"

    @pytest.mark.asyncio
    async def test_appeal_review(
        self, client: AsyncClient, db_session: AsyncSession, moderation_setup: dict
    ):
        """Test appeal review by admin."""
        # Create appeal
        log = ModerationLog(
            content_id=uuid4(),
            content_type="message",
            user_id=moderation_setup["user_id"],
            workspace_id=moderation_setup["workspace_id"],
            rule_id=moderation_setup["rule_id"],
            action="block",
            reason="Hate speech detected",
            confidence=0.95,
        )
        db_session.add(log)
        await db_session.commit()
        await db_session.refresh(log)

        from app.models.moderation import ModerationAppeal
        appeal = ModerationAppeal(
            log_id=log.id,
            user_id=moderation_setup["user_id"],
            reason="False positive",
            status="pending",
        )
        db_session.add(appeal)
        await db_session.commit()
        await db_session.refresh(appeal)

        # Admin reviews and approves
        response = await client.post(
            f"/api/v1/moderation/appeals/{appeal.id}/review",
            json={
                "decision": "approved",
                "review_notes": "Valid appeal, content is benign",
            },
            headers=moderation_setup["admin_token"]
        )
        
        assert response.status_code == 200
        reviewed = response.json()
        assert reviewed["status"] == "approved"

    @pytest.mark.asyncio
    async def test_appeal_reject(
        self, client: AsyncClient, db_session: AsyncSession, moderation_setup: dict
    ):
        """Test appeal rejection."""
        log = ModerationLog(
            content_id=uuid4(),
            content_type="message",
            user_id=moderation_setup["user_id"],
            workspace_id=moderation_setup["workspace_id"],
            rule_id=moderation_setup["rule_id"],
            action="block",
            reason="Hate speech detected",
            confidence=0.95,
        )
        db_session.add(log)
        await db_session.commit()
        await db_session.refresh(log)

        from app.models.moderation import ModerationAppeal
        appeal = ModerationAppeal(
            log_id=log.id,
            user_id=moderation_setup["user_id"],
            reason="False positive",
            status="pending",
        )
        db_session.add(appeal)
        await db_session.commit()
        await db_session.refresh(appeal)

        # Admin reviews and rejects
        response = await client.post(
            f"/api/v1/moderation/appeals/{appeal.id}/review",
            json={
                "decision": "rejected",
                "review_notes": "Appeal denied, violation confirmed",
            },
            headers=moderation_setup["admin_token"]
        )
        
        assert response.status_code == 200
        reviewed = response.json()
        assert reviewed["status"] == "rejected"

    @pytest.mark.asyncio
    async def test_moderation_logs_listing(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test listing moderation logs."""
        response = await client.get(
            f"/api/v1/workspaces/{moderation_setup['workspace_id']}/moderation/logs",
            headers=moderation_setup["admin_token"]
        )
        
        assert response.status_code == 200
        logs = response.json()
        assert isinstance(logs, list)

    @pytest.mark.asyncio
    async def test_moderation_stats(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test moderation statistics endpoint."""
        with patch("app.services.moderation_service.ModerationService.get_stats") as mock_stats:
            mock_stats.return_value = {
                "total_moderated": 1000,
                "flagged_count": 50,
                "blocked_count": 30,
                "flagged_count": 20,
                "by_category": {"hate_speech": 20, "sexual": 15, "violence": 10, "spam": 5},
                "by_action": {"block": 30, "flag": 20},
                "false_positive_rate": 0.05,
            }
            
            response = await client.get(
                f"/api/v1/workspaces/{moderation_setup['workspace_id']}/moderation/stats",
                headers=moderation_setup["admin_token"]
            )
        
        assert response.status_code == 200
        stats = response.json()
        assert stats["total_moderated"] == 1000
        assert stats["by_category"]["hate_speech"] == 20

    @pytest.mark.asyncio
    async def test_moderation_error_responses(
        self, client: AsyncClient, moderation_setup: dict
    ):
        """Test moderation error responses."""
        # Unauthorized access to admin endpoints
        response = await client.post(
            "/api/v1/moderation/rules",
            json={"name": "Test", "category": "test", "severity": "low", "pattern": "test", "action": "flag"},
            headers=moderation_setup["user_token"]  # Non-admin
        )
        assert response.status_code == 403
        
        # Invalid appeal ID
        response = await client.post(
            "/api/v1/moderation/appeals/invalid-id/review",
            json={"decision": "approved"},
            headers=moderation_setup["admin_token"]
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_openapi_schema_moderation_endpoints(
        self, client: AsyncClient
    ):
        """Test OpenAPI schema includes moderation endpoints."""
        response = await client.get("/openapi.json")
        schema = response.json()
        paths = schema.get("paths", {})
        
        # Check moderation endpoints
        assert "/api/v1/moderation/moderate" in paths
        assert "post" in paths["/api/v1/moderation/moderate"]
        
        assert "/api/v1/moderation/rules" in paths
        assert "get" in paths["/api/v1/moderation/rules"]
        assert "post" in paths["/api/v1/moderation/rules"]
        
        assert "/api/v1/moderation/appeals" in paths
        assert "post" in paths["/api/v1/moderation/appeals"]


class TestModerationAPIPropertyBased:
    """Property-based tests for moderation API."""

    from hypothesis import given, strategies as st, assume
    
    @given(
        content=st.text(min_size=1, max_size=500),
    )
    @pytest.mark.asyncio
    async def test_moderate_various_content(
        self, content: str,
        client: AsyncClient, moderation_setup: dict
    ):
        """Test moderation with various content."""
        assume(len(content.strip()) > 0)
        
        with patch("app.services.provider_service.ProviderService.chat_completion") as mock:
            mock.return_value = {
                "choices": [{"message": {"content": '{"flagged": false, "categories": {}}'}}],
                "usage": {"total_tokens": 10},
            }
            
            response = await client.post(
                "/api/v1/moderation/moderate",
                json={"content": content, "content_type": "text"},
                headers=moderation_setup["user_token"]
            )
        
        assert response.status_code == 200

    @given(
        pattern=st.from_regex(r"[a-zA-Z0-9\s\.\*\+\?\|\(\)\[\]\{\}\^\$\-]+", fullmatch=True),
    )
    @pytest.mark.asyncio
    async def test_rule_creation_valid_patterns(
        self, pattern: str,
        client: AsyncClient, moderation_setup: dict
    ):
        """Test rule creation with various regex patterns."""
        # Skip invalid regex
        import re
        try:
            re.compile(pattern)
        except re.error:
            assume(False)
        
        response = await client.post(
            "/api/v1/moderation/rules",
            json={
                "name": "Test Rule",
                "category": "test",
                "severity": "low",
                "pattern": pattern,
                "action": "flag",
            },
            headers=moderation_setup["admin_token"]
        )
        
        assert response.status_code in (201, 422)