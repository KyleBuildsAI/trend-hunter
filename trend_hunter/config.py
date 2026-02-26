"""
Configuration management for Trend Hunter.

Loads settings from a YAML file and environment variables, providing
structured dataclass access to all configuration parameters.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml


@dataclass
class SourceConfig:
    """Configuration for a single data source."""

    enabled: bool = True
    api_key: Optional[str] = None
    api_secret: Optional[str] = None
    base_url: Optional[str] = None
    rate_limit: float = 1.0  # requests per second
    timeout: int = 30
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class DeveloperProfile:
    """Developer profile for personalised scoring."""

    skills: list[str] = field(default_factory=lambda: ["python", "javascript", "react"])
    interests: list[str] = field(default_factory=lambda: ["ai", "devtools", "automation"])
    portfolio_gaps: list[str] = field(default_factory=lambda: ["mobile", "rust", "blockchain"])
    experience_level: str = "intermediate"  # beginner, intermediate, advanced
    preferred_complexity: str = "medium"  # low, medium, high


@dataclass
class ScoringWeights:
    """Weights for the composite viral score calculation."""

    growth_rate: float = 0.25
    cross_platform: float = 0.20
    novelty: float = 0.20
    engagement_depth: float = 0.15
    profile_match: float = 0.20

    def validate(self) -> None:
        total = (
            self.growth_rate
            + self.cross_platform
            + self.novelty
            + self.engagement_depth
            + self.profile_match
        )
        if abs(total - 1.0) > 0.01:
            raise ValueError(
                f"Scoring weights must sum to 1.0, got {total:.3f}. "
                "Adjust weights in config."
            )


@dataclass
class NotificationConfig:
    """Email and notification settings."""

    enabled: bool = False
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    from_address: str = ""
    to_addresses: list[str] = field(default_factory=list)
    use_tls: bool = True


@dataclass
class ScheduleConfig:
    """Scheduling intervals for automated operations."""

    collection_interval_minutes: int = 60
    analysis_interval_hours: int = 6
    report_day: str = "monday"  # day of week for weekly report
    report_hour: int = 8
    github_interval_minutes: int = 120
    hackernews_interval_minutes: int = 60
    reddit_interval_minutes: int = 90
    producthunt_interval_minutes: int = 180
    devto_interval_minutes: int = 120


@dataclass
class AIConfig:
    """Configuration for AI-powered idea generation."""

    provider: str = "openai"  # openai, anthropic, or template
    model: str = "gpt-4o-mini"
    api_key: str = ""
    max_tokens: int = 1500
    temperature: float = 0.8
    ideas_per_trend: int = 2


@dataclass
class DashboardConfig:
    """Web dashboard configuration."""

    host: str = "0.0.0.0"
    port: int = 8888
    reload: bool = False
    log_level: str = "info"


@dataclass
class Config:
    """Root configuration object for Trend Hunter."""

    sources: dict[str, SourceConfig] = field(default_factory=dict)
    developer: DeveloperProfile = field(default_factory=DeveloperProfile)
    scoring: ScoringWeights = field(default_factory=ScoringWeights)
    notifications: NotificationConfig = field(default_factory=NotificationConfig)
    schedule: ScheduleConfig = field(default_factory=ScheduleConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    dashboard: DashboardConfig = field(default_factory=DashboardConfig)
    database_path: str = "data/trend_hunter.db"
    templates_dir: str = "templates"
    data_dir: str = "data"
    log_level: str = "INFO"

    @classmethod
    def load(cls, path: str | Path = "config.yaml") -> Config:
        """Load configuration from a YAML file, with env-var overrides."""
        path = Path(path)
        if not path.exists():
            return cls._with_defaults()

        with open(path) as f:
            raw = yaml.safe_load(f) or {}

        return cls._from_dict(raw)

    @classmethod
    def _with_defaults(cls) -> Config:
        """Create a config with sensible defaults and env-var overrides."""
        config = cls()
        config._apply_env_overrides()
        config._ensure_default_sources()
        return config

    @classmethod
    def _from_dict(cls, raw: dict[str, Any]) -> Config:
        """Build Config from a parsed YAML dictionary."""
        config = cls()

        # Sources
        for name, src_data in raw.get("sources", {}).items():
            if isinstance(src_data, dict):
                config.sources[name] = SourceConfig(**{
                    k: v for k, v in src_data.items()
                    if k in SourceConfig.__dataclass_fields__
                })

        # Developer profile
        dev = raw.get("developer", {})
        if dev:
            config.developer = DeveloperProfile(**{
                k: v for k, v in dev.items()
                if k in DeveloperProfile.__dataclass_fields__
            })

        # Scoring weights
        scoring = raw.get("scoring", {})
        if scoring:
            config.scoring = ScoringWeights(**{
                k: v for k, v in scoring.items()
                if k in ScoringWeights.__dataclass_fields__
            })

        # Notifications
        notif = raw.get("notifications", {})
        if notif:
            config.notifications = NotificationConfig(**{
                k: v for k, v in notif.items()
                if k in NotificationConfig.__dataclass_fields__
            })

        # Schedule
        sched = raw.get("schedule", {})
        if sched:
            config.schedule = ScheduleConfig(**{
                k: v for k, v in sched.items()
                if k in ScheduleConfig.__dataclass_fields__
            })

        # AI
        ai = raw.get("ai", {})
        if ai:
            config.ai = AIConfig(**{
                k: v for k, v in ai.items()
                if k in AIConfig.__dataclass_fields__
            })

        # Dashboard
        dash = raw.get("dashboard", {})
        if dash:
            config.dashboard = DashboardConfig(**{
                k: v for k, v in dash.items()
                if k in DashboardConfig.__dataclass_fields__
            })

        # Top-level scalars
        for key in ("database_path", "templates_dir", "data_dir", "log_level"):
            if key in raw:
                setattr(config, key, raw[key])

        config._apply_env_overrides()
        config._ensure_default_sources()
        return config

    def _apply_env_overrides(self) -> None:
        """Override config values from environment variables."""
        env_map = {
            "TREND_HUNTER_GITHUB_TOKEN": ("sources", "github", "api_key"),
            "TREND_HUNTER_REDDIT_CLIENT_ID": ("sources", "reddit", "api_key"),
            "TREND_HUNTER_REDDIT_SECRET": ("sources", "reddit", "api_secret"),
            "TREND_HUNTER_PH_TOKEN": ("sources", "producthunt", "api_key"),
            "TREND_HUNTER_DEVTO_KEY": ("sources", "devto", "api_key"),
            "TREND_HUNTER_OPENAI_KEY": ("ai", "api_key"),
            "TREND_HUNTER_ANTHROPIC_KEY": ("ai", "api_key"),
            "TREND_HUNTER_SMTP_USER": ("notifications", "smtp_user"),
            "TREND_HUNTER_SMTP_PASS": ("notifications", "smtp_password"),
            "TREND_HUNTER_DB_PATH": ("database_path",),
            "TREND_HUNTER_LOG_LEVEL": ("log_level",),
        }

        for env_var, path in env_map.items():
            value = os.environ.get(env_var)
            if value is None:
                continue

            if len(path) == 1:
                setattr(self, path[0], value)
            elif path[0] == "sources":
                source_name = path[1]
                if source_name not in self.sources:
                    self.sources[source_name] = SourceConfig()
                setattr(self.sources[source_name], path[2], value)
            elif path[0] == "ai":
                setattr(self.ai, path[1], value)
            elif path[0] == "notifications":
                setattr(self.notifications, path[1], value)

        # Provider override
        if os.environ.get("TREND_HUNTER_ANTHROPIC_KEY"):
            self.ai.provider = "anthropic"
            self.ai.model = "claude-sonnet-4-20250514"

    def _ensure_default_sources(self) -> None:
        """Ensure all five sources exist in the config."""
        defaults = {
            "github": SourceConfig(
                base_url="https://github.com/trending",
                rate_limit=0.5,
            ),
            "hackernews": SourceConfig(
                base_url="https://hn.algolia.com/api/v1",
                rate_limit=1.0,
            ),
            "reddit": SourceConfig(
                base_url="https://oauth.reddit.com",
                rate_limit=0.5,
            ),
            "producthunt": SourceConfig(
                base_url="https://api.producthunt.com/v2/api/graphql",
                rate_limit=0.3,
            ),
            "devto": SourceConfig(
                base_url="https://dev.to/api",
                rate_limit=1.0,
            ),
        }
        for name, default in defaults.items():
            if name not in self.sources:
                self.sources[name] = default

    def ensure_dirs(self) -> None:
        """Create required directories if they don't exist."""
        Path(self.data_dir).mkdir(parents=True, exist_ok=True)
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
