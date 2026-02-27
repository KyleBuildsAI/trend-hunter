"""
Dev.to collector.

Uses the public Dev.to REST API to fetch trending articles, filtering
for developer-relevant content with high engagement.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from trend_hunter.collectors.base import Collector, EngagementMetrics, RawSignal
from trend_hunter.config import SourceConfig

DEVTO_API = "https://dev.to/api"

# Tags to specifically monitor
MONITORED_TAGS = [
    "ai", "machinelearning", "python", "typescript", "rust",
    "webdev", "devops", "opensource", "tutorial", "showdev",
    "discuss", "programming", "react", "go", "database",
]


class DevToCollector(Collector):
    """Collects trending articles from Dev.to."""

    source_name = "devto"

    async def collect(self) -> list[RawSignal]:
        signals: list[RawSignal] = []
        headers: dict[str, str] = {"User-Agent": "TrendHunter/0.1"}
        if self.config.api_key:
            headers["api-key"] = self.config.api_key

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            # Fetch top articles (trending by default)
            top_signals = await self._fetch_articles(client, headers, page=1)
            signals.extend(top_signals)

            # Fetch rising articles (latest with high engagement)
            rising = await self._fetch_articles(
                client, headers, page=1, sort="rising"
            )
            signals.extend(rising)

            # Fetch by specific tags
            for tag in MONITORED_TAGS[:8]:
                tag_signals = await self._fetch_by_tag(client, headers, tag)
                signals.extend(tag_signals)

        # Deduplicate
        seen: set[str] = set()
        unique: list[RawSignal] = []
        for sig in signals:
            if sig.url not in seen:
                seen.add(sig.url)
                unique.append(sig)

        return unique

    async def _fetch_articles(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        page: int = 1,
        sort: Optional[str] = None,
    ) -> list[RawSignal]:
        """Fetch articles from the articles endpoint."""
        params: dict[str, Any] = {"page": page, "per_page": 25}
        if sort:
            params["state"] = sort

        try:
            resp = await client.get(
                f"{DEVTO_API}/articles", headers=headers, params=params
            )
            resp.raise_for_status()
            articles = resp.json()
        except httpx.HTTPError as exc:
            self.logger.debug("Dev.to articles fetch failed: %s", exc)
            return []

        return [
            sig
            for article in articles
            if (sig := self._parse_article(article)) is not None
        ]

    async def _fetch_by_tag(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        tag: str,
    ) -> list[RawSignal]:
        """Fetch articles filtered by a specific tag."""
        try:
            resp = await client.get(
                f"{DEVTO_API}/articles",
                headers=headers,
                params={"tag": tag, "per_page": 10, "top": 7},
            )
            resp.raise_for_status()
            articles = resp.json()
        except httpx.HTTPError as exc:
            self.logger.debug("Dev.to tag '%s' fetch failed: %s", tag, exc)
            return []

        return [
            sig
            for article in articles
            if (sig := self._parse_article(article, extra_tags=[tag])) is not None
        ]

    def _parse_article(
        self, article: dict[str, Any], extra_tags: Optional[list[str]] = None
    ) -> Optional[RawSignal]:
        """Parse a Dev.to article into a RawSignal."""
        title = article.get("title", "")
        if not title:
            return None

        reactions = article.get("positive_reactions_count", 0)
        comments = article.get("comments_count", 0)

        # Skip low-engagement articles
        if reactions < 5 and comments < 2:
            return None

        published = article.get("published_at", "")
        try:
            timestamp = datetime.fromisoformat(published.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            timestamp = datetime.now(timezone.utc)

        age_hours = max(
            (datetime.now(timezone.utc) - timestamp).total_seconds() / 3600, 0.1
        )
        velocity = (reactions + comments * 3) / age_hours
        score = min(velocity * 2, 100)

        tag_list = article.get("tag_list", [])
        if isinstance(tag_list, str):
            tag_list = [t.strip() for t in tag_list.split(",")]
        tags = tag_list[:5]
        if extra_tags:
            tags.extend(extra_tags)
        tags = list(set(tags))

        reading_time = article.get("reading_time_minutes", 0)

        return RawSignal(
            source="devto",
            title=title,
            url=article.get("url", ""),
            content=article.get("description", ""),
            score=round(score, 2),
            timestamp=timestamp,
            tags=tags,
            engagement=EngagementMetrics(
                upvotes=reactions,
                comments=comments,
            ),
            metadata={
                "author": article.get("user", {}).get("username", ""),
                "reading_time": reading_time,
                "cover_image": article.get("cover_image", ""),
                "velocity": round(velocity, 2),
                "type_of": article.get("type_of", "article"),
            },
        )
