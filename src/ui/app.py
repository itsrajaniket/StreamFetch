"""Simplified, beginner-friendly StreamFetch desktop window."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from tkinter import filedialog, messagebox
from typing import Optional
import os
import queue
import threading

import customtkinter as ctk
from PIL import Image
import requests

from ..core.config import (
    ConfigManager,
    ensure_writable_dir,
    get_disk_space_info,
    open_folder_or_select_file,
)
from ..core.models import (
    DependencyStatus,
    DownloadJob,
    DownloadMode,
    FormatOption,
    JobStatus,
    ResolutionChoice,
    VideoInfo,
)
from ..core.queue_manager import QueueManager
from ..core.ytdlp_engine import fetch_video_info, validate_url
from .dialogs import DependenciesDialog, FormatsDialog, SettingsDialog
from .job_card import JobCard
from .theme import FONT_FAMILY, Palette, get_palette


THUMB_SIZE = (224, 126)


@dataclass
class QuickPreset:
    key: str
    label: str
    mode: DownloadMode
    height: Optional[int]  # None = best available
    container: str


class StreamFetchApp(ctk.CTk):
    """Effortless 3-step downloader: 1) Paste link  2) Pick quality  3) Download."""

    def __init__(self) -> None:
        super().__init__()

        self.config_manager = ConfigManager()
        self.theme_mode: str = self.config_manager.config.theme
        self.palette: Palette = get_palette(self.theme_mode)

        ctk.set_appearance_mode(self.theme_mode)
        ctk.set_default_color_theme("blue")

        self.title("StreamFetch")
        self.geometry("860x680")
        self.minsize(740, 580)
        self.configure(fg_color=self.palette.bg)

        self._ui_queue: queue.Queue = queue.Queue()
        self._current_video: Optional[VideoInfo] = None
        self._selected_exact_format: Optional[FormatOption] = None
        self._resolution_map: dict[str, ResolutionChoice] = {}
        self._presets: list[QuickPreset] = []
        self._preset_buttons: dict[str, ctk.CTkButton] = {}
        self._active_preset_key: str = ""
        self._advanced_open: bool = False
        self._thumb_image: Optional[ctk.CTkImage] = None
        self._job_cards: dict[str, JobCard] = {}
        self._fetching = False
        self._last_fetched_url = ""

        self.queue_manager = QueueManager(
            config_manager=self.config_manager,
            on_update=lambda event, job: self._ui_queue.put(("job", event, job)),
        )

        self._build_layout()
        self._apply_theme(self.theme_mode)
        self._update_setup_banner()
        self._update_folder_display()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(60, self._drain_ui_queue)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        # 0. Clean Minimal Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 12))
        header.grid_columnconfigure(0, weight=1)

        brand = ctk.CTkFrame(header, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="w")

        self.brand_title = ctk.CTkLabel(
            brand,
            text="StreamFetch",
            font=ctk.CTkFont(family=FONT_FAMILY, size=24, weight="bold"),
        )
        self.brand_title.pack(side="left")

        self.brand_sub = ctk.CTkLabel(
            brand,
            text="  Easy Video & Music Saver",
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
        )
        self.brand_sub.pack(side="left", pady=(5, 0))

        header_btns = ctk.CTkFrame(header, fg_color="transparent")
        header_btns.grid(row=0, column=1, sticky="e")

        self.settings_btn = ctk.CTkButton(
            header_btns,
            text="Settings",
            width=86,
            height=32,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            command=self._open_settings_dialog,
        )
        self.settings_btn.pack(side="left", padx=(0, 8))

        self.theme_btn = ctk.CTkButton(
            header_btns,
            text="Light Mode",
            width=96,
            height=32,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            command=self._toggle_theme,
        )
        self.theme_btn.pack(side="left")

        # 1. Friendly warning banner (hidden unless yt-dlp or FFmpeg is missing!)
        self.setup_banner = ctk.CTkFrame(self, border_width=1, corner_radius=12)
        self.setup_banner.grid(row=1, column=0, sticky="ew", padx=26, pady=(0, 12))
        self.setup_banner.grid_columnconfigure(0, weight=1)

        self.setup_banner_label = ctk.CTkLabel(
            self.setup_banner,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            anchor="w",
        )
        self.setup_banner_label.grid(row=0, column=0, sticky="ew", padx=14, pady=10)

        self.setup_banner_btn = ctk.CTkButton(
            self.setup_banner,
            text="Fix Now",
            width=88,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            command=self._open_dependencies_dialog,
        )
        self.setup_banner_btn.grid(row=0, column=1, padx=(0, 12), pady=10)
        self.setup_banner.grid_remove()

        # 2. Step 1 — Paste a Link
        self.step1_card = ctk.CTkFrame(self, border_width=1, corner_radius=16)
        self.step1_card.grid(row=2, column=0, sticky="ew", padx=26, pady=(0, 14))
        self.step1_card.grid_columnconfigure(0, weight=1)

        self.step1_title = ctk.CTkLabel(
            self.step1_card,
            text="1. Paste your video link",
            font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
            anchor="w",
        )
        self.step1_title.grid(row=0, column=0, columnspan=3, sticky="ew", padx=18, pady=(14, 6))

        self.url_entry = ctk.CTkEntry(
            self.step1_card,
            height=46,
            corner_radius=12,
            placeholder_text="https://... (click Paste to auto-fill and load!)",
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
        )
        self.url_entry.grid(row=1, column=0, sticky="ew", padx=(18, 8), pady=(0, 14))
        self.url_entry.bind("<Return>", lambda _e: self._on_fetch_clicked())
        self.url_entry.bind("<<Paste>>", lambda _e: self.after(80, self._maybe_autofetch_from_entry))

        self.paste_btn = ctk.CTkButton(
            self.step1_card,
            text="Paste & Load",
            width=126,
            height=46,
            corner_radius=12,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            command=self._on_paste_clicked,
        )
        self.paste_btn.grid(row=1, column=1, padx=(0, 8), pady=(0, 14))

        self.fetch_btn = ctk.CTkButton(
            self.step1_card,
            text="Go",
            width=58,
            height=46,
            corner_radius=12,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            command=self._on_fetch_clicked,
        )
        self.fetch_btn.grid(row=1, column=2, padx=(0, 18), pady=(0, 14))

        self.fetch_status_label = ctk.CTkLabel(
            self.step1_card,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            anchor="w",
        )
        self.fetch_status_label.grid(row=2, column=0, columnspan=3, sticky="ew", padx=20, pady=(0, 12))
        self.fetch_status_label.grid_remove()

        # 3. Step 2 — Choose Quality & Download
        self.step2_card = ctk.CTkFrame(self, border_width=1, corner_radius=16)
        self.step2_card.grid(row=3, column=0, sticky="ew", padx=26, pady=(0, 14))
        self.step2_card.grid_columnconfigure(0, weight=1)

        # Idle placeholder hint (shown before a video is loaded)
        self.idle_hint = ctk.CTkLabel(
            self.step2_card,
            text="Paste a link above — your video preview and big Download buttons will appear here.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
            justify="center",
        )
        self.idle_hint.grid(row=0, column=0, padx=20, pady=24)

        # Loaded video content frame (hidden until loaded)
        self.video_content = ctk.CTkFrame(self.step2_card, fg_color="transparent")
        self.video_content.grid_columnconfigure(1, weight=1)

        self.thumb_frame = ctk.CTkFrame(
            self.video_content,
            width=THUMB_SIZE[0],
            height=THUMB_SIZE[1],
            corner_radius=10,
        )
        self.thumb_frame.grid(row=0, column=0, rowspan=3, padx=(18, 16), pady=(16, 12), sticky="nw")
        self.thumb_frame.grid_propagate(False)

        self.thumb_label = ctk.CTkLabel(
            self.thumb_frame,
            text="Loading...",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            justify="center",
        )
        self.thumb_label.place(relx=0.5, rely=0.5, anchor="center")

        self.info_title_label = ctk.CTkLabel(
            self.video_content,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold"),
            anchor="w",
            justify="left",
            wraplength=500,
        )
        self.info_title_label.grid(row=0, column=1, sticky="ew", padx=(0, 18), pady=(16, 2))

        self.info_meta_label = ctk.CTkLabel(
            self.video_content,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            anchor="w",
        )
        self.info_meta_label.grid(row=1, column=1, sticky="ew", padx=(0, 18), pady=(0, 10))

        # Big one-click preset buttons row
        self.presets_frame = ctk.CTkFrame(self.video_content, fg_color="transparent")
        self.presets_frame.grid(row=2, column=1, sticky="ew", padx=(0, 18), pady=(0, 10))

        # Big download button + More options link
        action_row = ctk.CTkFrame(self.video_content, fg_color="transparent")
        action_row.grid(row=3, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 12))
        action_row.grid_columnconfigure(0, weight=1)

        self.more_btn = ctk.CTkButton(
            action_row,
            text="More options ▸",
            width=120,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            command=self._toggle_advanced,
        )
        self.more_btn.grid(row=0, column=0, sticky="w")

        self.download_btn = ctk.CTkButton(
            action_row,
            text="Download Now",
            width=210,
            height=44,
            corner_radius=12,
            font=ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold"),
            command=self._on_download_clicked,
        )
        self.download_btn.grid(row=0, column=1, sticky="e")

        # Collapsible Advanced options drawer (hidden by default!)
        self.adv_frame = ctk.CTkFrame(self.video_content, corner_radius=10, border_width=1)
        self.adv_frame.grid_columnconfigure(3, weight=1)

        self.quality_var = ctk.StringVar(value="Best Available")
        self.adv_lbl_q = ctk.CTkLabel(self.adv_frame, text="Quality:", font=ctk.CTkFont(family=FONT_FAMILY, size=12))
        self.adv_lbl_q.grid(row=0, column=0, padx=(12, 6), pady=10)
        self.quality_menu = ctk.CTkOptionMenu(
            self.adv_frame,
            values=["Best Available"],
            variable=self.quality_var,
            width=175,
            height=32,
            corner_radius=8,
            command=self._on_adv_quality_changed,
        )
        self.quality_menu.grid(row=0, column=1, padx=(0, 12), pady=10)

        self.container_var = ctk.StringVar(value="MP4")
        self.adv_lbl_f = ctk.CTkLabel(self.adv_frame, text="File type:", font=ctk.CTkFont(family=FONT_FAMILY, size=12))
        self.adv_lbl_f.grid(row=0, column=2, padx=(0, 6), pady=10)
        self.container_menu = ctk.CTkOptionMenu(
            self.adv_frame,
            values=["MP4", "MKV", "WebM", "M4A (Audio)", "MP3 (Audio)"],
            variable=self.container_var,
            width=128,
            height=32,
            corner_radius=8,
            command=self._on_adv_format_changed,
        )
        self.container_menu.grid(row=0, column=3, sticky="w", padx=(0, 12), pady=10)

        self.view_formats_btn = ctk.CTkButton(
            self.adv_frame,
            text="All Formats…",
            width=102,
            height=32,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            command=self._open_formats_dialog,
        )
        self.view_formats_btn.grid(row=0, column=4, padx=(0, 12), pady=10)

        self.exact_format_label = ctk.CTkLabel(
            self.adv_frame,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            anchor="w",
        )

        # Compact "Saving to" line always visible at bottom of Step 2 card
        self.folder_bar = ctk.CTkFrame(self.step2_card, fg_color="transparent")
        self.folder_bar.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 12))
        self.folder_bar.grid_columnconfigure(1, weight=1)

        self.folder_prefix = ctk.CTkLabel(
            self.folder_bar,
            text="Saving to:",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
        )
        self.folder_prefix.grid(row=0, column=0, padx=(0, 6))

        self.folder_path_label = ctk.CTkLabel(
            self.folder_bar,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            anchor="w",
        )
        self.folder_path_label.grid(row=0, column=1, sticky="ew")

        self.disk_space_label = ctk.CTkLabel(
            self.folder_bar,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
        )
        self.disk_space_label.grid(row=0, column=2, padx=(8, 10))

        self.choose_folder_btn = ctk.CTkButton(
            self.folder_bar,
            text="Change",
            width=74,
            height=28,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            command=self._choose_folder,
        )
        self.choose_folder_btn.grid(row=0, column=3, padx=(0, 6))

        self.open_folder_btn = ctk.CTkButton(
            self.folder_bar,
            text="Open Folder",
            width=96,
            height=28,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            command=lambda: open_folder_or_select_file(self.config_manager.config.download_dir),
        )
        self.open_folder_btn.grid(row=0, column=4)

        # 4. Downloads List Card
        self.queue_card = ctk.CTkFrame(self, border_width=1, corner_radius=16)
        self.queue_card.grid(row=4, column=0, sticky="nsew", padx=26, pady=(0, 10))
        self.queue_card.grid_columnconfigure(0, weight=1)
        self.queue_card.grid_rowconfigure(1, weight=1)

        q_hdr = ctk.CTkFrame(self.queue_card, fg_color="transparent")
        q_hdr.grid(row=0, column=0, sticky="ew", padx=18, pady=(12, 4))
        q_hdr.grid_columnconfigure(0, weight=1)

        self.queue_title_label = ctk.CTkLabel(
            q_hdr,
            text="Your Downloads",
            font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
        )
        self.queue_title_label.grid(row=0, column=0, sticky="w")

        self.clear_btn = ctk.CTkButton(
            q_hdr,
            text="Clear Done",
            width=96,
            height=28,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            command=self.queue_manager.clear_finished,
        )
        self.clear_btn.grid(row=0, column=1, sticky="e")

        self.queue_scroll = ctk.CTkScrollableFrame(self.queue_card, fg_color="transparent")
        self.queue_scroll.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.queue_scroll.grid_columnconfigure(0, weight=1)

        self.empty_queue_label = ctk.CTkLabel(
            self.queue_scroll,
            text="Nothing downloading yet.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
        )
        self.empty_queue_label.grid(row=0, column=0, pady=36)

        # 5. Subtle footer
        self.footer_label = ctk.CTkLabel(
            self,
            text="Only save videos and music you are permitted to download.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
        )
        self.footer_label.grid(row=5, column=0, pady=(0, 12))

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------
    def _toggle_theme(self) -> None:
        new_mode = "light" if self.theme_mode == "dark" else "dark"
        self.theme_mode = new_mode
        self.config_manager.config.theme = new_mode
        self.config_manager.save()
        ctk.set_appearance_mode(new_mode)
        self._apply_theme(new_mode)

    def _apply_theme(self, mode: str) -> None:
        p = get_palette(mode)
        self.palette = p
        self.configure(fg_color=p.bg)

        self.brand_title.configure(text_color=p.text)
        self.brand_sub.configure(text_color=p.text_muted)
        self.settings_btn.configure(fg_color=p.neutral_btn, hover_color=p.neutral_btn_hover, text_color=p.text)
        self.theme_btn.configure(
            text="Light Mode" if mode == "dark" else "Dark Mode",
            fg_color=p.neutral_btn,
            hover_color=p.neutral_btn_hover,
            text_color=p.text,
        )

        self.setup_banner.configure(fg_color=p.warning_bg, border_color=p.warning)
        self.setup_banner_label.configure(text_color=p.warning)
        self.setup_banner_btn.configure(fg_color=p.warning, hover_color=p.warning, text_color="#000000")

        for card in (self.step1_card, self.step2_card, self.queue_card):
            card.configure(fg_color=p.card, border_color=p.border)

        self.step1_title.configure(text_color=p.text)
        self.url_entry.configure(
            fg_color=p.input_bg,
            border_color=p.border,
            text_color=p.text,
            placeholder_text_color=p.text_muted,
        )
        self.paste_btn.configure(fg_color=p.accent, hover_color=p.accent_hover, text_color=p.accent_text)
        self.fetch_btn.configure(fg_color=p.neutral_btn, hover_color=p.neutral_btn_hover, text_color=p.text)

        self.idle_hint.configure(text_color=p.text_muted)
        self.thumb_frame.configure(fg_color=p.input_bg)
        self.thumb_label.configure(text_color=p.text_muted)
        self.info_title_label.configure(text_color=p.text)
        self.info_meta_label.configure(text_color=p.text_muted)

        self.more_btn.configure(fg_color=p.neutral_btn, hover_color=p.neutral_btn_hover, text_color=p.text_muted)
        self.download_btn.configure(fg_color=p.success, hover_color="#16A34A", text_color="#FFFFFF")

        self.adv_frame.configure(fg_color=p.card_alt, border_color=p.border)
        self.adv_lbl_q.configure(text_color=p.text_muted)
        self.adv_lbl_f.configure(text_color=p.text_muted)
        self.quality_menu.configure(fg_color=p.neutral_btn, button_color=p.border, button_hover_color=p.neutral_btn_hover, text_color=p.text)
        self.container_menu.configure(fg_color=p.neutral_btn, button_color=p.border, button_hover_color=p.neutral_btn_hover, text_color=p.text)
        self.view_formats_btn.configure(fg_color=p.neutral_btn, hover_color=p.neutral_btn_hover, text_color=p.text)
        self.exact_format_label.configure(text_color=p.accent)

        self.folder_prefix.configure(text_color=p.text)
        self.folder_path_label.configure(text_color=p.text_muted)
        self.choose_folder_btn.configure(fg_color=p.neutral_btn, hover_color=p.neutral_btn_hover, text_color=p.text)
        self.open_folder_btn.configure(fg_color=p.neutral_btn, hover_color=p.neutral_btn_hover, text_color=p.text)

        self.queue_title_label.configure(text_color=p.text)
        self.clear_btn.configure(fg_color=p.neutral_btn, hover_color=p.neutral_btn_hover, text_color=p.text)
        self.empty_queue_label.configure(text_color=p.text_muted)
        self.footer_label.configure(text_color=p.text_muted)

        self._style_preset_buttons()
        self._update_folder_display()
        for card in self._job_cards.values():
            card.update_palette(p)

    # ------------------------------------------------------------------
    # Setup banner & Folder
    # ------------------------------------------------------------------
    def _update_setup_banner(self) -> None:
        yt = self.queue_manager.ytdlp_status
        ff = self.queue_manager.ffmpeg_status
        missing = []
        if not yt.installed:
            missing.append("yt-dlp")
        if not ff.installed:
            missing.append("FFmpeg")
        if missing:
            names = " and ".join(missing)
            self.setup_banner_label.configure(
                text=f"Quick setup needed: {names} is missing. Click 'Fix Now' for guided setup."
            )
            self.setup_banner.grid()
        else:
            self.setup_banner.grid_remove()

    def _on_deps_refreshed(self, yt: DependencyStatus, ff: DependencyStatus) -> None:
        self.queue_manager.ytdlp_status = yt
        self.queue_manager.ffmpeg_status = ff
        self._update_setup_banner()

    def _update_folder_display(self) -> None:
        folder = self.config_manager.config.download_dir
        short = folder if len(folder) <= 52 else "…" + folder[-50:]
        self.folder_path_label.configure(text=short)
        space_text, is_low = get_disk_space_info(folder)
        self.disk_space_label.configure(
            text=space_text,
            text_color=self.palette.danger if is_low else self.palette.success,
        )

    def _choose_folder(self) -> None:
        current = self.config_manager.config.download_dir
        chosen = filedialog.askdirectory(
            initialdir=current if os.path.exists(current) else None,
            title="Where should StreamFetch save your videos?",
        )
        if not chosen:
            return
        ok, err = ensure_writable_dir(chosen)
        if not ok:
            messagebox.showerror("Can't use that folder", err, parent=self)
            return
        self.config_manager.config.download_dir = os.path.normpath(chosen)
        self.config_manager.save()
        self._update_folder_display()

    # ------------------------------------------------------------------
    # Step 1: Paste & Auto-Load
    # ------------------------------------------------------------------
    def _maybe_autofetch_from_entry(self) -> None:
        if not self.config_manager.config.auto_fetch_on_paste:
            return
        clip = self.url_entry.get().strip()
        ok, _ = validate_url(clip)
        if ok and clip != self._last_fetched_url and not self._fetching:
            self._on_fetch_clicked()

    def _on_paste_clicked(self) -> None:
        try:
            clip = self.clipboard_get().strip()
        except Exception:
            clip = ""
        if not clip:
            self._show_fetch_status("Nothing copied yet. Copy a video link first, then click Paste & Load.", is_error=True)
            return
        self.url_entry.delete(0, "end")
        self.url_entry.insert(0, clip)
        self._on_fetch_clicked()

    def _show_fetch_status(self, message: str, is_error: bool = False) -> None:
        self.fetch_status_label.configure(
            text=message,
            text_color=self.palette.danger if is_error else self.palette.text_muted,
        )
        self.fetch_status_label.grid()

    def _on_fetch_clicked(self) -> None:
        if self._fetching:
            return
        raw_url = self.url_entry.get().strip()
        ok, result = validate_url(raw_url)
        if not ok:
            self._show_fetch_status(result, is_error=True)
            return

        if not self.queue_manager.ytdlp_status.installed:
            self.queue_manager.refresh_dependencies()
            self._update_setup_banner()
        if not self.queue_manager.ytdlp_status.installed:
            self._show_fetch_status("Click 'Fix Now' at the top first to finish setup.", is_error=True)
            return

        self._fetching = True
        self.paste_btn.configure(state="disabled", text="Loading...")
        self.fetch_btn.configure(state="disabled")
        self._selected_exact_format = None
        self.exact_format_label.grid_forget()
        self._show_fetch_status("Getting video details… please wait a moment.")

        yt_status = self.queue_manager.ytdlp_status
        ff_status = self.queue_manager.ffmpeg_status

        def worker() -> None:
            try:
                info = fetch_video_info(result, yt_status, ff_status)
                self._ui_queue.put(("fetch_ok", info, result))
            except Exception as exc:
                self._ui_queue.put(("fetch_err", str(exc), result))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_fetch_ok(self, info: VideoInfo, url: str) -> None:
        self._fetching = False
        self._last_fetched_url = url
        self.paste_btn.configure(state="normal", text="Paste & Load")
        self.fetch_btn.configure(state="normal")

        if info.drm_detected:
            self._show_fetch_status(
                "This video is copy-protected (DRM) and cannot be downloaded.",
                is_error=True,
            )
        elif info.is_playlist:
            self._show_fetch_status(
                f"Playlist detected ({info.playlist_count} videos). Showing the first video."
            )
        else:
            self.fetch_status_label.grid_remove()

        self._current_video = info
        self.idle_hint.grid_remove()
        self.video_content.grid(row=0, column=0, sticky="ew")

        self.info_title_label.configure(text=info.title)
        self.info_meta_label.configure(text=f"{info.uploader}  •  {info.duration_label}")

        # Populate advanced dropdowns behind "More options"
        self._resolution_map = {c.label: c for c in info.resolution_choices}
        labels = [c.label for c in info.resolution_choices]
        self.quality_menu.configure(values=labels)
        if labels:
            self.quality_var.set(labels[0])
        self.container_var.set("MP4")
        self.view_formats_btn.configure(state="normal" if info.formats else "disabled")
        self.download_btn.configure(state="disabled" if info.drm_detected else "normal")

        # Build simple one-click preset buttons based ONLY on real available resolutions
        self._build_presets(info)

        # Load thumbnail asynchronously
        if info.thumbnail_url:
            self.thumb_label.configure(image=None, text="Loading…")
            thumb_url = info.thumbnail_url
            vid_id = info.video_id

            def load_thumb() -> None:
                try:
                    resp = requests.get(thumb_url, timeout=10)
                    if resp.status_code == 200:
                        pil_img = Image.open(BytesIO(resp.content)).convert("RGB")
                        pil_img.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
                        self._ui_queue.put(("thumb_ok", vid_id, pil_img))
                except Exception:
                    self._ui_queue.put(("thumb_err", vid_id, None))

            threading.Thread(target=load_thumb, daemon=True).start()
        else:
            self.thumb_label.configure(image=None, text="No preview")

    def _handle_fetch_err(self, message: str) -> None:
        self._fetching = False
        self.paste_btn.configure(state="normal", text="Paste & Load")
        self.fetch_btn.configure(state="normal")
        self._show_fetch_status(message, is_error=True)

    # ------------------------------------------------------------------
    # Step 2: Simple One-Click Presets & Advanced Toggle
    # ------------------------------------------------------------------
    def _build_presets(self, info: VideoInfo) -> None:
        for child in self.presets_frame.winfo_children():
            child.destroy()
        self._preset_buttons.clear()
        self._presets.clear()

        available_heights = {c.height for c in info.resolution_choices if c.height is not None}
        max_h = info.max_height or 0

        # Always offer Best Video first (clear, no jargon)
        best_lbl = "Best Video"
        if max_h >= 2140:
            best_lbl = f"Best ({max_h}p 4K)"
        elif max_h >= 1060:
            best_lbl = f"Best ({max_h}p HD)"
        elif max_h > 0:
            best_lbl = f"Best ({max_h}p)"
        self._presets.append(QuickPreset("best", best_lbl, DownloadMode.VIDEO, None, "mp4"))

        # Add clean standard quick choices ONLY if they actually exist & differ from max
        for target_h, label in ((1080, "1080p HD"), (720, "720p"), (480, "480p")):
            match = next((h for h in available_heights if abs(h - target_h) <= 16), None)
            if match is not None and abs(match - max_h) > 16:
                self._presets.append(QuickPreset(f"p{target_h}", label, DownloadMode.VIDEO, match, "mp4"))
            if len(self._presets) >= 3:
                break

        # Always offer simple MP3 Audio option
        self._presets.append(QuickPreset("mp3", "Audio (MP3)", DownloadMode.AUDIO, None, "mp3"))

        for idx, preset in enumerate(self._presets):
            btn = ctk.CTkButton(
                self.presets_frame,
                text=preset.label,
                height=36,
                corner_radius=10,
                font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
                command=lambda k=preset.key: self._select_preset(k),
            )
            btn.grid(row=0, column=idx, padx=(0, 8), pady=2)
            self._preset_buttons[preset.key] = btn

        self._select_preset(self._presets[0].key)

    def _select_preset(self, key: str) -> None:
        self._active_preset_key = key
        self._selected_exact_format = None
        self.exact_format_label.grid_forget()

        preset = next((pr for pr in self._presets if pr.key == key), None)
        if preset:
            if preset.mode == DownloadMode.AUDIO:
                self.container_var.set("MP3 (Audio)")
            else:
                self.container_var.set("MP4")
                if preset.height is None and self._current_video:
                    self.quality_var.set(self._current_video.resolution_choices[0].label)
                else:
                    match = next((lbl for lbl, c in self._resolution_map.items() if c.height == preset.height), None)
                    if match:
                        self.quality_var.set(match)

        self._style_preset_buttons()

    def _style_preset_buttons(self) -> None:
        p = self.palette
        for key, btn in self._preset_buttons.items():
            if key == self._active_preset_key:
                btn.configure(fg_color=p.accent, hover_color=p.accent_hover, text_color=p.accent_text)
            else:
                btn.configure(fg_color=p.neutral_btn, hover_color=p.neutral_btn_hover, text_color=p.text)

    def _toggle_advanced(self) -> None:
        self._advanced_open = not self._advanced_open
        if self._advanced_open:
            self.adv_frame.grid(row=4, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 12))
            self.more_btn.configure(text="Fewer options ▾")
        else:
            self.adv_frame.grid_remove()
            self.more_btn.configure(text="More options ▸")

    def _on_adv_quality_changed(self, _value: str) -> None:
        self._active_preset_key = ""
        self._selected_exact_format = None
        self.exact_format_label.grid_forget()
        self._style_preset_buttons()

    def _on_adv_format_changed(self, _value: str) -> None:
        self._active_preset_key = ""
        self._selected_exact_format = None
        self.exact_format_label.grid_forget()
        self._style_preset_buttons()

    def _on_format_selected(self, fmt: FormatOption) -> None:
        self._selected_exact_format = fmt
        self._active_preset_key = ""
        self._style_preset_buttons()
        if not self._advanced_open:
            self._toggle_advanced()
        if fmt.has_video:
            target = fmt.ext.upper() if fmt.ext.lower() in ("mp4", "mkv", "webm") else "MKV"
            self.container_var.set(target)
        else:
            self.container_var.set("M4A (Audio)" if fmt.ext.lower() == "m4a" else "MP3 (Audio)")
        self.exact_format_label.configure(
            text=f"Selected exact format #{fmt.format_id} ({fmt.resolution}, {fmt.ext}, {fmt.size_label})"
        )
        self.exact_format_label.grid(row=1, column=0, columnspan=5, sticky="w", padx=12, pady=(0, 8))

    # ------------------------------------------------------------------
    # Download Action
    # ------------------------------------------------------------------
    def _on_download_clicked(self) -> None:
        video = self._current_video
        if not video:
            return
        if video.drm_detected:
            messagebox.showwarning("Copy Protected", "This video uses DRM and cannot be downloaded.", parent=self)
            return

        output_dir = self.config_manager.config.download_dir
        ok, err = ensure_writable_dir(output_dir)
        if not ok:
            messagebox.showerror("Folder Error", err, parent=self)
            return

        fmt_choice = self.container_var.get()
        is_audio = "Audio" in fmt_choice
        if "MP3" in fmt_choice:
            container = "mp3"
        elif "M4A" in fmt_choice:
            container = "m4a"
        else:
            container = fmt_choice.lower()

        if not self.queue_manager.ffmpeg_status.installed and (not is_audio or container == "mp3"):
            if messagebox.askyesno(
                "Quick Setup Needed",
                "FFmpeg is needed to finish HD/4K videos and MP3 audio.\n\nOpen guided setup now?",
                parent=self,
            ):
                self._open_dependencies_dialog()
                return

        mode = DownloadMode.AUDIO if is_audio else DownloadMode.VIDEO
        height: Optional[int] = None
        quality_label = self.quality_var.get()
        exact_format_id: Optional[str] = None

        if self._selected_exact_format is not None:
            exact_format_id = self._selected_exact_format.format_id
            quality_label = f"Format {exact_format_id} ({self._selected_exact_format.resolution})"
            height = self._selected_exact_format.height
        elif is_audio:
            quality_label = f"Audio ({container.upper()})"
        else:
            choice = self._resolution_map.get(quality_label)
            height = choice.height if choice else None

        job = DownloadJob(
            url=video.url,
            title=video.title,
            output_dir=output_dir,
            mode=mode,
            height=height,
            quality_label=quality_label,
            container=container,
            exact_format_id=exact_format_id,
            audio_quality="0",
            thumbnail_url=video.thumbnail_url,
            video_id=video.video_id,
        )

        if self.config_manager.config.warn_duplicates:
            dup_reason = self.queue_manager.find_duplicate(job)
            if dup_reason:
                if not messagebox.askyesno("Already Downloaded", f"{dup_reason}\n\nDownload it again?", parent=self):
                    return

        self.queue_manager.enqueue(job)

    # ------------------------------------------------------------------
    # Queue UI Sync
    # ------------------------------------------------------------------
    def _drain_ui_queue(self) -> None:
        try:
            while True:
                item = self._ui_queue.get_nowait()
                kind = item[0]
                if kind == "fetch_ok":
                    self._handle_fetch_ok(item[1], item[2])
                elif kind == "fetch_err":
                    self._handle_fetch_err(item[1])
                elif kind == "thumb_ok":
                    _, video_id, pil_img = item
                    if self._current_video and self._current_video.video_id == video_id:
                        self._thumb_image = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                        self.thumb_label.configure(image=self._thumb_image, text="")
                elif kind == "thumb_err":
                    _, video_id, _ = item
                    if self._current_video and self._current_video.video_id == video_id:
                        self.thumb_label.configure(image=None, text="No preview")
                elif kind == "job":
                    _, event, job = item
                    self._sync_job_card(event, job)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(60, self._drain_ui_queue)

    def _sync_job_card(self, event: str, job: DownloadJob) -> None:
        if event == "added":
            self.empty_queue_label.grid_forget()
            card = JobCard(
                self.queue_scroll,
                job=job,
                palette=self.palette,
                on_pause=self.queue_manager.pause_job,
                on_resume=self.queue_manager.resume_or_retry_job,
                on_cancel=self.queue_manager.cancel_job,
                on_open_folder=lambda j: open_folder_or_select_file(j.output_dir, j.output_filepath),
                on_remove=self.queue_manager.remove_job,
            )
            self._job_cards[job.id] = card
            self._repack_job_cards()
        elif event == "updated":
            card = self._job_cards.get(job.id)
            if card and card.winfo_exists():
                card.update_job(job, self.palette)
            if job.status == JobStatus.COMPLETED:
                self._update_folder_display()
        elif event == "removed":
            card = self._job_cards.pop(job.id, None)
            if card and card.winfo_exists():
                card.destroy()
            if not self._job_cards:
                self.empty_queue_label.grid(row=0, column=0, pady=36)
            else:
                self._repack_job_cards()

    def _repack_job_cards(self) -> None:
        jobs = self.queue_manager.get_jobs()
        for idx, job in enumerate(jobs):
            card = self._job_cards.get(job.id)
            if card and card.winfo_exists():
                card.grid(row=idx, column=0, sticky="ew", padx=6, pady=5)

    # ------------------------------------------------------------------
    # Dialogs & Close
    # ------------------------------------------------------------------
    def _open_formats_dialog(self) -> None:
        if not self._current_video:
            return
        FormatsDialog(self, self._current_video, self.palette, self._on_format_selected)

    def _open_dependencies_dialog(self) -> None:
        self.queue_manager.refresh_dependencies()
        self._update_setup_banner()
        DependenciesDialog(
            self,
            self.palette,
            self.queue_manager.ytdlp_status,
            self.queue_manager.ffmpeg_status,
            on_refreshed=self._on_deps_refreshed,
        )

    def _open_settings_dialog(self) -> None:
        SettingsDialog(
            self,
            self.palette,
            self.config_manager,
            on_saved=self._update_folder_display,
            on_open_setup=self._open_dependencies_dialog,
        )

    def _on_close(self) -> None:
        if self.queue_manager.has_active_downloads():
            confirm = messagebox.askyesno(
                "Downloads in Progress",
                "Downloads are still running.\n\nClosing will pause them so you can continue later.\n\nClose StreamFetch?",
                parent=self,
            )
            if not confirm:
                return
        self.queue_manager.shutdown()
        self.destroy()
