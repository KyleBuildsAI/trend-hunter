"""
Product Hunt collector.

Uses the Product Hunt GraphQL API to fetch trending product launches,
focusing on developer tools, AI products, and open-source projects.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from trend_hunter.collectors.base import Collector, EngagementMetrics, RawSignal
from trend_hunter.config import SourceConfig

PH_GRAPHQL_URL = "https://api.producthunt.com/v2/api/graphql"

POSTS_QUERY = """
query TrendingPosts($first: Int!, $postedAfter: DateTime) {
  posts(first: $first, postedAfter: $postedAfter, order: VOTES) {
    edges {
      node {
        id
        name
        tagline
        description
        url
        votesCount
        commentsCount
        createdAt
        website
        topics {
          edges {
            node {
              name
              slug
            }
          }
        }
        makers {
          name
        }
      }
    }
  }
}
"""

# Topic slugs that indicate developer-relevant products
DEV_TOPICS = {
    "developer-tools", "artificial-intelligence", "open-source",
    "saas", "productivity", "api", "no-code", "devops",
    "machine-learning", "data-science", "web3", "tech",
    "software-engineering", "github", "automation",
}


class ProductHuntCollector(Collector):
    """Collects trending developer-focused products from Product Hunt."""

    source_name = "producthunt"

    async def collect(self) -> list[RawSignal]:
        if not self.config.api_key:
            self.logger.info("No Product Hunt API token, using public scraping fallback.")
            return await self._collect_public()

        return await self._collect_graphql()

    async def _collect_graphql(self) -> list[RawSignal]:
        """Fetch posts via the GraphQL API."""
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            try:
                resp = await client.post(
                    PH_GRAPHQL_URL,
                    json={
                        "query": POSTS_QUERY,
                        "variables": {"first": 30, "postedAfter": None},
                    },
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()
            except httpx.HTTPError as exc:
                self.logger.warning("Product Hunt API failed: %s", exc)
                return []

        edges = data.get("data", {}).get("posts", {}).get("edges", [])
        signals: list[RawSignal] = []

        for edge in edges:
            signal = self._parse_node(edge.get("node", {}))
            if signal:
                signals.append(signal)

        return signals

    async def _collect_public(self) -> list[RawSignal]:
        """Fallback: scrape the public homepage for basic product info."""
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            try:
                resp = await client.get(
                    "https://www.producthunt.com",
                    headers={"User-Agent": "TrendHunter/0.1"},
                )
                resp.raise_for_status()
            except httpx.HTTPError as exc:
                self.logger.warning("Product Hunt public page failed: %s", exc)
                return []

        # Basic extraction from homepage — limited without JS rendering
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(resp.text, "html.parser")
        signals: list[RawSignal] = []

        for item in soup.select("[data-test='post-item']")[:20]:
            title_el = item.select_one("a h3, a strong")
            if not title_el:
                continue
            link = item.select_one("a[href*='/posts/']")
            href = link.get("href", "") if link else ""
            url = f"https://www.producthunt.com{href}" if href.startswith("/") else href

            tagline_el = item.select_one("a p, a span")
            tagline = tagline_el.get_text(strip=True) if tagline_el else ""

            signals.append(
                RawSignal(
                    source="producthunt",
                    title=title_el.get_text(strip=True),
                    url=url,
                    content=tagline,
                    score=0,
                    tags=["producthunt"],
                )
            )

        return signals

    def _parse_node(self, node: dict[str, Any]) -> Optional[RawSignal]:
        """Parse a GraphQL post node into a RawSignal."""
        name = node.get("name", "")
        if not name:
            return None

        votes = node.get("votesCount", 0)
        comments = node.get("commentsCount", 0)

        # Extract topics
        topic_edges = node.get("topics", {}).get("edges", [])
        topics = [e["node"]["slug"] for e in topic_edges if "node" in e]
        topic_names = [e["node"]["name"] for e in topic_edges if "node" in e]

        # Parse timestamp
        created = node.get("createdAt", "")
        try:
            timestamp = datetime.fromisoformat(created.replace("Z", "+00:00"))
        except (ValueError, AttributeError):
            timestamp = datetime.now(timezone.utc)

        # Score based on votes and dev-relevance
        is_dev_relevant = bool(set(topics) & DEV_TOPICS)
        age_hours = max(
            (datetime.now(timezone.utc) - timestamp).total_seconds() / 3600, 0.1
        )
        velocity = (votes + comments * 3) / age_hours
        score = velocity * (1.5 if is_dev_relevant else 0.8)

        tags = topic_names[:5]
        if is_dev_relevant:
            tags.append("dev-relevant")

        makers = [m.get("name", "") for m in node.get("makers", [])]

        return RawSignal(
            source="producthunt",
            title=f"{name} — {node.get('tagline', '')}",
            url=node.get("url", ""),
            content=node.get("description", "") or node.get("tagline", ""),
            score=round(min(score, 100), 2),
            timestamp=timestamp,
            tags=tags,
            engagement=EngagementMetrics(
                upvotes=votes,
                comments=comments,
            ),
            metadata={
                "website": node.get("website", ""),
                "makers": makers,
                "topics": topics,
                "is_dev_relevant": is_dev_relevant,
                "velocity": round(velocity, 2),
            },
        )
