"""Floating control bar shown during recording."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QEnterEvent, QMouseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QWidget,
)

logger = logging.getLogger(__name__)


class FloatingBar(QWidget):
    """Frameless, always-on-top control bar for the active recording session."""

    pause_clicked = pyqtSignal()
    resume_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    cancel_clicked = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None)
        self._drag_pos: QPoint | None = None
        self._is_paused = False

        # Make it frameless, always on top, and invisible to taskbar
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(0.85)

        # UI Elements
        self.btn_pause_resume = QPushButton("⏸ Pause")
        self.btn_stop = QPushButton("⏹ Stop")
        self.btn_cancel = QPushButton("✕ Cancel")

        self.btn_stop.setObjectName("btn_stop")  # For specific styling

        self.lbl_time = QLabel("00:00")
        self.lbl_time.setFixedWidth(45)
        self.lbl_time.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_size = QLabel("~0.0 MB")
        self.lbl_size.setFixedWidth(65)
        self.lbl_size.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        self.progress_encode = QProgressBar()
        self.progress_encode.setRange(0, 100)
        self.progress_encode.setValue(0)
        self.progress_encode.setTextVisible(True)
        self.progress_encode.setFormat("Encoding %p%")
        self.progress_encode.setFixedWidth(170)
        self.progress_encode.hide()

        # Connections
        self.btn_pause_resume.clicked.connect(self._toggle_pause)
        self.btn_stop.clicked.connect(self.stop_clicked.emit)
        self.btn_cancel.clicked.connect(self.cancel_clicked.emit)

        # Layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)

        layout.addWidget(self.btn_pause_resume)
        layout.addWidget(self.btn_stop)
        layout.addWidget(self.btn_cancel)
        layout.addWidget(self.lbl_time)
        layout.addWidget(self.lbl_size)
        layout.addWidget(self.progress_encode)

        self._apply_style()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Reset state before a new recording."""
        self._is_paused = False
        self.btn_pause_resume.setText("⏸ Pause")
        self.lbl_time.setText("00:00")
        self.lbl_size.setText("~0.0 MB")
        self.progress_encode.setValue(0)
        self.progress_encode.hide()
        self.btn_pause_resume.show()
        self.lbl_time.show()
        self.lbl_size.show()
        self.btn_stop.setEnabled(True)
        self.btn_stop.setText("⏹ Stop")

    def show_near(self, rect: QRect) -> None:
        """Position the bar smartly relative to the recording region."""
        self.adjustSize()
        
        # Find which screen the selection is mostly on
        screen = QApplication.screenAt(rect.center())
        if not screen:
            screen = QApplication.primaryScreen()
        
        if screen:
            screen_geo = screen.availableGeometry()
        else:
            screen_geo = QRect(0, 0, 1920, 1080)

        # Center horizontally relative to the selection
        x = rect.center().x() - self.width() // 2
        # Default: slightly below the selection
        y = rect.bottom() + 15

        # Clamp X to screen bounds
        x = max(screen_geo.left(), min(x, screen_geo.right() - self.width()))

        # Check Y bounds
        if y + self.height() > screen_geo.bottom():
            # Try above
            y = rect.top() - self.height() - 15
            if y < screen_geo.top():
                # Fallback: inside the selection at the bottom
                y = rect.bottom() - self.height() - 5

        self.move(x, y)
        self.show()
        self.raise_()

    @pyqtSlot(int, float, float)
    def update_stats(self, frame_count: int, elapsed_seconds: float, est_mb: float) -> None:
        """Update the time and size labels."""
        _ = frame_count
        mins = int(elapsed_seconds // 60)
        secs = int(elapsed_seconds % 60)
        self.lbl_time.setText(f"{mins:02d}:{secs:02d}")
        self.lbl_size.setText(f"~{est_mb:.1f} MB")

    def set_encoding_mode(self) -> None:
        """Switch UI to encoding progress mode."""
        self.btn_pause_resume.hide()
        self.lbl_time.hide()
        self.lbl_size.hide()
        self.btn_stop.setEnabled(False)
        self.btn_stop.setText("⏳ Encoding")
        self.progress_encode.setValue(0)
        self.progress_encode.show()
        self.adjustSize()

    @pyqtSlot(int)
    def update_encoding_progress(self, percent: int) -> None:
        """Update encoding progress indicator."""
        self.progress_encode.setValue(max(0, min(100, int(percent))))

    # ------------------------------------------------------------------
    # Internal & Events
    # ------------------------------------------------------------------

    def _toggle_pause(self) -> None:
        if self._is_paused:
            self._is_paused = False
            self.btn_pause_resume.setText("⏸ Pause")
            self.resume_clicked.emit()
        else:
            self._is_paused = True
            self.btn_pause_resume.setText("▶ Resume")
            self.pause_clicked.emit()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """Start dragging."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """Handle dragging."""
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """Stop dragging."""
        self._drag_pos = None
        event.accept()

    def enterEvent(self, event: QEnterEvent) -> None:  # noqa: N802
        """Make fully opaque when hovered."""
        self.setWindowOpacity(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event: QEnterEvent) -> None:  # noqa: N802
        """Return to semi-transparent when not hovered."""
        self.setWindowOpacity(0.85)
        super().leaveEvent(event)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            FloatingBar {
                background-color: rgba(30, 30, 35, 240);
                border: 1px solid rgba(255, 255, 255, 30);
                border-radius: 8px;
            }
            QLabel {
                color: #eef2f7;
                font-family: sans-serif;
                font-size: 13px;
                font-variant-numeric: tabular-nums;
            }
            QPushButton {
                background-color: #3a3d44;
                color: #ffffff;
                border: 1px solid #4b4f57;
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton:hover {
                background-color: #4a4f59;
            }
            QPushButton:pressed {
                background-color: #2f333a;
            }
            QPushButton#btn_stop {
                background-color: #d93838;
                border: 1px solid #b52a2a;
            }
            QPushButton#btn_stop:hover {
                background-color: #e54545;
            }
            QPushButton#btn_stop:pressed {
                background-color: #b52a2a;
            }
            QProgressBar {
                background-color: #202227;
                color: #eef2f7;
                border: 1px solid #4b4f57;
                border-radius: 6px;
                text-align: center;
                padding: 1px;
            }
            QProgressBar::chunk {
                background-color: #2f7bf6;
                border-radius: 5px;
            }
            """
        )
