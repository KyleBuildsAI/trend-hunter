"""
GitHub Trending collector.

Scrapes the GitHub Trending page using httpx + BeautifulSoup to extract
repository information including stars, forks, language, and daily growth.
Falls back to the GitHub API for richer metadata when a token is available.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from trend_hunter.collectors.base import Collector, EngagementMetrics, RawSignal
from trend_hunter.config import SourceConfig

TRENDING_URL = "https://github.com/trending"
TRENDING_PERIODS = ["daily", "weekly"]
GITHUB_API = "https://api.github.com"


class GitHubTrendingCollector(Collector):
    """Collects trending repositories from GitHub."""

    source_name = "github"

    def __init__(self, source_config: Optional[SourceConfig] = None):
        super().__init__(source_config)
        self.headers = {
            "Accept": "text/html,application/xhtml+xml",
            "User-Agent": "TrendHunter/0.1 (trend-analysis-bot)",
        }
        if self.config.api_key:
            self.api_headers = {
                "Authorization": f"Bearer {self.config.api_key}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        else:
            self.api_headers = {}

    async def collect(self) -> list[RawSignal]:
        signals: list[RawSignal] = []
        async with httpx.AsyncClient(timeout=self.config.timeout) as client:
            for period in TRENDING_PERIODS:
                page_signals = await self._scrape_trending(client, period)
                signals.extend(page_signals)

            # Also scrape language-specific trending for popular languages
            for lang in ("python", "typescript", "rust", "go"):
                lang_signals = await self._scrape_trending(
                    client, "daily", language=lang
                )
                signals.extend(lang_signals)

        # Deduplicate by URL
        seen: set[str] = set()
        unique: list[RawSignal] = []
        for sig in signals:
            if sig.url not in seen:
                seen.add(sig.url)
                unique.append(sig)

        return unique

    async def _scrape_trending(
        self,
        client: httpx.AsyncClient,
        period: str = "daily",
        language: Optional[str] = None,
    ) -> list[RawSignal]:
        """Scrape the GitHub Trending HTML page."""
        url = TRENDING_URL
        params: dict[str, str] = {"since": period}
        if language:
            url = f"{TRENDING_URL}/{language}"

        try:
            resp = await client.get(url, params=params, headers=self.headers)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            self.logger.warning("Failed to fetch %s trending: %s", period, exc)
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        articles = soup.select("article.Box-row")
        signals: list[RawSignal] = []

        for article in articles:
            try:
                signal = self._parse_repo_article(article, period)
                if signal:
                    signals.append(signal)
            except Exception as exc:
                self.logger.debug("Failed to parse article: %s", exc)
                continue

        return signals

    def _parse_repo_article(
        self, article: BeautifulSoup, period: str
    ) -> Optional[RawSignal]:
        """Parse a single repository article from the trending page."""
        # Repository name and URL
        h2 = article.select_one("h2 a")
        if not h2:
            return None

        repo_path = h2.get("href", "").strip("/")
        if not repo_path or "/" not in repo_path:
            return None

        repo_url = f"https://github.com/{repo_path}"
        repo_name = repo_path.replace("/", " / ")

        # Description
        p_tag = article.select_one("p")
        description = p_tag.get_text(strip=True) if p_tag else ""

        # Language
        lang_span = article.select_one("[itemprop='programmingLanguage']")
        language = lang_span.get_text(strip=True) if lang_span else "Unknown"

        # Stars and forks from the inline links
        stats_links = article.select("a.Link--muted")
        stars = 0
        forks = 0
        for link in stats_links:
            href = link.get("href", "")
            text = link.get_text(strip=True).replace(",", "")
            if "/stargazers" in href:
                stars = self._parse_number(text)
            elif "/forks" in href or "/network" in href:
                forks = self._parse_number(text)

        # Daily stars growth
        daily_stars = 0
        growth_span = article.select_one("span.d-inline-block.float-sm-right")
        if not growth_span:
            growth_span = article.select_one("span.float-sm-right")
        if growth_span:
            growth_text = growth_span.get_text(strip=True).replace(",", "")
            match = re.search(r"([\d,]+)", growth_text)
            if match:
                daily_stars = int(match.group(1).replace(",", ""))

        # Built-by avatars count (contributors)
        built_by = article.select("span.d-inline-block img[data-src], span.d-inline-block img[src]")
        contributor_count = len(built_by)

        # Tags from language and repo topics
        tags = [language.lower()] if language != "Unknown" else []
        tags.append(f"period:{period}")

        # Calculate a simple score based on stars and growth
        growth_rate = daily_stars / max(stars, 1) * 100 if period == "daily" else 0
        score = (
            min(stars / 1000, 50)
            + min(daily_stars / 10, 30)
            + min(forks / 100, 10)
            + min(growth_rate * 10, 10)
        )

        return RawSignal(
            source="github",
            title=repo_name,
            url=repo_url,
            content=description,
            score=round(score, 2),
            timestamp=datetime.now(timezone.utc),
            tags=tags,
            engagement=EngagementMetrics(
                stars=stars,
                forks=forks,
                views=daily_stars,  # daily stars as a proxy for "views"
            ),
            metadata={
                "language": language,
                "daily_stars": daily_stars,
                "growth_rate": round(growth_rate, 4),
                "contributors": contributor_count,
                "period": period,
                "repo_path": repo_path,
            },
        )

    @staticmethod
    def _parse_number(text: str) -> int:
        """Parse human-readable numbers like '1.2k' or '15,234'."""
        text = text.strip().lower().replace(",", "")
        if not text:
            return 0
        if text.endswith("k"):
            return int(float(text[:-1]) * 1_000)
        if text.endswith("m"):
            return int(float(text[:-1]) * 1_000_000)
        try:
            return int(float(text))
        except ValueError:
            return 0

    async def enrich_with_api(
        self, client: httpx.AsyncClient, signal: RawSignal
    ) -> RawSignal:
        """Optionally enrich a signal with GitHub API data for more detail."""
        if not self.api_headers:
            return signal

        repo_path = signal.metadata.get("repo_path", "")
        if not repo_path:
            return signal

        try:
            resp = await client.get(
                f"{GITHUB_API}/repos/{repo_path}",
                headers=self.api_headers,
            )
            if resp.status_code == 200:
                data = resp.json()
                signal.engagement.stars = data.get("stargazers_count", signal.engagement.stars)
                signal.engagement.forks = data.get("forks_count", signal.engagement.forks)
                signal.content = data.get("description", signal.content) or signal.content
                signal.metadata["topics"] = data.get("topics", [])
                signal.metadata["open_issues"] = data.get("open_issues_count", 0)
                signal.metadata["watchers"] = data.get("subscribers_count", 0)
                signal.metadata["created_at"] = data.get("created_at", "")
                signal.metadata["pushed_at"] = data.get("pushed_at", "")
                signal.tags.extend(data.get("topics", [])[:5])
        except httpx.HTTPError:
            pass

        return signal
