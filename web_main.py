"""One-command launcher for the StreamFetch local web app."""

from __future__ import annotations

from src.web.server import launch_web_app

if __name__ == "__main__":
    launch_web_app(open_browser=True)
