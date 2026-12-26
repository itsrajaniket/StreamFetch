"""StreamFetch entry point.

Also supports `--ytdlp-worker ...` when frozen with PyInstaller so yt-dlp
can always run in an isolated child process for reliable cancellation.
"""

from __future__ import annotations

import sys


def _run_ytdlp_worker(argv: list[str]) -> int:
    import yt_dlp

    return int(yt_dlp.main(argv) or 0)


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "--ytdlp-worker":
        return _run_ytdlp_worker(sys.argv[2:])

    from src.ui.app import StreamFetchApp

    app = StreamFetchApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
