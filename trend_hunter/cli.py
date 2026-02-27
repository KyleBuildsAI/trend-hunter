"""
CLI interface for Trend Hunter.

Provides commands for collecting signals, analyzing trends, generating
reports, starting the scheduler, and launching the dashboard.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

import typer

from trend_hunter.config import Config

app = typer.Typer(
    name="trend-hunter",
    help="AI-powered trend detection for developer communities.",
    add_completion=False,
)


def _setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _load_config(config_path: str) -> Config:
    config = Config.load(config_path)
    config.ensure_dirs()
    return config


@app.command()
def collect(
    config: str = typer.Option("config.yaml", "--config", "-c", help="Config file path"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Collect signals from all configured sources."""
    _setup_logging("DEBUG" if verbose else "INFO")
    cfg = _load_config(config)

    from trend_hunter.scheduler import TrendScheduler

    scheduler = TrendScheduler(cfg)
    signals = asyncio.run(scheduler.run_collection())
    typer.echo(f"Collected {len(signals)} signals.")


@app.command()
def analyze(
    config: str = typer.Option("config.yaml", "--config", "-c"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run full analysis pipeline: collect, analyze, score, generate ideas."""
    _setup_logging("DEBUG" if verbose else "INFO")
    cfg = _load_config(config)

    from trend_hunter.scheduler import TrendScheduler

    scheduler = TrendScheduler(cfg)
    asyncio.run(scheduler.run_full_pipeline())
    typer.echo("Analysis complete. Check data/ for reports.")


@app.command()
def report(
    config: str = typer.Option("config.yaml", "--config", "-c"),
    format: str = typer.Option("both", "--format", "-f", help="Output format: md, html, or both"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Generate reports from existing database data."""
    _setup_logging("DEBUG" if verbose else "INFO")
    cfg = _load_config(config)

    from trend_hunter.database import Database
    from trend_hunter.report import ReportGenerator

    db = Database(cfg.database_path)
    reporter = ReportGenerator(cfg.templates_dir, cfg.data_dir)

    # Load data
    top_trends = db.get_top_trends(limit=20)
    ideas_data = db.get_ideas(limit=20)

    if not top_trends:
        typer.echo("No trends in database. Run 'analyze' first.")
        raise typer.Exit(1)

    typer.echo(f"Found {len(top_trends)} trends, {len(ideas_data)} ideas.")
    typer.echo(f"Reports saved to {cfg.data_dir}/")


@app.command()
def schedule(
    config: str = typer.Option("config.yaml", "--config", "-c"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Start the scheduler for continuous monitoring."""
    _setup_logging("DEBUG" if verbose else "INFO")
    cfg = _load_config(config)

    from trend_hunter.scheduler import TrendScheduler

    scheduler = TrendScheduler(cfg)

    typer.echo("Starting Trend Hunter scheduler...")
    typer.echo("Press Ctrl+C to stop.")

    scheduler.start()

    # Run initial collection
    asyncio.get_event_loop().run_until_complete(scheduler.run_full_pipeline())

    try:
        asyncio.get_event_loop().run_forever()
    except KeyboardInterrupt:
        scheduler.stop()
        typer.echo("\nScheduler stopped.")


@app.command()
def dashboard(
    config: str = typer.Option("config.yaml", "--config", "-c"),
    host: str = typer.Option("0.0.0.0", "--host"),
    port: int = typer.Option(8888, "--port", "-p"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Launch the web dashboard."""
    _setup_logging("DEBUG" if verbose else "INFO")
    cfg = _load_config(config)
    cfg.dashboard.host = host
    cfg.dashboard.port = port

    from trend_hunter.dashboard import create_app

    import uvicorn

    app = create_app(cfg)
    typer.echo(f"Dashboard: http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")


@app.command()
def stats(
    config: str = typer.Option("config.yaml", "--config", "-c"),
) -> None:
    """Show database statistics."""
    cfg = _load_config(config)

    from trend_hunter.database import Database

    db = Database(cfg.database_path)
    s = db.get_stats()

    typer.echo(f"Signals:  {s['total_signals']}")
    typer.echo(f"Trends:   {s['total_trends']}")
    typer.echo(f"Ideas:    {s['total_ideas']}")
    typer.echo("")
    typer.echo("Signals by source:")
    for source, count in s.get("signals_by_source", {}).items():
        typer.echo(f"  {source}: {count}")


if __name__ == "__main__":
    app()
