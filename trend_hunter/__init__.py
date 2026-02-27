"""
Trend Hunter — AI-powered trend detection agent for developer communities.

Monitors GitHub Trending, Hacker News, Reddit, Product Hunt, and Dev.to
to identify trending topics and generate project ideas with viral potential.
"""

__version__ = "0.1.0"
__author__ = "OpenClaw"
__license__ = "MIT"

from trend_hunter.config import Config, DeveloperProfile, SourceConfig
from trend_hunter.collectors.base import RawSignal, Collector
from trend_hunter.analyzer import Trend, TrendAnalyzer
from trend_hunter.scorer import ScoredTrend, ViralScorer
from trend_hunter.generator import ProjectIdea, IdeaGenerator
from trend_hunter.database import Database
from trend_hunter.report import ReportGenerator

__all__ = [
    "Config",
    "DeveloperProfile",
    "SourceConfig",
    "RawSignal",
    "Collector",
    "Trend",
    "TrendAnalyzer",
    "ScoredTrend",
    "ViralScorer",
    "ProjectIdea",
    "IdeaGenerator",
    "Database",
    "ReportGenerator",
]
