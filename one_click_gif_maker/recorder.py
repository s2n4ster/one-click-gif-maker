"""Screen region recorder — captures frames in a worker thread."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mss import mss
from PIL import Image
from PyQt6.QtCore import QObject, QMutex, QMutexLocker, pyqtSignal

logger = logging.getLogger(__name__)

# Downscale size for duplicate detection hash
_HASH_SIZE = 8
# Default memory ceiling in bytes (512 MB)
_MAX_MEMORY_BYTES = 512 * 1024 * 1024
# Rough estimate: 1 RGB pixel ≈ 3 bytes
_BYTES_PER_PIXEL = 3


@dataclass
class CaptureSpec:
    """Parameters for a recording session."""

    left: int
    top: int
    width: int
    height: int
    fps: int = 15
    max_duration: int = 60
    capture_cursor: bool = True
    max_memory_bytes: int = _MAX_MEMORY_BYTES


@dataclass
class FrameEntry:
    """A captured frame stored in memory or flushed to disk."""

    image: Image.Image | None = None
    path: Path | None = None
    size_bytes: int = 0

    def get_image(self) -> Image.Image:
        """Return the PIL Image, loading from disk if needed."""
        if self.image is not None:
            return self.image
        if self.path is not None and self.path.exists():
            img = Image.open(self.path)
            img.load()
            return img
        raise RuntimeError("Frame data lost")


class Recorder(QObject):
    """Captures screen frames at a configured FPS.

    Designed to be moved to a QThread via moveToThread().
    Call start_recording() from the thread's started signal.
    Control via pause() / resume() / stop() from the main thread.
    """

    # (frame_count, elapsed_seconds, estimated_size_mb)
    frame_captured = pyqtSignal(int, float, float)
    recording_stopped = pyqtSignal(list)  # list[FrameEntry]
    memory_warning = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(
        self,
        spec: CaptureSpec,
        cursor_provider: Any | None = None,
        temp_dir: Path | None = None,
    ) -> None:
        super().__init__()
        self._spec = spec
        self._cursor_provider = cursor_provider
        self._temp_dir = temp_dir or Path.home() / ".cache" / "one-click-gif-maker" / "frames"

        self._frames: list[FrameEntry] = []
        self._total_bytes: int = 0
        self._prev_hash: bytes = b""

        self._running = False
        self._paused = False
        self._mutex = QMutex()

        self._start_time: float = 0.0
        self._elapsed: float = 0.0
        self._pause_start: float = 0.0
        self._total_paused: float = 0.0

    # ------------------------------------------------------------------
    # Public control methods (called from main thread)
    # ------------------------------------------------------------------

    def start_recording(self) -> None:
        """Begin the capture loop. Call from QThread.started signal."""
        self._running = True
        self._paused = False
        self._total_paused = 0.0
        self._start_time = time.perf_counter()
        logger.info(
            "Recording started: %dx%d @ %d FPS (max %ds)",
            self._spec.width,
            self._spec.height,
            self._spec.fps,
            self._spec.max_duration,
        )
        try:
            self._capture_loop()
        except Exception as exc:
            logger.exception("Recording failed")
            self.error.emit(str(exc))

    def stop(self) -> None:
        """Signal the capture loop to stop."""
        with QMutexLocker(self._mutex):
            self._running = False
        logger.info("Recording stop requested")

    def pause(self) -> None:
        """Pause frame capture (timer keeps counting)."""
        with QMutexLocker(self._mutex):
            if not self._paused:
                self._paused = True
                self._pause_start = time.perf_counter()
        logger.info("Recording paused")

    def resume(self) -> None:
        """Resume frame capture after pause."""
        with QMutexLocker(self._mutex):
            if self._paused:
                self._total_paused += time.perf_counter() - self._pause_start
                self._paused = False
        logger.info("Recording resumed")

    @property
    def frames(self) -> list[FrameEntry]:
        """Access captured frames (after recording_stopped)."""
        return self._frames

    # ------------------------------------------------------------------
    # Capture loop
    # ------------------------------------------------------------------

    def _capture_loop(self) -> None:
        monitor = {
            "left": self._spec.left,
            "top": self._spec.top,
            "width": self._spec.width,
            "height": self._spec.height,
        }
        interval = 1.0 / max(1, self._spec.fps)
        next_frame = time.perf_counter()

        with mss() as sct:
            while True:
                # Check running flag
                with QMutexLocker(self._mutex):
                    if not self._running:
                        break
                    paused = self._paused

                # Elapsed time (excluding paused intervals)
                now = time.perf_counter()
                self._elapsed = now - self._start_time - self._total_paused
                if paused:
                    self._elapsed -= now - self._pause_start

                # Auto-stop at max duration
                if self._elapsed >= self._spec.max_duration:
                    logger.info("Max duration reached (%.1fs)", self._elapsed)
                    break

                # If paused, sleep briefly and continue
                if paused:
                    time.sleep(0.05)
                    continue

                # Frame timing
                if now < next_frame:
                    sleep_time = next_frame - now
                    if sleep_time > 0:
                        time.sleep(sleep_time)
                now = time.perf_counter()
                next_frame = now + interval

                # Capture
                shot = sct.grab(monitor)
                frame = Image.frombytes("RGB", shot.size, shot.rgb)

                # Composite cursor
                if self._spec.capture_cursor and self._cursor_provider is not None:
                    frame = self._composite_cursor(frame)

                # Duplicate detection
                if self._is_duplicate(frame):
                    continue

                # Store frame
                entry = self._store_frame(frame)
                self._frames.append(entry)

                # Emit progress
                est_mb = self._total_bytes / (1024 * 1024)
                self.frame_captured.emit(len(self._frames), self._elapsed, est_mb)

        # Done
        logger.info(
            "Recording finished: %d frames, %.1fs, ~%.1f MB",
            len(self._frames),
            self._elapsed,
            self._total_bytes / (1024 * 1024),
        )
        self.recording_stopped.emit(self._frames)

    # ------------------------------------------------------------------
    # Frame processing helpers
    # ------------------------------------------------------------------

    def _composite_cursor(self, frame: Image.Image) -> Image.Image:
        """Overlay the cursor sprite onto the frame."""
        if self._cursor_provider is None:
            return frame
        try:
            result = self._cursor_provider.composite(
                frame,
                offset_x=self._spec.left,
                offset_y=self._spec.top,
            )
            return result if result is not None else frame
        except Exception:
            logger.debug("Cursor compositing failed, skipping", exc_info=True)
            return frame

    def _is_duplicate(self, frame: Image.Image) -> bool:
        """Fast perceptual duplicate check via downscaled hash."""
        small = frame.resize((_HASH_SIZE, _HASH_SIZE), Image.Resampling.NEAREST)
        frame_hash = small.tobytes()
        if frame_hash == self._prev_hash:
            return True
        self._prev_hash = frame_hash
        return False

    def _store_frame(self, frame: Image.Image) -> FrameEntry:
        """Store frame in memory or flush to disk if memory limit approached."""
        frame_bytes = frame.width * frame.height * _BYTES_PER_PIXEL

        # Check if we need to flush old frames to disk
        if self._total_bytes + frame_bytes > self._spec.max_memory_bytes:
            self._flush_oldest_to_disk()
            self.memory_warning.emit()

        self._total_bytes += frame_bytes
        return FrameEntry(image=frame, size_bytes=frame_bytes)

    def _flush_oldest_to_disk(self) -> None:
        """Save the oldest in-memory frames to temp files to free RAM."""
        self._temp_dir.mkdir(parents=True, exist_ok=True)
        flushed = 0
        for entry in self._frames:
            if entry.image is not None and entry.path is None:
                path = self._temp_dir / f"frame_{id(entry)}.png"
                entry.image.save(path, "PNG")
                freed = entry.size_bytes
                entry.path = path
                entry.image = None
                self._total_bytes -= freed
                flushed += 1
                # Free ~25% of memory per flush cycle
                if self._total_bytes < self._spec.max_memory_bytes * 0.75:
                    break
        logger.info("Flushed %d frames to disk, memory now ~%.1f MB",
                     flushed, self._total_bytes / (1024 * 1024))

    def cleanup_temp_files(self) -> None:
        """Remove any temporary frame files from disk."""
        for entry in self._frames:
            if entry.path is not None and entry.path.exists():
                try:
                    entry.path.unlink()
                except OSError:
                    logger.debug("Failed to delete temp frame: %s", entry.path)
        if self._temp_dir.exists():
            try:
                self._temp_dir.rmdir()
            except OSError:
                pass
