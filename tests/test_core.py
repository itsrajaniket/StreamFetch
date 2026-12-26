"""Unit tests for StreamFetch core logic."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core.config import AppConfig, ConfigManager
from src.core.dependencies import detect_ffmpeg, detect_ytdlp
from src.core.errors import friendly_error_message
from src.core.models import (
    DependencyStatus,
    DownloadJob,
    DownloadMode,
    FormatOption,
    JobStatus,
    format_bytes,
    format_eta,
)
from src.core.queue_manager import QueueManager
from src.core.ytdlp_engine import (
    build_download_command,
    build_resolution_choices,
    detect_playlist_url,
    parse_playlist_info,
    parse_progress_line,
    parse_video_info,
    sanitize_folder_name,
    validate_url,
)


def test_validate_url() -> None:
    assert validate_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")[0] is True
    assert validate_url("http://example.com/video.mp4")[0] is True
    assert validate_url("")[0] is False
    assert validate_url("--exec calc")[0] is False
    assert validate_url("ftp://example.com/video")[0] is False
    assert validate_url("https://example.com/has spaces")[0] is False
    assert validate_url("not a url")[0] is False


def test_resolution_choices_never_upscale() -> None:
    formats = [
        FormatOption("18", "mp4", "640x360", 360, 640, 30, "avc1", "mp4a", 5_000_000, 400, "360p"),
        FormatOption("22", "mp4", "1280x720", 720, 1280, 30, "avc1", "mp4a", 15_000_000, 1200, "720p"),
        FormatOption("137", "mp4", "1920x1080", 1080, 1920, 60, "avc1", "none", 40_000_000, 3000, "1080p60"),
        FormatOption("140", "m4a", "audio only", None, None, None, "none", "mp4a", 3_000_000, 128, "audio"),
    ]
    choices, max_h, audio_bytes = build_resolution_choices(formats, duration=120)
    assert max_h == 1080
    heights = [c.height for c in choices if c.height is not None]
    assert heights == [1080, 720, 360]
    assert 1440 not in heights
    assert 2160 not in heights
    assert "1080p" in choices[0].label
    # Best/1080p combines video-only (40 MB) + audio (3 MB) = 43 MB
    assert choices[0].estimated_bytes == 43_000_000
    assert choices[0].size_label.startswith("~")
    assert audio_bytes == 3_000_000
    # 720p already has audio (15 MB)
    c720 = next(c for c in choices if c.height == 720)
    assert c720.estimated_bytes == 15_000_000


def test_resolution_choices_include_4k_and_8k_when_present() -> None:
    formats = [
        FormatOption("1", "webm", "1920x1080", 1080, 1920, 30, "vp9", "none", None, 2500, ""),
        FormatOption("2", "webm", "2560x1440", 1440, 2560, 30, "vp9", "none", None, 5000, ""),
        FormatOption("3", "webm", "3840x2160", 2160, 3840, 60, "vp9", "none", None, 12000, ""),
        FormatOption("4", "webm", "7680x4320", 4320, 7680, 30, "av01", "none", None, 24000, ""),
    ]
    choices, max_h, audio_bytes = build_resolution_choices(formats, duration=60)
    assert max_h == 4320
    heights = [c.height for c in choices if c.height is not None]
    assert heights == [4320, 2160, 1440, 1080]
    # Bitrate-based fallback size estimate works even when filesize is None
    assert choices[0].estimated_bytes is not None and choices[0].estimated_bytes > 0
    assert audio_bytes is not None and audio_bytes > 0


def test_playlist_detection_parsing_and_folder_sanitize() -> None:
    assert detect_playlist_url("https://www.youtube.com/playlist?list=PL12345")[0] is True
    is_pl, hint = detect_playlist_url("https://www.youtube.com/watch?v=abc&list=PL99999")
    assert is_pl is False
    assert hint == "https://www.youtube.com/playlist?list=PL99999"
    # Ignore YouTube auto Radio/Mix lists
    assert detect_playlist_url("https://www.youtube.com/watch?v=abc&list=RDabc") == (False, None)
    assert detect_playlist_url("https://www.youtube.com/watch?v=abc") == (False, None)

    raw_pl = {
        "id": "PL123",
        "title": "My Study Playlist",
        "uploader": "Teacher",
        "extractor_key": "YoutubeTab",
        "entries": [
            {"id": "v1", "title": "Lesson 1", "url": "v1", "duration": 300},
            {"id": "v2", "title": "[Deleted video]", "url": "v2", "duration": None},
        ],
    }
    pl = parse_playlist_info(raw_pl, "https://www.youtube.com/playlist?list=PL123")
    assert pl.title == "My Study Playlist"
    assert len(pl.entries) == 2
    assert pl.entries[0].url == "https://www.youtube.com/watch?v=v1"
    assert pl.entries[0].duration_label == "5:00"
    assert pl.entries[0].unavailable is False
    assert pl.entries[1].unavailable is True

    assert sanitize_folder_name('My: Playlist / 2026?') == "My Playlist  2026"
    assert sanitize_folder_name("CON") == "Playlist"


def test_parse_video_info_skips_storyboard_and_detects_drm() -> None:
    raw = {
        "id": "abc123",
        "title": "Sample Video",
        "uploader": "Test Channel",
        "duration": 125,
        "extractor_key": "TestSite",
        "webpage_url": "https://example.com/watch?v=abc123",
        "formats": [
            {"format_id": "sb0", "ext": "mhtml", "vcodec": "none", "acodec": "none", "format_note": "storyboard"},
            {"format_id": "137", "ext": "mp4", "width": 1920, "height": 1080, "vcodec": "avc1", "acodec": "none", "has_drm": True},
        ],
    }
    info = parse_video_info(raw, "https://example.com/watch?v=abc123")
    assert info.title == "Sample Video"
    assert info.duration_label == "2:05"
    assert info.drm_detected is True
    assert len(info.formats) == 1
    assert info.formats[0].format_id == "137"


def test_parse_progress_line() -> None:
    line = "STREAMFETCH_PROGRESS|downloading|5242880|10485760|NA|1048576|5| 50.0%"
    parsed = parse_progress_line(line)
    assert parsed is not None
    assert parsed.status == "downloading"
    assert parsed.downloaded_bytes == 5242880
    assert parsed.total_bytes == 10485760
    assert abs(parsed.percent - 50.0) < 0.01
    assert parsed.speed_text == "1.0 MB/s"
    assert parsed.eta_text == "5s"


def test_build_download_command_security_and_containers(tmp_path: Path) -> None:
    yt = DependencyStatus("yt-dlp", True, "2026.12.12", "yt-dlp.exe", "local", command_prefix=["yt-dlp.exe"])
    ff = DependencyStatus("FFmpeg", True, "9.0", str(tmp_path / "ffmpeg.exe"), "local", command_prefix=[str(tmp_path / "ffmpeg.exe")])
    cfg = AppConfig(download_dir=str(tmp_path))

    video_job = DownloadJob(
        url="https://example.com/video",
        title="Demo",
        output_dir=str(tmp_path),
        mode=DownloadMode.VIDEO,
        height=2160,
        container="mkv",
    )
    cmd = build_download_command(video_job, yt, ff, cfg)
    assert cmd[-2:] == ["--", "https://example.com/video"]
    assert "--continue" in cmd
    assert "--windows-filenames" in cmd
    assert "--merge-output-format" in cmd
    assert "mkv" in cmd
    assert "bv*[height<=2160]+ba/b[height<=2160]/bv*+ba/b" in cmd

    audio_job = DownloadJob(
        url="https://example.com/audio",
        title="Song",
        output_dir=str(tmp_path),
        mode=DownloadMode.AUDIO,
        container="m4a",
    )
    acmd = build_download_command(audio_job, yt, ff, cfg)
    assert "-x" in acmd
    assert "m4a" in acmd
    assert "bestaudio[ext=m4a]/bestaudio/best" in acmd


def test_friendly_errors() -> None:
    assert "DRM" in friendly_error_message("ERROR: This video is DRM protected")
    assert "private" in friendly_error_message("ERROR: Private video").lower()
    assert "internet" in friendly_error_message("URLError: getaddrinfo failed").lower()
    assert "ffmpeg" in friendly_error_message("ERROR: You have requested merging but ffmpeg is not installed").lower()


def test_config_persistence_and_duplicate_detection(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.json"
    cm = ConfigManager(cfg_path)
    cm.config.download_dir = str(tmp_path / "HDD_Videos")
    cm.config.theme = "light"
    cm.save()

    cm2 = ConfigManager(cfg_path)
    assert cm2.config.theme == "light"
    assert cm2.config.download_dir == str(tmp_path / "HDD_Videos")

    events: list[str] = []
    qm = QueueManager(cm2, on_update=lambda ev, _job: events.append(ev))
    job1 = DownloadJob(url="https://example.com/v1", title="Video 1", output_dir=str(tmp_path), height=1080, container="mp4")
    job2 = DownloadJob(url="https://example.com/v1", title="Video 1", output_dir=str(tmp_path), height=1080, container="mp4")
    # Put job1 directly into internal state to avoid spawning download thread in unit test.
    qm._jobs[job1.id] = job1
    qm._order.append(job1.id)
    job1.status = JobStatus.QUEUED

    reason = qm.find_duplicate(job2)
    assert reason is not None
    assert "already in your download queue" in reason


def test_formatters_and_dependency_detection() -> None:
    assert format_bytes(1024) == "1.0 KB"
    assert format_bytes(1048576) == "1.0 MB"
    assert format_eta(65) == "1m 05s"
    assert format_eta(3661) == "1h 01m"

    yt = detect_ytdlp()
    ff = detect_ffmpeg()
    assert yt.name == "yt-dlp"
    assert ff.name == "FFmpeg"
