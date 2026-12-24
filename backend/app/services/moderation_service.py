"""
Enhanced Moderation service for NexaAI Workspace.

Integrates Repo A's ModerationService with:
- OpenAI moderation API
- Custom keyword/pattern filtering
- Configurable thresholds per category
- Batch moderation
- Streaming moderation for real-time chat
"""
import re
from dataclasses import dataclass, field
from enum import Enum as PyEnum
from typing import TYPE_CHECKING, Optional

from app.core.config import settings

if TYPE_CHECKING:
    from openai import AsyncOpenAI


class ModerationProvider(str, PyEnum):
    """Supported moderation providers."""

    OPENAI = "openai"
    CUSTOM = "custom"
    NONE = "none"


class ModerationAction(str, PyEnum):
    """Actions to take on flagged content."""

    ALLOW = "allow"
    FLAG = "flag"      # Log but allow
    BLOCK = "block"    # Reject the content
    REDACT = "redact"  # Redact sensitive parts


@dataclass
class ModerationThresholds:
    """Configurable thresholds for each category."""

    sexual: float = 0.7
    hate: float = 0.7
    harassment: float = 0.7
    self_harm: float = 0.7
    sexual_minors: float = 0.5
    hate_threatening: float = 0.5
    violence: float = 0.7
    violence_graphic: float = 0.7

    def get(self, category: str) -> float:
        return getattr(self, category, 0.7)

    def set(self, category: str, value: float) -> None:
        if hasattr(self, category):
            setattr(self, category, value)


@dataclass
class ModerationCategoryResult:
    """Result for a single moderation category."""

    flagged: bool
    score: float
    threshold: float


@dataclass
class ModerationResult:
    """Result of content moderation."""

    flagged: bool
    action: ModerationAction
    categories: dict[str, ModerationCategoryResult] = field(default_factory=dict)
    provider: str = "none"
    model: str = "none"
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "flagged": self.flagged,
            "action": self.action.value,
            "categories": {
                k: {"flagged": v.flagged, "score": v.score, "threshold": v.threshold}
                for k, v in self.categories.items()
            },
            "provider": self.provider,
            "model": self.model,
            "metadata": self.metadata,
        }


class ModerationService:
    """
    Content moderation service.

    Integrates Repo A's ModerationService patterns with support for
    multiple moderation providers and configurable thresholds.
    """

    def __init__(
        self,
        provider: ModerationProvider = ModerationProvider.OPENAI,
        thresholds: ModerationThresholds | None = None,
        default_action: ModerationAction = ModerationAction.BLOCK,
    ):
        self.provider = provider
        self.thresholds = thresholds or ModerationThresholds()
        self.default_action = default_action
        self._openai_client = None
        self._custom_patterns: list[tuple[re.Pattern, str]] = []

        # Load custom patterns
        self._load_custom_patterns()

    def _load_custom_patterns(self) -> None:
        """Load custom keyword/pattern filters."""
        # Default patterns (can be extended via config)
        patterns = [
            # PII patterns
            (r'\b\d{3}-\d{2}-\d{4}\b', "ssn"),
            (r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b', "credit_card"),
            # Custom keywords (extend as needed)
        ]

        for pattern, category in patterns:
            self._custom_patterns.append((re.compile(pattern, re.IGNORECASE), category))

    def add_custom_pattern(self, pattern: str, category: str) -> None:
        """Add a custom regex pattern for moderation."""
        self._custom_patterns.append((re.compile(pattern, re.IGNORECASE), category))

    def _get_openai_client(self) -> "AsyncOpenAI | None":
        """Get OpenAI client for moderation."""
        if self._openai_client is None and settings.OPENAI_API_KEY:
            from openai import AsyncOpenAI
            self._openai_client = AsyncOpenAI(
                api_key=settings.OPENAI_API_KEY,
                organization=settings.OPENAI_ORG_ID,
                base_url=settings.OPENAI_BASE_URL,
            )
        return self._openai_client

    async def moderate(
        self,
        text: str,
        provider: ModerationProvider | None = None,
        thresholds: ModerationThresholds | None = None,
    ) -> ModerationResult:
        """
        Moderate text content.

        Args:
            text: Text to moderate
            provider: Override provider
            thresholds: Override thresholds

        Returns:
            ModerationResult with flagged status and category scores
        """
        provider = provider or self.provider
        thresholds = thresholds or self.thresholds

        if provider == ModerationProvider.OPENAI:
            return await self._moderate_openai(text, thresholds)
        elif provider == ModerationProvider.CUSTOM:
            return await self._moderate_custom(text, thresholds)
        else:
            return ModerationResult(
                flagged=False,
                action=ModerationAction.ALLOW,
                categories={},
                provider="none",
                model="none",
            )

    async def _moderate_openai(
        self, text: str, thresholds: ModerationThresholds
    ) -> ModerationResult:
        """Moderate using OpenAI Moderation API."""
        client = self._get_openai_client()
        if not client:
            return ModerationResult(
                flagged=False,
                action=ModerationAction.ALLOW,
                categories={},
                provider="openai",
                model="omitted",
                metadata={"warning": "OpenAI not configured"},
            )

        try:
            response = await client.moderations.create(
                input=text,
                model="omni-moderation-latest",
            )

            result = response.results[0]

            # Build category results with thresholds
            categories = {}
            openai_categories = [
                "sexual", "hate", "harassment", "self_harm",
                "sexual_minors", "hate_threatening", "violence", "violence_graphic"
            ]

            flagged_any = False
            for cat in openai_categories:
                cat_result = getattr(result.categories, cat)
                cat_score = getattr(result.category_scores, cat)
                threshold = thresholds.get(cat)
                flagged = cat_score >= threshold
                flagged_any = flagged_any or flagged

                categories[cat] = ModerationCategoryResult(
                    flagged=flagged,
                    score=cat_score,
                    threshold=threshold,
                )

            # Also check custom patterns
            custom_results = self._check_custom_patterns(text)
            for cat, score in custom_results.items():
                threshold = thresholds.get(cat) if hasattr(thresholds, cat) else 0.5
                flagged = score >= threshold
                flagged_any = flagged_any or flagged
                categories[cat] = ModerationCategoryResult(
                    flagged=flagged,
                    score=score,
                    threshold=threshold,
                )

            return ModerationResult(
                flagged=flagged_any or result.flagged,
                action=self.default_action if (flagged_any or result.flagged) else ModerationAction.ALLOW,
                categories=categories,
                provider="openai",
                model="omni-moderation-latest",
            )

        except Exception as e:
            import structlog
            logger = structlog.get_logger(__name__)
            logger.warning("moderation_failed", error=str(e))

            # On error, allow content but log
            return ModerationResult(
                flagged=False,
                action=ModerationAction.ALLOW,
                categories={},
                provider="openai",
                model="error",
                metadata={"error": str(e)},
            )

    async def _moderate_custom(
        self, text: str, thresholds: ModerationThresholds
    ) -> ModerationResult:
        """Custom moderation logic (keyword-based, pattern-based)."""
        custom_results = self._check_custom_patterns(text)

        categories = {}
        flagged_any = False

        for cat, score in custom_results.items():
            threshold = thresholds.get(cat) if hasattr(thresholds, cat) else 0.5
            flagged = score >= threshold
            flagged_any = flagged_any or flagged
            categories[cat] = ModerationCategoryResult(
                flagged=flagged,
                score=score,
                threshold=threshold,
            )

        return ModerationResult(
            flagged=flagged_any,
            action=self.default_action if flagged_any else ModerationAction.ALLOW,
            categories=categories,
            provider="custom",
            model="pattern-matcher",
        )

    def _check_custom_patterns(self, text: str) -> dict[str, float]:
        """Check text against custom patterns."""
        results = {}

        for pattern, category in self._custom_patterns:
            matches = pattern.findall(text)
            if matches:
                # Score based on match count (capped at 1.0)
                score = min(len(matches) * 0.3, 1.0)
                results[category] = max(results.get(category, 0), score)

        return results

    async def moderate_batch(
        self,
        texts: list[str],
        provider: ModerationProvider | None = None,
        thresholds: ModerationThresholds | None = None,
    ) -> list[ModerationResult]:
        """Moderate multiple texts in batch."""
        if provider == ModerationProvider.OPENAI:
            return await self._moderate_openai_batch(texts, thresholds or self.thresholds)
        else:
            return [await self.moderate(text, provider, thresholds) for text in texts]

    async def _moderate_openai_batch(
        self, texts: list[str], thresholds: ModerationThresholds
    ) -> list[ModerationResult]:
        """Moderate batch using OpenAI."""
        client = self._get_openai_client()
        if not client:
            return [
                ModerationResult(
                    flagged=False,
                    action=ModerationAction.ALLOW,
                    categories={},
                    provider="openai",
                    model="omitted",
                )
                for _ in texts
            ]

        try:
            response = await client.moderations.create(
                input=texts,
                model="omni-moderation-latest",
            )

            results = []
            for i, result in enumerate(response.results):
                categories = {}
                openai_categories = [
                    "sexual", "hate", "harassment", "self_harm",
                    "sexual_minors", "hate_threatening", "violence", "violence_graphic"
                ]

                flagged_any = False
                for cat in openai_categories:
                    cat_result = getattr(result.categories, cat)
                    cat_score = getattr(result.category_scores, cat)
                    threshold = thresholds.get(cat)
                    flagged = cat_score >= threshold
                    flagged_any = flagged_any or flagged

                    categories[cat] = ModerationCategoryResult(
                        flagged=flagged,
                        score=cat_score,
                        threshold=threshold,
                    )

                # Check custom patterns for each text
                custom_results = self._check_custom_patterns(texts[i])
                for cat, score in custom_results.items():
                    threshold = thresholds.get(cat) if hasattr(thresholds, cat) else 0.5
                    flagged = score >= threshold
                    flagged_any = flagged_any or flagged
                    categories[cat] = ModerationCategoryResult(
                        flagged=flagged,
                        score=score,
                        threshold=threshold,
                    )

                results.append(
                    ModerationResult(
                        flagged=flagged_any or result.flagged,
                        action=self.default_action if (flagged_any or result.flagged) else ModerationAction.ALLOW,
                        categories=categories,
                        provider="openai",
                        model="omni-moderation-latest",
                    )
                )

            return results

        except Exception as e:
            import structlog
            logger = structlog.get_logger(__name__)
            logger.warning("batch_moderation_failed", error=str(e))

            return [
                ModerationResult(
                    flagged=False,
                    action=ModerationAction.ALLOW,
                    categories={},
                    provider="openai",
                    model="error",
                )
                for _ in texts
            ]

    async def moderate_streaming(
        self, text_chunks: list[str]
    ) -> ModerationResult:
        """
        Moderate streaming text chunks.

        Useful for real-time chat moderation where text arrives in chunks.
        """
        # Combine chunks for moderation
        full_text = "".join(text_chunks)
        return await self.moderate(full_text)

    def get_moderation_config(self) -> dict:
        """Get current moderation configuration."""
        return {
            "provider": self.provider.value,
            "thresholds": {
                "sexual": self.thresholds.sexual,
                "hate": self.thresholds.hate,
                "harassment": self.thresholds.harassment,
                "self_harm": self.thresholds.self_harm,
                "sexual_minors": self.thresholds.sexual_minors,
                "hate_threatening": self.thresholds.hate_threatening,
                "violence": self.thresholds.violence,
                "violence_graphic": self.thresholds.violence_graphic,
            },
            "default_action": self.default_action.value,
            "custom_patterns_count": len(self._custom_patterns),
        }

    def update_thresholds(self, thresholds: dict[str, float]) -> None:
        """Update moderation thresholds."""
        for cat, value in thresholds.items():
            self.thresholds.set(cat, value)


# Global instance with default configuration
moderation_service = ModerationService(
    provider=ModerationProvider.OPENAI if settings.OPENAI_API_KEY else ModerationProvider.CUSTOM,
)