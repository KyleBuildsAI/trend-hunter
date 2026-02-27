"""
Web dashboard — FastAPI app serving trend data and a live UI.

Provides REST API endpoints for the frontend and serves the HTML dashboard
from templates.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from trend_hunter.config import Config
from trend_hunter.database import Database

logger = logging.getLogger(__name__)


def create_app(config: Config | None = None) -> FastAPI:
    """Create and configure the FastAPI dashboard application."""
    config = config or Config.load()
    db = Database(config.database_path)

    app = FastAPI(title="Trend Hunter Dashboard", version="0.1.0")

    templates_dir = Path(config.templates_dir)

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        """Serve the main dashboard page."""
        template_path = templates_dir / "dashboard.html"
        if template_path.exists():
            html = template_path.read_text(encoding="utf-8")
            # Inject data
            stats = db.get_stats()
            html = html.replace("{{total_signals}}", str(stats["total_signals"]))
            html = html.replace("{{total_trends}}", str(stats["total_trends"]))
            html = html.replace("{{total_ideas}}", str(stats["total_ideas"]))
            return HTMLResponse(html)

        return HTMLResponse(_fallback_html(db))

    @app.get("/api/trends")
    async def api_trends(limit: int = 20) -> list[dict[str, Any]]:
        """Get top trends."""
        return db.get_top_trends(limit=limit)

    @app.get("/api/signals")
    async def api_signals(
        limit: int = 100, source: str | None = None
    ) -> list[dict[str, Any]]:
        """Get recent signals."""
        return db.get_recent_signals(limit=limit, source=source)

    @app.get("/api/ideas")
    async def api_ideas(limit: int = 20) -> list[dict[str, Any]]:
        """Get generated project ideas."""
        return db.get_ideas(limit=limit)

    @app.get("/api/stats")
    async def api_stats() -> dict[str, Any]:
        """Get database statistics."""
        return db.get_stats()

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def _fallback_html(db: Database) -> str:
    """Generate a basic dashboard when no template file exists."""
    stats = db.get_stats()
    trends = db.get_top_trends(limit=10)
    ideas = db.get_ideas(limit=5)

    trends_rows = ""
    for t in trends:
        vs = t.get("viral_score", 0) or 0
        trends_rows += (
            f'<tr><td>{t["name"]}</td><td>{vs:.1f}</td>'
            f'<td>{t.get("signal_count", 0)}</td>'
            f'<td>{t.get("sources", "")}</td></tr>'
        )

    ideas_rows = ""
    for idea in ideas:
        ideas_rows += (
            f'<tr><td>{idea["name"]}</td><td>{idea.get("tagline", "")}</td>'
            f'<td>{idea.get("complexity", "")}</td></tr>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Trend Hunter Dashboard</title>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: -apple-system, sans-serif; background: #0d1117; color: #e6edf3; padding: 2rem; }}
h1 {{ color: #58a6ff; margin-bottom: 1rem; }}
h2 {{ color: #79c0ff; margin: 2rem 0 1rem; border-bottom: 1px solid #30363d; padding-bottom: .5rem; }}
.stats {{ display: flex; gap: 1rem; margin: 1rem 0; }}
.stat {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 1rem 1.5rem; text-align: center; }}
.stat-value {{ font-size: 2rem; font-weight: bold; color: #58a6ff; }}
.stat-label {{ font-size: .85rem; color: #8b949e; }}
table {{ width: 100%; border-collapse: collapse; margin: .5rem 0; }}
th, td {{ padding: .75rem; text-align: left; border-bottom: 1px solid #21262d; }}
th {{ background: #161b22; color: #79c0ff; }}
tr:hover {{ background: #161b22; }}
a {{ color: #58a6ff; text-decoration: none; }}
.refresh {{ background: #238636; color: white; border: none; padding: .5rem 1rem; border-radius: 6px; cursor: pointer; margin-left: 1rem; }}
</style>
</head>
<body>
<h1>Trend Hunter Dashboard</h1>
<div class="stats">
  <div class="stat"><div class="stat-value">{stats['total_signals']}</div><div class="stat-label">Signals</div></div>
  <div class="stat"><div class="stat-value">{stats['total_trends']}</div><div class="stat-label">Trends</div></div>
  <div class="stat"><div class="stat-value">{stats['total_ideas']}</div><div class="stat-label">Ideas</div></div>
</div>

<h2>Top Trends</h2>
<table>
<thead><tr><th>Trend</th><th>Viral Score</th><th>Signals</th><th>Sources</th></tr></thead>
<tbody>{trends_rows}</tbody>
</table>

<h2>Project Ideas</h2>
<table>
<thead><tr><th>Name</th><th>Tagline</th><th>Complexity</th></tr></thead>
<tbody>{ideas_rows}</tbody>
</table>

<h2>API</h2>
<p><a href="/api/trends">/api/trends</a> | <a href="/api/signals">/api/signals</a> | <a href="/api/ideas">/api/ideas</a> | <a href="/api/stats">/api/stats</a></p>
</body></html>"""
