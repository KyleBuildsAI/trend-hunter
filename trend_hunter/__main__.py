"""
Entry point for `python -m trend_hunter`.

Delegates to the Typer CLI application defined in trend_hunter.cli.
"""

from trend_hunter.cli import app

if __name__ == "__main__":
    app()
