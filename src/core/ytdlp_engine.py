"""yt-dlp engine: URL validation, metadata parsing, command building, and progress tracking."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse
import json
import os
import re
import signal
import subprocess
import sys

from .config import AppConfig
from .dependencies import subprocess_creationflags
from .errors import friendly_error_message
from .models import (
    DependencyStatus,
    DownloadJob,
    DownloadMode,
    FormatOption,
    PlaylistEntry,
    PlaylistInfo,
    ResolutionChoice,
    VideoInfo,
    format_bytes,
    format_eta,
)

STANDARD_RESOLUTIONS = [360, 480, 720, 1080, 1440, 2160]
PROGRESS_PREFIX = "STREAMFETCH_PROGRESS|"
AFTER_MOVE_PREFIX = "STREAMFETCH_FILE|"
POSTPROCESS_PREFIX = "STREAMFETCH_POST|"


def validate_url(raw_url: str) -> tuple[bool, str]:
    """Validate that input is a safe http/https URL and not a CLI flag."""
    url = (raw_url or "").strip()
    if not url:
        return False, "Please paste a video link first."
    if url.startswith("-"):
        return False, "Invalid link. Links must start with http:// or https://."
    if any(ch.isspace() for ch in url):
        return False, "The link contains spaces. Please paste a single valid URL."
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https"):
        return False, "Invalid link scheme. Only http:// and https:// links are supported."
    if not parsed.netloc or "." not in parsed.netloc:
        return False, "Please enter a complete web address (e.g., https://www.youtube.com/watch?v=...)."
    return True, url


def _estimate_format_bytes(fmt: FormatOption, duration: Optional[int]) -> Optional[int]:
    if fmt.filesize and fmt.filesize > 0:
        return int(fmt.filesize)
    if fmt.tbr and fmt.tbr > 0 and duration and duration > 0:
        return int((fmt.tbr * 1000.0 / 8.0) * duration)
    return None


def _estimate_best_audio_bytes(formats: list[FormatOption], duration: Optional[int]) -> Optional[int]:
    audio_only = [f for f in formats if f.has_audio and not f.has_video]
    if audio_only:
        # Prefer m4a or higher bitrate audio for realistic estimate
        def score(f: FormatOption) -> tuple[int, float]:
            return (1 if f.ext.lower() == "m4a" else 0, f.tbr or 0.0)

        best_audio = max(audio_only, key=score)
        est = _estimate_format_bytes(best_audio, duration)
        if est:
            return est
    # Fallback estimate if audio-only format sizes are missing (approx 160 kbps)
    if duration and duration > 0:
        return int((160 * 1000.0 / 8.0) * duration)
    return None


def _estimate_resolution_bytes(
    formats: list[FormatOption],
    target_height: Optional[int],
    best_audio_bytes: Optional[int],
    duration: Optional[int],
) -> Optional[int]:
    video_fmts = [f for f in formats if f.has_video and f.height and f.height > 0]
    if not video_fmts:
        return None
    if target_height is not None:
        candidates = [f for f in video_fmts if f.height <= target_height]
        if not candidates:
            candidates = video_fmts
    else:
        candidates = video_fmts

    # Prefer highest height, MP4-friendly container, then highest bitrate/size
    def score(f: FormatOption) -> tuple[int, int, float]:
        mp4_pref = 1 if f.ext.lower() == "mp4" else 0
        return (int(f.height or 0), mp4_pref, float(f.tbr or 0.0))

    picked = max(candidates, key=score)
    vid_bytes = _estimate_format_bytes(picked, duration)
    if vid_bytes is None:
        return None
    if picked.has_audio:
        return vid_bytes
    if best_audio_bytes and best_audio_bytes > 0:
        return vid_bytes + best_audio_bytes
    return vid_bytes


def build_resolution_choices(
    formats: list[FormatOption],
    duration: Optional[int] = None,
) -> tuple[list[ResolutionChoice], Optional[int], Optional[int]]:
    """
    Build beginner-friendly resolution choices strictly from available source formats,
    including estimated final file sizes. Never invents or upscales beyond source max.
    """
    best_audio_bytes = _estimate_best_audio_bytes(formats, duration)
    video_heights: set[int] = set()
    for fmt in formats:
        if fmt.has_video and fmt.height and fmt.height > 0:
            video_heights.add(int(fmt.height))

    if not video_heights:
        return (
            [ResolutionChoice(label="Best Available", height=None, description="Source default quality")],
            None,
            best_audio_bytes,
        )

    max_height = max(video_heights)
    choices: list[ResolutionChoice] = [
        ResolutionChoice(
            label=f"Best Available ({max_height}p)",
            height=None,
            description="Highest native quality available without upscaling",
            estimated_bytes=_estimate_resolution_bytes(formats, None, best_audio_bytes, duration),
        )
    ]

    included_heights: list[int] = []
    for std_h in STANDARD_RESOLUTIONS:
        if std_h in video_heights:
            included_heights.append(std_h)
        elif any(abs(h - std_h) <= 16 and h <= max_height for h in video_heights):
            closest = min(
                (h for h in video_heights if abs(h - std_h) <= 16 and h <= max_height),
                key=lambda h: abs(h - std_h),
            )
            if closest not in included_heights:
                included_heights.append(closest)

    for h in sorted(video_heights):
        if h > 2160 and h not in included_heights:
            included_heights.append(h)

    if not included_heights:
        included_heights = sorted(video_heights)

    for h in sorted(set(included_heights), reverse=True):
        label = _resolution_label(h)
        choices.append(
            ResolutionChoice(
                label=label,
                height=h,
                description=f"Up to {h}p native source quality",
                estimated_bytes=_estimate_resolution_bytes(formats, h, best_audio_bytes, duration),
            )
        )

    return choices, max_height, best_audio_bytes


def detect_playlist_url(raw_url: str) -> tuple[bool, Optional[str]]:
    """
    Return (is_dedicated_playlist, playlist_url_hint).
    - Dedicated playlist URLs (e.g. youtube.com/playlist?list=...) return (True, url).
    - Single videos carrying a regular &list= parameter return (False, playlist_url)
      so the UI can offer a one-click 'Load Whole Playlist' option.
    """
    parsed = urlparse((raw_url or "").strip())
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    qs = parse_qs(parsed.query)

    if "/playlist" in path or "/sets/" in path or "/playlists" in path:
        return True, raw_url.strip()

    if "list" in qs and qs["list"]:
        list_id = qs["list"][0].strip()
        # Skip auto-generated YouTube Mixes/Radio/Watch-later lists
        if list_id and not list_id.startswith(("RD", "UL")) and list_id not in ("WL", "LL"):
            if "youtube." in host or "youtu.be" in host:
                pl_url = f"https://www.youtube.com/playlist?list={list_id}"
                return False, pl_url
            return False, raw_url.strip()

    return False, None


def sanitize_folder_name(name: str, fallback: str = "Playlist") -> str:
    """Create a safe Windows folder name from a playlist title."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", (name or "").strip())
    cleaned = cleaned.rstrip(". ").strip()
    if len(cleaned) > 80:
        cleaned = cleaned[:80].rstrip(". ").strip()
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if not cleaned or cleaned.upper() in reserved:
        return fallback
    return cleaned


def _resolution_label(height: int) -> str:
    if height >= 4300:
        return f"{height}p (8K)"
    if height >= 2140:
        return f"{height}p (4K)"
    if height >= 1420:
        return f"{height}p (2K)"
    if height >= 1060:
        return f"{height}p (Full HD)"
    if height >= 700:
        return f"{height}p (HD)"
    return f"{height}p"


def parse_video_info(data: dict, fallback_url: str) -> VideoInfo:
    """Convert yt-dlp JSON info dictionary into a clean VideoInfo object."""
    is_playlist = data.get("_type") == "playlist" and bool(data.get("entries"))
    playlist_count = len(data.get("entries") or []) if is_playlist else 0

    # If user pasted a playlist URL, preview first entry safely with warning.
    target = data
    if is_playlist:
        entries = [e for e in (data.get("entries") or []) if isinstance(e, dict)]
        if entries:
            target = entries[0]

    raw_formats = target.get("formats") or []
    formats: list[FormatOption] = []
    drm_detected = bool(target.get("drm"))

    for fmt in raw_formats:
        if not isinstance(fmt, dict):
            continue
        if fmt.get("has_drm"):
            drm_detected = True
        vcodec = str(fmt.get("vcodec") or "none")
        acodec = str(fmt.get("acodec") or "none")
        # Skip storyboard/mhtml image formats
        ext = str(fmt.get("ext") or "")
        if ext == "mhtml" or (vcodec == "none" and acodec == "none" and "storyboard" in str(fmt.get("format_note") or "").lower()):
            continue

        height = fmt.get("height")
        width = fmt.get("width")
        resolution = str(fmt.get("resolution") or "")
        if not resolution:
            if width and height:
                resolution = f"{width}x{height}"
            elif height:
                resolution = f"{height}p"
            elif vcodec == "none" and acodec != "none":
                resolution = "audio only"
            else:
                resolution = "unknown"

        filesize = fmt.get("filesize") or fmt.get("filesize_approx")
        formats.append(
            FormatOption(
                format_id=str(fmt.get("format_id") or ""),
                ext=ext,
                resolution=resolution,
                height=int(height) if isinstance(height, (int, float)) else None,
                width=int(width) if isinstance(width, (int, float)) else None,
                fps=float(fmt["fps"]) if isinstance(fmt.get("fps"), (int, float)) else None,
                vcodec=vcodec,
                acodec=acodec,
                filesize=int(filesize) if isinstance(filesize, (int, float)) else None,
                tbr=float(fmt["tbr"]) if isinstance(fmt.get("tbr"), (int, float)) else None,
                note=str(fmt.get("format_note") or ""),
            )
        )

    duration = target.get("duration")
    dur_int = int(duration) if isinstance(duration, (int, float)) else None
    resolution_choices, max_height, best_audio_bytes = build_resolution_choices(formats, dur_int)
    _, playlist_url_hint = detect_playlist_url(fallback_url)

    return VideoInfo(
        url=str(target.get("webpage_url") or fallback_url),
        video_id=str(target.get("id") or ""),
        title=str(target.get("title") or data.get("title") or "Untitled Video"),
        uploader=str(target.get("uploader") or target.get("channel") or target.get("extractor_key") or "Unknown"),
        duration=dur_int,
        thumbnail_url=target.get("thumbnail"),
        extractor=str(target.get("extractor_key") or target.get("extractor") or "Web"),
        webpage_url=str(target.get("webpage_url") or fallback_url),
        max_height=max_height,
        is_live=bool(target.get("is_live")),
        is_playlist=is_playlist,
        playlist_count=playlist_count,
        playlist_url=playlist_url_hint,
        formats=formats,
        resolution_choices=resolution_choices,
        estimated_audio_bytes=best_audio_bytes,
        drm_detected=drm_detected,
    )


def parse_playlist_info(data: dict, fallback_url: str) -> PlaylistInfo:
    """Convert yt-dlp --flat-playlist JSON dict into a PlaylistInfo object."""
    raw_entries = data.get("entries") or []
    entries: list[PlaylistEntry] = []
    extractor = str(data.get("extractor_key") or data.get("extractor") or "Web")

    for idx, item in enumerate(raw_entries, start=1):
        if not isinstance(item, dict):
            continue
        vid_id = str(item.get("id") or "")
        title = str(item.get("title") or f"Video {idx}")
        url = str(item.get("url") or item.get("webpage_url") or "")
        if url and not url.startswith(("http://", "https://")):
            if "youtube" in extractor.lower() and vid_id:
                url = f"https://www.youtube.com/watch?v={vid_id}"
        thumbs = item.get("thumbnails") or []
        thumb_url = item.get("thumbnail")
        if not thumb_url and isinstance(thumbs, list) and thumbs:
            last_t = thumbs[-1]
            if isinstance(last_t, dict):
                thumb_url = last_t.get("url")

        dur = item.get("duration")
        dur_int = int(dur) if isinstance(dur, (int, float)) else None
        title_lower = title.lower()
        unavailable = (
            title_lower in ("[deleted video]", "[private video]", "deleted video", "private video")
            or not url.startswith(("http://", "https://"))
        )

        entries.append(
            PlaylistEntry(
                index=idx,
                video_id=vid_id,
                title=title,
                url=url,
                duration=dur_int,
                uploader=str(item.get("uploader") or item.get("channel") or ""),
                thumbnail_url=thumb_url,
                unavailable=unavailable,
            )
        )

    return PlaylistInfo(
        url=str(data.get("webpage_url") or fallback_url),
        playlist_id=str(data.get("id") or ""),
        title=str(data.get("title") or "Playlist"),
        uploader=str(data.get("uploader") or data.get("channel") or extractor),
        extractor=extractor,
        entries=entries,
    )


def fetch_playlist_info(
    url: str,
    ytdlp_status: DependencyStatus,
    ffmpeg_status: Optional[DependencyStatus] = None,
    timeout: int = 60,
) -> PlaylistInfo:
    """Quickly fetch playlist entries via yt-dlp --flat-playlist without downloading."""
    ok, result = validate_url(url)
    if not ok:
        raise ValueError(result)
    if not ytdlp_status.installed or not ytdlp_status.command_prefix:
        raise RuntimeError("yt-dlp is not installed. Please open Settings to install it.")

    cmd = [
        *ytdlp_status.command_prefix,
        "--flat-playlist",
        "--dump-single-json",
        "--no-warnings",
        "--skip-download",
        "--socket-timeout",
        "20",
    ]
    if ffmpeg_status and ffmpeg_status.installed and ffmpeg_status.path:
        cmd.extend(["--ffmpeg-location", str(Path(ffmpeg_status.path).parent)])
    cmd.extend(["--", result])

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=subprocess_creationflags(),
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Timed out while loading the playlist. Check your internet connection and try again.") from exc
    except FileNotFoundError as exc:
        raise RuntimeError("yt-dlp executable could not be started. Please check Settings.") from exc

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(friendly_error_message(err))

    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError("yt-dlp returned empty playlist details.")
    json_text = raw
    if not raw.startswith("{"):
        lines = [ln for ln in raw.splitlines() if ln.strip().startswith("{")]
        if lines:
            json_text = lines[-1]
    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Could not parse playlist details from yt-dlp output.") from exc

    return parse_playlist_info(data, result)


def fetch_video_info(
    url: str,
    ytdlp_status: DependencyStatus,
    ffmpeg_status: Optional[DependencyStatus] = None,
    timeout: int = 45,
) -> VideoInfo:
    """Fetch video metadata via yt-dlp without downloading any media."""
    ok, result = validate_url(url)
    if not ok:
        raise ValueError(result)
    if not ytdlp_status.installed or not ytdlp_status.command_prefix:
        raise RuntimeError("yt-dlp is not installed. Please open Dependencies Setup to install it.")

    cmd = [
        *ytdlp_status.command_prefix,
        "--dump-single-json",
        "--no-playlist",
        "--no-warnings",
        "--skip-download",
        "--socket-timeout",
        "20",
    ]
    if ffmpeg_status and ffmpeg_status.installed and ffmpeg_status.path:
        cmd.extend(["--ffmpeg-location", str(Path(ffmpeg_status.path).parent)])
    cmd.extend(["--", result])

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=subprocess_creationflags(),
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Timed out while fetching video info. Check your internet connection and try again.") from exc
    except FileNotFoundError as exc:
        raise RuntimeError("yt-dlp executable could not be started. Please check Dependencies Setup.") from exc

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(friendly_error_message(err))

    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError("yt-dlp returned empty metadata for this link.")

    # Sometimes stdout has stray lines; parse the last JSON object line.
    json_text = raw
    if not raw.startswith("{"):
        lines = [ln for ln in raw.splitlines() if ln.strip().startswith("{")]
        if lines:
            json_text = lines[-1]
    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Could not parse video details from yt-dlp output.") from exc

    return parse_video_info(data, result)


def build_download_command(
    job: DownloadJob,
    ytdlp_status: DependencyStatus,
    ffmpeg_status: DependencyStatus,
    config: AppConfig,
) -> list[str]:
    """Build a safe, deterministic yt-dlp command for a DownloadJob."""
    cmd: list[str] = [
        *ytdlp_status.command_prefix,
        "--newline",
        "--progress",
        "--no-simulate",
        "--no-warnings",
        "--no-playlist",
        "--continue",
        "--windows-filenames",
        "--no-overwrites",
        "--retries",
        "5",
        "--fragment-retries",
        "5",
        "--socket-timeout",
        "30",
        "--progress-template",
        (
            f"download:{PROGRESS_PREFIX}"
            "%(progress.status)s|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|"
            "%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s|"
            "%(progress._percent_str)s"
        ),
        "--progress-template",
        f"postprocess:{POSTPROCESS_PREFIX}%(progress.status)s|%(progress.postprocessor)s",
        "--print",
        f"after_move:{AFTER_MOVE_PREFIX}%(filepath)s",
    ]

    if config.restrict_filenames:
        cmd.append("--restrict-filenames")

    if ffmpeg_status.installed and ffmpeg_status.path:
        cmd.extend(["--ffmpeg-location", str(Path(ffmpeg_status.path).parent)])

    # Safe filename template limiting title length to protect against Windows MAX_PATH.
    if job.mode == DownloadMode.AUDIO:
        out_tmpl = str(Path(job.output_dir) / "%(title).120B [%(id)s].%(ext)s")
    elif job.exact_format_id:
        out_tmpl = str(Path(job.output_dir) / "%(title).120B [%(id)s-%(format_id)s].%(ext)s")
    elif job.height is not None:
        out_tmpl = str(Path(job.output_dir) / f"%(title).120B [%(id)s-{job.height}p].%(ext)s")
    else:
        out_tmpl = str(Path(job.output_dir) / "%(title).120B [%(id)s-best].%(ext)s")

    cmd.extend(["-P", job.output_dir, "-o", out_tmpl])

    # Format selection prioritizing quality without unnecessary re-encoding.
    container = job.container.lower()
    if job.mode == DownloadMode.AUDIO:
        if container == "m4a":
            # Prefer native m4a audio to avoid re-encoding whenever possible.
            cmd.extend([
                "-f", "bestaudio[ext=m4a]/bestaudio/best",
                "-x",
                "--audio-format", "m4a",
                "--audio-quality", "0",
            ])
        else:
            cmd.extend([
                "-f", "bestaudio/best",
                "-x",
                "--audio-format", "mp3",
                "--audio-quality", job.audio_quality or "0",
            ])
    else:
        if job.exact_format_id:
            if "+" in job.exact_format_id:
                cmd.extend(["-f", job.exact_format_id])
            else:
                cmd.extend(["-f", f"{job.exact_format_id}+bestaudio/{job.exact_format_id}"])
        elif job.height is not None:
            cmd.extend(["-f", f"bv*[height<={job.height}]+ba/b[height<={job.height}]/bv*+ba/b"])
        else:
            cmd.extend(["-f", "bv*+ba/b"])

        # Format sorting without upscaling:
        if container == "mp4" and config.prefer_mp4_compatible:
            # Prefer native H.264/AAC MP4 at same resolution; automatically falls back to VP9/AV1
            # for 1440p/4K where H.264 is unavailable.
            cmd.extend(["-S", "res,ext:mp4:m4a"])
        elif container == "webm":
            cmd.extend(["-S", "res,ext:webm:opus"])
        else:
            cmd.extend(["-S", "res,fps"])

        # Merge streams cleanly without re-encoding video/audio.
        cmd.extend(["--merge-output-format", container])
        if container == "mkv":
            # MKV supports virtually all video/audio codecs via lossless remuxing.
            cmd.extend(["--remux-video", "mkv"])
        elif container == "mp4":
            # Remux only compatible containers/codecs cleanly without re-encoding.
            cmd.extend(["--remux-video", "mp4"])

    if config.embed_metadata and ffmpeg_status.installed:
        cmd.append("--embed-metadata")

    if config.embed_thumbnail and ffmpeg_status.installed and container in ("mp3", "m4a", "mp4", "mkv"):
        cmd.append("--embed-thumbnail")

    # Always separate options from URL with '--' to prevent option injection.
    cmd.extend(["--", job.url.strip()])
    return cmd


@dataclass
class ParsedProgress:
    status: str
    downloaded_bytes: int
    total_bytes: Optional[int]
    percent: float
    speed_text: str
    eta_text: str


def _safe_float(val: str) -> Optional[float]:
    v = (val or "").strip()
    if not v or v.lower() in ("na", "none", "unknown"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def parse_progress_line(line: str) -> Optional[ParsedProgress]:
    """Parse structured STREAMFETCH_PROGRESS| lines emitted by yt-dlp."""
    if not line.startswith(PROGRESS_PREFIX):
        return None
    parts = line[len(PROGRESS_PREFIX):].split("|")
    if len(parts) < 6:
        return None
    status = parts[0].strip()
    downloaded = int(_safe_float(parts[1]) or 0)
    total = _safe_float(parts[2])
    total_est = _safe_float(parts[3])
    total_bytes = int(total) if total and total > 0 else (int(total_est) if total_est and total_est > 0 else None)

    speed_val = _safe_float(parts[4])
    speed_text = f"{format_bytes(speed_val)}/s" if speed_val and speed_val > 0 else ""

    eta_val = _safe_float(parts[5])
    eta_text = format_eta(eta_val) if eta_val is not None else ""

    percent = 0.0
    if len(parts) >= 7:
        pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", parts[6])
        if pct_match:
            percent = float(pct_match.group(1))
    if percent == 0.0 and total_bytes and total_bytes > 0 and downloaded > 0:
        percent = min(100.0, (downloaded / total_bytes) * 100.0)
    if status == "finished":
        percent = 100.0

    return ParsedProgress(
        status=status,
        downloaded_bytes=downloaded,
        total_bytes=total_bytes,
        percent=max(0.0, min(100.0, percent)),
        speed_text=speed_text,
        eta_text=eta_text,
    )


def terminate_process_tree(proc: subprocess.Popen) -> None:
    """Reliably terminate yt-dlp and any spawned FFmpeg child process on Windows."""
    if proc.poll() is not None:
        return
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                timeout=8,
                creationflags=subprocess_creationflags(),
            )
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
            proc.wait(timeout=4)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def run_download_process(
    cmd: list[str],
    on_progress: Callable[[ParsedProgress], None],
    on_postprocess: Callable[[str, str], None],
    on_output_file: Callable[[str], None],
    on_process_created: Callable[[subprocess.Popen], None],
    is_cancelled: Callable[[], bool],
) -> tuple[int, str]:
    """Run a yt-dlp download subprocess and stream parsed events."""
    stderr_lines: list[str] = []
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess_creationflags(),
    )
    on_process_created(proc)

    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if is_cancelled():
                terminate_process_tree(proc)
                break
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith(PROGRESS_PREFIX):
                parsed = parse_progress_line(line)
                if parsed:
                    on_progress(parsed)
            elif line.startswith(POSTPROCESS_PREFIX):
                parts = line[len(POSTPROCESS_PREFIX):].split("|", 1)
                status = parts[0].strip() if parts else ""
                pp_name = parts[1].strip() if len(parts) > 1 else ""
                on_postprocess(status, pp_name)
            elif line.startswith(AFTER_MOVE_PREFIX):
                fp = line[len(AFTER_MOVE_PREFIX):].strip()
                if fp and fp.upper() != "NA":
                    on_output_file(fp)
            else:
                if len(stderr_lines) < 80:
                    stderr_lines.append(line)
                else:
                    stderr_lines.pop(0)
                    stderr_lines.append(line)
    finally:
        if is_cancelled():
            terminate_process_tree(proc)
        try:
            proc.wait(timeout=10)
        except Exception:
            terminate_process_tree(proc)

    return proc.returncode or 0, "\n".join(stderr_lines)
