"""Fast, local-only FastAPI web server for StreamFetch.

Bound strictly to 127.0.0.1 so only this computer can access it.
Reuses all tested logic from src.core.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Optional
import os
import socket
import subprocess
import sys
import threading
import urllib.request
import webbrowser

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
import uvicorn

from ..core.config import (
    ConfigManager,
    ensure_writable_dir,
    get_available_drives,
    get_disk_space_info,
    open_folder_or_select_file,
)
from ..core.dependencies import (
    detect_ffmpeg,
    detect_ytdlp,
    get_ffmpeg_install_or_update_command,
    get_ytdlp_update_command,
    run_command_with_output,
)
from ..core.models import DownloadJob, DownloadMode, JobStatus
from ..core.queue_manager import QueueManager
from ..core.ytdlp_engine import (
    detect_playlist_url,
    fetch_playlist_info,
    fetch_video_info,
    sanitize_folder_name,
    validate_url,
)


WEB_DIR = Path(__file__).resolve().parent
INDEX_HTML = WEB_DIR / "index.html"
DEFAULT_PORT = 8765


class FetchRequest(BaseModel):
    url: str
    force_playlist: bool = False


class BatchItem(BaseModel):
    url: str
    title: str
    video_id: str = ""
    thumbnail_url: Optional[str] = None


class BatchDownloadRequest(BaseModel):
    playlist_title: str = "Playlist"
    use_subfolder: bool = True
    mode: str = "video"
    height: Optional[int] = None
    quality_label: str = "Best Available"
    container: str = "mp4"
    items: list[BatchItem]


class DownloadRequest(BaseModel):
    url: str
    title: str
    mode: str = "video"  # "video" or "audio"
    height: Optional[int] = None
    quality_label: str = "Best Available"
    container: str = "mp4"
    exact_format_id: Optional[str] = None
    audio_quality: str = "0"
    thumbnail_url: Optional[str] = None
    video_id: str = ""
    force: bool = False


class FolderRequest(BaseModel):
    folder: str


class OpenRequest(BaseModel):
    folder: str = ""
    filepath: str = ""
    play: bool = False


class SettingsRequest(BaseModel):
    theme: Optional[str] = None
    max_concurrent: Optional[int] = None
    prefer_mp4_compatible: Optional[bool] = None
    embed_metadata: Optional[bool] = None
    embed_thumbnail: Optional[bool] = None
    warn_duplicates: Optional[bool] = None
    auto_fetch_on_paste: Optional[bool] = None
    restrict_filenames: Optional[bool] = None


class DepActionRequest(BaseModel):
    target: str  # "ytdlp" or "ffmpeg"
    confirmed: bool = False


def _serialize_job(job: DownloadJob) -> dict:
    return {
        "id": job.id,
        "url": job.url,
        "title": job.title,
        "output_dir": job.output_dir,
        "mode": job.mode.value,
        "height": job.height,
        "quality_label": job.quality_label,
        "container": job.container,
        "format_summary": job.format_summary,
        "status": job.status.value,
        "progress": round(job.progress, 1),
        "speed_text": job.speed_text,
        "eta_text": job.eta_text,
        "bytes_label": job.bytes_label,
        "stage_text": job.stage_text,
        "error_message": job.error_message,
        "output_filepath": job.output_filepath,
        "file_exists": bool(job.output_filepath and os.path.exists(job.output_filepath)),
    }


def _pick_native_folder(initial_dir: str) -> str:
    """Open native Windows folder picker dialog on the local machine."""
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
    except Exception:
        pass
    chosen = filedialog.askdirectory(
        initialdir=initial_dir if initial_dir and os.path.exists(initial_dir) else None,
        title="Choose where to save downloads",
    )
    root.destroy()
    return chosen or ""


def create_app() -> FastAPI:
    app = FastAPI(title="StreamFetch", docs_url=None, redoc_url=None)
    config_manager = ConfigManager()
    queue_manager = QueueManager(config_manager=config_manager, on_update=lambda _ev, _job: None)

    app.state.config_manager = config_manager
    app.state.queue_manager = queue_manager

    @app.get("/", response_class=HTMLResponse)
    def serve_index() -> HTMLResponse:
        if not INDEX_HTML.exists():
            raise HTTPException(status_code=500, detail="index.html not found")
        return HTMLResponse(INDEX_HTML.read_text(encoding="utf-8"))

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "app": "StreamFetch"}

    @app.get("/api/state")
    def get_state() -> dict:
        folder = config_manager.config.download_dir
        space_text, is_low = get_disk_space_info(folder)
        yt = queue_manager.ytdlp_status
        ff = queue_manager.ffmpeg_status
        return {
            "config": asdict(config_manager.config),
            "folder": folder,
            "space_text": space_text,
            "low_space": is_low,
            "drives": get_available_drives(),
            "dependencies": {
                "ytdlp": {
                    "installed": yt.installed,
                    "version": yt.version,
                    "path": yt.path,
                    "source": yt.source,
                    "notes": yt.notes,
                },
                "ffmpeg": {
                    "installed": ff.installed,
                    "version": ff.version,
                    "path": ff.path,
                    "source": ff.source,
                    "notes": ff.notes,
                },
            },
            "jobs": [_serialize_job(j) for j in queue_manager.get_jobs()],
        }

    @app.post("/api/fetch")
    def api_fetch(req: FetchRequest) -> dict:
        ok, result = validate_url(req.url)
        if not ok:
            raise HTTPException(status_code=400, detail=result)

        if not queue_manager.ytdlp_status.installed:
            queue_manager.refresh_dependencies()
        if not queue_manager.ytdlp_status.installed:
            raise HTTPException(status_code=400, detail="yt-dlp is missing. Open Tools & Setup to install it.")

        is_dedicated_playlist, _ = detect_playlist_url(result)
        if req.force_playlist or is_dedicated_playlist:
            try:
                pl = fetch_playlist_info(result, queue_manager.ytdlp_status, queue_manager.ffmpeg_status)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            return {
                "type": "playlist",
                "url": pl.url,
                "playlist_id": pl.playlist_id,
                "title": pl.title,
                "uploader": pl.uploader,
                "extractor": pl.extractor,
                "count": len(pl.entries),
                "entries": [
                    {
                        "index": e.index,
                        "video_id": e.video_id,
                        "title": e.title,
                        "url": e.url,
                        "duration": e.duration,
                        "duration_label": e.duration_label,
                        "uploader": e.uploader,
                        "thumbnail_url": e.thumbnail_url,
                        "unavailable": e.unavailable,
                    }
                    for e in pl.entries
                ],
            }

        try:
            info = fetch_video_info(result, queue_manager.ytdlp_status, queue_manager.ffmpeg_status)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        return {
            "type": "video",
            "url": info.url,
            "video_id": info.video_id,
            "title": info.title,
            "uploader": info.uploader,
            "duration": info.duration,
            "duration_label": info.duration_label,
            "thumbnail_url": info.thumbnail_url,
            "extractor": info.extractor,
            "max_height": info.max_height,
            "is_live": info.is_live,
            "is_playlist": info.is_playlist,
            "playlist_count": info.playlist_count,
            "playlist_url": info.playlist_url,
            "drm_detected": info.drm_detected,
            "estimated_audio_bytes": info.estimated_audio_bytes,
            "audio_size_label": info.audio_size_label,
            "resolution_choices": [
                {
                    "label": c.label,
                    "height": c.height,
                    "description": c.description,
                    "estimated_bytes": c.estimated_bytes,
                    "size_label": c.size_label,
                }
                for c in info.resolution_choices
            ],
            "formats": [
                {
                    "format_id": f.format_id,
                    "ext": f.ext,
                    "resolution": f.resolution,
                    "height": f.height,
                    "fps": int(f.fps) if f.fps else None,
                    "vcodec": f.vcodec,
                    "acodec": f.acodec,
                    "has_video": f.has_video,
                    "has_audio": f.has_audio,
                    "kind_label": f.kind_label,
                    "size_label": f.size_label,
                }
                for f in sorted(
                    info.formats,
                    key=lambda x: (1 if x.has_video else 0, x.height or 0, x.tbr or 0),
                    reverse=True,
                )
            ],
        }

    @app.post("/api/download-batch")
    def api_download_batch(req: BatchDownloadRequest) -> JSONResponse:
        if not req.items:
            raise HTTPException(status_code=400, detail="Please select at least one video from the playlist.")

        base_folder = config_manager.config.download_dir
        if req.use_subfolder:
            sub = sanitize_folder_name(req.playlist_title, fallback="Playlist")
            target_folder = os.path.join(base_folder, sub)
        else:
            target_folder = base_folder

        writable, err = ensure_writable_dir(target_folder)
        if not writable:
            raise HTTPException(status_code=400, detail=err)

        mode = DownloadMode.AUDIO if req.mode == "audio" else DownloadMode.VIDEO
        container = req.container.lower()
        if mode == DownloadMode.VIDEO and container not in ("mp4", "mkv", "webm"):
            container = "mp4"
        if mode == DownloadMode.AUDIO and container not in ("mp3", "m4a"):
            container = "mp3"

        added = 0
        skipped = 0
        for item in req.items:
            ok, item_url = validate_url(item.url)
            if not ok:
                skipped += 1
                continue
            job = DownloadJob(
                url=item_url,
                title=item.title.strip() or "Video",
                output_dir=target_folder,
                mode=mode,
                height=req.height,
                quality_label=req.quality_label,
                container=container,
                audio_quality="0",
                thumbnail_url=item.thumbnail_url,
                video_id=item.video_id,
            )
            if config_manager.config.warn_duplicates and queue_manager.find_duplicate(job):
                skipped += 1
                continue
            queue_manager.enqueue(job)
            added += 1

        return JSONResponse(
            content={
                "ok": True,
                "added": added,
                "skipped": skipped,
                "output_dir": target_folder,
            }
        )

    @app.post("/api/download")
    def api_download(req: DownloadRequest) -> JSONResponse:
        ok, url = validate_url(req.url)
        if not ok:
            raise HTTPException(status_code=400, detail=url)

        folder = config_manager.config.download_dir
        writable, err = ensure_writable_dir(folder)
        if not writable:
            raise HTTPException(status_code=400, detail=err)

        mode = DownloadMode.AUDIO if req.mode == "audio" else DownloadMode.VIDEO
        container = req.container.lower()
        if mode == DownloadMode.VIDEO and container not in ("mp4", "mkv", "webm"):
            container = "mp4"
        if mode == DownloadMode.AUDIO and container not in ("mp3", "m4a"):
            container = "mp3"

        job = DownloadJob(
            url=url,
            title=req.title.strip() or "Video",
            output_dir=folder,
            mode=mode,
            height=req.height,
            quality_label=req.quality_label,
            container=container,
            exact_format_id=req.exact_format_id,
            audio_quality=req.audio_quality or "0",
            thumbnail_url=req.thumbnail_url,
            video_id=req.video_id,
        )

        if config_manager.config.warn_duplicates and not req.force:
            dup = queue_manager.find_duplicate(job)
            if dup:
                return JSONResponse(status_code=409, content={"duplicate": True, "message": dup})

        queue_manager.enqueue(job)
        return JSONResponse(content={"ok": True, "job": _serialize_job(job)})

    @app.get("/api/jobs")
    def api_jobs() -> dict:
        folder = config_manager.config.download_dir
        space_text, is_low = get_disk_space_info(folder)
        return {
            "jobs": [_serialize_job(j) for j in queue_manager.get_jobs()],
            "space_text": space_text,
            "low_space": is_low,
        }

    @app.post("/api/jobs/{job_id}/pause")
    def api_pause(job_id: str) -> dict:
        queue_manager.pause_job(job_id)
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/resume")
    def api_resume(job_id: str) -> dict:
        queue_manager.resume_or_retry_job(job_id)
        return {"ok": True}

    @app.post("/api/jobs/{job_id}/cancel")
    def api_cancel(job_id: str) -> dict:
        queue_manager.cancel_job(job_id)
        return {"ok": True}

    @app.delete("/api/jobs/{job_id}")
    def api_remove(job_id: str) -> dict:
        queue_manager.remove_job(job_id)
        return {"ok": True}

    @app.post("/api/jobs/clear-done")
    def api_clear_done() -> dict:
        queue_manager.clear_finished()
        return {"ok": True}

    @app.post("/api/folder/pick")
    def api_pick_folder() -> dict:
        chosen = _pick_native_folder(config_manager.config.download_dir)
        if not chosen:
            return {"cancelled": True, "folder": config_manager.config.download_dir}
        ok, err = ensure_writable_dir(chosen)
        if not ok:
            raise HTTPException(status_code=400, detail=err)
        config_manager.config.download_dir = os.path.normpath(chosen)
        config_manager.save()
        space_text, is_low = get_disk_space_info(config_manager.config.download_dir)
        return {
            "cancelled": False,
            "folder": config_manager.config.download_dir,
            "space_text": space_text,
            "low_space": is_low,
        }

    @app.post("/api/folder/set")
    def api_set_folder(req: FolderRequest) -> dict:
        ok, err = ensure_writable_dir(req.folder)
        if not ok:
            raise HTTPException(status_code=400, detail=err)
        config_manager.config.download_dir = os.path.normpath(req.folder)
        config_manager.save()
        space_text, is_low = get_disk_space_info(config_manager.config.download_dir)
        return {
            "folder": config_manager.config.download_dir,
            "space_text": space_text,
            "low_space": is_low,
        }

    @app.post("/api/open")
    def api_open(req: OpenRequest) -> dict:
        if req.play and req.filepath and os.path.exists(req.filepath):
            try:
                if sys.platform == "win32":
                    os.startfile(os.path.normpath(req.filepath))
                else:
                    subprocess.Popen(["xdg-open", req.filepath])
                return {"ok": True}
            except Exception as exc:
                raise HTTPException(status_code=500, detail=str(exc))
        target_folder = req.folder or config_manager.config.download_dir
        ok = open_folder_or_select_file(target_folder, req.filepath)
        return {"ok": ok}

    @app.post("/api/settings")
    def api_settings(req: SettingsRequest) -> dict:
        cfg = config_manager.config
        if req.theme in ("dark", "light"):
            cfg.theme = req.theme
        if req.max_concurrent is not None:
            cfg.max_concurrent = max(1, min(3, int(req.max_concurrent)))
        if req.prefer_mp4_compatible is not None:
            cfg.prefer_mp4_compatible = req.prefer_mp4_compatible
        if req.embed_metadata is not None:
            cfg.embed_metadata = req.embed_metadata
        if req.embed_thumbnail is not None:
            cfg.embed_thumbnail = req.embed_thumbnail
        if req.warn_duplicates is not None:
            cfg.warn_duplicates = req.warn_duplicates
        if req.auto_fetch_on_paste is not None:
            cfg.auto_fetch_on_paste = req.auto_fetch_on_paste
        if req.restrict_filenames is not None:
            cfg.restrict_filenames = req.restrict_filenames
        config_manager.save(cfg)
        return {"ok": True, "config": asdict(cfg)}

    @app.post("/api/dependencies/refresh")
    def api_refresh_deps() -> dict:
        yt, ff = queue_manager.refresh_dependencies()
        return {
            "ytdlp": {"installed": yt.installed, "version": yt.version, "path": yt.path, "source": yt.source, "notes": yt.notes},
            "ffmpeg": {"installed": ff.installed, "version": ff.version, "path": ff.path, "source": ff.source, "notes": ff.notes},
        }

    @app.post("/api/dependencies/action")
    def api_dep_action(req: DepActionRequest) -> dict:
        if req.target == "ytdlp":
            status = detect_ytdlp()
            cmd, desc = get_ytdlp_update_command(status)
        elif req.target == "ffmpeg":
            status = detect_ffmpeg()
            cmd, desc = get_ffmpeg_install_or_update_command(status)
        else:
            raise HTTPException(status_code=400, detail="Unknown dependency target")

        if not cmd:
            return {"ok": False, "requires_manual": True, "description": desc, "command": ""}

        cmd_str = " ".join(cmd)
        if not req.confirmed:
            return {"ok": True, "needs_confirmation": True, "description": desc, "command": cmd_str}

        ok, output = run_command_with_output(cmd, timeout=300)
        queue_manager.refresh_dependencies()
        return {"ok": ok, "output": output, "command": cmd_str}

    @app.on_event("shutdown")
    def on_shutdown() -> None:
        queue_manager.shutdown()

    return app


def _is_already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=0.6) as resp:
            return resp.status == 200
    except Exception:
        return False


def _find_free_port(preferred: int = DEFAULT_PORT) -> int:
    for port in (preferred, 8766, 8767, 8768, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return int(s.getsockname()[1])
            except OSError:
                continue
    return preferred


def launch_web_app(open_browser: bool = True, port: int = DEFAULT_PORT) -> None:
    if _is_already_running(port):
        if open_browser:
            webbrowser.open(f"http://127.0.0.1:{port}")
        return

    chosen_port = _find_free_port(port)
    url = f"http://127.0.0.1:{chosen_port}"

    if open_browser:
        def _open_when_ready() -> None:
            for _ in range(30):
                if _is_already_running(chosen_port):
                    webbrowser.open(url)
                    return
                threading.Event().wait(0.15)
            webbrowser.open(url)

        threading.Thread(target=_open_when_ready, daemon=True).start()

    print(f"StreamFetch is running at {url}")
    print("Keep this window open while downloading. Close it when you're done.")
    app = create_app()
    uvicorn.run(app, host="127.0.0.1", port=chosen_port, log_level="warning")
