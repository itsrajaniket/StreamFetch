"""Simple, friendly queue item card widget."""

from __future__ import annotations

from typing import Callable
import os
import subprocess
import sys

import customtkinter as ctk

from ..core.models import DownloadJob, JobStatus
from .theme import FONT_FAMILY, Palette


def _open_file(filepath: str) -> None:
    try:
        if filepath and os.path.exists(filepath):
            if sys.platform == "win32":
                os.startfile(os.path.normpath(filepath))
            else:
                subprocess.Popen(["xdg-open", filepath])
    except Exception:
        pass


class JobCard(ctk.CTkFrame):
    def __init__(
        self,
        master: ctk.CTkBaseClass,
        job: DownloadJob,
        palette: Palette,
        on_pause: Callable[[str], None],
        on_resume: Callable[[str], None],
        on_cancel: Callable[[str], None],
        on_open_folder: Callable[[DownloadJob], None],
        on_remove: Callable[[str], None],
    ) -> None:
        super().__init__(
            master,
            fg_color=palette.card_alt,
            border_color=palette.border,
            border_width=1,
            corner_radius=12,
        )
        self.job_id = job.id
        self.palette = palette
        self._on_pause = on_pause
        self._on_resume = on_resume
        self._on_cancel = on_cancel
        self._on_open_folder = on_open_folder
        self._on_remove = on_remove
        self._current_job = job

        self.grid_columnconfigure(0, weight=1)

        # Title + friendly status badge
        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
        top_row.grid_columnconfigure(0, weight=1)

        self.title_label = ctk.CTkLabel(
            top_row,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            text_color=palette.text,
            anchor="w",
        )
        self.title_label.grid(row=0, column=0, sticky="ew", padx=(0, 10))

        self.status_badge = ctk.CTkLabel(
            top_row,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            corner_radius=8,
            padx=10,
            pady=3,
        )
        self.status_badge.grid(row=0, column=1, sticky="e")

        # Progress bar
        self.progress_bar = ctk.CTkProgressBar(
            self,
            height=9,
            corner_radius=5,
            fg_color=palette.border,
            progress_color=palette.accent,
        )
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 6))

        # Friendly single-line status + action buttons
        bottom_row = ctk.CTkFrame(self, fg_color="transparent")
        bottom_row.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 10))
        bottom_row.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(
            bottom_row,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=palette.text_muted,
            anchor="w",
        )
        self.status_label.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.btns_frame = ctk.CTkFrame(bottom_row, fg_color="transparent")
        self.btns_frame.grid(row=0, column=1, sticky="e")

        self.btn_pause = ctk.CTkButton(
            self.btns_frame,
            text="Pause",
            width=70,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            fg_color=palette.neutral_btn,
            hover_color=palette.neutral_btn_hover,
            text_color=palette.text,
            command=lambda: self._on_pause(self.job_id),
        )
        self.btn_resume = ctk.CTkButton(
            self.btns_frame,
            text="Resume",
            width=78,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=palette.accent,
            hover_color=palette.accent_hover,
            text_color=palette.accent_text,
            command=lambda: self._on_resume(self.job_id),
        )
        self.btn_cancel = ctk.CTkButton(
            self.btns_frame,
            text="Cancel",
            width=70,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            fg_color=palette.danger_bg,
            hover_color=palette.danger_hover,
            text_color=palette.danger,
            command=lambda: self._on_cancel(self.job_id),
        )
        self.btn_play = ctk.CTkButton(
            self.btns_frame,
            text="Play / Open",
            width=96,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=palette.accent,
            hover_color=palette.accent_hover,
            text_color=palette.accent_text,
            command=lambda: _open_file(self._current_job.output_filepath),
        )
        self.btn_open = ctk.CTkButton(
            self.btns_frame,
            text="Show Folder",
            width=96,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            fg_color=palette.success_bg,
            hover_color=palette.success,
            text_color=palette.success,
            command=lambda: self._on_open_folder(self._current_job),
        )
        self.btn_remove = ctk.CTkButton(
            self.btns_frame,
            text="✕",
            width=30,
            height=30,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            fg_color=palette.neutral_btn,
            hover_color=palette.neutral_btn_hover,
            text_color=palette.text_muted,
            command=lambda: self._on_remove(self.job_id),
        )

        # Error line (shown only when failed)
        self.error_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=palette.danger,
            anchor="w",
            justify="left",
            wraplength=680,
        )

        self.update_job(job, palette)

    def update_palette(self, palette: Palette) -> None:
        self.palette = palette
        self.configure(fg_color=palette.card_alt, border_color=palette.border)
        self.title_label.configure(text_color=palette.text)
        self.status_label.configure(text_color=palette.text_muted)
        self.error_label.configure(text_color=palette.danger)
        self.progress_bar.configure(fg_color=palette.border)
        self.btn_pause.configure(fg_color=palette.neutral_btn, hover_color=palette.neutral_btn_hover, text_color=palette.text)
        self.btn_resume.configure(fg_color=palette.accent, hover_color=palette.accent_hover, text_color=palette.accent_text)
        self.btn_cancel.configure(fg_color=palette.danger_bg, hover_color=palette.danger_hover, text_color=palette.danger)
        self.btn_play.configure(fg_color=palette.accent, hover_color=palette.accent_hover, text_color=palette.accent_text)
        self.btn_open.configure(fg_color=palette.success_bg, hover_color=palette.success, text_color=palette.success)
        self.btn_remove.configure(fg_color=palette.neutral_btn, hover_color=palette.neutral_btn_hover, text_color=palette.text_muted)
        self.update_job(self._current_job, palette)

    def update_job(self, job: DownloadJob, palette: Palette | None = None) -> None:
        if palette is not None:
            self.palette = palette
        p = self.palette
        self._current_job = job

        display_title = job.title if len(job.title) <= 68 else job.title[:65] + "..."
        self.title_label.configure(text=display_title)

        status_styles = {
            JobStatus.QUEUED: ("Waiting", p.badge_bg, p.text_muted, p.accent),
            JobStatus.DOWNLOADING: (f"{job.progress:.0f}%" if job.progress > 0 else "Starting", p.badge_bg, p.accent, p.accent),
            JobStatus.PROCESSING: ("Finishing", p.warning_bg, p.warning, p.warning),
            JobStatus.PAUSED: ("Paused", p.warning_bg, p.warning, p.warning),
            JobStatus.CANCELLED: ("Cancelled", p.badge_bg, p.text_muted, p.text_muted),
            JobStatus.COMPLETED: ("Done ✓", p.success_bg, p.success, p.success),
            JobStatus.FAILED: ("Couldn't download", p.danger_bg, p.danger, p.danger),
        }
        badge_text, badge_bg, badge_fg, bar_color = status_styles.get(
            job.status, (job.status.value, p.badge_bg, p.text, p.accent)
        )
        self.status_badge.configure(text=badge_text, fg_color=badge_bg, text_color=badge_fg)

        self.progress_bar.configure(progress_color=bar_color)
        self.progress_bar.set(max(0.0, min(1.0, job.progress / 100.0)))

        # Friendly plain-English line
        if job.status == JobStatus.DOWNLOADING:
            bits = [job.quality_label if job.mode.value == "video" else f"Audio ({job.container.upper()})"]
            if job.eta_text:
                bits.append(f"{job.eta_text} left")
            elif job.speed_text:
                bits.append(job.speed_text)
            if job.bytes_label:
                bits.append(job.bytes_label)
            self.status_label.configure(text="  •  ".join(bits))
        elif job.status == JobStatus.PROCESSING:
            self.status_label.configure(text="Putting video & audio together — almost done...")
        elif job.status == JobStatus.COMPLETED:
            self.status_label.configure(text=f"Saved!  •  {job.format_summary}")
        elif job.status == JobStatus.PAUSED:
            self.status_label.configure(text="Paused — click Resume anytime to continue.")
        elif job.status == JobStatus.QUEUED:
            self.status_label.configure(text=f"Waiting its turn  •  {job.format_summary}")
        else:
            self.status_label.configure(text=job.stage_text)

        if job.error_message and job.status == JobStatus.FAILED:
            self.error_label.configure(text=job.error_message)
            self.error_label.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 10))
        else:
            self.error_label.grid_forget()

        for btn in (self.btn_pause, self.btn_resume, self.btn_cancel, self.btn_play, self.btn_open, self.btn_remove):
            btn.pack_forget()

        if job.status in (JobStatus.QUEUED, JobStatus.DOWNLOADING):
            self.btn_pause.pack(side="left", padx=(0, 6))
            self.btn_cancel.pack(side="left")
        elif job.status == JobStatus.PROCESSING:
            self.btn_cancel.pack(side="left")
        elif job.status == JobStatus.PAUSED:
            self.btn_resume.configure(text="Resume")
            self.btn_resume.pack(side="left", padx=(0, 6))
            self.btn_remove.pack(side="left")
        elif job.status in (JobStatus.FAILED, JobStatus.CANCELLED):
            self.btn_resume.configure(text="Try Again")
            self.btn_resume.pack(side="left", padx=(0, 6))
            self.btn_remove.pack(side="left")
        elif job.status == JobStatus.COMPLETED:
            if job.output_filepath and os.path.exists(job.output_filepath):
                self.btn_play.pack(side="left", padx=(0, 6))
            self.btn_open.pack(side="left", padx=(0, 6))
            self.btn_remove.pack(side="left")
