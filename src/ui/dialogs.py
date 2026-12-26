"""Dialogs for StreamFetch: Formats Explorer, Dependencies Setup, and Settings."""

from __future__ import annotations

from tkinter import messagebox
from typing import Callable, Optional
import threading
import webbrowser

import customtkinter as ctk

from ..core.config import ConfigManager
from ..core.dependencies import (
    detect_ffmpeg,
    detect_ytdlp,
    get_ffmpeg_install_or_update_command,
    get_ytdlp_update_command,
    run_command_with_output,
)
from ..core.models import DependencyStatus, FormatOption, VideoInfo
from .theme import FONT_FAMILY, Palette


class FormatsDialog(ctk.CTkToplevel):
    """Display all available formats reported by yt-dlp and allow selecting a specific one."""

    def __init__(
        self,
        master: ctk.CTk,
        video: VideoInfo,
        palette: Palette,
        on_select_format: Callable[[FormatOption], None],
    ) -> None:
        super().__init__(master)
        self.title("Available Formats")
        self.geometry("760x500")
        self.minsize(640, 380)
        self.configure(fg_color=palette.bg)
        self.transient(master)
        self.grab_set()
        self.palette = palette
        self._on_select = on_select_format

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text=f"Formats for: {video.title[:70]}",
            font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
            text_color=palette.text,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header,
            text="Select a specific format to download directly, or close to use the simple resolution picker.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text_muted,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=palette.card,
            border_color=palette.border,
            border_width=1,
            corner_radius=12,
        )
        scroll.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 12))
        scroll.grid_columnconfigure(0, weight=1)

        # Column header
        col_hdr = ctk.CTkFrame(scroll, fg_color=palette.badge_bg, corner_radius=8)
        col_hdr.grid(row=0, column=0, sticky="ew", padx=4, pady=(2, 6))
        headers = [("ID", 60), ("Ext", 50), ("Resolution", 95), ("Type", 105), ("Codecs", 145), ("FPS", 45), ("Size", 80), ("", 70)]
        for idx, (label, width) in enumerate(headers):
            ctk.CTkLabel(
                col_hdr,
                text=label,
                width=width,
                anchor="w",
                font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
                text_color=palette.text_muted,
            ).grid(row=0, column=idx, padx=4, pady=6)

        sorted_formats = sorted(
            video.formats,
            key=lambda f: (1 if f.has_video else 0, f.height or 0, f.tbr or 0),
            reverse=True,
        )

        for row_idx, fmt in enumerate(sorted_formats, start=1):
            row = ctk.CTkFrame(scroll, fg_color=palette.card_alt if row_idx % 2 == 0 else "transparent", corner_radius=6)
            row.grid(row=row_idx, column=0, sticky="ew", padx=4, pady=1)

            codecs = f"{fmt.vcodec if fmt.has_video else '-'} / {fmt.acodec if fmt.has_audio else '-'}"
            if len(codecs) > 22:
                codecs = codecs[:20] + "…"
            fps_str = f"{int(fmt.fps)}" if fmt.fps else "—"

            vals = [
                (fmt.format_id, 60),
                (fmt.ext, 50),
                (fmt.resolution, 95),
                (fmt.kind_label, 105),
                (codecs, 145),
                (fps_str, 45),
                (fmt.size_label, 80),
            ]
            for c_idx, (text, width) in enumerate(vals):
                ctk.CTkLabel(
                    row,
                    text=text,
                    width=width,
                    anchor="w",
                    font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                    text_color=palette.text,
                ).grid(row=0, column=c_idx, padx=4, pady=5)

            ctk.CTkButton(
                row,
                text="Use",
                width=60,
                height=24,
                corner_radius=6,
                font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
                fg_color=palette.accent,
                hover_color=palette.accent_hover,
                text_color=palette.accent_text,
                command=lambda f=fmt: self._pick(f),
            ).grid(row=0, column=7, padx=4, pady=4)

        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 14))
        ctk.CTkButton(
            footer,
            text="Close",
            width=96,
            height=32,
            corner_radius=8,
            fg_color=palette.neutral_btn,
            hover_color=palette.neutral_btn_hover,
            text_color=palette.text,
            command=self.destroy,
        ).pack(side="right")

    def _pick(self, fmt: FormatOption) -> None:
        self._on_select(fmt)
        self.destroy()


class DependenciesDialog(ctk.CTkToplevel):
    """Show yt-dlp and FFmpeg status, official setup instructions, and approved update/install actions."""

    def __init__(
        self,
        master: ctk.CTk,
        palette: Palette,
        ytdlp_status: DependencyStatus,
        ffmpeg_status: DependencyStatus,
        on_refreshed: Callable[[DependencyStatus, DependencyStatus], None],
    ) -> None:
        super().__init__(master)
        self.title("Dependencies & Setup")
        self.geometry("680x560")
        self.minsize(600, 480)
        self.configure(fg_color=palette.bg)
        self.transient(master)
        self.grab_set()
        self.palette = palette
        self.ytdlp_status = ytdlp_status
        self.ffmpeg_status = ffmpeg_status
        self.on_refreshed = on_refreshed
        self._busy = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # Header
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 10))
        ctk.CTkLabel(
            hdr,
            text="Dependencies & Guided Setup",
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
            text_color=palette.text,
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            hdr,
            text="StreamFetch only uses official sources (GitHub, PyPI, Microsoft WinGet, and Gyan.dev FFmpeg).",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text_muted,
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        # Status cards
        self.ytdlp_card = self._build_dep_card(row=1, dep_key="ytdlp")
        self.ffmpeg_card = self._build_dep_card(row=2, dep_key="ffmpeg")

        # Output log area
        log_frame = ctk.CTkFrame(self, fg_color=palette.card, border_color=palette.border, border_width=1, corner_radius=12)
        log_frame.grid(row=3, column=0, sticky="nsew", padx=20, pady=(6, 10))
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            log_frame,
            text="Setup Log / Manual Official Commands",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            text_color=palette.text,
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(10, 4))

        self.log_box = ctk.CTkTextbox(
            log_frame,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=palette.input_bg,
            text_color=palette.text,
            corner_radius=8,
        )
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))

        # Footer
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 16))
        self.refresh_btn = ctk.CTkButton(
            footer,
            text="Re-check Dependencies",
            width=160,
            height=34,
            corner_radius=8,
            fg_color=palette.neutral_btn,
            hover_color=palette.neutral_btn_hover,
            text_color=palette.text,
            command=self._refresh,
        )
        self.refresh_btn.pack(side="left")

        ctk.CTkButton(
            footer,
            text="Close",
            width=96,
            height=34,
            corner_radius=8,
            fg_color=palette.accent,
            hover_color=palette.accent_hover,
            text_color=palette.accent_text,
            command=self.destroy,
        ).pack(side="right")

        self._render_cards()
        self._write_default_instructions()

    def _build_dep_card(self, row: int, dep_key: str) -> dict:
        p = self.palette
        card = ctk.CTkFrame(self, fg_color=p.card, border_color=p.border, border_width=1, corner_radius=12)
        card.grid(row=row, column=0, sticky="ew", padx=20, pady=6)
        card.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(card, text="", font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"), text_color=p.text, anchor="w")
        title.grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))

        badge = ctk.CTkLabel(card, text="", font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"), corner_radius=8, padx=8, pady=2)
        badge.grid(row=0, column=1, sticky="e", padx=14, pady=(12, 2))

        details = ctk.CTkLabel(card, text="", font=ctk.CTkFont(family=FONT_FAMILY, size=11), text_color=p.text_muted, anchor="w", justify="left", wraplength=590)
        details.grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 8))

        btn_row = ctk.CTkFrame(card, fg_color="transparent")
        btn_row.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 12))

        action_btn = ctk.CTkButton(
            btn_row,
            text="",
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=p.accent,
            hover_color=p.accent_hover,
            text_color=p.accent_text,
            command=lambda k=dep_key: self._handle_action(k),
        )
        action_btn.pack(side="left", padx=(0, 8))

        site_url = "https://github.com/yt-dlp/yt-dlp/releases" if dep_key == "ytdlp" else "https://www.gyan.dev/ffmpeg/builds/"
        site_btn = ctk.CTkButton(
            btn_row,
            text="Open Official Website",
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            fg_color=p.neutral_btn,
            hover_color=p.neutral_btn_hover,
            text_color=p.text,
            command=lambda u=site_url: webbrowser.open(u),
        )
        site_btn.pack(side="left")

        return {"title": title, "badge": badge, "details": details, "action_btn": action_btn}

    def _render_cards(self) -> None:
        p = self.palette
        for dep_key, status, widgets in (
            ("ytdlp", self.ytdlp_status, self.ytdlp_card),
            ("ffmpeg", self.ffmpeg_status, self.ffmpeg_card),
        ):
            widgets["title"].configure(text=status.name)
            if status.installed:
                widgets["badge"].configure(text=f"Installed ({status.version})", fg_color=p.success_bg, text_color=p.success)
                widgets["details"].configure(text=f"{status.notes}\nPath: {status.path}")
                widgets["action_btn"].configure(text=f"Update {status.name}")
            else:
                widgets["badge"].configure(text="Missing", fg_color=p.danger_bg, text_color=p.danger)
                widgets["details"].configure(text=status.notes)
                widgets["action_btn"].configure(text=f"Install {status.name} (Guided)")

    def _write_default_instructions(self) -> None:
        self._set_log(
            "Manual official commands (PowerShell):\n"
            "  • Install yt-dlp:  winget install --id yt-dlp.yt-dlp -e\n"
            "  • Update yt-dlp:   winget upgrade --id yt-dlp.yt-dlp -e   (or: yt-dlp -U)\n"
            "  • Install FFmpeg:  winget install --id Gyan.FFmpeg -e\n"
            "  • Update FFmpeg:   winget upgrade --id Gyan.FFmpeg -e\n\n"
            "StreamFetch will ALWAYS ask for your permission before running any install or update command."
        )

    def _set_log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.insert("1.0", text)
        self.log_box.configure(state="disabled")

    def _append_log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", "\n" + text)
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.ytdlp_card["action_btn"].configure(state=state)
        self.ffmpeg_card["action_btn"].configure(state=state)
        self.refresh_btn.configure(state=state)

    def _refresh(self) -> None:
        self.ytdlp_status = detect_ytdlp()
        self.ffmpeg_status = detect_ffmpeg()
        self._render_cards()
        self.on_refreshed(self.ytdlp_status, self.ffmpeg_status)
        self._append_log("Re-checked dependencies.")

    def _handle_action(self, dep_key: str) -> None:
        if self._busy:
            return
        if dep_key == "ytdlp":
            cmd, desc = get_ytdlp_update_command(self.ytdlp_status)
            name = "yt-dlp"
        else:
            cmd, desc = get_ffmpeg_install_or_update_command(self.ffmpeg_status)
            name = "FFmpeg"

        if not cmd:
            messagebox.showinfo(f"Manual Setup for {name}", desc, parent=self)
            return

        cmd_preview = " ".join(cmd)
        approved = messagebox.askyesno(
            f"Confirm Official Command for {name}",
            f"{desc}\n\nCommand to run:\n{cmd_preview}\n\nDo you want StreamFetch to run this command now?",
            parent=self,
        )
        if not approved:
            return

        self._set_busy(True)
        self._set_log(f"Running official command:\n> {cmd_preview}\n\nPlease wait...")

        def worker() -> None:
            ok, output = run_command_with_output(cmd, timeout=300)
            def finish() -> None:
                if not self.winfo_exists():
                    return
                self._append_log(output or ("Completed successfully." if ok else "Command failed."))
                self._append_log("\n--- DONE: SUCCESS ---" if ok else "\n--- DONE: FAILED ---")
                self._set_busy(False)
                self._refresh()
            self.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()


class SettingsDialog(ctk.CTkToplevel):
    """Beginner-friendly settings tuned for Dell Inspiron (i3-1115G4 + SSD/HDD)."""

    def __init__(
        self,
        master: ctk.CTk,
        palette: Palette,
        config_manager: ConfigManager,
        on_saved: Callable[[], None],
        on_open_setup: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(master)
        self.title("Settings")
        self.geometry("480x500")
        self.resizable(False, False)
        self.configure(fg_color=palette.bg)
        self.transient(master)
        self.grab_set()
        self.config_manager = config_manager
        self.on_saved = on_saved
        self.on_open_setup = on_open_setup
        cfg = config_manager.config

        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self,
            text="Settings",
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
            text_color=palette.text,
        ).grid(row=0, column=0, sticky="w", padx=22, pady=(18, 10))

        card = ctk.CTkFrame(self, fg_color=palette.card, border_color=palette.border, border_width=1, corner_radius=12)
        card.grid(row=1, column=0, sticky="nsew", padx=22, pady=(0, 12))
        card.grid_columnconfigure(0, weight=1)

        # Max concurrent downloads
        ctk.CTkLabel(
            card,
            text="Simultaneous downloads (1 recommended for HDD & i3 CPU)",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text,
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 4))

        self.concurrent_var = ctk.StringVar(value=str(cfg.max_concurrent))
        ctk.CTkSegmentedButton(
            card,
            values=["1", "2", "3"],
            variable=self.concurrent_var,
            selected_color=palette.accent,
            selected_hover_color=palette.accent_hover,
        ).grid(row=1, column=0, sticky="w", padx=16, pady=(0, 10))

        self.prefer_mp4_var = ctk.BooleanVar(value=cfg.prefer_mp4_compatible)
        ctk.CTkSwitch(
            card,
            text="Prefer H.264/AAC compatible streams when MP4 is selected",
            variable=self.prefer_mp4_var,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text,
            progress_color=palette.accent,
        ).grid(row=2, column=0, sticky="w", padx=16, pady=6)

        self.embed_meta_var = ctk.BooleanVar(value=cfg.embed_metadata)
        ctk.CTkSwitch(
            card,
            text="Embed title & metadata into saved files",
            variable=self.embed_meta_var,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text,
            progress_color=palette.accent,
        ).grid(row=3, column=0, sticky="w", padx=16, pady=6)

        self.embed_thumb_var = ctk.BooleanVar(value=cfg.embed_thumbnail)
        ctk.CTkSwitch(
            card,
            text="Embed cover thumbnail (MP3 / M4A / MP4 / MKV)",
            variable=self.embed_thumb_var,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text,
            progress_color=palette.accent,
        ).grid(row=4, column=0, sticky="w", padx=16, pady=6)

        self.warn_dup_var = ctk.BooleanVar(value=cfg.warn_duplicates)
        ctk.CTkSwitch(
            card,
            text="Warn before downloading duplicate items",
            variable=self.warn_dup_var,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text,
            progress_color=palette.accent,
        ).grid(row=5, column=0, sticky="w", padx=16, pady=6)

        self.auto_fetch_var = ctk.BooleanVar(value=cfg.auto_fetch_on_paste)
        ctk.CTkSwitch(
            card,
            text="Automatically fetch video info when pasting a link",
            variable=self.auto_fetch_var,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text,
            progress_color=palette.accent,
        ).grid(row=6, column=0, sticky="w", padx=16, pady=6)

        self.restrict_var = ctk.BooleanVar(value=cfg.restrict_filenames)
        ctk.CTkSwitch(
            card,
            text="Use ASCII-only filenames (no spaces or special characters)",
            variable=self.restrict_var,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text,
            progress_color=palette.accent,
        ).grid(row=7, column=0, sticky="w", padx=16, pady=(6, 16))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 18))

        if self.on_open_setup is not None:
            ctk.CTkButton(
                btn_row,
                text="Check / Update Tools",
                width=155,
                height=34,
                corner_radius=8,
                fg_color=palette.neutral_btn,
                hover_color=palette.neutral_btn_hover,
                text_color=palette.text,
                command=self._open_setup,
            ).pack(side="left")

        ctk.CTkButton(
            btn_row,
            text="Cancel",
            width=90,
            height=34,
            corner_radius=8,
            fg_color=palette.neutral_btn,
            hover_color=palette.neutral_btn_hover,
            text_color=palette.text,
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            btn_row,
            text="Save",
            width=100,
            height=34,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=palette.accent,
            hover_color=palette.accent_hover,
            text_color=palette.accent_text,
            command=self._save,
        ).pack(side="right")

    def _open_setup(self) -> None:
        cb = self.on_open_setup
        self.destroy()
        if cb:
            cb()

    def _save(self) -> None:
        cfg = self.config_manager.config
        cfg.max_concurrent = int(self.concurrent_var.get())
        cfg.prefer_mp4_compatible = self.prefer_mp4_var.get()
        cfg.embed_metadata = self.embed_meta_var.get()
        cfg.embed_thumbnail = self.embed_thumb_var.get()
        cfg.warn_duplicates = self.warn_dup_var.get()
        cfg.auto_fetch_on_paste = self.auto_fetch_var.get()
        cfg.restrict_filenames = self.restrict_var.get()
        self.config_manager.save(cfg)
        self.on_saved()
        self.destroy()
