"""
Collector registry - imports and exposes all data source collectors.

Each collector implements the abstract Collector interface and produces
a list of RawSignal objects from its respective platform.
"""

from trend_hunter.collectors.base import Collector, RawSignal
from trend_hunter.collectors.github_trending import GitHubTrendingCollector
from trend_hunter.collectors.hackernews import HackerNewsCollector
from trend_hunter.collectors.reddit import RedditCollector
from trend_hunter.collectors.producthunt import ProductHuntCollector
from trend_hunter.collectors.devto import DevToCollector

COLLECTOR_REGISTRY: dict[str, type[Collector]] = {
    "github": GitHubTrendingCollector,
    "hackernews": HackerNewsCollector,
    "reddit": RedditCollector,
    "producthunt": ProductHuntCollector,
    "devto": DevToCollector,
}


def get_collector(name: str, **kwargs) -> Collector:
    """Instantiate a collector by name."""
    cls = COLLECTOR_REGISTRY.get(name)
    if cls is None:
        raise ValueError(
            f"Unknown collector '{name}'. Available: {list(COLLECTOR_REGISTRY.keys())}"
        )
    return cls(**kwargs)


def get_all_collectors(**kwargs) -> dict[str, Collector]:
    """Instantiate all registered collectors."""
    return {name: cls(**kwargs) for name, cls in COLLECTOR_REGISTRY.items()}


__all__ = [
    "Collector",
    "RawSignal",
    "GitHubTrendingCollector",
    "HackerNewsCollector",
    "RedditCollector",
    "ProductHuntCollector",
    "DevToCollector",
    "COLLECTOR_REGISTRY",
    "get_collector",
    "get_all_collectors",
]
