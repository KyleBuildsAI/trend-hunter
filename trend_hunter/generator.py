"""
AI-powered project idea generator.

Takes scored trends and generates concrete project ideas with names,
descriptions, tech stacks, and estimated complexity. Supports OpenAI,
Anthropic, or a simple template-based fallback.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from trend_hunter.config import AIConfig
from trend_hunter.scorer import ScoredTrend

logger = logging.getLogger(__name__)


@dataclass
class ProjectIdea:
    """A generated project idea based on a trend."""

    trend_id: str
    name: str
    tagline: str
    description: str
    tech_stack: list[str] = field(default_factory=list)
    complexity: str = "medium"  # low, medium, high
    estimated_hours: int = 20
    target_audience: str = ""
    differentiator: str = ""
    viral_hooks: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trend_id": self.trend_id,
            "name": self.name,
            "tagline": self.tagline,
            "description": self.description,
            "tech_stack": self.tech_stack,
            "complexity": self.complexity,
            "estimated_hours": self.estimated_hours,
            "target_audience": self.target_audience,
            "differentiator": self.differentiator,
            "viral_hooks": self.viral_hooks,
        }


class IdeaGenerator:
    """Generates project ideas from scored trends using AI or templates."""

    def __init__(self, config: AIConfig | None = None):
        self.config = config or AIConfig()

    async def generate(
        self, scored_trends: list[ScoredTrend], max_ideas: int = 10
    ) -> list[ProjectIdea]:
        """Generate project ideas from top-scoring trends."""
        top_trends = scored_trends[:max_ideas]
        ideas: list[ProjectIdea] = []

        for scored in top_trends:
            if self.config.provider == "template" or not self.config.api_key:
                trend_ideas = self._template_generate(scored)
            else:
                trend_ideas = await self._ai_generate(scored)

            ideas.extend(trend_ideas)

        return ideas

    async def _ai_generate(self, scored: ScoredTrend) -> list[ProjectIdea]:
        """Generate ideas using an LLM API."""
        prompt = self._build_prompt(scored)

        try:
            if self.config.provider == "anthropic":
                return await self._call_anthropic(prompt, scored)
            else:
                return await self._call_openai(prompt, scored)
        except Exception as exc:
            logger.warning("AI generation failed, falling back to template: %s", exc)
            return self._template_generate(scored)

    async def _call_openai(
        self, prompt: str, scored: ScoredTrend
    ) -> list[ProjectIdea]:
        """Call the OpenAI API."""
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.config.model,
                    "messages": [
                        {"role": "system", "content": "You generate creative project ideas in JSON format."},
                        {"role": "user", "content": prompt},
                    ],
                    "max_tokens": self.config.max_tokens,
                    "temperature": self.config.temperature,
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return self._parse_ai_response(content, scored.trend.id)

    async def _call_anthropic(
        self, prompt: str, scored: ScoredTrend
    ) -> list[ProjectIdea]:
        """Call the Anthropic API."""
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.config.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.config.model,
                    "max_tokens": self.config.max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            resp.raise_for_status()
            content = resp.json()["content"][0]["text"]
            return self._parse_ai_response(content, scored.trend.id)

    def _build_prompt(self, scored: ScoredTrend) -> str:
        """Build the generation prompt from a scored trend."""
        trend = scored.trend
        signals_summary = "\n".join(
            f"- {s.title} ({s.source}, score: {s.score})"
            for s in trend.signals[:5]
        )

        return f"""Based on this trending topic, generate {self.config.ideas_per_trend} project ideas.

TREND: {trend.name}
Topics: {', '.join(trend.topics)}
Sources: {', '.join(trend.sources)}
Viral Score: {scored.viral_score}/100
Engagement: {trend.total_engagement}
Top Signals:
{signals_summary}

For each idea, respond with a JSON array of objects with these fields:
- name: project name (short, catchy)
- tagline: one-line description
- description: 2-3 sentence explanation
- tech_stack: array of technologies
- complexity: "low", "medium", or "high"
- estimated_hours: integer
- target_audience: who would use this
- differentiator: what makes it unique
- viral_hooks: array of reasons it could go viral

Respond ONLY with the JSON array, no other text."""

    def _parse_ai_response(
        self, content: str, trend_id: str
    ) -> list[ProjectIdea]:
        """Parse AI response JSON into ProjectIdea objects."""
        # Extract JSON from the response
        content = content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1] if "\n" in content else content[3:]
            content = content.rsplit("```", 1)[0]

        try:
            ideas_data = json.loads(content)
            if not isinstance(ideas_data, list):
                ideas_data = [ideas_data]
        except json.JSONDecodeError:
            logger.warning("Failed to parse AI response as JSON")
            return []

        ideas: list[ProjectIdea] = []
        for data in ideas_data:
            if not isinstance(data, dict):
                continue
            ideas.append(
                ProjectIdea(
                    trend_id=trend_id,
                    name=data.get("name", "Untitled"),
                    tagline=data.get("tagline", ""),
                    description=data.get("description", ""),
                    tech_stack=data.get("tech_stack", []),
                    complexity=data.get("complexity", "medium"),
                    estimated_hours=data.get("estimated_hours", 20),
                    target_audience=data.get("target_audience", ""),
                    differentiator=data.get("differentiator", ""),
                    viral_hooks=data.get("viral_hooks", []),
                )
            )

        return ideas

    def _template_generate(self, scored: ScoredTrend) -> list[ProjectIdea]:
        """Generate ideas using templates (no API key needed)."""
        trend = scored.trend
        ideas: list[ProjectIdea] = []

        templates = [
            {
                "prefix": "Open-Source",
                "tagline": "A free alternative built with modern tools",
                "stack": ["Python", "FastAPI", "React", "SQLite"],
                "audience": "Developers looking for self-hosted solutions",
            },
            {
                "prefix": "AI-Powered",
                "tagline": "Leverage LLMs to automate and enhance",
                "stack": ["Python", "LangChain", "OpenAI", "Streamlit"],
                "audience": "AI enthusiasts and early adopters",
            },
        ]

        topic_str = " ".join(trend.topics[:3]).title()

        for i, tmpl in enumerate(templates[: self.config.ideas_per_trend]):
            ideas.append(
                ProjectIdea(
                    trend_id=trend.id,
                    name=f"{tmpl['prefix']} {topic_str} Tool",
                    tagline=f"{tmpl['tagline']} for {topic_str.lower()}",
                    description=(
                        f"Build on the '{trend.name}' trend (viral score: {scored.viral_score}) "
                        f"by creating a {tmpl['prefix'].lower()} tool that addresses the core need. "
                        f"Spotted across {', '.join(trend.sources)} with {trend.total_engagement} total engagement."
                    ),
                    tech_stack=tmpl["stack"],
                    complexity="medium",
                    estimated_hours=20 + i * 10,
                    target_audience=tmpl["audience"],
                    differentiator=f"Built specifically for the {topic_str.lower()} use case",
                    viral_hooks=[
                        f"Riding the {topic_str} trend wave",
                        f"Seen on {len(trend.sources)} platforms simultaneously",
                        f"{trend.total_engagement} engagement and growing",
                    ],
                )
            )

        return ideas
