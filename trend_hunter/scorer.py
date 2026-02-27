"""
Viral potential scorer.

Computes a composite "viral score" for each trend by weighing:
1. Growth rate — how fast engagement is accelerating
2. Cross-platform presence — trend appears on multiple sources
3. Novelty — how new/unique the topic is
4. Engagement depth — ratio of comments to votes (deeper discussion)
5. Developer profile match — alignment with user's skills and interests
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from trend_hunter.analyzer import Trend
from trend_hunter.config import DeveloperProfile, ScoringWeights


@dataclass
class ScoredTrend:
    """A trend with a composite viral score and component breakdown."""

    trend: Trend
    viral_score: float = 0.0
    growth_score: float = 0.0
    cross_platform_score: float = 0.0
    novelty_score: float = 0.0
    engagement_depth_score: float = 0.0
    profile_match_score: float = 0.0
    recommended_actions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.trend.to_dict(),
            "viral_score": round(self.viral_score, 2),
            "components": {
                "growth": round(self.growth_score, 2),
                "cross_platform": round(self.cross_platform_score, 2),
                "novelty": round(self.novelty_score, 2),
                "engagement_depth": round(self.engagement_depth_score, 2),
                "profile_match": round(self.profile_match_score, 2),
            },
            "recommended_actions": self.recommended_actions,
        }


class ViralScorer:
    """Scores trends for viral potential using weighted composite scoring."""

    def __init__(
        self,
        weights: ScoringWeights | None = None,
        profile: DeveloperProfile | None = None,
    ):
        self.weights = weights or ScoringWeights()
        self.weights.validate()
        self.profile = profile or DeveloperProfile()
        self._seen_topics: set[str] = set()

    def score_trends(self, trends: list[Trend]) -> list[ScoredTrend]:
        """Score all trends and return them sorted by viral_score descending."""
        scored: list[ScoredTrend] = []

        for trend in trends:
            scored_trend = self._score_single(trend)
            scored.append(scored_trend)

            # Track seen topics for novelty scoring
            for topic in trend.topics:
                self._seen_topics.add(topic.lower())

        scored.sort(key=lambda s: s.viral_score, reverse=True)

        # Add recommended actions to top trends
        for i, st in enumerate(scored[:10]):
            st.recommended_actions = self._generate_actions(st, rank=i + 1)

        return scored

    def _score_single(self, trend: Trend) -> ScoredTrend:
        """Compute the composite score for a single trend."""
        growth = self._score_growth(trend)
        cross = self._score_cross_platform(trend)
        novelty = self._score_novelty(trend)
        depth = self._score_engagement_depth(trend)
        match = self._score_profile_match(trend)

        w = self.weights
        viral = (
            growth * w.growth_rate
            + cross * w.cross_platform
            + novelty * w.novelty
            + depth * w.engagement_depth
            + match * w.profile_match
        )

        return ScoredTrend(
            trend=trend,
            viral_score=round(viral * 100, 2),
            growth_score=round(growth * 100, 2),
            cross_platform_score=round(cross * 100, 2),
            novelty_score=round(novelty * 100, 2),
            engagement_depth_score=round(depth * 100, 2),
            profile_match_score=round(match * 100, 2),
        )

    def _score_growth(self, trend: Trend) -> float:
        """Score based on engagement velocity (engagement per hour)."""
        # Normalize velocity: 100+ engagement/hour = perfect score
        velocity = trend.velocity
        return min(velocity / 100, 1.0)

    def _score_cross_platform(self, trend: Trend) -> float:
        """Score based on how many platforms the trend appears on."""
        # 1 source = 0.2, 2 = 0.5, 3 = 0.8, 4+ = 1.0
        count = trend.cross_platform_count
        if count >= 4:
            return 1.0
        if count == 3:
            return 0.8
        if count == 2:
            return 0.5
        return 0.2

    def _score_novelty(self, trend: Trend) -> float:
        """Score based on how new/unseen the topic is."""
        topics = {t.lower() for t in trend.topics}
        if not topics:
            return 0.5

        # If none of the topics have been seen before, it's novel
        overlap = topics & self._seen_topics
        novelty_ratio = 1.0 - (len(overlap) / len(topics))

        # Boost for very recent signals
        age_bonus = 0.0
        if trend.signals:
            avg_age = sum(s.age_hours for s in trend.signals) / len(trend.signals)
            if avg_age < 6:
                age_bonus = 0.3
            elif avg_age < 24:
                age_bonus = 0.15

        return min(novelty_ratio + age_bonus, 1.0)

    def _score_engagement_depth(self, trend: Trend) -> float:
        """Score based on discussion depth (comments vs votes ratio)."""
        if not trend.signals:
            return 0.0

        total_comments = sum(s.engagement.comments for s in trend.signals)
        total_upvotes = sum(s.engagement.upvotes for s in trend.signals)

        if total_upvotes == 0:
            return 0.3 if total_comments > 0 else 0.0

        ratio = total_comments / total_upvotes
        # Ratio of 0.3+ indicates deep discussion
        return min(ratio / 0.3, 1.0)

    def _score_profile_match(self, trend: Trend) -> float:
        """Score based on alignment with the developer's profile."""
        topics = {t.lower() for t in trend.topics}
        all_text = " ".join(
            f"{s.title} {s.content}" for s in trend.signals
        ).lower()

        match_score = 0.0
        checks = 0

        # Skills match
        skill_matches = sum(1 for s in self.profile.skills if s.lower() in all_text)
        if self.profile.skills:
            match_score += skill_matches / len(self.profile.skills) * 0.4
            checks += 1

        # Interests match
        interest_matches = sum(
            1 for i in self.profile.interests
            if i.lower() in all_text or i.lower() in topics
        )
        if self.profile.interests:
            match_score += interest_matches / len(self.profile.interests) * 0.3
            checks += 1

        # Portfolio gaps bonus — trends matching gaps score higher
        gap_matches = sum(
            1 for g in self.profile.portfolio_gaps
            if g.lower() in all_text or g.lower() in topics
        )
        if self.profile.portfolio_gaps:
            match_score += gap_matches / len(self.profile.portfolio_gaps) * 0.3
            checks += 1

        return min(match_score, 1.0)

    def _generate_actions(self, scored: ScoredTrend, rank: int) -> list[str]:
        """Generate recommended actions for a top-scoring trend."""
        actions: list[str] = []

        if scored.viral_score > 70:
            actions.append("Build a project around this trend within 48 hours")
        elif scored.viral_score > 50:
            actions.append("Research this trend deeper and draft a project plan")

        if scored.cross_platform_score > 60:
            actions.append("High cross-platform visibility — good for blog content")

        if scored.profile_match_score > 60:
            actions.append("Strong match with your skills — fast execution possible")

        if scored.growth_score > 70:
            actions.append("Rapidly growing — early mover advantage available")

        if scored.engagement_depth_score > 60:
            actions.append("Deep community discussion — opportunity for thought leadership")

        if not actions:
            actions.append("Monitor this trend for further development")

        return actions
