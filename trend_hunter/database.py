"""
SQLite persistence layer.

Stores signals, trends, and generated ideas so they can be compared
across runs and displayed in the dashboard.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

from trend_hunter.analyzer import Trend
from trend_hunter.collectors.base import EngagementMetrics, RawSignal
from trend_hunter.generator import ProjectIdea
from trend_hunter.scorer import ScoredTrend

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    content TEXT,
    score REAL,
    timestamp TEXT,
    tags TEXT,
    engagement TEXT,
    metadata TEXT,
    collected_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trends (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    topics TEXT,
    sources TEXT,
    signal_count INTEGER,
    total_engagement INTEGER,
    avg_score REAL,
    velocity REAL,
    cross_platform_count INTEGER,
    first_seen TEXT,
    peak_score REAL,
    detected_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scored_trends (
    trend_id TEXT PRIMARY KEY,
    viral_score REAL,
    growth_score REAL,
    cross_platform_score REAL,
    novelty_score REAL,
    engagement_depth_score REAL,
    profile_match_score REAL,
    recommended_actions TEXT,
    scored_at TEXT NOT NULL,
    FOREIGN KEY (trend_id) REFERENCES trends(id)
);

CREATE TABLE IF NOT EXISTS ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trend_id TEXT,
    name TEXT NOT NULL,
    tagline TEXT,
    description TEXT,
    tech_stack TEXT,
    complexity TEXT,
    estimated_hours INTEGER,
    target_audience TEXT,
    differentiator TEXT,
    viral_hooks TEXT,
    generated_at TEXT NOT NULL,
    FOREIGN KEY (trend_id) REFERENCES trends(id)
);

CREATE INDEX IF NOT EXISTS idx_signals_source ON signals(source);
CREATE INDEX IF NOT EXISTS idx_signals_timestamp ON signals(timestamp);
CREATE INDEX IF NOT EXISTS idx_trends_detected ON trends(detected_at);
CREATE INDEX IF NOT EXISTS idx_scored_viral ON scored_trends(viral_score);
"""


class Database:
    """SQLite storage for signals, trends, and ideas."""

    def __init__(self, db_path: str = "data/trend_hunter.db"):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def save_signals(self, signals: list[RawSignal]) -> int:
        """Save collected signals. Returns count saved."""
        now = datetime.now(timezone.utc).isoformat()
        rows = [
            (
                s.source, s.title, s.url, s.content[:500], s.score,
                s.timestamp.isoformat(), json.dumps(s.tags),
                json.dumps(s.engagement.__dict__ if hasattr(s.engagement, '__dict__') else {}),
                json.dumps(s.metadata), now,
            )
            for s in signals
        ]

        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO signals (source, title, url, content, score, "
                "timestamp, tags, engagement, metadata, collected_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )

        logger.info("Saved %d signals to database.", len(rows))
        return len(rows)

    def save_trends(self, trends: list[Trend]) -> int:
        """Save detected trends (upsert)."""
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            for t in trends:
                conn.execute(
                    "INSERT OR REPLACE INTO trends "
                    "(id, name, topics, sources, signal_count, total_engagement, "
                    "avg_score, velocity, cross_platform_count, first_seen, "
                    "peak_score, detected_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        t.id, t.name, json.dumps(t.topics), json.dumps(t.sources),
                        t.signal_count, t.total_engagement, t.avg_score,
                        t.velocity, t.cross_platform_count,
                        t.first_seen.isoformat(), t.peak_score, now,
                    ),
                )

        return len(trends)

    def save_scored_trends(self, scored: list[ScoredTrend]) -> int:
        """Save scored trends."""
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            for s in scored:
                conn.execute(
                    "INSERT OR REPLACE INTO scored_trends "
                    "(trend_id, viral_score, growth_score, cross_platform_score, "
                    "novelty_score, engagement_depth_score, profile_match_score, "
                    "recommended_actions, scored_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        s.trend.id, s.viral_score, s.growth_score,
                        s.cross_platform_score, s.novelty_score,
                        s.engagement_depth_score, s.profile_match_score,
                        json.dumps(s.recommended_actions), now,
                    ),
                )

        return len(scored)

    def save_ideas(self, ideas: list[ProjectIdea]) -> int:
        """Save generated project ideas."""
        now = datetime.now(timezone.utc).isoformat()
        rows = [
            (
                idea.trend_id, idea.name, idea.tagline, idea.description,
                json.dumps(idea.tech_stack), idea.complexity,
                idea.estimated_hours, idea.target_audience,
                idea.differentiator, json.dumps(idea.viral_hooks), now,
            )
            for idea in ideas
        ]

        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO ideas (trend_id, name, tagline, description, "
                "tech_stack, complexity, estimated_hours, target_audience, "
                "differentiator, viral_hooks, generated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )

        return len(rows)

    def get_recent_signals(self, limit: int = 100, source: str | None = None) -> list[dict[str, Any]]:
        """Retrieve recent signals."""
        with self._connect() as conn:
            if source:
                rows = conn.execute(
                    "SELECT * FROM signals WHERE source = ? ORDER BY collected_at DESC LIMIT ?",
                    (source, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM signals ORDER BY collected_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()

        return [dict(r) for r in rows]

    def get_top_trends(self, limit: int = 20) -> list[dict[str, Any]]:
        """Retrieve top trends with their scores."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT t.*, s.viral_score, s.recommended_actions "
                "FROM trends t "
                "LEFT JOIN scored_trends s ON t.id = s.trend_id "
                "ORDER BY s.viral_score DESC NULLS LAST "
                "LIMIT ?",
                (limit,),
            ).fetchall()

        return [dict(r) for r in rows]

    def get_ideas(self, limit: int = 20) -> list[dict[str, Any]]:
        """Retrieve generated ideas."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ideas ORDER BY generated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()

        return [dict(r) for r in rows]

    def get_stats(self) -> dict[str, Any]:
        """Get database statistics."""
        with self._connect() as conn:
            signal_count = conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0]
            trend_count = conn.execute("SELECT COUNT(*) FROM trends").fetchone()[0]
            idea_count = conn.execute("SELECT COUNT(*) FROM ideas").fetchone()[0]
            sources = conn.execute(
                "SELECT source, COUNT(*) as count FROM signals GROUP BY source"
            ).fetchall()

        return {
            "total_signals": signal_count,
            "total_trends": trend_count,
            "total_ideas": idea_count,
            "signals_by_source": {r["source"]: r["count"] for r in sources},
        }
