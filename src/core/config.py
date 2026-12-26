"""Persistent user configuration and file management helpers."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

from .models import format_bytes


def get_app_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    app_dir = Path(base) / "StreamFetch"
    try:
        app_dir.mkdir(parents=True, exist_ok=True)
        # Verify directory is actually accessible/writable
        os.listdir(app_dir)
        return app_dir
    except OSError:
        # Fallback next to application directory if %APPDATA% is not accessible
        local_dir = Path(__file__).resolve().parents[2] / ".streamfetch_data"
        try:
            local_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        return local_dir


def get_default_download_dir() -> str:
    videos = Path.home() / "Videos" / "StreamFetch"
    try:
        videos.mkdir(parents=True, exist_ok=True)
        return str(videos)
    except OSError:
        fallback = Path.home() / "Downloads"
        if fallback.exists():
            return str(fallback)
        return str(Path.cwd())


@dataclass
class AppConfig:
    download_dir: str = ""
    theme: str = "dark"  # "dark" or "light"
    default_container: str = "mp4"
    default_audio_format: str = "m4a"
    default_mode: str = "video"
    max_concurrent: int = 1
    prefer_mp4_compatible: bool = True
    embed_metadata: bool = True
    embed_thumbnail: bool = False
    auto_fetch_on_paste: bool = True
    restrict_filenames: bool = False
    warn_duplicates: bool = True

    def __post_init__(self) -> None:
        if not self.download_dir:
            self.download_dir = get_default_download_dir()
        if self.theme not in ("dark", "light"):
            self.theme = "dark"
        if self.default_container not in ("mp4", "mkv", "webm"):
            self.default_container = "mp4"
        if self.default_audio_format not in ("m4a", "mp3"):
            self.default_audio_format = "m4a"
        self.max_concurrent = max(1, min(3, int(self.max_concurrent or 1)))


class ConfigManager:
    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path = config_path or (get_app_data_dir() / "config.json")
        self.history_path = self.config_path.parent / "history.json"
        self.config = self.load()

    def load(self) -> AppConfig:
        try:
            if not self.config_path.exists():
                cfg = AppConfig()
                self.save(cfg)
                return cfg
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return AppConfig()
            valid_fields = {f for f in AppConfig.__dataclass_fields__}
            filtered = {k: v for k, v in raw.items() if k in valid_fields}
            return AppConfig(**filtered)
        except Exception:
            return AppConfig()

    def save(self, cfg: AppConfig | None = None) -> None:
        if cfg is not None:
            self.config = cfg
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(
                json.dumps(asdict(self.config), indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def load_history(self) -> list[dict]:
        try:
            if not self.history_path.exists():
                return []
            data = json.loads(self.history_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def save_history(self, items: list[dict], max_items: int = 200) -> None:
        try:
            self.history_path.parent.mkdir(parents=True, exist_ok=True)
            trimmed = items[-max_items:]
            self.history_path.write_text(
                json.dumps(trimmed, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass


def get_disk_space_info(path_str: str) -> tuple[str, bool]:
    """Return (human label, is_low_space) for the drive containing path_str."""
    target = Path(path_str)
    probe = target
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        usage = shutil.disk_usage(str(probe))
        free_label = format_bytes(usage.free)
        low = usage.free < 2 * 1024 * 1024 * 1024  # < 2 GB
        return f"{free_label} free", low
    except OSError:
        return "Drive unavailable", True


def get_available_drives() -> list[str]:
    if sys.platform != "win32":
        return ["/"]
    drives: list[str] = []
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if os.path.exists(root):
            drives.append(root)
    return drives


def open_folder_or_select_file(folder_path: str, file_path: str = "") -> bool:
    """Open Windows Explorer at folder_path, or highlight file_path if it exists."""
    try:
        if sys.platform == "win32":
            if file_path and os.path.exists(file_path):
                norm_file = os.path.normpath(file_path)
                subprocess.Popen(["explorer", f"/select,{norm_file}"])
                return True
            target = folder_path if folder_path and os.path.exists(folder_path) else get_default_download_dir()
            os.startfile(os.path.normpath(target))
            return True
        target = folder_path or get_default_download_dir()
        subprocess.Popen(["xdg-open", target])
        return True
    except Exception:
        return False


def ensure_writable_dir(folder_path: str) -> tuple[bool, str]:
    try:
        path = Path(folder_path)
        path.mkdir(parents=True, exist_ok=True)
        test_file = path / ".streamfetch_write_test"
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink(missing_ok=True)
        return True, ""
    except OSError as exc:
        return False, f"Cannot write to folder '{folder_path}': {exc.strerror or exc}"
