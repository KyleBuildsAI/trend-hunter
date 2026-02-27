"""
Scheduler — runs collection, analysis, and report generation on a timer.

Uses APScheduler to periodically collect signals, analyze trends, and
generate reports. Can run as a background service or one-shot.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from trend_hunter.analyzer import TrendAnalyzer
from trend_hunter.collectors import get_all_collectors
from trend_hunter.collectors.base import RawSignal
from trend_hunter.config import Config
from trend_hunter.database import Database
from trend_hunter.generator import IdeaGenerator
from trend_hunter.report import ReportGenerator
from trend_hunter.scorer import ViralScorer

logger = logging.getLogger(__name__)


class TrendScheduler:
    """Manages scheduled collection, analysis, and reporting tasks."""

    def __init__(self, config: Config):
        self.config = config
        self.db = Database(config.database_path)
        self.analyzer = TrendAnalyzer()
        self.scorer = ViralScorer(
            weights=config.scoring,
            profile=config.developer,
        )
        self.generator = IdeaGenerator(config.ai)
        self.reporter = ReportGenerator(
            templates_dir=config.templates_dir,
            output_dir=config.data_dir,
        )
        self.scheduler: Optional[AsyncIOScheduler] = None

    async def run_collection(self) -> list[RawSignal]:
        """Collect signals from all enabled sources."""
        logger.info("Starting signal collection...")
        collectors = get_all_collectors()

        # Override with per-source configs
        for name, collector in collectors.items():
            if name in self.config.sources:
                collector.config = self.config.sources[name]

        # Collect from all sources concurrently
        tasks = [c.safe_collect() for c in collectors.values()]
        results = await asyncio.gather(*tasks)

        all_signals: list[RawSignal] = []
        for signals in results:
            all_signals.extend(signals)

        logger.info("Collected %d total signals from %d sources.",
                     len(all_signals), len(collectors))

        # Persist
        self.db.save_signals(all_signals)

        return all_signals

    async def run_analysis(self, signals: list[RawSignal] | None = None) -> None:
        """Analyze signals into trends, score them, and generate ideas."""
        if signals is None:
            # Load recent signals from database
            raw_rows = self.db.get_recent_signals(limit=500)
            logger.info("Loaded %d signals from database for analysis.", len(raw_rows))
            # For fresh analysis, we need actual RawSignal objects
            # If no signals provided, run collection first
            signals = await self.run_collection()

        logger.info("Analyzing %d signals...", len(signals))

        # Cluster into trends
        trends = self.analyzer.analyze(signals)
        logger.info("Detected %d trends.", len(trends))
        self.db.save_trends(trends)

        # Score trends
        scored = self.scorer.score_trends(trends)
        logger.info("Scored %d trends. Top score: %.1f",
                     len(scored), scored[0].viral_score if scored else 0)
        self.db.save_scored_trends(scored)

        # Generate project ideas
        ideas = await self.generator.generate(scored)
        logger.info("Generated %d project ideas.", len(ideas))
        self.db.save_ideas(ideas)

        # Generate reports
        self.reporter.generate_markdown(scored, ideas)
        self.reporter.generate_html(scored, ideas)

        logger.info("Analysis complete. Results saved to database and reports.")

    async def run_full_pipeline(self) -> None:
        """Run the complete pipeline: collect -> analyze -> report."""
        signals = await self.run_collection()
        await self.run_analysis(signals)

    def start(self) -> None:
        """Start the scheduler with configured intervals."""
        self.scheduler = AsyncIOScheduler()
        sched = self.config.schedule

        # Collection job
        self.scheduler.add_job(
            self.run_collection,
            IntervalTrigger(minutes=sched.collection_interval_minutes),
            id="collect",
            name="Signal Collection",
        )

        # Analysis job
        self.scheduler.add_job(
            self.run_full_pipeline,
            IntervalTrigger(hours=sched.analysis_interval_hours),
            id="analyze",
            name="Full Analysis Pipeline",
        )

        # Weekly report job
        self.scheduler.add_job(
            self.run_full_pipeline,
            CronTrigger(
                day_of_week=sched.report_day[:3].lower(),
                hour=sched.report_hour,
            ),
            id="weekly_report",
            name="Weekly Report",
        )

        self.scheduler.start()
        logger.info(
            "Scheduler started. Collection every %d min, analysis every %d hours, "
            "weekly report on %s at %02d:00.",
            sched.collection_interval_minutes,
            sched.analysis_interval_hours,
            sched.report_day,
            sched.report_hour,
        )

    def stop(self) -> None:
        """Stop the scheduler."""
        if self.scheduler:
            self.scheduler.shutdown()
            logger.info("Scheduler stopped.")
