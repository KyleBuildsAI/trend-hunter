"""
Abstract base collector and the RawSignal data model.

Every data source collector must subclass Collector and implement
the collect() method, returning a list of RawSignal instances.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from trend_hunter.config import SourceConfig

logger = logging.getLogger(__name__)


@dataclass
class EngagementMetrics:
    """Engagement statistics for a signal."""

    upvotes: int = 0
    downvotes: int = 0
    comments: int = 0
    shares: int = 0
    stars: int = 0
    forks: int = 0
    views: int = 0
    awards: int = 0

    @property
    def total_engagement(self) -> int:
        return (
            self.upvotes + self.comments * 3 + self.shares * 2
            + self.stars + self.forks * 2 + self.awards * 5
        )

    @property
    def discussion_ratio(self) -> float:
        """Ratio of comments to total positive signals - higher means deeper discussion."""
        positive = max(self.upvotes + self.stars + self.shares, 1)
        return self.comments / positive


@dataclass
class RawSignal:
    """A single data point collected from any source."""

    source: str
    title: str
    url: str
    content: str = ""
    score: float = 0.0
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    tags: list[str] = field(default_factory=list)
    engagement: EngagementMetrics = field(default_factory=EngagementMetrics)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def age_hours(self) -> float:
        delta = datetime.now(timezone.utc) - self.timestamp
        return delta.total_seconds() / 3600

    @property
    def engagement_velocity(self) -> float:
        """Engagement per hour since creation."""
        hours = max(self.age_hours, 0.1)
        return self.engagement.total_engagement / hours

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "title": self.title,
            "url": self.url,
            "content": self.content[:500],
            "score": self.score,
            "timestamp": self.timestamp.isoformat(),
            "tags": self.tags,
            "engagement": {
                "upvotes": self.engagement.upvotes,
                "downvotes": self.engagement.downvotes,
                "comments": self.engagement.comments,
                "shares": self.engagement.shares,
                "stars": self.engagement.stars,
                "forks": self.engagement.forks,
                "views": self.engagement.views,
                "awards": self.engagement.awards,
                "total": self.engagement.total_engagement,
            },
        }


class Collector(ABC):
    """
    Abstract base class for data source collectors.

    Subclasses must implement collect() and return a list of RawSignal objects.
    Configuration is injected via source_config at init time.
    """

    source_name: str = "unknown"

    def __init__(self, source_config: Optional[SourceConfig] = None):
        self.config = source_config or SourceConfig()
        self.logger = logging.getLogger(f"{__name__}.{self.source_name}")

    @abstractmethod
    async def collect(self) -> list[RawSignal]:
        """Fetch and return raw signals from this source."""
        ...

    async def safe_collect(self) -> list[RawSignal]:
        """Wrapper around collect() with error handling."""
        if not self.config.enabled:
            self.logger.info("Collector %s is disabled, skipping.", self.source_name)
            return []
        try:
            self.logger.info("Starting collection from %s...", self.source_name)
            signals = await self.collect()
            self.logger.info(
                "Collected %d signals from %s.", len(signals), self.source_name
            )
            return signals
        except Exception as exc:
            self.logger.error(
                "Collection from %s failed: %s", self.source_name, exc, exc_info=True
            )
            return []
