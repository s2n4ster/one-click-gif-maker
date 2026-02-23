from __future__ import annotations

import logging
from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QTimer, Qt
from PyQt6.QtGui import QImageReader, QMouseEvent, QPixmap
from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from PyQt6.QtGui import QDesktopServices

logger = logging.getLogger(__name__)


class Notification(QWidget):
    def __init__(self) -> None:
        super().__init__(None)
        self._current_path = ""
        self._dismiss_generation = 0
        self._animation = QPropertyAnimation(self, b"pos", self)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.lbl_thumbnail = QLabel()
        self.lbl_thumbnail.setFixedSize(80, 60)
        self.lbl_thumbnail.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_info = QLabel()
        self.lbl_info.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_info.setWordWrap(True)

        self.btn_open = QPushButton("Open")
        self.btn_open.clicked.connect(self._open_file)

        self.btn_show_folder = QPushButton("Show in Folder")
        self.btn_show_folder.clicked.connect(self._show_in_folder)

        self.btn_copy_path = QPushButton("Copy Path")
        self.btn_copy_path.clicked.connect(self._copy_path)

        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(6)
        buttons_layout.addWidget(self.btn_open)
        buttons_layout.addWidget(self.btn_show_folder)
        buttons_layout.addWidget(self.btn_copy_path)

        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        right_layout.addWidget(self.lbl_info)
        right_layout.addLayout(buttons_layout)

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)
        root.addWidget(self.lbl_thumbnail)
        root.addLayout(right_layout)

        self.setStyleSheet(
            """
            QWidget {
                background-color: rgba(28, 28, 31, 238);
                color: #f5f7fa;
                border-radius: 12px;
                font-size: 13px;
            }
            QLabel {
                color: #eef2f7;
            }
            QPushButton {
                background-color: #3a3d44;
                color: #ffffff;
                border: 1px solid #4b4f57;
                border-radius: 8px;
                padding: 4px 8px;
            }
            QPushButton:hover {
                background-color: #4a4f59;
            }
            QPushButton:pressed {
                background-color: #2f333a;
            }
            """
        )

    def show_result(self, path: str, size_mb: float, duration: float) -> None:
        self._current_path = path
        file_path = Path(path)
        self._set_thumbnail(path)

        self.lbl_info.setText(
            f"<b>{file_path.name}</b><br>"
            f"{size_mb:.1f} MB · {duration:.1f}s"
        )

        self.adjustSize()
        screen = QApplication.primaryScreen()
        if screen is None:
            self.show()
            return

        area = screen.availableGeometry()
        margin = 16
        target_x = area.right() - self.width() - margin + 1
        target_y = area.bottom() - self.height() - margin + 1
        start_y = area.bottom() + self.height() + margin

        self.move(target_x, start_y)
        self.show()
        self.raise_()

        self._animation.stop()
        self._animation.setDuration(300)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.setStartValue(self.pos())
        self._animation.setEndValue(QPoint(target_x, target_y))
        self._animation.start()

        self._dismiss_generation += 1
        token = self._dismiss_generation
        QTimer.singleShot(8000, lambda: self._dismiss_if_current(token))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._dismiss_generation += 1
        super().mousePressEvent(event)

    def _dismiss_if_current(self, token: int) -> None:
        if token == self._dismiss_generation:
            self.close()

    def _set_thumbnail(self, path: str) -> None:
        try:
            reader = QImageReader(path)
            image = reader.read()
            if image.isNull():
                raise ValueError(reader.errorString() or "Failed to decode GIF thumbnail")
            pixmap = QPixmap.fromImage(image).scaled(
                self.lbl_thumbnail.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.lbl_thumbnail.setPixmap(pixmap)
        except Exception:
            logger.exception("Failed loading notification thumbnail for %s", path)
            self.lbl_thumbnail.clear()
            self.lbl_thumbnail.setText("GIF")

    def _open_file(self) -> None:
        if not self._current_path:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(self._current_path))

    def _show_in_folder(self) -> None:
        if not self._current_path:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self._current_path).parent)))

    def _copy_path(self) -> None:
        if not self._current_path:
            return
        QApplication.clipboard().setText(self._current_path)
