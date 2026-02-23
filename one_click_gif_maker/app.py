"""Main application controller, tray UI, and recording/encoding orchestration."""

from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image
from PyQt6.QtCore import QObject, QRect, QThread, QTimer, QUrl, pyqtSlot
from PyQt6.QtGui import QAction, QDesktopServices, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QStyle, QSystemTrayIcon

from .clipboard_utils import copy_gif_to_clipboard
from .config import Config
from .constants import APP_NAME
from .countdown_overlay import CountdownOverlay
from .encoder import GifEncoder
from .floating_bar import FloatingBar
from .hotkey_capture_dialog import HotkeyCaptureDialog
from .hotkeys import HotkeyManager
from .notification import Notification
from .overlay import Overlay
from .recorder import CaptureSpec, FrameEntry, Recorder

logger = logging.getLogger(__name__)


class AppController(QObject):
    """Coordinates hotkey -> overlay -> countdown -> recording -> encoding -> result."""

    def __init__(self, app: QApplication, config: Config | None = None) -> None:
        super().__init__()
        self.app = app
        self.config = config or Config.load()

        self._busy = False
        self._selected_rect: QRect | None = None
        self._overlay: Overlay | None = None
        self._countdown_overlay: CountdownOverlay | None = None

        self._recorder_thread: QThread | None = None
        self._recorder: Recorder | None = None
        self._encoder: GifEncoder | None = None
        self._frames_for_encode: list[Image.Image] = []

        self._hotkey_action: QAction | None = None

        self.hotkeys = HotkeyManager(self.config.hotkey)
        self.hotkeys.activated.connect(self._on_hotkey)

        self.floating_bar = FloatingBar()
        self.floating_bar.pause_clicked.connect(self.pause_recording)
        self.floating_bar.resume_clicked.connect(self.resume_recording)
        self.floating_bar.stop_clicked.connect(self.stop_recording)
        self.floating_bar.cancel_clicked.connect(self.cancel_recording)

        self.notification = Notification()

        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(self._default_icon())
        self.tray.setContextMenu(self._build_menu())
        self._refresh_tray_texts()
        self.tray.show()

    def start(self) -> None:
        self.hotkeys.start()
        self._notify("Ready", f"Press {self.hotkeys.hotkey} to capture")

    def shutdown(self) -> None:
        self.hotkeys.stop()
        self.cancel_recording()
        if self._encoder is not None and self._encoder.isRunning():
            self._encoder.requestInterruption()
            self._encoder.wait(2000)

    def _build_menu(self) -> QMenu:
        menu = QMenu()

        action_capture = QAction("Create GIF Now", menu)
        action_capture.triggered.connect(self._begin_capture)
        menu.addAction(action_capture)

        self._hotkey_action = QAction("", menu)
        self._hotkey_action.triggered.connect(self._set_hotkey)
        menu.addAction(self._hotkey_action)

        action_open = QAction("Open Output Folder", menu)
        action_open.triggered.connect(self._open_output_folder)
        menu.addAction(action_open)

        menu.addSeparator()

        action_quit = QAction("Quit", menu)
        action_quit.triggered.connect(self.app.quit)
        menu.addAction(action_quit)

        return menu

    def _default_icon(self) -> QIcon:
        return self.app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)

    def _on_hotkey(self) -> None:
        QTimer.singleShot(0, self._begin_capture)

    @pyqtSlot()
    def _begin_capture(self) -> None:
        if self._busy:
            self._notify("Busy", "Capture already in progress")
            return

        self._overlay = Overlay()
        self._overlay.selection_confirmed.connect(self._on_region_selected)
        self._overlay.cancelled.connect(self._on_cancelled)
        self._overlay.start_selection()

    @pyqtSlot(QRect)
    def _on_region_selected(self, global_rect: QRect) -> None:
        self._selected_rect = global_rect
        self._busy = True

        virtual = self._virtual_geometry()
        self._countdown_overlay = CountdownOverlay(
            virtual_geometry=virtual,
            target_rect_global=global_rect,
            seconds=max(1, self.config.countdown_seconds),
        )
        self._countdown_overlay.finished.connect(self._start_recording)
        self._countdown_overlay.cancelled.connect(self._on_cancelled)
        self._countdown_overlay.start()

    @pyqtSlot()
    def _start_recording(self) -> None:
        if self._selected_rect is None:
            self._on_cancelled()
            return

        rect = self._selected_rect
        spec = CaptureSpec(
            left=rect.x(),
            top=rect.y(),
            width=rect.width(),
            height=rect.height(),
            fps=self.config.fps,
            max_duration=self.config.max_duration,
            capture_cursor=self.config.capture_cursor,
        )

        self._recorder_thread = QThread(self)
        self._recorder = Recorder(spec)
        self._recorder.moveToThread(self._recorder_thread)

        self._recorder_thread.started.connect(self._recorder.start_recording)
        self._recorder.frame_captured.connect(self.floating_bar.update_stats)
        self._recorder.recording_stopped.connect(self._on_recording_finished)
        self._recorder.error.connect(self._on_worker_error)

        self._recorder.recording_stopped.connect(self._recorder_thread.quit)
        self._recorder.error.connect(self._recorder_thread.quit)
        self._recorder_thread.finished.connect(self._cleanup_recorder_thread)

        self.floating_bar.reset()
        self.floating_bar.show_near(rect)

        self._notify("Recording", "Capturing selected screen region...")
        self._recorder_thread.start()

    @pyqtSlot()
    def pause_recording(self) -> None:
        if self._recorder is not None:
            self._recorder.pause()

    @pyqtSlot()
    def resume_recording(self) -> None:
        if self._recorder is not None:
            self._recorder.resume()

    @pyqtSlot()
    def stop_recording(self) -> None:
        if self._recorder is not None:
            self._recorder.stop()
        if self._encoder is not None and self._encoder.isRunning():
            self._encoder.requestInterruption()
        self.floating_bar.hide()

    @pyqtSlot()
    def cancel_recording(self) -> None:
        if self._recorder is not None:
            self._recorder.stop()
            self._recorder.cleanup_temp_files()
        if self._encoder is not None and self._encoder.isRunning():
            self._encoder.requestInterruption()
        self.floating_bar.hide()
        self._busy = False
        self._selected_rect = None

    @pyqtSlot(list)
    def _on_recording_finished(self, frames: list[FrameEntry]) -> None:
        if not frames:
            self._busy = False
            self._selected_rect = None
            self._notify("Capture failed", "No frames captured")
            self.floating_bar.hide()
            return

        try:
            self._frames_for_encode = [entry.get_image() for entry in frames]
        except Exception as exc:
            self._busy = False
            self._selected_rect = None
            self._notify("Capture failed", f"Frame decode failed: {exc}")
            self.floating_bar.hide()
            return

        output_path = self.config.get_output_path()
        self.floating_bar.set_encoding_mode()
        self._start_encoding_engine(self._frames_for_encode, output_path)

        if self._recorder is not None:
            self._recorder.cleanup_temp_files()

    def _start_encoding_engine(self, frames: list[Image.Image], output_path: Path) -> None:
        self._notify("Encoding", "Optimizing GIF...")

        self._encoder = GifEncoder()
        self._encoder.progress.connect(self.floating_bar.update_encoding_progress)
        self._encoder.finished.connect(self._on_encoding_success)
        self._encoder.error.connect(self._on_worker_error)
        self._encoder.finished.connect(self._cleanup_encoder)
        self._encoder.error.connect(self._cleanup_encoder)
        self._encoder.encode(frames, str(output_path), self.config.fps, self.config.quality_preset)

    @pyqtSlot(str, float, float)
    def _on_encoding_success(self, path: str, size_mb: float, duration: float) -> None:
        gif_path = Path(path)
        self.config.add_recent_gif(gif_path)

        if self.config.auto_copy_clipboard:
            copy_gif_to_clipboard(gif_path)

        self.notification.show_result(path, size_mb, duration)
        self._notify("GIF ready", f"Saved: {gif_path.name}")
        self.floating_bar.hide()

        self._busy = False
        self._selected_rect = None

    @pyqtSlot(str)
    def _on_worker_error(self, message: str) -> None:
        logger.error("Worker error: %s", message)
        self._busy = False
        self._selected_rect = None
        self.floating_bar.hide()
        QMessageBox.critical(None, f"{APP_NAME} Error", message)

    @pyqtSlot()
    def _on_cancelled(self) -> None:
        self._busy = False
        self._selected_rect = None
        self._notify("Cancelled", "Capture was cancelled")

    def _virtual_geometry(self) -> QRect:
        screen = self.app.primaryScreen()
        if screen is None:
            return QRect(0, 0, 1920, 1080)
        return screen.virtualGeometry()

    def _open_output_folder(self) -> None:
        path = self.config.get_output_dir()
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _notify(self, title: str, message: str) -> None:
        self.tray.showMessage(f"{APP_NAME}: {title}", message, QSystemTrayIcon.MessageIcon.Information, 2500)

    def _set_hotkey(self) -> None:
        dialog = HotkeyCaptureDialog(current_hotkey=self.hotkeys.hotkey)
        if dialog.exec() != dialog.DialogCode.Accepted or not dialog.captured_hotkey:
            return

        ok, result = self.hotkeys.set_hotkey(dialog.captured_hotkey)
        if not ok:
            self._notify("Invalid hotkey", result)
            return

        self.config.hotkey = result
        self.config.save()
        self._refresh_tray_texts()
        self._notify("Hotkey updated", f"New hotkey: {result}")

    def _refresh_tray_texts(self) -> None:
        hotkey = self.hotkeys.hotkey
        self.tray.setToolTip(f"{APP_NAME} | One-click GIF maker | {hotkey}")
        if self._hotkey_action is not None:
            self._hotkey_action.setText(f"Set Hotkey ({hotkey})")

    def _cleanup_recorder_thread(self) -> None:
        if self._recorder is not None:
            self._recorder.deleteLater()
            self._recorder = None
        if self._recorder_thread is not None:
            self._recorder_thread.deleteLater()
            self._recorder_thread = None

    def _cleanup_encoder(self, *_args: object) -> None:
        if self._encoder is not None:
            self._encoder.deleteLater()
            self._encoder = None
        self._frames_for_encode = []
