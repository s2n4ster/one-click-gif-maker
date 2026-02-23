from __future__ import annotations

from PyQt6.QtCore import QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import QWidget


class CountdownOverlay(QWidget):
    finished = pyqtSignal()
    cancelled = pyqtSignal()

    def __init__(self, virtual_geometry: QRect, target_rect_global: QRect, seconds: int = 3) -> None:
        super().__init__(None)
        self._virtual_geometry = virtual_geometry
        self._target_local = QRect(
            target_rect_global.x() - virtual_geometry.x(),
            target_rect_global.y() - virtual_geometry.y(),
            target_rect_global.width(),
            target_rect_global.height(),
        )
        self._remaining = max(1, seconds)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

        self.setGeometry(virtual_geometry)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def start(self) -> None:
        self.show()
        self.raise_()
        self._timer.start(1000)
        self.update()

    def _tick(self) -> None:
        self._remaining -= 1
        if self._remaining <= 0:
            self._timer.stop()
            self.close()
            self.finished.emit()
            return
        self.update()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self._timer.stop()
            self.cancelled.emit()
            self.close()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 90))
        painter.setPen(Qt.GlobalColor.white)
        painter.setFont(QFont("Segoe UI", 88, QFont.Weight.Bold))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(self._remaining))

        painter.setPen(QColor(255, 255, 255, 180))
        painter.drawRect(self._target_local)
