"""Background worker for assembling and optimizing GIF files."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from PIL import Image
from PyQt6.QtCore import QThread, pyqtSignal

logger = logging.getLogger(__name__)


class GifEncoder(QThread):
    """Encodes a list of PIL Images into a GIF file asynchronously."""

    progress = pyqtSignal(int)
    finished = pyqtSignal(str, float, float)
    error = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self._frames: list[Image.Image] = []
        self._output_path: str = ""
        self._fps: int = 15
        self._preset: str = "balanced"

    def encode(self, frames: list[Image.Image], output_path: str, fps: int, preset: str = "balanced") -> None:
        """Start the encoding process in this thread."""
        self._frames = frames
        self._output_path = output_path
        self._fps = max(1, fps)
        self._preset = preset
        self.start()

    def run(self) -> None:
        """Thread entry point."""
        if not self._frames:
            self.error.emit("No frames to encode.")
            return

        logger.info("Starting GIF encoding: %d frames, %d FPS", len(self._frames), self._fps)
        start_time = time.perf_counter()

        try:
            duration_ms = int(1000 / self._fps)
            total_duration_sec = len(self._frames) / self._fps

            colors = 256
            if self._preset == "quick":
                colors = 128
            elif self._preset == "high":
                colors = 256

            palette_frames: list[Image.Image] = []
            total_frames = len(self._frames)

            for i, frame in enumerate(self._frames, start=1):
                if self.isInterruptionRequested():
                    self.error.emit("Encoding cancelled.")
                    return

                p_frame = frame.convert("P", palette=Image.Palette.ADAPTIVE, colors=colors)
                palette_frames.append(p_frame)
                self.progress.emit(int((i / total_frames) * 50))

            path = Path(self._output_path)
            path.parent.mkdir(parents=True, exist_ok=True)

            self.progress.emit(60)

            palette_frames[0].save(
                self._output_path,
                save_all=True,
                append_images=palette_frames[1:],
                duration=duration_ms,
                loop=0,
                optimize=True,
                disposal=2,
            )

            self.progress.emit(100)

            file_size_mb = path.stat().st_size / (1024 * 1024)
            encode_time = time.perf_counter() - start_time
            logger.info("Encoding finished in %.1fs. Size: %.1f MB", encode_time, file_size_mb)

            self._frames.clear()
            palette_frames.clear()

            self.finished.emit(self._output_path, file_size_mb, total_duration_sec)

        except Exception as exc:
            logger.exception("GIF encoding failed")
            self.error.emit(f"Encoding failed: {exc}")
