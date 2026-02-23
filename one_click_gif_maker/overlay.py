"""Fullscreen transparent overlay for screen region selection."""

from __future__ import annotations

from PyQt6.QtCore import QRect, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PyQt6.QtWidgets import QWidget

from .selection import Selection, State


class Overlay(QWidget):
    selection_confirmed = pyqtSignal(QRect)
    cancelled = pyqtSignal()

    def __init__(self) -> None:
        super().__init__(None)

        self._virtual_geo = self._compute_virtual_geometry()
        self.setGeometry(self._virtual_geo)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

        local_bounds = QRect(0, 0, self._virtual_geo.width(), self._virtual_geo.height())
        self._selection = Selection(local_bounds)
        self._selection.on_animation_tick(self.update)

    def start_selection(self) -> None:
        self._selection.reset()
        self._virtual_geo = self._compute_virtual_geometry()
        self.setGeometry(self._virtual_geo)
        local_bounds = QRect(0, 0, self._virtual_geo.width(), self._virtual_geo.height())
        self._selection.set_bounds(local_bounds)
        self.show()
        self.activateWindow()
        self.raise_()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        painter.fillRect(self.rect(), QColor(0, 0, 0, 110))

        sel_rect = self._selection.rect
        if sel_rect is not None and self._selection.state != State.IDLE:
            painter.save()
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(sel_rect, Qt.GlobalColor.transparent)
            painter.restore()

        self._selection.paint(painter)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._selection.mouse_press(event.position().toPoint(), event.button())
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        cursor = self._selection.mouse_move(event.position().toPoint())
        if cursor is not None:
            self.setCursor(cursor)
        else:
            self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self._selection.mouse_release(event.button())
        self.update()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._selection.state == State.ADJUSTING:
            self._confirm()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
            return

        consumed = self._selection.key_press(event.key(), event.modifiers())
        if consumed:
            if self._selection.state == State.CONFIRMED:
                self._confirm()
            self.update()

    def _confirm(self) -> None:
        local_rect = self._selection.confirm()
        if local_rect is None:
            self._cancel()
            return

        global_rect = QRect(
            local_rect.x() + self._virtual_geo.x(),
            local_rect.y() + self._virtual_geo.y(),
            local_rect.width(),
            local_rect.height(),
        )
        self.hide()
        self.selection_confirmed.emit(global_rect)

    def _cancel(self) -> None:
        self._selection.reset()
        self.hide()
        self.cancelled.emit()

    @staticmethod
    def _compute_virtual_geometry() -> QRect:
        screens = QGuiApplication.screens()
        if not screens:
            return QRect(0, 0, 800, 600)
        result = screens[0].geometry()
        for screen in screens[1:]:
            result = result.united(screen.geometry())
        return result
