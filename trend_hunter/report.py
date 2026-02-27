"""
Report generator — produces HTML and Markdown trend reports.

Renders scored trends and project ideas into shareable reports using
Jinja2 templates.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from trend_hunter.generator import ProjectIdea
from trend_hunter.scorer import ScoredTrend

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generates HTML and Markdown reports from scored trends and ideas."""

    def __init__(self, templates_dir: str = "templates", output_dir: str = "data"):
        self.templates_dir = Path(templates_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate_markdown(
        self,
        scored_trends: list[ScoredTrend],
        ideas: list[ProjectIdea],
        title: str = "Trend Hunter Report",
    ) -> str:
        """Generate a Markdown report."""
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines = [
            f"# {title}",
            f"*Generated: {now}*",
            "",
            f"**{len(scored_trends)} trends detected** | "
            f"**{len(ideas)} project ideas generated**",
            "",
            "---",
            "",
        ]

        # Top trends section
        lines.append("## Top Trends")
        lines.append("")

        for i, st in enumerate(scored_trends[:15], 1):
            trend = st.trend
            lines.append(f"### {i}. {trend.name}")
            lines.append("")
            lines.append(f"**Viral Score:** {st.viral_score}/100 | "
                         f"**Sources:** {', '.join(trend.sources)} | "
                         f"**Signals:** {trend.signal_count}")
            lines.append("")

            # Score breakdown
            lines.append("| Component | Score |")
            lines.append("|---|---|")
            lines.append(f"| Growth Rate | {st.growth_score} |")
            lines.append(f"| Cross-Platform | {st.cross_platform_score} |")
            lines.append(f"| Novelty | {st.novelty_score} |")
            lines.append(f"| Engagement Depth | {st.engagement_depth_score} |")
            lines.append(f"| Profile Match | {st.profile_match_score} |")
            lines.append("")

            # Top signals
            if trend.signals:
                lines.append("**Top Signals:**")
                for sig in sorted(trend.signals, key=lambda s: s.score, reverse=True)[:3]:
                    lines.append(f"- [{sig.title}]({sig.url}) ({sig.source}, score: {sig.score})")
                lines.append("")

            # Recommended actions
            if st.recommended_actions:
                lines.append("**Actions:**")
                for action in st.recommended_actions:
                    lines.append(f"- {action}")
                lines.append("")

            lines.append("---")
            lines.append("")

        # Project ideas section
        if ideas:
            lines.append("## Project Ideas")
            lines.append("")

            for idea in ideas[:10]:
                lines.append(f"### {idea.name}")
                lines.append(f"*{idea.tagline}*")
                lines.append("")
                lines.append(idea.description)
                lines.append("")
                lines.append(f"**Tech Stack:** {', '.join(idea.tech_stack)}")
                lines.append(f"**Complexity:** {idea.complexity} | "
                             f"**Est. Hours:** {idea.estimated_hours}")
                lines.append(f"**Audience:** {idea.target_audience}")
                lines.append("")

                if idea.viral_hooks:
                    lines.append("**Viral Hooks:**")
                    for hook in idea.viral_hooks:
                        lines.append(f"- {hook}")
                    lines.append("")

                lines.append("---")
                lines.append("")

        content = "\n".join(lines)

        # Save to file
        filename = f"report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M')}.md"
        filepath = self.output_dir / filename
        filepath.write_text(content, encoding="utf-8")
        logger.info("Markdown report saved: %s", filepath)

        return content

    def generate_html(
        self,
        scored_trends: list[ScoredTrend],
        ideas: list[ProjectIdea],
        title: str = "Trend Hunter Report",
    ) -> str:
        """Generate an HTML report. Uses Jinja2 if available, otherwise basic HTML."""
        try:
            return self._generate_html_jinja(scored_trends, ideas, title)
        except ImportError:
            return self._generate_html_basic(scored_trends, ideas, title)

    def _generate_html_jinja(
        self,
        scored_trends: list[ScoredTrend],
        ideas: list[ProjectIdea],
        title: str,
    ) -> str:
        """Generate HTML using Jinja2 templates."""
        from jinja2 import Environment, FileSystemLoader

        env = Environment(loader=FileSystemLoader(str(self.templates_dir)))
        template = env.get_template("report.html")

        html = template.render(
            title=title,
            generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            scored_trends=scored_trends[:15],
            ideas=ideas[:10],
            total_trends=len(scored_trends),
            total_ideas=len(ideas),
        )

        filename = f"report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M')}.html"
        filepath = self.output_dir / filename
        filepath.write_text(html, encoding="utf-8")
        logger.info("HTML report saved: %s", filepath)

        return html

    def _generate_html_basic(
        self,
        scored_trends: list[ScoredTrend],
        ideas: list[ProjectIdea],
        title: str,
    ) -> str:
        """Generate basic HTML without Jinja2."""
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        trends_html = ""
        for i, st in enumerate(scored_trends[:15], 1):
            t = st.trend
            signals_html = "".join(
                f'<li><a href="{s.url}">{s.title}</a> ({s.source})</li>'
                for s in sorted(t.signals, key=lambda x: x.score, reverse=True)[:3]
            )
            trends_html += f"""
            <div class="trend">
                <h3>{i}. {t.name}</h3>
                <p>Viral Score: <strong>{st.viral_score}</strong> |
                   Sources: {', '.join(t.sources)} |
                   Signals: {t.signal_count}</p>
                <ul>{signals_html}</ul>
            </div>"""

        ideas_html = ""
        for idea in ideas[:10]:
            stack = ", ".join(idea.tech_stack)
            ideas_html += f"""
            <div class="idea">
                <h3>{idea.name}</h3>
                <p><em>{idea.tagline}</em></p>
                <p>{idea.description}</p>
                <p>Stack: {stack} | Complexity: {idea.complexity}</p>
            </div>"""

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
body {{ font-family: -apple-system, sans-serif; max-width: 900px; margin: 0 auto; padding: 2rem; background: #0d1117; color: #e6edf3; }}
h1 {{ color: #58a6ff; }} h2 {{ color: #79c0ff; border-bottom: 1px solid #30363d; padding-bottom: .5rem; }}
h3 {{ color: #d2a8ff; }} a {{ color: #58a6ff; }} .trend, .idea {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 1rem; margin: 1rem 0; }}
strong {{ color: #ff7b72; }} em {{ color: #7ee787; }}
</style>
</head>
<body>
<h1>{title}</h1>
<p>Generated: {now} | {len(scored_trends)} trends | {len(ideas)} ideas</p>
<h2>Top Trends</h2>{trends_html}
<h2>Project Ideas</h2>{ideas_html}
</body></html>"""

        filename = f"report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M')}.html"
        filepath = self.output_dir / filename
        filepath.write_text(html, encoding="utf-8")
        logger.info("Basic HTML report saved: %s", filepath)

        return html
