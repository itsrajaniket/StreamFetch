# 📥 StreamFetch

![Python](https://img.shields.io/badge/Python-3.11.5-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-%E2%89%A50.110.0-009688?logo=fastapi&logoColor=white)
![Uvicorn](https://img.shields.io/badge/Uvicorn-%E2%89%A50.29.0-2F3640)
![yt--dlp](https://img.shields.io/badge/yt--dlp-%E2%89%A52024.8.0-FF0000)
![FFmpeg](https://img.shields.io/badge/FFmpeg-9.0.2-007808?logo=ffmpeg&logoColor=white)
![CustomTkinter](https://img.shields.io/badge/CustomTkinter-%E2%89%A55.2.2-1F6AA5)
![Pillow](https://img.shields.io/badge/Pillow-%E2%89%A510.0.0-3776AB)
![Requests](https://img.shields.io/badge/Requests-%E2%89%A52.31.0-2C3E50)
![PyInstaller](https://img.shields.io/badge/PyInstaller-%E2%89%A56.10.0-4B8BBE)
![pytest](https://img.shields.io/badge/pytest-%E2%89%A58.0.0-0A9EDC?logo=pytest&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white)
![License](https://img.shields.io/badge/License-TODO-lightgrey)

Local-first Windows video and audio downloader powered by `yt-dlp` and FFmpeg, with a single-page web UI and an optional CustomTkinter desktop UI

## Table of contents

- [Project overview](#project-overview)
- [Live demo and visuals](#live-demo-and-visuals)
- [Tech stack and choices](#tech-stack-and-choices)
- [Core features](#core-features)
- [Architecture and project structure](#architecture-and-project-structure)
- [State management and data flow](#state-management-and-data-flow)
- [API reference](#api-reference)
- [Browser APIs and technical highlights](#browser-apis-and-technical-highlights)
- [Getting started](#getting-started)
- [Scripts reference](#scripts-reference)
- [Configuration and customization](#configuration-and-customization)
- [Known limitations and troubleshooting](#known-limitations-and-troubleshooting)
- [Security and privacy](#security-and-privacy)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

## Project overview

StreamFetch is a local Windows application that wraps the `yt-dlp` CLI engine and FFmpeg in a browser-based interface (served from `127.0.0.1:8765`) plus an alternative CustomTkinter desktop window. It retrieves available metadata, thumbnails, resolution choices, estimated file sizes, and playlist entries before queuing downloads with live progress tracking.

Command-line downloaders require remembering format-selection flags, merge options, and safe filename templates, while ad-supported downloader websites expose pasted URLs to third parties and frequently cap quality or fail on adaptive streams. Everyday Windows users—especially people on modest dual-core hardware saving authorized videos or playlists to a secondary HDD—need a graphical workflow that runs strictly on their own machine.

The target user is a non-technical Windows end user who wants to paste a link, pick a native resolution or audio format, choose a drive folder, and monitor downloads without opening Command Prompt.

**_StreamFetch delivers local-only, native-resolution video, audio, and playlist downloads powered by `yt-dlp` and FFmpeg in a one-click browser UI that never sends your links to third-party downloader services._**

## Live demo and visuals

StreamFetch is a local-only desktop and localhost web tool; it has no hosted live demo URL (`<!-- TODO: add hosted video walkthrough URL if desired -->`). To view it locally, double-click `Open StreamFetch.bat` (or run `python web_main.py` inside `StreamFetch/`), which opens `http://127.0.0.1:8765` in your default browser.

> Replace the placeholder image paths below with real screenshots stored under `./screenshots/`.

- ![Main view in dark mode](./screenshots/main-dark-mode.png)
- ![Video preview with resolution preset buttons and estimated file sizes](./screenshots/video-preview-sizes.png)
- ![Playlist picker with filter box and batch queue controls](./screenshots/playlist-picker.png)
- ![Active download queue with progress bars and action buttons](./screenshots/download-queue.png)
- ![Settings and helper tools modal with dependency update actions](./screenshots/settings-dependencies.png)
- ![Light mode theme view](./screenshots/main-light-mode.png)

## Tech stack and choices

Versions below reflect `StreamFetch/requirements.txt` and `StreamFetch/requirements-dev.txt`, with installed `.venv` versions noted in parentheses.

### Core

| Technology | Version                         | Purpose                                            | Why chosen over alternatives                                                                                     |
| :--------- | :------------------------------ | :------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------- |
| Python     | `unspecified` (`3.11.5` in env) | Backend runtime, subprocess engine, and desktop UI | Required by `yt-dlp`; union type syntax (`X \| Y`) in source requires Python 3.10+                               |
| FastAPI    | `>=0.110.0` (`0.168.4`)         | Local HTTP API and static HTML serving             | Typed Pydantic request validation, built-in `HTTPException` error responses, and minimal boilerplate vs Django   |
| Uvicorn    | `>=0.29.0` (`0.58.0`)           | ASGI server bound to `127.0.0.1`                   | Runs FastAPI directly from `web_main.py` in a single process without needing a separate reverse proxy            |
| `yt-dlp`   | `>=2024.8.0` (`2026.12.12`)     | Metadata extraction, playlist listing, downloading | Active fork of `youtube-dl` with `--progress-template`, `--flat-playlist`, `--remux-video`, and broad site support |
| FFmpeg     | `9.0.2-full_build` (system)     | Adaptive stream merging, remuxing, audio extract   | Required by `yt-dlp` to mux separate 1080p+/4K video and audio streams and convert streams to MP3/M4A losslessly |

### State management

| Technology         | Version          | Purpose                                              | Why chosen over alternatives                                                                               |
| :----------------- | :--------------- | :--------------------------------------------------- | :--------------------------------------------------------------------------------------------------------- |
| `threading.RLock`  | Python stdlib    | Thread-safe job map, queue order, and process dict   | Prevents race conditions between HTTP/UI threads and worker download threads without external broker setup |
| Vanilla JS globals | Browser built-in | Client UI state (`currentVideo`, `playlistSelected`) | Avoids bundler/node_modules overhead for a single 1,411-line HTML page served straight from Python         |
| `queue.Queue`      | Python stdlib    | Thread-to-Tkinter event marshaling (desktop UI)      | Tkinter widgets can only be updated on the main thread; `after(60, ...)` drains background updates safely  |

### Styling

| Technology     | Version               | Purpose                                   | Why chosen over alternatives                                                                             |
| :------------- | :-------------------- | :---------------------------------------- | :------------------------------------------------------------------------------------------------------- |
| CSS3 variables | Browser built-in      | Dark/light themes via `data-theme` attr   | Switches palette across the entire page with zero build step and zero runtime CDN requests               |
| CustomTkinter  | `>=5.2.2` (`6.0.0`)   | Optional native desktop UI (`src/ui/`)    | Lighter memory footprint than Electron while offering rounded widgets and light/dark appearance modes    |
| Pillow         | `>=10.0.0` (`13.0.0`) | Thumbnail decoding and resizing (desktop) | Native `tkinter.PhotoImage` cannot decode JPEG/WebP thumbnails returned by most video extractors         |

### Storage & APIs

| Technology      | Version               | Purpose                                     | Why chosen over alternatives                                                                        |
| :-------------- | :-------------------- | :------------------------------------------ | :-------------------------------------------------------------------------------------------------- |
| JSON flat files | Python stdlib (`json`)| Persist `config.json` and `history.json`    | Small configuration and up to 200 history records need no SQL schema, migrations, or locking daemon |
| `requests`      | `>=2.31.0` (`2.34.2`) | Async thumbnail downloads in desktop UI     | Handles redirects, timeouts, and binary response streams more concisely than raw `urllib`           |
| `pydantic`      | `2.14.4` (transitive) | Request body schemas in `src/web/server.py` | Ships with FastAPI and enforces field types/defaults on JSON POST payloads before handler logic runs|
| `starlette`     | `1.11.2` (transitive) | Underlying ASGI routing/responses for FastAPI| Included with FastAPI; provides `HTMLResponse` and `JSONResponse`                                  |

### Real-time

| Technology                 | Version          | Purpose                                    | Why chosen over alternatives                                                                             |
| :------------------------- | :--------------- | :----------------------------------------- | :------------------------------------------------------------------------------------------------------- |
| `setInterval` HTTP polling | Browser built-in | Refresh `/api/jobs` every 500 ms           | Keeps backend stateless regarding client connections; browser reloads recover queue state immediately    |
| `yt-dlp` progress stdout   | Subprocess pipe  | Structured line-by-line download telemetry | `--progress-template` emits pipe-delimited stats parsed in `parse_progress_line` without fragile regexes |

### Security

| Technology                   | Version          | Purpose                                           | Why chosen over alternatives                                                                              |
| :--------------------------- | :--------------- | :------------------------------------------------ | :-------------------------------------------------------------------------------------------------------- |
| `urllib.parse.urlparse`      | Python stdlib    | Reject non-HTTP(S) schemes and CLI-flag inputs    | Blocks `--` option injection before user URLs reach subprocess argv, paired with `--` argument terminator |
| `127.0.0.1` loopback binding | Uvicorn / socket | Restrict web server strictly to the local machine | Prevents LAN devices from triggering downloads or Explorer actions on the host computer                   |
| `escapeHtml()` helper        | Inline JS        | Escape metadata titles, paths, and error strings  | Stops HTML/attribute injection when rendering untrusted remote video titles inside template literals      |

### Dev tools

| Technology  | Version               | Purpose                                           | Why chosen over alternatives                                                                          |
| :---------- | :-------------------- | :------------------------------------------------ | :---------------------------------------------------------------------------------------------------- |
| PyInstaller | `>=6.10.0` (`6.22.3`) | Package desktop UI + `yt_dlp` into Windows bundle | Produces a standalone directory (`dist/StreamFetch/StreamFetch.exe`) requiring no preinstalled Python |
| Batch files | Windows `cmd.exe`     | One-click launchers and build script (`.bat`)     | Double-clickable on stock Windows without changing PowerShell execution policies                      |

### Testing

| Technology | Version             | Purpose                            | Why chosen over alternatives                                                         |
| :--------- | :------------------ | :--------------------------------- | :----------------------------------------------------------------------------------- |
| `pytest`   | `>=8.0.0` (`9.2.0`) | Unit tests in `tests/test_core.py` | Provides `tmp_path` fixtures and concise assertion diffs with zero class boilerplate |

**Architecture philosophy:** All download, parsing, dependency detection, configuration, and queue orchestration logic lives in `src/core/` with zero UI imports. Both the FastAPI web frontend (`src/web/`) and the CustomTkinter desktop frontend (`src/ui/`) sit as thin adapters on top of the same core layer, while `yt-dlp` always runs in an isolated child process so cancelling or pausing kills the entire process tree cleanly via `taskkill /T /F`.

## Core features

### Video discovery and format selection

- **URL validation and flag-injection guard** (⭐)
  - Technical: `validate_url()` rejects empty strings, whitespace, strings starting with `-`, schemes other than `http`/`https`, and hostless URLs; `fetch_video_info()`, `fetch_playlist_info()`, and `build_download_command()` always place `--` immediately before the URL.
  - User experience: Invalid links display a plain-English message without spawning `yt-dlp`.
  - Powered by: `StreamFetch/src/core/ytdlp_engine.py`.
- **Single-video metadata preview**
  - Technical: Runs `yt-dlp --dump-single-json --no-playlist --no-warnings --skip-download` and parses title, uploader/channel, duration, extractor key, thumbnail URL, live status, and formats while skipping `mhtml` storyboard entries.
  - User experience: Displays thumbnail, title, channel, and duration (`M:SS`, `H:MM:SS`, or `LIVE`) right after pasting a link.
  - Powered by: `StreamFetch/src/core/ytdlp_engine.py` (`fetch_video_info`, `parse_video_info`), `StreamFetch/src/web/index.html`, `StreamFetch/src/ui/app.py`.
- **Native-only resolution picker (never upscales)** (⭐)
  - Technical: `build_resolution_choices()` intersects actual format heights with `[360, 480, 720, 1080, 1440, 2160]` (within ±16 px tolerance), includes any native heights above `2160` (e.g., `4320p` / 8K), and falls back to source heights if none match standard tiers.
  - User experience: Preset buttons and dropdowns only show resolutions that exist in the source video.
  - Powered by: `StreamFetch/src/core/ytdlp_engine.py` (`build_resolution_choices`, `_resolution_label`).
- **Estimated file size on every quality button and dropdown item** (🆕)
  - Technical: `_estimate_format_bytes()` uses `filesize` (or `filesize_approx`), falling back to `(tbr * 1000 / 8) * duration`. `_estimate_resolution_bytes()` adds `_estimate_best_audio_bytes()` when the chosen video stream has no bundled audio track.
  - User experience: Each quick button (`Best (2160p 4K)`, `1080p HD`, `720p`, `Audio (MP3)`) and dropdown entry displays an approximate size like `~95.2 MB`.
  - Powered by: `StreamFetch/src/core/ytdlp_engine.py`, `StreamFetch/src/core/models.py`, `StreamFetch/src/web/index.html`.
- **Container selection and audio-only mode**
  - Technical: Supports `mp4`, `mkv`, and `webm` video merging (`--merge-output-format`) plus lossless `--remux-video` for `mp4`/`mkv`; audio-only mode prefers native `m4a` (`bestaudio[ext=m4a]/bestaudio/best`) or extracts `mp3` via FFmpeg (`-x --audio-format mp3`).
  - User experience: One-click `Audio (MP3)` preset or full `MP4` / `MKV` / `WebM` / `M4A (Audio)` / `MP3 (Audio)` selector inside **More options ▸**.
  - Powered by: `StreamFetch/src/core/ytdlp_engine.py` (`build_download_command`), `StreamFetch/src/web/index.html`, `StreamFetch/src/ui/app.py`.
- **All-formats explorer**
  - Technical: Lists every non-storyboard `FormatOption` sorted by `(has_video, height, tbr)` descending, allowing exact `format_id` override (`{id}+bestaudio/{id}` when audio is absent).
  - User experience: **All Formats…** modal lets advanced users inspect ID, container, resolution, stream kind, FPS, and size, then click **Use**.
  - Powered by: `StreamFetch/src/web/index.html` (`formatsModal`), `StreamFetch/src/ui/dialogs.py` (`FormatsDialog`).
- **DRM detection warning**
  - Technical: Sets `VideoInfo.drm_detected = True` if `target.get("drm")` or any format has `has_drm`; disables the Download button in both UIs and blocks circumvention.
  - User experience: Displays a clear warning that copy-protected content cannot be downloaded.
  - Powered by: `StreamFetch/src/core/ytdlp_engine.py`, `StreamFetch/src/core/errors.py`.

### Playlist support

- **Automatic playlist detection and fast flat listing** (⭐ 🆕)
  - Technical: `detect_playlist_url()` routes `/playlist`, `/sets/`, and `/playlists` directly to `fetch_playlist_info()`, which runs `yt-dlp --flat-playlist --dump-single-json`. For single video URLs carrying a non-radio `&list=` parameter (skipping `RD*`, `UL*`, `WL`, `LL`), returns `playlist_url` so the UI offers a **Load Whole Playlist** button.
  - User experience: Playlist links load titles and durations in a checklist without waiting for per-video format probes; deleted/private entries are marked unavailable and disabled.
  - Powered by: `StreamFetch/src/core/ytdlp_engine.py` (`detect_playlist_url`, `parse_playlist_info`, `fetch_playlist_info`), `StreamFetch/src/web/server.py`, `StreamFetch/src/web/index.html`.
- **Batch selection, title filter, and playlist subfolder creation** (🆕)
  - Technical: `POST /api/download-batch` filters valid URLs, creates a Windows-safe subfolder via `sanitize_folder_name()` (stripping invalid characters and guarding reserved device names like `CON`/`NUL`), skips duplicates when `warn_duplicates` is enabled, and enqueues items through `QueueManager.enqueue()`.
  - User experience: Select All / Select None, live title filter, quality pill selector, optional subfolder checkbox, and a summary reporting added vs duplicate-skipped counts.
  - Powered by: `StreamFetch/src/web/server.py` (`api_download_batch`), `StreamFetch/src/web/index.html`.

### Queue and download management

- **Concurrent download queue with live progress** (⭐)
  - Technical: `QueueManager` schedules oldest-queued jobs first up to `config.max_concurrent` (default `1`, range `1–3`). `run_download_process()` parses `STREAMFETCH_PROGRESS|`, `STREAMFETCH_POST|`, and `STREAMFETCH_FILE|` lines from combined stdout/stderr, throttling desktop callback emits to 120 ms intervals.
  - User experience: Progress bar, percentage, speed, ETA, downloaded/total bytes, and plain-English stage messages.
  - Powered by: `StreamFetch/src/core/queue_manager.py`, `StreamFetch/src/core/ytdlp_engine.py`.
- **Pause, resume, cancel, retry, and remove** (⭐)
  - Technical: Uses `--continue` to retain `.part` files. `pause_job()` and `cancel_job()` set `_cancel_intent` and call `terminate_process_tree()`, which runs `taskkill /PID <pid> /T /F` on Windows (or `os.killpg` on POSIX) so FFmpeg child processes never linger.
  - User experience: Pause/Resume continues partial downloads; Retry re-queues failed or cancelled items; **Clear Done** removes completed and cancelled entries.
  - Powered by: `StreamFetch/src/core/queue_manager.py`, `StreamFetch/src/core/ytdlp_engine.py`.
- **Duplicate download protection**
  - Technical: `QueueManager.find_duplicate()` compares a 5-tuple `dedupe_key` `(normalized_url, mode, height_or_best, container, exact_format_id)` against active/paused/completed in-memory jobs and disk-existing entries in `history.json`.
  - User experience: Warns before re-downloading in single-video mode (HTTP `409` confirmation prompt) and automatically skips duplicates in playlist batch mode.
  - Powered by: `StreamFetch/src/core/queue_manager.py`, `StreamFetch/src/core/models.py`.
- **Plain-English error translation**
  - Technical: `friendly_error_message()` maps 20+ error signatures (DRM, private, members-only, age-restricted, deleted, geo-restricted, copyright, missing FFmpeg, disk full, permission denied, HTTP 403/404/429, timeouts, SSL failures, DNS/network errors, premieres, format unavailable, bot checks) to concise text, falling back to the final `ERROR:` line capped at 220 characters.
  - User experience: Actionable error messages instead of raw Python tracebacks.
  - Powered by: `StreamFetch/src/core/errors.py`.

### File management and system integration

- **Persistent folder selection and free-space indicator**
  - Technical: Stores `download_dir` in `%APPDATA%\StreamFetch\config.json` (with fallback to `StreamFetch/.streamfetch_data/` if `%APPDATA%` is inaccessible); checks writability with a `.streamfetch_write_test` probe; computes drive free space via `shutil.disk_usage()` and flags `< 2 GB` as low space.
  - User experience: Native Windows folder picker dialog (including secondary HDD drives), remembered folder, and color-coded free-space readout.
  - Powered by: `StreamFetch/src/core/config.py`, `StreamFetch/src/web/server.py` (`_pick_native_folder`).
- **Safe Windows filenames and Explorer integration**
  - Technical: Uses `--windows-filenames`, optional `--restrict-filenames`, and `%(title).120B [%(id)s-...].%(ext)s` output templates to avoid `MAX_PATH` errors and collisions. Opens finished files via `os.startfile()` and highlights files in Explorer using `explorer /select,<path>`.
  - User experience: One-click **Play / Open** and **Show Folder** buttons on completed downloads.
  - Powered by: `StreamFetch/src/core/ytdlp_engine.py`, `StreamFetch/src/core/config.py`.

### Setup, UI, and desktop packaging

- **Dependency detection and user-approved official updates** (⭐)
  - Technical: `detect_ytdlp()` searches local `tools/`/`bin/`/app dir, `PATH`, WinGet packages, then Python module (`-m yt_dlp` or frozen `--ytdlp-worker`). `detect_ffmpeg()` searches local dirs, `PATH`, and WinGet `*FFmpeg*` packages. Update endpoints return `needs_confirmation: True` unless `confirmed: True` is explicitly sent.
  - User experience: Shows version/path for `yt-dlp` and FFmpeg inside Settings (and a warning banner if either is missing); prompts with the exact official `winget`, `pip`, or `yt-dlp -U` command before running anything.
  - Powered by: `StreamFetch/src/core/dependencies.py`, `StreamFetch/src/web/server.py`, `StreamFetch/src/ui/dialogs.py`.
- **Dark and light themes**
  - Technical: Persists `theme` (`"dark"` or `"light"`) in `config.json`; web UI toggles `html[data-theme]`, desktop UI swaps `Palette` dataclasses and calls `ctk.set_appearance_mode()`.
  - User experience: Instant theme toggle persisted across restarts.
  - Powered by: `StreamFetch/src/web/index.html`, `StreamFetch/src/ui/theme.py`, `StreamFetch/src/ui/app.py`.
- **Auto-fetch on paste and single-instance web launch**
  - Technical: `launch_web_app()` probes `http://127.0.0.1:8765/api/health` before binding; if already active, it opens a browser tab to the existing server instead of spawning a duplicate. If port `8765` is occupied by another app, it falls back across `8766–8768` or OS port `0`.
  - User experience: Clicking `Open StreamFetch.bat` again reopens the UI without port errors; pasting a URL immediately fetches details when enabled.
  - Powered by: `StreamFetch/src/web/server.py`, `StreamFetch/src/web/index.html`.
- **Frozen PyInstaller desktop mode with `--ytdlp-worker`**
  - Technical: `main.py` intercepts `--ytdlp-worker` argv and delegates directly to `yt_dlp.main(argv)` so the packaged GUI `.exe` still runs downloads in a killable child process.
  - User experience: Standalone Windows desktop executable (`dist/StreamFetch/StreamFetch.exe` / `dist_v2/StreamFetch/StreamFetch.exe`) works without Python installed.
  - Powered by: `StreamFetch/main.py`, `StreamFetch/build_exe.bat`, `StreamFetch/StreamFetch.spec`.

## Architecture and project structure

### 7a. High-level architecture

StreamFetch follows a layered architecture where `src/core/` owns every domain rule (URL validation, metadata/playlist parsing, command construction, subprocess lifecycle, queue scheduling, config persistence, and dependency discovery). Two independent frontends consume `src/core/`: the primary **web frontend** (`src/web/server.py` + `src/web/index.html`) served locally over FastAPI/Uvicorn, and an optional **CustomTkinter desktop frontend** (`src/ui/`). Every `yt-dlp` metadata request and download runs in a separate subprocess with hidden console windows on Windows (`CREATE_NO_WINDOW`).

### 7b. File and folder tree

```text
yt download/
├── Open StreamFetch.bat                  # Root one-click launcher (starts web app via .venv or system python)
└── StreamFetch/
    ├── .venv/                            # Local Python 3.11 virtual environment (generated)
    ├── .pytest_cache/                    # pytest cache (generated)
    ├── assets/                           # Reserved empty directory for future icons/assets
    ├── build/                            # PyInstaller intermediate build artifacts (generated)
    ├── dist/                             # Initial PyInstaller desktop EXE bundle (generated)
    ├── dist_v2/                          # Simplified desktop EXE bundle (generated while dist/ was locked)
    ├── build_exe.bat                     # Builds standalone Windows EXE from main.py
    ├── main.py                           # Desktop GUI entry point + frozen --ytdlp-worker hook
    ├── web_main.py                       # Local web app entry point
    ├── Run StreamFetch.bat               # In-folder launcher for web_main.py
    ├── README.md                         # Project documentation
    ├── requirements.txt                  # Runtime Python dependencies
    ├── requirements-dev.txt              # Adds pyinstaller and pytest for dev/packaging
    ├── StreamFetch.spec                  # Auto-generated PyInstaller build specification
    ├── src/
    │   ├── __init__.py                   # App name ("StreamFetch") and version ("1.0.0")
    │   ├── core/
    │   │   ├── __init__.py
    │   │   ├── config.py                 # Persistent JSON config/history, disk space, Explorer helpers
    │   │   ├── dependencies.py           # yt-dlp/FFmpeg discovery and safe official update command builder
    │   │   ├── errors.py                 # Plain-English error message translator
    │   │   ├── models.py                 # Dataclasses, enums, byte/ETA formatters
    │   │   ├── queue_manager.py          # Thread-safe queue, worker pool, pause/resume/cancel, dedupe
    │   │   └── ytdlp_engine.py        🌟 # URL validation, size estimates, playlists, yt-dlp CLI runner
    │   ├── ui/
    │   │   ├── __init__.py
    │   │   ├── app.py                    # Alternative CustomTkinter 3-step desktop window
    │   │   ├── dialogs.py                # Formats, Dependencies Setup, and Settings modals
    │   │   ├── job_card.py               # Queue item widget for desktop UI
    │   │   └── theme.py                  # Dark/light Palette tokens and font constant
    │   └── web/
    │       ├── __init__.py
    │       ├── index.html                # Self-contained single-page web UI (HTML/CSS/JS, zero CDN)
    │       └── server.py                 # Local-only FastAPI backend and browser auto-launcher
    └── tests/
        └── test_core.py                  # 10 unit tests covering core backend logic
```

### 7c. Folder and file explanations

- `📄 Open StreamFetch.bat` — Top-level launcher; changes directory to `StreamFetch/` and invokes `.venv\Scripts\python.exe web_main.py` (falling back to global `python`).
- `📄 StreamFetch/web_main.py` — Calls `launch_web_app(open_browser=True)` to start the local web server and open the browser.
- `📄 StreamFetch/main.py` — Entry point for the CustomTkinter desktop app; also intercepts `--ytdlp-worker` when frozen with PyInstaller.
- `📄 StreamFetch/Run StreamFetch.bat` — Equivalent launcher placed inside `StreamFetch/` so users inside that folder can start the web app directly.
- `📄 StreamFetch/build_exe.bat` & `StreamFetch/StreamFetch.spec` — PyInstaller packaging script and spec file collecting `customtkinter`, `yt_dlp` submodules, and `PIL._tkinter_finder`.
- `📁 StreamFetch/src/core/` — Pure backend modules shared by both UIs; contains zero Tkinter/FastAPI imports.
- `📁 StreamFetch/src/web/` — Primary browser-based interface (FastAPI API + single-file HTML/CSS/JS frontend).
- `📁 StreamFetch/src/ui/` — Optional native Windows desktop interface built with CustomTkinter.
- `📁 StreamFetch/tests/` — `pytest` suite covering validation, resolution/size logic, playlists, command building, progress parsing, errors, config persistence, deduplication, and dependency detection.
- `📁 StreamFetch/assets/` — Currently empty directory created during initial scaffolding.

### 7d. Deep-dive on the most important files

1. **`StreamFetch/src/core/ytdlp_engine.py`** 🌟 — Solves safe, deterministic integration with the `yt-dlp` binary/module. Key exports: `validate_url()`, `build_resolution_choices()`, `detect_playlist_url()`, `sanitize_folder_name()`, `parse_video_info()`, `parse_playlist_info()`, `fetch_video_info()`, `fetch_playlist_info()`, `build_download_command()`, `parse_progress_line()`, `terminate_process_tree()`, `run_download_process()`. Connects to `models.py`, `config.py`, `dependencies.py`, and `errors.py`, and is invoked by both `QueueManager` and the two UI frontends.
2. **`StreamFetch/src/core/queue_manager.py`** — Coordinates multi-item downloads without blocking UI threads or thrashing an HDD. Key class: `QueueManager` with `enqueue()`, `pause_job()`, `cancel_job()`, `resume_or_retry_job()`, `remove_job()`, `clear_finished()`, `find_duplicate()`, `refresh_dependencies()`, and `shutdown()`. Reads `ConfigManager`, launches `ytdlp_engine.run_download_process()` on daemon threads guarded by `threading.RLock`, and persists completed items to `history.json`.
3. **`StreamFetch/src/web/server.py`** — Exposes `src/core/` over a loopback-only FastAPI app. Key exports: `create_app()`, `launch_web_app()`, Pydantic models (`FetchRequest`, `DownloadRequest`, `BatchDownloadRequest`, `BatchItem`, `FolderRequest`, `OpenRequest`, `SettingsRequest`, `DepActionRequest`), and `_pick_native_folder()`. Serves `index.html` at `/` and manages single-instance port checks on `8765`.
4. **`StreamFetch/src/web/index.html`** — Complete single-page frontend with inline CSS and JavaScript. Handles theme toggling, clipboard auto-load, single-video preset buttons with estimated sizes, playlist checklist/filtering/batch enqueueing, live polling of `/api/jobs`, and modals for format inspection, settings, and confirmed dependency updates.
5. **`StreamFetch/src/core/dependencies.py`** — Eliminates manual PATH setup by discovering `yt-dlp` (local, `PATH`, WinGet, Python module, frozen worker) and FFmpeg (local, `PATH`, WinGet). Key exports: `detect_ytdlp()`, `detect_ffmpeg()`, `get_ytdlp_update_command()`, `get_ffmpeg_install_or_update_command()`, `run_command_with_output()`, and `subprocess_creationflags()`.
6. **`StreamFetch/src/core/config.py`** — Manages persistent user preferences (`AppConfig` dataclass) and history storage under `%APPDATA%\StreamFetch\` with automatic fallback to `.streamfetch_data/`. Also provides `get_disk_space_info()`, `get_available_drives()`, `open_folder_or_select_file()`, and `ensure_writable_dir()`.
7. **`StreamFetch/src/core/models.py`** — Central contract shared across every layer. Defines `JobStatus`, `DownloadMode`, `FormatOption`, `ResolutionChoice`, `PlaylistEntry`, `PlaylistInfo`, `VideoInfo`, `DownloadJob` (including `dedupe_key` and `to_history_dict()`), `DependencyStatus`, `format_bytes()`, and `format_eta()`.

## State management and data flow

- **Backend authoritative state (`QueueManager` + `ConfigManager`):** `QueueManager` holds `_jobs: dict[str, DownloadJob]`, `_order: list[str]` (newest-first for UI display), `_processes: dict[str, subprocess.Popen]`, `_cancel_intent: dict[str, JobStatus]`, `_active_workers: set[str]`, and `_history: list[dict]`, all synchronized with `threading.RLock`. `ConfigManager` keeps `config: AppConfig` in memory and writes changes to `config.json` (plus up to 200 completed entries in `history.json`).
- **Web frontend state (`src/web/index.html`):** Module-level JS variables hold `appState`, `currentVideo`, `currentPlaylist`, `playlistSelected` (`Set`), `playlistPreset`, `playlistHintUrl`, `presets`, `activePresetKey`, `exactFormat`, `fetching`, `lastFetchedUrl`, and `jobsById`. Initial load calls `GET /api/state`; live progress stays in sync via `setInterval(pollJobs, 500)` calling `GET /api/jobs`.
- **Desktop frontend state (`src/ui/app.py`):** Background threads push tuple events (`("fetch_ok", ...)`, `("fetch_err", ...)`, `("thumb_ok", ...)`, `("job", event, job)`) onto `self._ui_queue` (`queue.Queue`), which `_drain_ui_queue()` reads every `60 ms` via Tkinter `after()` to update widgets safely on the main thread.

### Step-by-step trace: pasting a link and downloading a video (web UI)

1. User clicks **Paste & Load** (or presses `Ctrl+V`) in `src/web/index.html`; `navigator.clipboard.readText()` populates `#urlInput` and calls `fetchVideo()`.
2. `fetchVideo()` sends `POST /api/fetch` with `{ url, force_playlist: false }` to `src/web/server.py` (`api_fetch`).
3. `api_fetch()` calls `validate_url()` and `detect_playlist_url()` from `src/core/ytdlp_engine.py`. For a video URL, it invokes `fetch_video_info()`, which runs `yt-dlp --dump-single-json --no-playlist --no-warnings --skip-download -- <url>`.
4. `parse_video_info()` filters storyboards, detects DRM, builds `FormatOption` items, and calls `build_resolution_choices(formats, dur_int)` to compute native resolution tiers and estimated byte sizes (adding best audio size when streams are separate).
5. `api_fetch()` returns the JSON payload; `showVideoPreview()` renders thumbnail, title, duration, preset buttons (`buildPresets()`) with `~MB`/`~GB` labels, and the optional **Load Whole Playlist** bar if `playlist_url` is present.
6. User selects a preset (e.g., `1080p HD`) and clicks **Download Now**, invoking `startDownload()` → `POST /api/download`.
7. `api_download()` validates the URL, verifies write permissions via `ensure_writable_dir()`, constructs a `DownloadJob`, checks `queue_manager.find_duplicate()` (returning HTTP `409` if found unless `force: true`), and calls `queue_manager.enqueue(job)`.
8. `QueueManager._schedule()` spawns a daemon thread running `_run_job()`, which builds the argv list via `build_download_command()` (including `--continue`, `--windows-filenames`, `--progress-template`, `--merge-output-format`, and `--remux-video` for MP4/MKV) and streams output through `run_download_process()`.
9. Every `STREAMFETCH_PROGRESS|`, `STREAMFETCH_POST|`, and `STREAMFETCH_FILE|` line updates the `DownloadJob` under `_lock`. The browser's 500 ms `pollJobs()` loop receives the updated job from `GET /api/jobs` and re-renders `#queueList` via `renderJobs()`.
10. When `yt-dlp` exits with code `0`, `_run_job()` sets `status = JobStatus.COMPLETED`, records the entry to `history.json` via `_record_history()`, and the UI displays **Play / Open** and **Show Folder** buttons wired to `POST /api/open`.

## API reference

All endpoints are served by FastAPI (`StreamFetch/src/web/server.py`) on `http://127.0.0.1:8765` (with fallback to `8766–8768` or OS-assigned port if `8765` is busy). No WebSockets or Server-Sent Events exist; the web UI polls `GET /api/jobs` every 500 ms.

| Method   | Endpoint                    | Description                                          | Request body                                                                                                                                      | Response                                                                                              |
| :------- | :-------------------------- | :--------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------ | :---------------------------------------------------------------------------------------------------- |
| `GET`    | `/`                         | Serve single-page web UI (`src/web/index.html`)      | None                                                                                                                                              | `text/html` (`200`) or `500` if missing                                                               |
| `GET`    | `/api/health`               | Single-instance liveness probe                       | None                                                                                                                                              | `{ ok: true, app: "StreamFetch" }`                                                                    |
| `GET`    | `/api/state`                | Initial config, folder, disk space, deps, and jobs   | None                                                                                                                                              | `{ config, folder, space_text, low_space, drives, dependencies: { ytdlp, ffmpeg }, jobs }`            |
| `POST`   | `/api/fetch`                | Fetch single-video or playlist metadata              | `{ url, force_playlist? }`                                                                                                                        | `{ type: "video", ...resolution_choices, formats }` or `{ type: "playlist", count, entries }`; `400`  |
| `POST`   | `/api/download`             | Enqueue a single video or audio download             | `{ url, title, mode, height?, quality_label, container, exact_format_id?, audio_quality?, thumbnail_url?, video_id?, force? }`                    | `200 { ok: true, job }`, `409 { duplicate: true, message }`, or `400`                                 |
| `POST`   | `/api/download-batch`       | Enqueue multiple selected playlist entries           | `{ playlist_title, use_subfolder, mode, height?, quality_label, container, items: [{ url, title, video_id?, thumbnail_url? }] }`                  | `{ ok: true, added, skipped, output_dir }` or `400`                                                   |
| `GET`    | `/api/jobs`                 | Poll active queue and current drive free space       | None                                                                                                                                              | `{ jobs: [...], space_text, low_space }`                                                              |
| `POST`   | `/api/jobs/{job_id}/pause`  | Pause a queued or active job (keeps `.part` file)    | None                                                                                                                                              | `{ ok: true }`                                                                                        |
| `POST`   | `/api/jobs/{job_id}/resume` | Resume a paused job or retry a failed/cancelled job  | None                                                                                                                                              | `{ ok: true }`                                                                                        |
| `POST`   | `/api/jobs/{job_id}/cancel` | Cancel a job and terminate its process tree          | None                                                                                                                                              | `{ ok: true }`                                                                                        |
| `DELETE` | `/api/jobs/{job_id}`        | Cancel (if running) and remove job from queue        | None                                                                                                                                              | `{ ok: true }`                                                                                        |
| `POST`   | `/api/jobs/clear-done`      | Remove all `Completed` and `Cancelled` jobs          | None                                                                                                                                              | `{ ok: true }`                                                                                        |
| `POST`   | `/api/folder/pick`          | Open native Windows folder picker and save selection | None                                                                                                                                              | `{ cancelled, folder, space_text?, low_space? }` or `400`                                             |
| `POST`   | `/api/folder/set`           | Set download folder directly without dialog          | `{ folder }`                                                                                                                                      | `{ folder, space_text, low_space }` or `400`                                                          |
| `POST`   | `/api/open`                 | Play finished file or open/select in Explorer        | `{ folder?, filepath?, play? }`                                                                                                                   | `{ ok: true \| false }` or `500`                                                                      |
| `POST`   | `/api/settings`             | Update persisted preferences in `config.json`        | `{ theme?, max_concurrent?, prefer_mp4_compatible?, embed_metadata?, embed_thumbnail?, warn_duplicates?, auto_fetch_on_paste?, restrict_filenames? }` | `{ ok: true, config }`                                                                            |
| `POST`   | `/api/dependencies/refresh` | Re-detect installed `yt-dlp` and FFmpeg              | None                                                                                                                                              | `{ ytdlp: {...}, ffmpeg: {...} }`                                                                     |
| `POST`   | `/api/dependencies/action`  | Preview or run approved official install/update cmd  | `{ target: "ytdlp" \| "ffmpeg", confirmed }`                                                                                                      | `{ ok, needs_confirmation?, requires_manual?, description?, command?, output? }`                      |

## Browser APIs and technical highlights

### 10a. Native browser APIs

| API                           | File                 | How used here                                                            | Why chosen                                                                 |
| :---------------------------- | :------------------- | :----------------------------------------------------------------------- | :------------------------------------------------------------------------- |
| `navigator.clipboard.readText`| `src/web/index.html` | **Paste & Load** button reads the copied URL and triggers `fetchVideo()` | Lets users load a link in one click without clicking inside the text input |
| `fetch()`                     | `src/web/index.html` | Communicates with all `/api/*` endpoints and handles HTTP `409` dupes    | Standard zero-dependency async HTTP client with clean JSON/status handling |
| `window.setInterval`          | `src/web/index.html` | Calls `pollJobs()` every `500 ms`                                        | Keeps download bars, ETA, and free space updated with minimal server code  |
| `window.setTimeout`           | `src/web/index.html` | Waits `60 ms` after `paste` event before reading `#urlInput.value`       | Browser fires `paste` before inserting text into the input element         |
| `window.confirm` / `alert`    | `src/web/index.html` | Duplicate confirmation, official update approval, and error feedback     | Blocks destructive or privileged actions with zero extra modal markup      |
| `document.documentElement`    | `src/web/index.html` | Sets `data-theme="light" \| "dark"` on `<html>`                          | Switches all CSS custom properties atomically across cards and modals      |

### 10b. External libraries

- **`yt-dlp`** — Invoked as a subprocess from `StreamFetch/src/core/ytdlp_engine.py` (detected via `detect_ytdlp()`; key flags: `--dump-single-json`, `--flat-playlist`, `--progress-template`, `--merge-output-format`, `--remux-video`, `--continue`, `--windows-filenames`).

```python
cmd = [
    *ytdlp_status.command_prefix,
    "--flat-playlist",
    "--dump-single-json",
    "--no-warnings",
    "--skip-download",
    "--socket-timeout",
    "20",
]
cmd.extend(["--", result])
```

- **FastAPI + Uvicorn** — Initialized inside `create_app()` and launched by `launch_web_app()` in `StreamFetch/src/web/server.py` (key APIs: `FastAPI`, `HTTPException`, `HTMLResponse`, `JSONResponse`, `uvicorn.run`).

```python
app = FastAPI(title="StreamFetch", docs_url=None, redoc_url=None)
uvicorn.run(app, host="127.0.0.1", port=chosen_port, log_level="warning")
```

- **CustomTkinter + Pillow + `requests`** — Used in the optional desktop frontend (`StreamFetch/src/ui/app.py`) for rounded widgets, theme switching, and async thumbnail resizing.

```python
pil_img = Image.open(BytesIO(resp.content)).convert("RGB")
pil_img.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
```

### 10c. Performance optimizations

- **Default `max_concurrent = 1`** (`src/core/config.py`, `src/core/queue_manager.py`): Serializes downloads by default to avoid saturating dual-core CPUs (such as Intel i3-1115G4) and causing random-write thrashing on mechanical HDDs.
- **Flat playlist extraction** (`src/core/ytdlp_engine.py`): `--flat-playlist` fetches an entire playlist's titles, URLs, and durations in a single request instead of probing per-video format tables up front.
- **Container remuxing without re-encoding** (`src/core/ytdlp_engine.py`): Uses `--merge-output-format` and `--remux-video` (MP4/MKV) instead of transcoding, avoiding heavy CPU encoding loads while preserving source quality.
- **Throttled progress emissions** (`src/core/queue_manager.py`): Limits intermediate callback emissions to every `0.12 s` (always emitting on `finished`) so desktop UI rendering is not flooded by stdout lines.
- **Zero-build, zero-CDN web UI** (`src/web/index.html`): Single 48 KB HTML document loads immediately with no framework hydration or external asset requests.
- **Hidden subprocess windows** (`src/core/dependencies.py`): `subprocess.CREATE_NO_WINDOW` prevents Windows console window allocation/flashing during metadata fetches and downloads.

## Getting started

### Prerequisites

- **OS:** Windows 10/11 recommended (Linux/POSIX fallbacks exist for `xdg-open` and `os.killpg`, though launcher `.bat` scripts are Windows-only).
- **Python:** `3.10+` (`3.11.5` used in this environment).
- **FFmpeg:** Recommended on `PATH` or installed via WinGet (`Gyan.FFmpeg`) — verified version `9.0.2-full_build`. Required for merging 1080p+/4K adaptive streams and extracting MP3 audio.
- **Network access:** Needed only during `pip install` and when fetching/downloading URLs you supply.

### Installation

1. Clone or copy the project folder:

```powershell
git clone https://github.com/itsrajaniket/StreamFetch.git
cd StreamFetch
```

2. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

3. Install runtime dependencies (add `requirements-dev.txt` if you want `pytest` and PyInstaller):

```powershell
python -m pip install -r requirements.txt
# Optional dev & packaging tools:
python -m pip install -r requirements-dev.txt
```

4. *(Optional)* Install FFmpeg from an official source if not already installed:

```powershell
winget install --id Gyan.FFmpeg -e
```

### Environment variables

StreamFetch does not require any `.env` file or API keys. It only reads standard Windows system variables:

| Variable       | Required | Description                                                                                    | Example (placeholder only)        |
| :------------- | :------- | :--------------------------------------------------------------------------------------------- | :-------------------------------- |
| `APPDATA`      | No       | Base directory for `StreamFetch\config.json` and `history.json` (fallback: `.streamfetch_data\`) | `C:\Users\<user>\AppData\Roaming` |
| `LOCALAPPDATA` | No       | Scanned under `Microsoft\WinGet\Packages\` to locate WinGet `yt-dlp`/FFmpeg                    | `C:\Users\<user>\AppData\Local`   |

### Running the application

- **Development / local web app (recommended):**

```powershell
# From the StreamFetch/ folder
.\.venv\Scripts\python.exe web_main.py
```

Or double-click `Open StreamFetch.bat` in the parent folder (`yt download/`).

- **Optional desktop GUI (from source):**

```powershell
.\.venv\Scripts\python.exe main.py
```

- **Production Windows executable build (desktop UI):**

```powershell
.\build_exe.bat
```

Output lands in `StreamFetch\dist\StreamFetch\StreamFetch.exe`.

### Verify it works

1. Launch `Open StreamFetch.bat` (or `python web_main.py`); the console prints `StreamFetch is running at http://127.0.0.1:8765` and your browser opens automatically.
2. Open **Settings** and confirm both **yt-dlp** and **FFmpeg** display green `Installed` badges (otherwise click **Install** or run the shown official `winget` command).
3. Run the unit test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Expected output: `10 passed`.

## Scripts reference

There is no `package.json`; all scripts live as batch files and Python entry points.

| Script                            | Command                                      | What it does                                                                  |
| :-------------------------------- | :------------------------------------------- | :---------------------------------------------------------------------------- |
| `Open StreamFetch.bat`            | Double-click or `.\Open StreamFetch.bat`     | Enters `StreamFetch/` and starts `web_main.py` using `.venv` or global Python |
| `StreamFetch/Run StreamFetch.bat` | Double-click or `.\Run StreamFetch.bat`      | Starts `web_main.py` from inside `StreamFetch/`                               |
| `StreamFetch/web_main.py`         | `.\.venv\Scripts\python.exe web_main.py`     | Launches local FastAPI/Uvicorn web app and opens `http://127.0.0.1:8765`      |
| `StreamFetch/main.py`             | `.\.venv\Scripts\python.exe main.py`         | Launches the alternative CustomTkinter desktop UI                             |
| `StreamFetch/main.py` (worker)    | `StreamFetch.exe --ytdlp-worker <args>`      | Runs `yt_dlp.main(argv)` inside a frozen PyInstaller child process            |
| `StreamFetch/build_exe.bat`       | `.\build_exe.bat`                            | Creates `.venv` if missing and runs PyInstaller to produce `StreamFetch.exe`  |
| Unit tests                        | `.\.venv\Scripts\python.exe -m pytest -v`    | Runs all 10 tests in `tests/test_core.py`                                     |

## Configuration and customization

1. **Change default server port** — `StreamFetch/src/web/server.py`:

```python
# Before
DEFAULT_PORT = 8765

# After
DEFAULT_PORT = 9000
```

2. **Adjust default download folder fallback** — `StreamFetch/src/core/config.py`:

```python
# Before
def get_default_download_dir() -> str:
    videos = Path.home() / "Videos" / "StreamFetch"

# After
def get_default_download_dir() -> str:
    videos = Path("D:/Videos/StreamFetch")
```

3. **Change default concurrency limit or container** — `StreamFetch/src/core/config.py`:

```python
# Before
default_container: str = "mp4"
max_concurrent: int = 1

# After
default_container: str = "mkv"
max_concurrent: int = 2
```

4. **Change web queue polling interval** — `StreamFetch/src/web/index.html`:

```javascript
// Before
setInterval(pollJobs, 500);

// After
setInterval(pollJobs, 1000);
```

5. **Customize low-disk-space threshold (default 2 GB)** — `StreamFetch/src/core/config.py`:

```python
# Before
low = usage.free < 2 * 1024 * 1024 * 1024  # < 2 GB

# After
low = usage.free < 10 * 1024 * 1024 * 1024  # < 10 GB
```

## Known limitations and troubleshooting

### Known limitations

- **In-memory active queue:** `history.json` records completed downloads, but queued, paused, or failed jobs are not restored after restarting the server/app.
- **No dedicated History tab in the UI yet:** `history.json` is currently used only for duplicate detection.
- **No subtitles, trimming, or sponsor-skip controls:** Those `yt-dlp` features are not exposed in the UI.
- **Desktop UI lacks playlist picker and size badges:** Full playlist support and estimated file sizes are implemented in the web UI (`src/web/`), not yet backported to `src/ui/app.py`.
- **Console window remains open for the web app:** `Open StreamFetch.bat` keeps a small `cmd.exe` window open to host Uvicorn; closing it stops downloads.
- **4K MP4 audio compatibility:** Some sites serve Opus audio at 4K; when merged into MP4, Windows Media Player may play video silently even though VLC plays the audio normally.
- **Frozen `.exe` updates:** `dist/` and `dist_v2/` contain bundled copies of `yt_dlp`; updating `yt-dlp` in that mode recommends installing standalone `yt-dlp` via WinGet.
- **Web app uses browser `confirm()`/`alert()` dialogs** and has no authentication (by design, because it binds strictly to `127.0.0.1`).

### Troubleshooting

| Error / symptom                                   | Likely cause                                                      | Fix                                                                                             |
| :------------------------------------------------ | :---------------------------------------------------------------- | :---------------------------------------------------------------------------------------------- |
| `yt-dlp is missing` or `FFmpeg is missing` banner | Tool not installed in `.venv`, `PATH`, or WinGet packages         | Open **Settings → Helper Tools** and approve the official `pip`/`winget` command, then re-check |
| Downloaded 4K/1080p MP4 has no sound in WMP       | Source used Opus audio inside MP4 container                       | Play the file in VLC, or pick **MKV** under **More options ▸**                                  |
| `Access was forbidden (HTTP 403)`                 | Site changed player signature or rate-limited an older `yt-dlp`   | Run **Update yt-dlp** in **Settings** (`pip install -U yt-dlp[default]` or `yt-dlp -U`)         |
| `WinError 5: Access is denied` rebuilding `.exe`  | A previous `StreamFetch.exe` instance is still running and locked | Close StreamFetch from Windows Task Manager, then re-run `build_exe.bat`                        |
| `Secure connection (SSL/HTTPS) check failed`      | Incorrect Windows clock, corporate proxy, or missing root CA cert | Verify system date/time and proxy/VPN settings, then retry                                      |

## Security and privacy

- **Data handled:** Pasted video/playlist URLs, fetched public metadata (title, thumbnail, uploader, format list), download history (URL, output path, format, timestamps), and user preferences. No accounts, cookies, passwords, or payment details are collected or stored by StreamFetch.
- **Where data is stored:** `%APPDATA%\StreamFetch\config.json` and `%APPDATA%\StreamFetch\history.json` (falling back to `StreamFetch\.streamfetch_data\` if `%APPDATA%` is not accessible). Downloaded media stays in the folder you select.
- **What is never sent anywhere:** StreamFetch has no analytics, telemetry, ads, or third-party backend APIs. It binds strictly to `127.0.0.1` and contacts only the URLs you paste (via `yt-dlp`) and the video thumbnail URLs for preview rendering.
- **Subprocess and HTML safety:** `validate_url()` blocks non-HTTP(S) schemes, whitespace, and leading `-` characters; every `yt-dlp` command passes `--` before the URL; `escapeHtml()` sanitizes remote strings in `src/web/index.html`; dependency updates require explicit confirmation (`confirmed: true`).
- **DRM, rate limits, and ToS:** StreamFetch detects and refuses DRM-protected formats and does not bypass paywalls, private videos, memberships, or copy protections. Only download content you are authorized to save, and respect source websites' terms of service and rate limits (HTTP `429`).

## Roadmap

- [x] Core `yt-dlp` subprocess engine with URL validation, progress parsing, and process-tree termination
- [x] Native-only resolution picker (up to 4K/8K when available) and FFmpeg MP4/MKV/WebM/MP3/M4A output
- [x] FastAPI local web interface (`127.0.0.1:8765`) with dark/light themes and one-click launcher
- [x] Estimated file sizes on quality preset buttons and resolution dropdown options
- [x] Full playlist support with `--flat-playlist`, title filtering, duplicate skipping, and safe subfolders
- [x] Dependency detection and user-approved official update commands (`yt-dlp` and FFmpeg)
- [ ] Backport estimated file sizes and playlist picker to the CustomTkinter desktop UI (`src/ui/`)
- [ ] Add a searchable History tab in the web UI reading from `history.json`
- [ ] Add optional subtitle download and embedding toggle (`--write-subs` / `--embed-subs`)
- [ ] Add clip trimming controls (start/end timestamps via `yt-dlp --download-sections`)
- [ ] Force or offer automatic AAC audio fallback for MP4 outputs to maximize Windows Media Player compatibility
- [ ] Replace `cmd.exe` launcher console with a background tray/headless launcher and in-page Quit button
- [ ] Remove stale PyInstaller `dist/` / `dist_v2/` folders or consolidate into one documented build output

## Contributing

Contributions focused on download reliability, accessibility, Windows usability, and unit test coverage for `src/core/` are welcome.

1. Fork the repository (`https://github.com/itsrajaniket/StreamFetch`).
2. Create a branch named `feature/<short-name>` or `fix/<short-name>`.
3. Make your changes and run `python -m pytest -v` inside `StreamFetch/`.
4. Commit your changes with a clear message describing the behavior change.
5. Push your branch and open a pull request explaining what changed and how it was tested.

## License

`<!-- TODO: add a LICENSE file and confirm the license type and year (e.g., MIT, Unlicense) -->`

No `LICENSE` file is currently present in the repository. Until a license is added, all rights remain with the repository author; upstream dependencies (`yt-dlp`, FFmpeg, FastAPI, Uvicorn, CustomTkinter, Pillow, Requests, PyInstaller, pytest) remain under their own respective licenses.
