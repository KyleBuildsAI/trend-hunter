# Trend Hunter

AI-powered trend detection agent that monitors GitHub Trending, Hacker News, Reddit, Product Hunt, and Dev.to to identify emerging trends, score their viral potential, and generate project ideas tailored to your developer profile.

```
┌─────────────────────────────────────────────────────┐
│              TREND HUNTER PIPELINE                   │
│                                                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐          │
│  │  GitHub   │  │  Hacker  │  │  Reddit  │  ...     │
│  │ Trending  │  │   News   │  │ DevSubs  │          │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘          │
│       │              │              │                │
│       └──────────┬───┴──────────────┘                │
│                  ▼                                    │
│          ┌──────────────┐                            │
│          │   Analyzer    │ Topic clustering           │
│          │  (Clustering) │ Cross-platform detection   │
│          └──────┬───────┘                            │
│                 ▼                                     │
│          ┌──────────────┐                            │
│          │    Scorer     │ Viral potential scoring    │
│          │  (Composite)  │ Profile matching           │
│          └──────┬───────┘                            │
│                 ▼                                     │
│          ┌──────────────┐                            │
│          │  Generator   │ AI project ideas           │
│          │  (LLM/Tmpl)  │ Tech stack suggestions     │
│          └──────┬───────┘                            │
│                 ▼                                     │
│    ┌────────────┴────────────┐                       │
│    │   Reports + Dashboard   │                       │
│    │   HTML / MD / Web UI    │                       │
│    └─────────────────────────┘                       │
└─────────────────────────────────────────────────────┘
```

## Features

- **5 Data Sources** — GitHub Trending (scraper + API), Hacker News (Algolia), Reddit (OAuth + public), Product Hunt (GraphQL), Dev.to (REST)
- **Trend Clustering** — Groups signals by keyword similarity across platforms
- **Viral Scoring** — Composite score from growth rate, cross-platform presence, novelty, engagement depth, and developer profile match
- **AI Idea Generation** — Generates project ideas using OpenAI, Anthropic, or template fallback
- **SQLite Persistence** — Stores signals, trends, and ideas for historical analysis
- **Web Dashboard** — FastAPI-powered live dashboard with auto-refresh
- **HTML/Markdown Reports** — Shareable trend reports with Jinja2 templates
- **Scheduled Monitoring** — APScheduler for continuous collection and analysis
- **CLI Interface** — Typer-based CLI for all operations
- **Configurable Scoring** — Adjustable weights for the viral score formula
- **Developer Profile** — Personalized results based on your skills, interests, and portfolio gaps

## Quick Start

```bash
# Install
pip install -e .

# Configure
cp config.example.yaml config.yaml
# Edit config.yaml with your API keys and profile

# Run analysis
trend-hunter analyze

# View results
trend-hunter dashboard
# Open http://localhost:8888
```

## CLI Commands

```bash
# Collect signals from all sources
trend-hunter collect

# Full pipeline: collect → analyze → score → generate ideas → report
trend-hunter analyze

# Generate reports from database
trend-hunter report --format both

# Start continuous monitoring
trend-hunter schedule

# Launch web dashboard
trend-hunter dashboard --port 8888

# Show database stats
trend-hunter stats
```

## Configuration

Copy `config.example.yaml` to `config.yaml`. Key settings:

### API Keys (all optional — works without them)

| Variable | Source | Benefit |
|---|---|---|
| `TREND_HUNTER_GITHUB_TOKEN` | GitHub | Richer repo metadata |
| `TREND_HUNTER_REDDIT_CLIENT_ID` | Reddit | Higher rate limits |
| `TREND_HUNTER_PH_TOKEN` | Product Hunt | GraphQL API access |
| `TREND_HUNTER_DEVTO_KEY` | Dev.to | Higher rate limits |
| `TREND_HUNTER_OPENAI_KEY` | OpenAI | AI idea generation |
| `TREND_HUNTER_ANTHROPIC_KEY` | Anthropic | AI idea generation (auto-selects Claude) |

### Scoring Weights

```yaml
scoring:
  growth_rate: 0.25       # How fast engagement is growing
  cross_platform: 0.20    # Appears on multiple platforms
  novelty: 0.20           # How new/unique the topic is
  engagement_depth: 0.15  # Comment-to-vote ratio (discussion depth)
  profile_match: 0.20     # Alignment with your profile
```

### Developer Profile

```yaml
developer:
  skills: [python, typescript, react]
  interests: [ai, devtools, automation]
  portfolio_gaps: [mobile, rust]
  experience_level: intermediate
```

## Architecture

```
trend_hunter/
├── __init__.py          # Package exports
├── __main__.py          # Entry point
├── cli.py               # Typer CLI
├── config.py            # YAML + env config
├── collectors/
│   ├── base.py          # Abstract collector + RawSignal
│   ├── github_trending.py   # GitHub scraper + API
│   ├── hackernews.py    # HN Algolia API
│   ├── reddit.py        # Reddit JSON/OAuth
│   ├── producthunt.py   # PH GraphQL API
│   └── devto.py         # Dev.to REST API
├── analyzer.py          # Topic clustering + momentum
├── scorer.py            # Viral potential scoring
├── generator.py         # AI project idea generation
├── database.py          # SQLite persistence
├── report.py            # HTML + Markdown reports
├── scheduler.py         # APScheduler automation
└── dashboard.py         # FastAPI web dashboard
```

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /` | Dashboard HTML |
| `GET /api/trends` | Top trends with scores |
| `GET /api/signals` | Recent collected signals |
| `GET /api/ideas` | Generated project ideas |
| `GET /api/stats` | Database statistics |
| `GET /health` | Health check |

## Tech Stack

- **Python 3.10+** with async/await throughout
- **httpx** — Async HTTP client for all API calls
- **BeautifulSoup4** — HTML scraping for GitHub Trending
- **Typer** — CLI framework
- **FastAPI** — Web dashboard and API
- **APScheduler** — Task scheduling
- **SQLite** — Zero-config persistence
- **Jinja2** — Report templating
- **PyYAML** — Configuration

## License

MIT
