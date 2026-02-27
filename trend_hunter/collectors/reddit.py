"""
Reddit collector.

Uses the Reddit JSON API (no auth required for public subreddits) to fetch
trending posts from developer-relevant subreddits.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from trend_hunter.collectors.base import Collector, EngagementMetrics, RawSignal
from trend_hunter.config import SourceConfig

SUBREDDITS = [
    "programming", "webdev", "machinelearning", "artificial",
    "devops", "selfhosted", "opensource", "rust", "golang",
    "Python", "typescript", "reactjs", "LocalLLaMA",
    "ExperiencedDevs", "sideproject",
]

USER_AGENT = "TrendHunter/0.1 (trend-analysis-bot)"


class RedditCollector(Collector):
    """Collects trending posts from developer-focused subreddits."""

    source_name = "reddit"

    def __init__(self, source_config: Optional[SourceConfig] = None):
        super().__init__(source_config)
        self._token: Optional[str] = None

    async def collect(self) -> list[RawSignal]:
        signals: list[RawSignal] = []
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            if self.config.api_key and self.config.api_secret:
                await self._authenticate(client)

            for subreddit in SUBREDDITS:
                sub_signals = await self._fetch_subreddit(client, subreddit)
                signals.extend(sub_signals)

        # Deduplicate
        seen: set[str] = set()
        unique: list[RawSignal] = []
        for sig in signals:
            if sig.url not in seen:
                seen.add(sig.url)
                unique.append(sig)

        return unique

    async def _authenticate(self, client: httpx.AsyncClient) -> None:
        """Obtain OAuth2 token if credentials are available."""
        try:
            resp = await client.post(
                "https://www.reddit.com/api/v1/access_token",
                data={"grant_type": "client_credentials"},
                auth=(self.config.api_key or "", self.config.api_secret or ""),
                headers={"User-Agent": USER_AGENT},
            )
            if resp.status_code == 200:
                self._token = resp.json().get("access_token")
        except httpx.HTTPError as exc:
            self.logger.warning("Reddit auth failed: %s", exc)

    async def _fetch_subreddit(
        self, client: httpx.AsyncClient, subreddit: str
    ) -> list[RawSignal]:
        """Fetch hot posts from a subreddit."""
        if self._token:
            url = f"https://oauth.reddit.com/r/{subreddit}/hot.json"
            headers = {
                "Authorization": f"Bearer {self._token}",
                "User-Agent": USER_AGENT,
            }
        else:
            url = f"https://www.reddit.com/r/{subreddit}/hot.json"
            headers = {"User-Agent": USER_AGENT}

        try:
            resp = await client.get(url, headers=headers, params={"limit": 15})
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            self.logger.debug("Failed to fetch r/%s: %s", subreddit, exc)
            return []

        posts = data.get("data", {}).get("children", [])
        signals: list[RawSignal] = []

        for post in posts:
            signal = self._parse_post(post.get("data", {}), subreddit)
            if signal:
                signals.append(signal)

        return signals

    def _parse_post(
        self, post: dict[str, Any], subreddit: str
    ) -> Optional[RawSignal]:
        """Parse a Reddit post into a RawSignal."""
        title = post.get("title", "")
        if not title or post.get("stickied"):
            return None

        score = post.get("score", 0)
        num_comments = post.get("num_comments", 0)
        permalink = post.get("permalink", "")
        url = f"https://reddit.com{permalink}" if permalink else ""
        link_url = post.get("url", url)

        created_utc = post.get("created_utc", 0)
        timestamp = datetime.fromtimestamp(created_utc, tz=timezone.utc) if created_utc else datetime.now(timezone.utc)

        upvote_ratio = post.get("upvote_ratio", 0.5)
        awards = post.get("total_awards_received", 0)

        # Calculate trending score
        age_hours = max(
            (datetime.now(timezone.utc) - timestamp).total_seconds() / 3600, 0.1
        )
        velocity = (score + num_comments * 2) / age_hours
        computed_score = min(velocity * 1.5 + upvote_ratio * 10, 100)

        tags = [f"r/{subreddit}"]
        if post.get("link_flair_text"):
            tags.append(post["link_flair_text"].lower())

        return RawSignal(
            source="reddit",
            title=title,
            url=url,
            content=post.get("selftext", "")[:500],
            score=round(computed_score, 2),
            timestamp=timestamp,
            tags=tags,
            engagement=EngagementMetrics(
                upvotes=score,
                downvotes=int(score * (1 - upvote_ratio) / max(upvote_ratio, 0.01)),
                comments=num_comments,
                awards=awards,
            ),
            metadata={
                "subreddit": subreddit,
                "upvote_ratio": upvote_ratio,
                "link_url": link_url,
                "is_self": post.get("is_self", False),
                "flair": post.get("link_flair_text", ""),
                "velocity": round(velocity, 2),
            },
        )
