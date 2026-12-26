"""Data models for StreamFetch."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import time
import uuid


class JobStatus(str, Enum):
    QUEUED = "Queued"
    DOWNLOADING = "Downloading"
    PROCESSING = "Merging / Converting"
    PAUSED = "Paused"
    CANCELLED = "Cancelled"
    COMPLETED = "Completed"
    FAILED = "Failed"


class DownloadMode(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"


@dataclass
class FormatOption:
    format_id: str
    ext: str
    resolution: str
    height: Optional[int]
    width: Optional[int]
    fps: Optional[float]
    vcodec: str
    acodec: str
    filesize: Optional[int]
    tbr: Optional[float]
    note: str

    @property
    def has_video(self) -> bool:
        return bool(self.vcodec and self.vcodec != "none")

    @property
    def has_audio(self) -> bool:
        return bool(self.acodec and self.acodec != "none")

    @property
    def size_label(self) -> str:
        if not self.filesize:
            return "—"
        return format_bytes(self.filesize)

    @property
    def kind_label(self) -> str:
        if self.has_video and self.has_audio:
            return "Video + Audio"
        if self.has_video:
            return "Video only"
        if self.has_audio:
            return "Audio only"
        return "Other"


@dataclass
class ResolutionChoice:
    label: str
    height: Optional[int]  # None means "Best Available"
    description: str = ""
    exact_format_id: Optional[str] = None
    estimated_bytes: Optional[int] = None

    @property
    def size_label(self) -> str:
        if not self.estimated_bytes or self.estimated_bytes <= 0:
            return ""
        return f"~{format_bytes(self.estimated_bytes)}"


@dataclass
class PlaylistEntry:
    index: int
    video_id: str
    title: str
    url: str
    duration: Optional[int] = None
    uploader: str = ""
    thumbnail_url: Optional[str] = None
    unavailable: bool = False

    @property
    def duration_label(self) -> str:
        if self.duration is None or self.duration < 0:
            return ""
        total = int(self.duration)
        hours, remainder = divmod(total, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        return f"{minutes}:{seconds:02d}"


@dataclass
class PlaylistInfo:
    url: str
    playlist_id: str
    title: str
    uploader: str
    extractor: str
    entries: list[PlaylistEntry] = field(default_factory=list)


@dataclass
class VideoInfo:
    url: str
    video_id: str
    title: str
    uploader: str
    duration: Optional[int]
    thumbnail_url: Optional[str]
    extractor: str
    webpage_url: str
    max_height: Optional[int]
    is_live: bool = False
    is_playlist: bool = False
    playlist_count: int = 0
    playlist_url: Optional[str] = None
    formats: list[FormatOption] = field(default_factory=list)
    resolution_choices: list[ResolutionChoice] = field(default_factory=list)
    estimated_audio_bytes: Optional[int] = None
    drm_detected: bool = False

    @property
    def audio_size_label(self) -> str:
        if not self.estimated_audio_bytes or self.estimated_audio_bytes <= 0:
            return ""
        return f"~{format_bytes(self.estimated_audio_bytes)}"

    @property
    def duration_label(self) -> str:
        if self.is_live:
            return "LIVE"
        if self.duration is None or self.duration < 0:
            return "Unknown"
        total = int(self.duration)
        hours, remainder = divmod(total, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        return f"{minutes}:{seconds:02d}"


@dataclass
class DownloadJob:
    url: str
    title: str
    output_dir: str
    mode: DownloadMode = DownloadMode.VIDEO
    height: Optional[int] = None  # None = best available
    quality_label: str = "Best Available"
    container: str = "mp4"  # mp4 / mkv / webm (video) or mp3 / m4a (audio)
    exact_format_id: Optional[str] = None
    audio_quality: str = "0"  # yt-dlp mp3 quality ('0' = best VBR, '192K', '320K')
    thumbnail_url: Optional[str] = None
    video_id: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    status: JobStatus = JobStatus.QUEUED
    progress: float = 0.0  # 0.0 to 100.0
    speed_text: str = ""
    eta_text: str = ""
    downloaded_bytes: int = 0
    total_bytes: Optional[int] = None
    stage_text: str = "Waiting in queue..."
    error_message: str = ""
    output_filepath: str = ""
    created_at: float = field(default_factory=time.time)
    completed_at: Optional[float] = None
    stream_index: int = 0

    @property
    def dedupe_key(self) -> tuple[str, str, str, str, str]:
        normalized_url = self.url.strip().rstrip("/")
        return (
            normalized_url,
            self.mode.value,
            str(self.height) if self.height is not None else "best",
            self.container.lower(),
            self.exact_format_id or "",
        )

    @property
    def format_summary(self) -> str:
        if self.mode == DownloadMode.AUDIO:
            return f"Audio • {self.container.upper()}"
        return f"{self.quality_label} • {self.container.upper()}"

    @property
    def bytes_label(self) -> str:
        if self.total_bytes and self.total_bytes > 0:
            return f"{format_bytes(self.downloaded_bytes)} / {format_bytes(self.total_bytes)}"
        if self.downloaded_bytes > 0:
            return format_bytes(self.downloaded_bytes)
        return ""

    def to_history_dict(self) -> dict:
        return {
            "id": self.id,
            "url": self.url,
            "title": self.title,
            "output_dir": self.output_dir,
            "mode": self.mode.value,
            "height": self.height,
            "quality_label": self.quality_label,
            "container": self.container,
            "exact_format_id": self.exact_format_id,
            "video_id": self.video_id,
            "status": self.status.value,
            "output_filepath": self.output_filepath,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
        }


@dataclass
class DependencyStatus:
    name: str
    installed: bool
    version: str = ""
    path: str = ""
    source: str = ""  # "local", "path", "winget", "python", "bundled", ""
    notes: str = ""
    command_prefix: list[str] = field(default_factory=list)


def format_bytes(num_bytes: Optional[float]) -> str:
    if num_bytes is None or num_bytes < 0:
        return "—"
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} TB"


def format_eta(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return ""
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    if minutes > 0:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"
