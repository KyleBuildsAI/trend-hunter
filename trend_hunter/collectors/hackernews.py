"""
Hacker News collector.

Uses the Algolia HN Search API to fetch top stories, search by tech
keywords, and extract engagement metrics (points, comments, age).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from trend_hunter.collectors.base import Collector, EngagementMetrics, RawSignal
from trend_hunter.config import SourceConfig

HN_ALGOLIA_API = "https://hn.algolia.com/api/v1"
HN_ITEM_URL = "https://news.ycombinator.com/item?id="

# Keywords that indicate developer-relevant tech topics
TECH_KEYWORDS = [
    "AI", "LLM", "GPT", "machine learning", "deep learning", "neural",
    "Rust", "Go", "Python", "TypeScript", "JavaScript", "WebAssembly",
    "Kubernetes", "Docker", "serverless", "edge computing", "WASM",
    "open source", "startup", "developer tools", "devtools", "CLI",
    "database", "API", "framework", "library", "SDK",
    "self-hosted", "privacy", "security", "encryption",
    "blockchain", "web3", "crypto",
    "robotics", "IoT", "embedded",
    "Show HN", "Launch HN",
]


class HackerNewsCollector(Collector):
    """Collects trending stories and tech discussions from Hacker News."""

    source_name = "hackernews"

    def __init__(self, source_config: Optional[SourceConfig] = None):
        super().__init__(source_config)
        self.base_url = self.config.base_url or HN_ALGOLIA_API

    async def collect(self) -> list[RawSignal]:
        signals: list[RawSignal] = []
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            # Fetch front page stories
            front_page = await self._fetch_front_page(client)
            signals.extend(front_page)

            # Search for tech-specific stories
            for keyword in self._get_search_keywords():
                keyword_signals = await self._search_stories(client, keyword)
                signals.extend(keyword_signals)

            # Fetch "Show HN" posts specifically - these are project launches
            show_hn = await self._search_stories(client, "Show HN", tag="show_hn")
            signals.extend(show_hn)

        # Deduplicate
        seen: set[str] = set()
        unique: list[RawSignal] = []
        for sig in signals:
            if sig.url not in seen:
                seen.add(sig.url)
                unique.append(sig)

        return unique

    async def _fetch_front_page(self, client: httpx.AsyncClient) -> list[RawSignal]:
        """Fetch current front page stories."""
        try:
            resp = await client.get(
                f"{self.base_url}/search",
                params={
                    "tags": "front_page",
                    "hitsPerPage": 30,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return [
                self._parse_hit(hit, extra_tags=["front_page"])
                for hit in data.get("hits", [])
                if self._parse_hit(hit) is not None
            ]
        except httpx.HTTPError as exc:
            self.logger.warning("Failed to fetch HN front page: %s", exc)
            return []

    async def _search_stories(
        self,
        client: httpx.AsyncClient,
        query: str,
        tag: Optional[str] = None,
    ) -> list[RawSignal]:
        """Search HN stories by keyword."""
        params: dict[str, Any] = {
            "query": query,
            "tags": tag or "story",
            "hitsPerPage": 15,
            "numericFilters": "points>20,num_comments>5",
        }
        try:
            resp = await client.get(
                f"{self.base_url}/search_by_date", params=params
            )
            resp.raise_for_status()
            data = resp.json()
            return [
                sig
                for hit in data.get("hits", [])
                if (sig := self._parse_hit(hit, extra_tags=[query.lower()])) is not None
            ]
        except httpx.HTTPError as exc:
            self.logger.debug("HN search for '%s' failed: %s", query, exc)
            return []

    def _parse_hit(
        self, hit: dict[str, Any], extra_tags: Optional[list[str]] = None
    ) -> Optional[RawSignal]:
        """Parse an Algolia HN hit into a RawSignal."""
        title = hit.get("title")
        if not title:
            return None

        object_id = hit.get("objectID", "")
        story_url = hit.get("url") or f"{HN_ITEM_URL}{object_id}"
        hn_url = f"{HN_ITEM_URL}{object_id}"
        points = hit.get("points", 0) or 0
        num_comments = hit.get("num_comments", 0) or 0

        # Parse timestamp
        created_at = hit.get("created_at", "")
        try:
            timestamp = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            timestamp = datetime.now(timezone.utc)

        # Detect tech topics from title
        detected_topics = self._detect_topics(title)

        # Build tags
        tags = list(detected_topics)
        if extra_tags:
            tags.extend(extra_tags)
        tags = list(set(tags))  # deduplicate

        # Score based on points, comments, and recency
        age_hours = max(
            (datetime.now(timezone.utc) - timestamp).total_seconds() / 3600, 0.1
        )
        velocity = (points + num_comments * 2) / age_hours
        score = min(velocity * 2, 100)

        return RawSignal(
            source="hackernews",
            title=title,
            url=story_url,
            content=hit.get("story_text", "") or "",
            score=round(score, 2),
            timestamp=timestamp,
            tags=tags,
            engagement=EngagementMetrics(
                upvotes=points,
                comments=num_comments,
            ),
            metadata={
                "hn_url": hn_url,
                "hn_id": object_id,
                "author": hit.get("author", ""),
                "velocity": round(velocity, 2),
                "age_hours": round(age_hours, 1),
                "is_show_hn": title.lower().startswith("show hn"),
                "is_ask_hn": title.lower().startswith("ask hn"),
            },
        )

    @staticmethod
    def _detect_topics(title: str) -> set[str]:
        """Detect tech topics mentioned in a title."""
        title_lower = title.lower()
        topics: set[str] = set()
        topic_keywords = {
            "ai": ["ai", "artificial intelligence", "llm", "gpt", "claude", "gemini"],
            "ml": ["machine learning", "deep learning", "neural", "transformer"],
            "rust": ["rust", "rustlang", "cargo"],
            "go": [" go ", "golang"],
            "python": ["python", "pip", "django", "flask", "fastapi"],
            "javascript": ["javascript", "typescript", "node", "deno", "bun", "react", "vue", "svelte"],
            "devtools": ["developer tool", "devtool", "cli", "sdk", "framework"],
            "database": ["database", "sql", "postgres", "sqlite", "redis", "mongo"],
            "infra": ["kubernetes", "docker", "serverless", "cloud", "aws", "terraform"],
            "security": ["security", "vulnerability", "encryption", "privacy", "zero-day"],
            "web3": ["blockchain", "crypto", "web3", "ethereum", "bitcoin"],
            "open-source": ["open source", "open-source", "oss", "foss"],
            "startup": ["startup", "yc", "launch", "funding"],
            "self-hosted": ["self-hosted", "self hosted", "homelab"],
        }
        for topic, keywords in topic_keywords.items():
            if any(kw in title_lower for kw in keywords):
                topics.add(topic)
        return topics

    @staticmethod
    def _get_search_keywords() -> list[str]:
        """Return a curated list of search keywords to monitor."""
        return [
            "AI agent",
            "LLM tool",
            "Rust rewrite",
            "open source alternative",
            "self-hosted",
            "developer experience",
            "local-first",
        ]
