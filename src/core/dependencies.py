"""Detect, inspect, and safely help install/update yt-dlp and FFmpeg."""

from __future__ import annotations

from pathlib import Path
import importlib.util
import os
import re
import shutil
import subprocess
import sys

from .models import DependencyStatus

WINGET_YTDLP_CMD = ["winget", "install", "--id", "yt-dlp.yt-dlp", "-e", "--accept-package-agreements", "--accept-source-agreements"]
WINGET_FFMPEG_CMD = ["winget", "install", "--id", "Gyan.FFmpeg", "-e", "--accept-package-agreements", "--accept-source-agreements"]
WINGET_UPGRADE_YTDLP_CMD = ["winget", "upgrade", "--id", "yt-dlp.yt-dlp", "-e", "--accept-package-agreements", "--accept-source-agreements"]
WINGET_UPGRADE_FFMPEG_CMD = ["winget", "upgrade", "--id", "Gyan.FFmpeg", "-e", "--accept-package-agreements", "--accept-source-agreements"]


def get_app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def subprocess_creationflags() -> int:
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW
    return 0


def _run_version(cmd: list[str], timeout: int = 8) -> str:
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=subprocess_creationflags(),
        )
        output = (res.stdout or res.stderr or "").strip()
        return output.splitlines()[0].strip() if output else ""
    except Exception:
        return ""


def _find_winget_ffmpeg() -> Path | None:
    if sys.platform != "win32":
        return None
    local_app = os.environ.get("LOCALAPPDATA", "")
    if not local_app:
        return None
    winget_pkgs = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
    if not winget_pkgs.exists():
        return None
    for pkg_dir in winget_pkgs.glob("*FFmpeg*"):
        for exe in pkg_dir.rglob("ffmpeg.exe"):
            return exe
    return None


def _find_winget_ytdlp() -> Path | None:
    if sys.platform != "win32":
        return None
    local_app = os.environ.get("LOCALAPPDATA", "")
    if not local_app:
        return None
    winget_pkgs = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
    if not winget_pkgs.exists():
        return None
    for pkg_dir in winget_pkgs.glob("*yt-dlp*"):
        for exe in pkg_dir.rglob("yt-dlp.exe"):
            return exe
    return None


def detect_ffmpeg() -> DependencyStatus:
    """Locate FFmpeg in local tools/, PATH, or WinGet package folders."""
    base_dir = get_app_base_dir()
    candidates: list[tuple[str, Path]] = []

    for sub in ("tools", "bin", "."):
        cand = base_dir / sub / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
        if cand.exists():
            candidates.append(("local", cand))

    which_path = shutil.which("ffmpeg")
    if which_path:
        candidates.append(("path", Path(which_path)))

    winget_exe = _find_winget_ffmpeg()
    if winget_exe:
        candidates.append(("winget", winget_exe))

    for source, exe in candidates:
        raw_ver = _run_version([str(exe), "-version"])
        match = re.search(r"ffmpeg version\s+([^\s]+)", raw_ver, re.IGNORECASE)
        version = match.group(1) if match else (raw_ver[:32] if raw_ver else "Installed")
        return DependencyStatus(
            name="FFmpeg",
            installed=True,
            version=version,
            path=str(exe),
            source=source,
            notes="Ready for merging high-resolution video/audio and MP3/M4A conversion.",
            command_prefix=[str(exe)],
        )

    return DependencyStatus(
        name="FFmpeg",
        installed=False,
        notes=(
            "FFmpeg is missing. Without it, 1080p+/4K downloads cannot merge video and audio, "
            "and MP3 conversion is unavailable."
        ),
    )


def detect_ytdlp() -> DependencyStatus:
    """Locate yt-dlp: prefer external binary on local/PATH/WinGet, then Python module."""
    base_dir = get_app_base_dir()
    exe_name = "yt-dlp.exe" if sys.platform == "win32" else "yt-dlp"

    # 1. Local tools/ or app dir
    for sub in ("tools", "bin", "."):
        cand = base_dir / sub / exe_name
        if cand.exists():
            ver = _run_version([str(cand), "--version"])
            if ver:
                return DependencyStatus(
                    name="yt-dlp",
                    installed=True,
                    version=ver,
                    path=str(cand),
                    source="local",
                    notes="Using standalone yt-dlp executable in app folder.",
                    command_prefix=[str(cand)],
                )

    # 2. System PATH
    which_path = shutil.which("yt-dlp")
    if which_path:
        ver = _run_version([which_path, "--version"])
        if ver:
            return DependencyStatus(
                name="yt-dlp",
                installed=True,
                version=ver,
                path=which_path,
                source="path",
                notes="Using yt-dlp installed on your system PATH.",
                command_prefix=[which_path],
            )

    # 3. WinGet package directory
    winget_exe = _find_winget_ytdlp()
    if winget_exe:
        ver = _run_version([str(winget_exe), "--version"])
        if ver:
            return DependencyStatus(
                name="yt-dlp",
                installed=True,
                version=ver,
                path=str(winget_exe),
                source="winget",
                notes="Using yt-dlp installed via WinGet.",
                command_prefix=[str(winget_exe)],
            )

    # 4. Python package (either in current venv or frozen bundle worker mode)
    if importlib.util.find_spec("yt_dlp") is not None:
        try:
            import yt_dlp.version

            version = str(getattr(yt_dlp.version, "__version__", "Installed"))
        except Exception:
            version = "Installed"

        if getattr(sys, "frozen", False):
            cmd_prefix = [sys.executable, "--ytdlp-worker"]
            source = "bundled"
            notes = "Using yt-dlp bundled inside StreamFetch."
            path = sys.executable
        else:
            cmd_prefix = [sys.executable, "-m", "yt_dlp"]
            source = "python"
            spec = importlib.util.find_spec("yt_dlp")
            path = str(spec.origin) if spec and spec.origin else sys.executable
            notes = "Using yt-dlp installed in the Python environment."

        return DependencyStatus(
            name="yt-dlp",
            installed=True,
            version=version,
            path=path,
            source=source,
            notes=notes,
            command_prefix=cmd_prefix,
        )

    return DependencyStatus(
        name="yt-dlp",
        installed=False,
        notes="yt-dlp is the core download engine and must be installed before downloading.",
    )


def has_winget() -> bool:
    return shutil.which("winget") is not None


def get_ytdlp_update_command(status: DependencyStatus) -> tuple[list[str] | None, str]:
    """Return (argv command, human description) to update yt-dlp safely."""
    if not status.installed:
        if has_winget():
            return WINGET_YTDLP_CMD, "Install official yt-dlp via Windows Package Manager (winget)."
        return None, "Install yt-dlp from https://github.com/yt-dlp/yt-dlp/releases"

    if status.source == "local":
        return [status.path, "-U"], "Run yt-dlp's built-in official updater (yt-dlp -U)."
    if status.source == "winget" and has_winget():
        return WINGET_UPGRADE_YTDLP_CMD, "Upgrade official yt-dlp via winget."
    if status.source == "path":
        # Check if it's inside Python Scripts (pip) vs standalone
        if "python" in status.path.lower() and "scripts" in status.path.lower():
            return [sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"], (
                "Upgrade yt-dlp via pip from PyPI."
            )
        if has_winget() and "winget" in status.path.lower():
            return WINGET_UPGRADE_YTDLP_CMD, "Upgrade official yt-dlp via winget."
        return [status.path, "-U"], "Run yt-dlp's built-in official updater (yt-dlp -U)."
    if status.source == "python":
        return [sys.executable, "-m", "pip", "install", "-U", "yt-dlp[default]"], (
            "Upgrade yt-dlp in this app's Python environment via pip."
        )
    if status.source == "bundled":
        if has_winget():
            return WINGET_YTDLP_CMD, (
                "Install standalone yt-dlp via winget so it can update independently of StreamFetch."
            )
        return None, "Rebuild/update StreamFetch or download yt-dlp.exe from GitHub Releases."
    return None, "Download the latest yt-dlp.exe from https://github.com/yt-dlp/yt-dlp/releases"


def get_ffmpeg_install_or_update_command(status: DependencyStatus) -> tuple[list[str] | None, str]:
    if not has_winget():
        return None, "Download official FFmpeg builds from https://www.gyan.dev/ffmpeg/builds/ or https://ffmpeg.org/download.html"
    if status.installed:
        return WINGET_UPGRADE_FFMPEG_CMD, "Upgrade FFmpeg via winget (Gyan.FFmpeg)."
    return WINGET_FFMPEG_CMD, "Install official FFmpeg via winget (Gyan.FFmpeg)."


def run_command_with_output(cmd: list[str], timeout: int = 300) -> tuple[bool, str]:
    """Execute a user-approved official install/update command and capture output."""
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=subprocess_creationflags(),
            encoding="utf-8",
            errors="replace",
        )
        combined = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
        return res.returncode == 0, combined
    except subprocess.TimeoutExpired:
        return False, "The command timed out. Please check your internet connection and try again."
    except FileNotFoundError:
        return False, f"Command not found: {cmd[0]}"
    except Exception as exc:
        return False, str(exc)
