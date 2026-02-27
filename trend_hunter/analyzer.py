"""
Trend analyzer — clusters signals into trends and scores momentum.

Groups related RawSignals by topic similarity, calculates cross-platform
presence, and identifies velocity (how fast a trend is growing).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from trend_hunter.collectors.base import RawSignal


@dataclass
class Trend:
    """A detected trend aggregated from multiple signals."""

    id: str
    name: str
    signals: list[RawSignal] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    first_seen: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    peak_score: float = 0.0
    velocity: float = 0.0
    cross_platform_count: int = 0

    @property
    def total_engagement(self) -> int:
        return sum(s.engagement.total_engagement for s in self.signals)

    @property
    def avg_score(self) -> float:
        if not self.signals:
            return 0.0
        return sum(s.score for s in self.signals) / len(self.signals)

    @property
    def signal_count(self) -> int:
        return len(self.signals)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "signal_count": self.signal_count,
            "topics": self.topics,
            "sources": self.sources,
            "total_engagement": self.total_engagement,
            "avg_score": round(self.avg_score, 2),
            "velocity": round(self.velocity, 2),
            "cross_platform_count": self.cross_platform_count,
            "first_seen": self.first_seen.isoformat(),
            "peak_score": round(self.peak_score, 2),
            "top_signals": [s.to_dict() for s in sorted(
                self.signals, key=lambda x: x.score, reverse=True
            )[:5]],
        }


class TrendAnalyzer:
    """Clusters signals into trends and calculates momentum metrics."""

    def __init__(self, min_signals: int = 2, similarity_threshold: float = 0.3):
        self.min_signals = min_signals
        self.similarity_threshold = similarity_threshold

    def analyze(self, signals: list[RawSignal]) -> list[Trend]:
        """Cluster signals into trends and rank by momentum."""
        # Step 1: Extract keywords from each signal
        signal_keywords = {id(s): self._extract_keywords(s) for s in signals}

        # Step 2: Group by shared keywords
        clusters = self._cluster_signals(signals, signal_keywords)

        # Step 3: Build Trend objects
        trends: list[Trend] = []
        for cluster_name, cluster_signals in clusters.items():
            if len(cluster_signals) < self.min_signals:
                continue

            sources = list({s.source for s in cluster_signals})
            all_tags = [t for s in cluster_signals for t in s.tags]
            top_topics = [t for t, _ in Counter(all_tags).most_common(5)]

            first_seen = min(s.timestamp for s in cluster_signals)
            peak_score = max(s.score for s in cluster_signals)

            # Calculate velocity: engagement growth rate
            velocity = self._calculate_velocity(cluster_signals)

            trend = Trend(
                id=self._make_id(cluster_name),
                name=cluster_name,
                signals=cluster_signals,
                topics=top_topics,
                sources=sources,
                first_seen=first_seen,
                peak_score=peak_score,
                velocity=velocity,
                cross_platform_count=len(sources),
            )
            trends.append(trend)

        # Sort by composite momentum score
        trends.sort(
            key=lambda t: (t.cross_platform_count * 20 + t.velocity * 10 + t.total_engagement * 0.01),
            reverse=True,
        )

        return trends

    def _extract_keywords(self, signal: RawSignal) -> set[str]:
        """Extract normalized keywords from a signal's title and tags."""
        text = f"{signal.title} {' '.join(signal.tags)}"
        text = re.sub(r"[^a-zA-Z0-9\s\-/.]", "", text.lower())
        words = text.split()

        # Filter out common stop words
        stop_words = {
            "the", "a", "an", "is", "are", "was", "were", "be", "been",
            "being", "have", "has", "had", "do", "does", "did", "will",
            "would", "could", "should", "may", "might", "can", "shall",
            "to", "of", "in", "for", "on", "with", "at", "by", "from",
            "as", "into", "through", "during", "before", "after", "and",
            "but", "or", "nor", "not", "so", "yet", "both", "either",
            "neither", "each", "every", "all", "any", "few", "more",
            "most", "other", "some", "such", "no", "only", "own",
            "same", "than", "too", "very", "just", "how", "what",
            "which", "who", "whom", "this", "that", "these", "those",
            "i", "me", "my", "we", "our", "you", "your", "he", "she",
            "it", "its", "they", "them", "their", "new", "show", "hn",
            "ask", "front_page", "daily", "weekly",
        }

        keywords = {w for w in words if len(w) > 2 and w not in stop_words}

        # Add bigrams for better topic matching
        for i in range(len(words) - 1):
            bigram = f"{words[i]} {words[i + 1]}"
            if words[i] not in stop_words or words[i + 1] not in stop_words:
                keywords.add(bigram)

        return keywords

    def _cluster_signals(
        self,
        signals: list[RawSignal],
        signal_keywords: dict[int, set[str]],
    ) -> dict[str, list[RawSignal]]:
        """Group signals by keyword overlap using greedy clustering."""
        clusters: dict[str, list[RawSignal]] = defaultdict(list)
        assigned: set[int] = set()

        # Sort signals by score descending — high-score signals become cluster seeds
        sorted_signals = sorted(signals, key=lambda s: s.score, reverse=True)

        for signal in sorted_signals:
            sig_id = id(signal)
            if sig_id in assigned:
                continue

            keywords = signal_keywords[sig_id]
            if not keywords:
                continue

            # Find best matching existing cluster
            best_cluster = None
            best_overlap = 0.0

            for cluster_name, cluster_signals in clusters.items():
                cluster_kws = set()
                for cs in cluster_signals:
                    cluster_kws |= signal_keywords[id(cs)]

                if not cluster_kws:
                    continue

                overlap = len(keywords & cluster_kws) / min(len(keywords), len(cluster_kws))
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_cluster = cluster_name

            if best_cluster and best_overlap >= self.similarity_threshold:
                clusters[best_cluster].append(signal)
            else:
                # Create new cluster named after the highest-score keyword
                cluster_name = self._pick_cluster_name(signal, keywords)
                clusters[cluster_name].append(signal)

            assigned.add(sig_id)

        return dict(clusters)

    def _pick_cluster_name(self, signal: RawSignal, keywords: set[str]) -> str:
        """Pick a readable name for a cluster based on the seed signal."""
        # Prefer the signal title, cleaned up
        title = signal.title.strip()
        if len(title) > 50:
            title = title[:50].rsplit(" ", 1)[0] + "..."
        return title

    def _calculate_velocity(self, signals: list[RawSignal]) -> float:
        """Calculate how fast a trend is growing (engagement per hour)."""
        if not signals:
            return 0.0

        total_engagement = sum(s.engagement.total_engagement for s in signals)
        ages = [s.age_hours for s in signals]
        avg_age = sum(ages) / len(ages) if ages else 1.0

        return total_engagement / max(avg_age, 0.1)

    @staticmethod
    def _make_id(name: str) -> str:
        """Generate a URL-safe ID from a trend name."""
        clean = re.sub(r"[^a-zA-Z0-9\s]", "", name.lower())
        return re.sub(r"\s+", "-", clean.strip())[:60]
