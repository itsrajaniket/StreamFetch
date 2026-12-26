"""Thread-safe download queue manager with pause/resume, cancel, retry, and duplicate detection."""

from __future__ import annotations

from typing import Callable, Optional
import os
import subprocess
import threading
import time

from .config import ConfigManager, ensure_writable_dir
from .dependencies import detect_ffmpeg, detect_ytdlp
from .errors import friendly_error_message
from .models import DependencyStatus, DownloadJob, JobStatus
from .ytdlp_engine import ParsedProgress, build_download_command, run_download_process, terminate_process_tree


class QueueManager:
    """Manages queued, active, paused, completed, and failed download jobs."""

    def __init__(
        self,
        config_manager: ConfigManager,
        on_update: Callable[[str, DownloadJob], None],
    ) -> None:
        self.config_manager = config_manager
        self.on_update = on_update

        self._lock = threading.RLock()
        self._jobs: dict[str, DownloadJob] = {}
        self._order: list[str] = []
        self._processes: dict[str, subprocess.Popen] = {}
        self._cancel_intent: dict[str, JobStatus] = {}  # PAUSED or CANCELLED
        self._active_workers: set[str] = set()
        self._shutting_down = False

        self.ytdlp_status: DependencyStatus = detect_ytdlp()
        self.ffmpeg_status: DependencyStatus = detect_ffmpeg()
        self._history: list[dict] = self.config_manager.load_history()

    def refresh_dependencies(self) -> tuple[DependencyStatus, DependencyStatus]:
        self.ytdlp_status = detect_ytdlp()
        self.ffmpeg_status = detect_ffmpeg()
        return self.ytdlp_status, self.ffmpeg_status

    def get_jobs(self) -> list[DownloadJob]:
        with self._lock:
            return [self._jobs[jid] for jid in self._order if jid in self._jobs]

    def get_job(self, job_id: str) -> Optional[DownloadJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def has_active_downloads(self) -> bool:
        with self._lock:
            return any(
                self._jobs[jid].status in (JobStatus.DOWNLOADING, JobStatus.PROCESSING, JobStatus.QUEUED)
                for jid in self._order
                if jid in self._jobs
            )

    def find_duplicate(self, candidate: DownloadJob) -> Optional[str]:
        """Return a human-readable reason if an identical job already exists or completed."""
        key = candidate.dedupe_key
        with self._lock:
            for job in self._jobs.values():
                if job.dedupe_key == key and job.status != JobStatus.CANCELLED:
                    if job.status in (JobStatus.QUEUED, JobStatus.DOWNLOADING, JobStatus.PROCESSING):
                        return f"'{job.title}' ({job.format_summary}) is already in your download queue."
                    if job.status == JobStatus.PAUSED:
                        return f"'{job.title}' ({job.format_summary}) is paused in your queue. You can click Resume instead."
                    if job.status == JobStatus.COMPLETED:
                        if job.output_filepath and os.path.exists(job.output_filepath):
                            return f"'{job.title}' ({job.format_summary}) was already downloaded to your folder."
                        return f"'{job.title}' ({job.format_summary}) was already completed in this session."

            for item in reversed(self._history):
                hist_url = str(item.get("url") or "").strip().rstrip("/")
                hist_mode = str(item.get("mode") or "")
                hist_height = str(item.get("height")) if item.get("height") is not None else "best"
                hist_container = str(item.get("container") or "").lower()
                hist_fmt = str(item.get("exact_format_id") or "")
                if (hist_url, hist_mode, hist_height, hist_container, hist_fmt) == key:
                    if item.get("status") == JobStatus.COMPLETED.value:
                        fp = str(item.get("output_filepath") or "")
                        if fp and os.path.exists(fp):
                            return f"'{item.get('title', 'This video')}' ({candidate.format_summary}) is already saved on disk."
        return None

    def enqueue(self, job: DownloadJob) -> None:
        with self._lock:
            job.status = JobStatus.QUEUED
            job.stage_text = "Waiting in queue..."
            job.error_message = ""
            self._jobs[job.id] = job
            self._order.insert(0, job.id)
        self._emit("added", job)
        self._schedule()

    def pause_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if job.status == JobStatus.QUEUED:
                job.status = JobStatus.PAUSED
                job.stage_text = "Paused — click Resume to continue"
                job.speed_text = ""
                job.eta_text = ""
                self._emit("updated", job)
                return
            if job.status in (JobStatus.DOWNLOADING, JobStatus.PROCESSING):
                self._cancel_intent[job_id] = JobStatus.PAUSED
                job.stage_text = "Pausing (keeping partial file)..."
                proc = self._processes.get(job_id)
                if proc:
                    terminate_process_tree(proc)
                self._emit("updated", job)

    def cancel_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if job.status in (JobStatus.QUEUED, JobStatus.PAUSED):
                job.status = JobStatus.CANCELLED
                job.stage_text = "Cancelled"
                job.speed_text = ""
                job.eta_text = ""
                self._emit("updated", job)
                return
            if job.status in (JobStatus.DOWNLOADING, JobStatus.PROCESSING):
                self._cancel_intent[job_id] = JobStatus.CANCELLED
                job.stage_text = "Cancelling..."
                proc = self._processes.get(job_id)
                if proc:
                    terminate_process_tree(proc)
                self._emit("updated", job)

    def resume_or_retry_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if job.status not in (JobStatus.PAUSED, JobStatus.FAILED, JobStatus.CANCELLED):
                return
            self._cancel_intent.pop(job_id, None)
            job.status = JobStatus.QUEUED
            job.error_message = ""
            job.speed_text = ""
            job.eta_text = ""
            job.stage_text = "Waiting to resume..." if job.progress > 0 else "Waiting in queue..."
        self._emit("updated", job)
        self._schedule()

    def remove_job(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            if job.status in (JobStatus.DOWNLOADING, JobStatus.PROCESSING):
                self._cancel_intent[job_id] = JobStatus.CANCELLED
                proc = self._processes.get(job_id)
                if proc:
                    terminate_process_tree(proc)
            self._jobs.pop(job_id, None)
            if job_id in self._order:
                self._order.remove(job_id)
        self._emit("removed", job)

    def clear_finished(self) -> None:
        removed: list[DownloadJob] = []
        with self._lock:
            keep: list[str] = []
            for jid in self._order:
                job = self._jobs.get(jid)
                if job and job.status in (JobStatus.COMPLETED, JobStatus.CANCELLED):
                    removed.append(job)
                    self._jobs.pop(jid, None)
                else:
                    keep.append(jid)
            self._order = keep
        for job in removed:
            self._emit("removed", job)

    def shutdown(self) -> None:
        with self._lock:
            self._shutting_down = True
            procs = list(self._processes.items())
            for jid, _ in procs:
                self._cancel_intent[jid] = JobStatus.PAUSED
        for _, proc in procs:
            terminate_process_tree(proc)

    def _schedule(self) -> None:
        with self._lock:
            if self._shutting_down:
                return
            max_conc = max(1, int(self.config_manager.config.max_concurrent))
            available_slots = max_conc - len(self._active_workers)
            if available_slots <= 0:
                return

            # Start oldest queued jobs first (order list is newest-first for UI display).
            queued = [
                self._jobs[jid]
                for jid in reversed(self._order)
                if jid in self._jobs
                and self._jobs[jid].status == JobStatus.QUEUED
                and jid not in self._active_workers
            ]
            for job in queued[:available_slots]:
                self._active_workers.add(job.id)
                thread = threading.Thread(target=self._run_job, args=(job.id,), daemon=True)
                thread.start()

    def _run_job(self, job_id: str) -> None:
        try:
            with self._lock:
                job = self._jobs.get(job_id)
                if not job or self._shutting_down:
                    return
                self._cancel_intent.pop(job_id, None)
                job.status = JobStatus.DOWNLOADING
                job.stage_text = "Starting download..."
                job.stream_index = 0
            self._emit("updated", job)

            # Check folder writability before starting
            writable, write_err = ensure_writable_dir(job.output_dir)
            if not writable:
                self._fail_job(job, write_err)
                return

            if not self.ytdlp_status.installed:
                self.refresh_dependencies()
            if not self.ytdlp_status.installed:
                self._fail_job(job, "yt-dlp is not installed. Open Setup to install yt-dlp first.")
                return

            cmd = build_download_command(
                job=job,
                ytdlp_status=self.ytdlp_status,
                ffmpeg_status=self.ffmpeg_status,
                config=self.config_manager.config,
            )

            last_emit = [0.0]

            def on_progress(p: ParsedProgress) -> None:
                with self._lock:
                    if job_id in self._cancel_intent:
                        return
                    job.status = JobStatus.DOWNLOADING
                    if p.status == "downloading":
                        # When merging separate video + audio streams, track smoothly.
                        if job.progress > 95 and p.percent < 5 and job.stream_index == 0:
                            job.stream_index = 1
                        job.progress = p.percent
                        job.downloaded_bytes = p.downloaded_bytes
                        if p.total_bytes:
                            job.total_bytes = p.total_bytes
                        job.speed_text = p.speed_text
                        job.eta_text = p.eta_text
                        job.stage_text = (
                            "Downloading audio stream..." if job.stream_index == 1 else "Downloading..."
                        )
                    elif p.status == "finished":
                        job.progress = 100.0
                        job.speed_text = ""
                        job.eta_text = ""
                        job.stage_text = "Stream downloaded, preparing next step..."
                now = time.monotonic()
                if p.status == "finished" or now - last_emit[0] >= 0.12:
                    last_emit[0] = now
                    self._emit("updated", job)

            def on_postprocess(status: str, pp_name: str) -> None:
                with self._lock:
                    if job_id in self._cancel_intent:
                        return
                    job.status = JobStatus.PROCESSING
                    job.speed_text = ""
                    job.eta_text = ""
                    nice_pp = _friendly_postprocessor_name(pp_name)
                    job.stage_text = f"{nice_pp}..." if status != "finished" else "Finalizing file..."
                self._emit("updated", job)

            def on_output_file(fp: str) -> None:
                with self._lock:
                    job.output_filepath = fp

            def on_process_created(proc: subprocess.Popen) -> None:
                with self._lock:
                    self._processes[job_id] = proc

            def is_cancelled() -> bool:
                with self._lock:
                    return job_id in self._cancel_intent or self._shutting_down

            returncode, raw_output = run_download_process(
                cmd=cmd,
                on_progress=on_progress,
                on_postprocess=on_postprocess,
                on_output_file=on_output_file,
                on_process_created=on_process_created,
                is_cancelled=is_cancelled,
            )

            with self._lock:
                self._processes.pop(job_id, None)
                intent = self._cancel_intent.pop(job_id, None)

                if intent == JobStatus.PAUSED:
                    job.status = JobStatus.PAUSED
                    job.speed_text = ""
                    job.eta_text = ""
                    job.stage_text = "Paused — click Resume to continue"
                elif intent == JobStatus.CANCELLED:
                    job.status = JobStatus.CANCELLED
                    job.speed_text = ""
                    job.eta_text = ""
                    job.stage_text = "Cancelled"
                elif returncode == 0:
                    job.status = JobStatus.COMPLETED
                    job.progress = 100.0
                    job.speed_text = ""
                    job.eta_text = ""
                    job.completed_at = time.time()
                    if job.output_filepath and os.path.exists(job.output_filepath):
                        job.stage_text = "Completed"
                    else:
                        job.stage_text = "Completed (file already existed or saved in folder)"
                    self._record_history(job)
                else:
                    job.status = JobStatus.FAILED
                    job.speed_text = ""
                    job.eta_text = ""
                    job.error_message = friendly_error_message(raw_output)
                    job.stage_text = "Failed"

            self._emit("updated", job)
        except Exception as exc:
            with self._lock:
                job = self._jobs.get(job_id)
            if job:
                self._fail_job(job, friendly_error_message(str(exc)))
        finally:
            with self._lock:
                self._processes.pop(job_id, None)
                self._active_workers.discard(job_id)
            self._schedule()

    def _fail_job(self, job: DownloadJob, message: str) -> None:
        with self._lock:
            job.status = JobStatus.FAILED
            job.speed_text = ""
            job.eta_text = ""
            job.error_message = message
            job.stage_text = "Failed"
        self._emit("updated", job)

    def _record_history(self, job: DownloadJob) -> None:
        self._history.append(job.to_history_dict())
        self.config_manager.save_history(self._history)

    def _emit(self, event: str, job: DownloadJob) -> None:
        try:
            self.on_update(event, job)
        except Exception:
            pass


def _friendly_postprocessor_name(name: str) -> str:
    mapping = {
        "Merger": "Merging video and audio with FFmpeg",
        "FFmpegMerger": "Merging video and audio with FFmpeg",
        "ExtractAudio": "Extracting audio with FFmpeg",
        "FFmpegExtractAudio": "Converting audio with FFmpeg",
        "VideoRemuxer": "Remuxing container without re-encoding",
        "FFmpegVideoRemuxer": "Remuxing container without re-encoding",
        "EmbedThumbnail": "Embedding thumbnail",
        "Metadata": "Writing metadata",
        "FFmpegMetadata": "Writing metadata",
        "FixupM4a": "Optimizing M4A container",
        "FixupM3u8": "Finalizing stream",
    }
    return mapping.get(name, f"Processing ({name})" if name else "Processing")
