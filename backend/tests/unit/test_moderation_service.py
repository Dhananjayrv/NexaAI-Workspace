"""
Unit tests for ModerationService.

Tests cover:
- Content moderation (text and images)
- Policy violation detection
- Custom rule management
- Moderation logging
- Appeal handling
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.models.moderation import ModerationLog, ModerationRule, ModerationAction
from app.schemas.moderation import (
    ModerationRequest,
    ModerationResponse,
    ModerationResult,
    RuleCreate,
    RuleUpdate,
    AppealRequest,
    AppealResponse,
)
from app.services.moderation_service import ModerationService
from app.services.moderation_repository import ModerationRepository
from app.services.provider_service import ProviderService


class TestModerationServiceUnit:
    """Unit tests for ModerationService with mocked dependencies."""

    @pytest.fixture
    def mock_moderation_repo(self) -> MagicMock:
        """Create a mock ModerationRepository."""
        repo = MagicMock(spec=ModerationRepository)
        repo.create_log = AsyncMock()
        repo.get_log = AsyncMock()
        repo.list_logs = AsyncMock()
        repo.create_rule = AsyncMock()
        repo.get_rule = AsyncMock()
        repo.list_rules = AsyncMock()
        repo.update_rule = AsyncMock()
        repo.delete_rule = AsyncMock()
        repo.create_appeal = AsyncMock()
        repo.get_appeal = AsyncMock()
        repo.update_appeal = AsyncMock()
        return repo

    @pytest.fixture
    def mock_provider_service(self) -> MagicMock:
        """Create a mock ProviderService for AI-based moderation."""
        service = MagicMock(spec=ProviderService)
        service.chat_completion = AsyncMock()
        return service

    @pytest.fixture
    def moderation_service(
        self,
        mock_moderation_repo: MagicMock,
        mock_provider_service: MagicMock,
    ) -> ModerationService:
        """Create ModerationService with mocked dependencies."""
        return ModerationService(
            moderation_repo=mock_moderation_repo,
            provider_service=mock_provider_service,
        )

    @pytest.fixture
    def sample_rule(self) -> ModerationRule:
        """Create a sample moderation rule."""
        return ModerationRule(
            id=uuid4(),
            name="No Hate Speech",
            description="Detect hate speech content",
            category="hate_speech",
            severity="high",
            pattern=r"(?i)(hate|racist|discriminat)",
            action="block",
            is_active=True,
            created_by_id=uuid4(),
        )

    @pytest.fixture
    def sample_log(self) -> ModerationLog:
        """Create a sample moderation log."""
        return ModerationLog(
            id=uuid4(),
            content_id=uuid4(),
            content_type="message",
            user_id=uuid4(),
            workspace_id=uuid4(),
            rule_id=uuid4(),
            action="block",
            reason="Hate speech detected",
            confidence=0.95,
            metadata={"matched_pattern": "hate"},
        )

    # --- Content Moderation Tests ---

    @pytest.mark.asyncio
    async def test_moderate_text_clean(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, mock_provider_service: MagicMock
    ):
        """Test moderation of clean text."""
        request = ModerationRequest(
            content="Hello, how are you today?",
            content_type="text",
            user_id=uuid4(),
            workspace_id=uuid4(),
        )
        
        # Mock AI moderation returning clean
        mock_provider_service.chat_completion.return_value = {
            "choices": [{
                "message": {"content": '{"flagged": false, "categories": {}}'},
            }],
            "usage": {"total_tokens": 10},
        }
        
        # No rules match
        mock_moderation_repo.list_rules.return_value = []
        
        response = await moderation_service.moderate(request)
        
        assert isinstance(response, ModerationResponse)
        assert response.flagged is False
        assert response.action == "allow"
        assert len(response.results) == 0

    @pytest.mark.asyncio
    async def test_moderate_text_flagged_by_rule(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, mock_provider_service: MagicMock,
        sample_rule: ModerationRule
    ):
        """Test moderation flags content matching a rule."""
        request = ModerationRequest(
            content="I hate this so much!",
            content_type="text",
            user_id=uuid4(),
            workspace_id=uuid4(),
        )
        
        mock_provider_service.chat_completion.return_value = {
            "choices": [{
                "message": {"content": '{"flagged": false, "categories": {}}'},
            }],
            "usage": {"total_tokens": 10},
        }
        
        mock_moderation_repo.list_rules.return_value = [sample_rule]
        mock_moderation_repo.create_log.return_value = ModerationLog(
            id=uuid4(),
            **request.model_dump(),
            rule_id=sample_rule.id,
            action="block",
            reason="Rule matched: No Hate Speech",
            confidence=1.0,
        )
        
        response = await moderation_service.moderate(request)
        
        assert response.flagged is True
        assert response.action == "block"
        assert len(response.results) == 1
        assert response.results[0].category == "hate_speech"
        assert response.results[0].rule_id == sample_rule.id
        mock_moderation_repo.create_log.assert_called_once()

    @pytest.mark.asyncio
    async def test_moderate_text_flagged_by_ai(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, mock_provider_service: MagicMock
    ):
        """Test moderation flags content via AI detection."""
        request = ModerationRequest(
            content="This content contains explicit sexual material...",
            content_type="text",
            user_id=uuid4(),
            workspace_id=uuid4(),
        )
        
        # Mock AI moderation returning flagged
        mock_provider_service.chat_completion.return_value = {
            "choices": [{
                "message": {"content": '{"flagged": true, "categories": {"sexual": true, "violence": false}}'},
            }],
            "usage": {"total_tokens": 15},
        }
        
        mock_moderation_repo.list_rules.return_value = []
        mock_moderation_repo.create_log.return_value = ModerationLog(
            id=uuid4(),
            **request.model_dump(),
            rule_id=None,
            action="block",
            reason="AI moderation: sexual content detected",
            confidence=0.92,
        )
        
        response = await moderation_service.moderate(request)
        
        assert response.flagged is True
        assert response.action == "block"
        assert any(r.category == "sexual" for r in response.results)

    @pytest.mark.asyncio
    async def test_moderate_image(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, mock_provider_service: MagicMock
    ):
        """Test image moderation."""
        request = ModerationRequest(
            content="https://example.com/image.jpg",
            content_type="image",
            user_id=uuid4(),
            workspace_id=uuid4(),
        )
        
        # Mock vision model response
        mock_provider_service.chat_completion.return_value = {
            "choices": [{
                "message": {"content": '{"flagged": true, "categories": {"violence": true}}'},
            }],
            "usage": {"total_tokens": 50},
        }
        
        mock_moderation_repo.list_rules.return_value = []
        mock_moderation_repo.create_log.return_value = ModerationLog(
            id=uuid4(),
            **request.model_dump(),
            rule_id=None,
            action="block",
            reason="AI vision: violence detected",
            confidence=0.88,
        )
        
        response = await moderation_service.moderate(request)
        
        assert response.flagged is True
        assert response.action == "block"
        assert any(r.category == "violence" for r in response.results)

    @pytest.mark.asyncio
    async def test_moderate_with_custom_rules(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock
    ):
        """Test moderation with multiple custom rules."""
        rules = [
            ModerationRule(
                id=uuid4(), name="No PII", category="pii", severity="high",
                pattern=r"\b\d{3}-\d{2}-\d{4}\b", action="flag", is_active=True,
                created_by_id=uuid4(),
            ),
            ModerationRule(
                id=uuid4(), name="No Profanity", category="profanity", severity="medium",
                pattern=r"(?i)(damn|hell)", action="flag", is_active=True,
                created_by_id=uuid4(),
            ),
        ]
        
        request = ModerationRequest(
            content="My SSN is 123-45-6789 and this is damn good!",
            content_type="text",
            user_id=uuid4(),
            workspace_id=uuid4(),
        )
        
        mock_moderation_repo.list_rules.return_value = rules
        mock_moderation_repo.create_log.return_value = ModerationLog(
            id=uuid4(), **request.model_dump(),
            rule_id=rules[0].id, action="flag", reason="PII detected", confidence=1.0,
        )
        
        response = await moderation_service.moderate(request)
        
        assert response.flagged is True
        assert response.action == "flag"
        assert len(response.results) == 2  # Both rules matched
        categories = [r.category for r in response.results]
        assert "pii" in categories
        assert "profanity" in categories

    @pytest.mark.asyncio
    async def test_moderate_inactive_rule_ignored(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, mock_provider_service: MagicMock,
        sample_rule: ModerationRule
    ):
        """Test inactive rules are ignored."""
        sample_rule.is_active = False
        
        request = ModerationRequest(
            content="I hate this!",
            content_type="text",
            user_id=uuid4(),
            workspace_id=uuid4(),
        )
        
        mock_provider_service.chat_completion.return_value = {
            "choices": [{"message": {"content": '{"flagged": false, "categories": {}}'}}],
        }
        mock_moderation_repo.list_rules.return_value = [sample_rule]
        
        response = await moderation_service.moderate(request)
        
        assert response.flagged is False
        mock_moderation_repo.create_log.assert_not_called()

    # --- Rule Management Tests ---

    @pytest.mark.asyncio
    async def test_create_rule(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock
    ):
        """Test creating a moderation rule."""
        rule_data = RuleCreate(
            name="No Spam",
            description="Detect spam content",
            category="spam",
            severity="medium",
            pattern=r"(?i)(buy now|click here|limited offer)",
            action="flag",
        )
        
        created = ModerationRule(
            id=uuid4(),
            **rule_data.model_dump(),
            is_active=True,
            created_by_id=uuid4(),
        )
        mock_moderation_repo.create_rule.return_value = created
        
        rule = await moderation_service.create_rule(rule_data, created.created_by_id)
        
        assert rule.name == "No Spam"
        assert rule.pattern == rule_data.pattern
        assert rule.is_active is True
        mock_moderation_repo.create_rule.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_rule(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, sample_rule: ModerationRule
    ):
        """Test updating a moderation rule."""
        mock_moderation_repo.get_rule.return_value = sample_rule
        
        update = RuleUpdate(
            name="Updated Rule",
            severity="critical",
            action="block",
        )
        updated = ModerationRule(
            **sample_rule.model_dump(),
            name="Updated Rule",
            severity="critical",
            action="block",
        )
        mock_moderation_repo.update_rule.return_value = updated
        
        rule = await moderation_service.update_rule(sample_rule.id, update)
        
        assert rule.name == "Updated Rule"
        assert rule.severity == "critical"
        assert rule.action == "block"
        mock_moderation_repo.update_rule.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_rule(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, sample_rule: ModerationRule
    ):
        """Test deleting a moderation rule."""
        mock_moderation_repo.get_rule.return_value = sample_rule
        
        result = await moderation_service.delete_rule(sample_rule.id)
        
        assert result == {"message": "Rule deleted successfully"}
        mock_moderation_repo.delete_rule.assert_called_once_with(sample_rule.id)

    @pytest.mark.asyncio
    async def test_list_rules(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, sample_rule: ModerationRule
    ):
        """Test listing moderation rules."""
        mock_moderation_repo.list_rules.return_value = [sample_rule]
        
        rules = await moderation_service.list_rules(active_only=True)
        
        assert len(rules) == 1
        assert rules[0].id == sample_rule.id
        mock_moderation_repo.list_rules.assert_called_once_with(active_only=True)

    # --- Appeal Tests ---

    @pytest.mark.asyncio
    async def test_submit_appeal(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, sample_log: ModerationLog
    ):
        """Test submitting a moderation appeal."""
        mock_moderation_repo.get_log.return_value = sample_log
        
        appeal_data = AppealRequest(
            log_id=sample_log.id,
            user_id=sample_log.user_id,
            reason="This was a false positive, I was quoting a book.",
        )
        
        appeal = ModerationLog(
            id=uuid4(),
            log_id=sample_log.id,
            user_id=sample_log.user_id,
            reason=appeal_data.reason,
            status="pending",
        )
        mock_moderation_repo.create_appeal.return_value = appeal
        
        result = await moderation_service.submit_appeal(appeal_data)
        
        assert result.log_id == sample_log.id
        assert result.status == "pending"
        mock_moderation_repo.create_appeal.assert_called_once()

    @pytest.mark.asyncio
    async def test_review_appeal_approve(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, sample_log: ModerationLog
    ):
        """Test reviewing and approving an appeal."""
        appeal = ModerationLog(
            id=uuid4(),
            log_id=sample_log.id,
            user_id=sample_log.user_id,
            reason="False positive",
            status="pending",
        )
        mock_moderation_repo.get_appeal.return_value = appeal
        mock_moderation_repo.get_log.return_value = sample_log
        
        reviewed = ModerationLog(
            **appeal.model_dump(),
            status="approved",
            reviewed_by_id=uuid4(),
            reviewed_at=datetime.utcnow(),
        )
        mock_moderation_repo.update_appeal.return_value = reviewed
        
        # Also update the original log
        updated_log = ModerationLog(
            **sample_log.model_dump(),
            action="allow",  # Override the block
        )
        mock_moderation_repo.update_log = AsyncMock(return_value=updated_log)
        
        result = await moderation_service.review_appeal(
            appeal.id, "approved", uuid4(), "Valid appeal, content is benign"
        )
        
        assert result.status == "approved"
        mock_moderation_repo.update_appeal.assert_called_once()
        mock_moderation_repo.update_log.assert_called_once()

    @pytest.mark.asyncio
    async def test_review_appeal_reject(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, sample_log: ModerationLog
    ):
        """Test reviewing and rejecting an appeal."""
        appeal = ModerationLog(
            id=uuid4(),
            log_id=sample_log.id,
            user_id=sample_log.user_id,
            reason="False positive",
            status="pending",
        )
        mock_moderation_repo.get_appeal.return_value = appeal
        
        reviewed = ModerationLog(
            **appeal.model_dump(),
            status="rejected",
            reviewed_by_id=uuid4(),
            reviewed_at=datetime.utcnow(),
        )
        mock_moderation_repo.update_appeal.return_value = reviewed
        
        result = await moderation_service.review_appeal(
            appeal.id, "rejected", uuid4(), "Appeal denied, violation confirmed"
        )
        
        assert result.status == "rejected"
        mock_moderation_repo.update_appeal.assert_called_once()

    # --- Moderation Log Tests ---

    @pytest.mark.asyncio
    async def test_get_moderation_logs(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, sample_log: ModerationLog
    ):
        """Test retrieving moderation logs."""
        mock_moderation_repo.list_logs.return_value = [sample_log]
        
        logs = await moderation_service.get_moderation_logs(
            workspace_id=sample_log.workspace_id,
            user_id=sample_log.user_id,
            limit=10,
        )
        
        assert len(logs) == 1
        assert logs[0].id == sample_log.id
        mock_moderation_repo.list_logs.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_moderation_stats(
        self, moderation_service: ModerationService,
        mock_moderation_repo: MagicMock
    ):
        """Test getting moderation statistics."""
        mock_moderation_repo.get_stats = AsyncMock(return_value={
            "total_moderated": 1000,
            "flagged_count": 50,
            "blocked_count": 30,
            "flagged_count": 20,
            "by_category": {"hate_speech": 20, "sexual": 15, "violence": 10, "spam": 5},
            "by_action": {"block": 30, "flag": 20},
            "false_positive_rate": 0.05,
        })
        
        stats = await moderation_service.get_stats(workspace_id=uuid4())
        
        assert stats["total_moderated"] == 1000
        assert stats["flagged_count"] == 50
        assert stats["by_category"]["hate_speech"] == 20


# Property-based tests
from hypothesis import given, strategies as st, assume
import re

class TestModerationServicePropertyBased:
    """Property-based tests for ModerationService."""

    @given(
        pattern=st.from_regex(r"[a-zA-Z0-9\s\.\*\+\?\|\(\)\[\]\{\}\^\$\-]+", fullmatch=True),
        test_string=st.text(min_size=1, max_size=100),
    )
    @pytest.mark.asyncio
    async def test_rule_pattern_matching(
        self, pattern: str, test_string: str,
        moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, mock_provider_service: MagicMock
    ):
        """Test rule pattern matching with various regex patterns."""
        # Skip invalid regex patterns
        try:
            re.compile(pattern)
        except re.error:
            assume(False)
        
        rule = ModerationRule(
            id=uuid4(), name="Test", category="test", severity="low",
            pattern=pattern, action="flag", is_active=True, created_by_id=uuid4(),
        )
        
        request = ModerationRequest(
            content=test_string, content_type="text", user_id=uuid4(), workspace_id=uuid4(),
        )
        
        mock_provider_service.chat_completion.return_value = {
            "choices": [{"message": {"content": '{"flagged": false, "categories": {}}'}}],
        }
        mock_moderation_repo.list_rules.return_value = [rule]
        mock_moderation_repo.create_log.return_value = ModerationLog(
            id=uuid4(), **request.model_dump(), rule_id=rule.id,
            action="flag", reason="Matched", confidence=1.0,
        )
        
        response = await moderation_service.moderate(request)
        
        # Verify regex matching behavior matches Python's re
        expected_match = bool(re.search(pattern, test_string))
        if expected_match:
            assert response.flagged is True
        else:
            assert response.flagged is False

    @given(
        content=st.text(min_size=1, max_size=500),
        categories=st.lists(st.sampled_from(["hate", "sexual", "violence", "harassment", "self-harm"]), min_size=0, max_size=5),
    )
    @pytest.mark.asyncio
    async def test_ai_moderation_categories(
        self, content: str, categories: list[str],
        moderation_service: ModerationService,
        mock_moderation_repo: MagicMock, mock_provider_service: MagicMock
    ):
        """Test AI moderation with various category combinations."""
        flagged = len(categories) > 0
        category_dict = {cat: True for cat in categories}
        
        mock_provider_service.chat_completion.return_value = {
            "choices": [{
                "message": {"content": f'{{"flagged": {str(flagged).lower()}, "categories": {category_dict}}}'},
            }],
        }
        mock_moderation_repo.list_rules.return_value = []
        
        if flagged:
            mock_moderation_repo.create_log.return_value = ModerationLog(
                id=uuid4(), content=content, content_type="text",
                user_id=uuid4(), workspace_id=uuid4(), rule_id=None,
                action="block", reason="AI flagged", confidence=0.9,
            )
        
        request = ModerationRequest(
            content=content, content_type="text", user_id=uuid4(), workspace_id=uuid4(),
        )
        
        response = await moderation_service.moderate(request)
        
        assert response.flagged == flagged
        if flagged:
            response_cats = [r.category for r in response.results]
            for cat in categories:
                assert cat in response_cats