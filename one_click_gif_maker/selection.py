"""Rubber-band selection with resize handles, dimension label, and marching ants."""

from __future__ import annotations

import enum
from collections.abc import Callable

from PyQt6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen

MIN_SIZE = 32
HANDLE_RADIUS = 5
HANDLE_SIZE = HANDLE_RADIUS * 2


class State(enum.Enum):
    IDLE = "idle"
    DRAWING = "drawing"
    ADJUSTING = "adjusting"
    CONFIRMED = "confirmed"


class HandlePosition(enum.Enum):
    TOP_LEFT = "top_left"
    TOP = "top"
    TOP_RIGHT = "top_right"
    RIGHT = "right"
    BOTTOM_RIGHT = "bottom_right"
    BOTTOM = "bottom"
    BOTTOM_LEFT = "bottom_left"
    LEFT = "left"


_HANDLE_CURSORS: dict[HandlePosition, Qt.CursorShape] = {
    HandlePosition.TOP_LEFT: Qt.CursorShape.SizeFDiagCursor,
    HandlePosition.TOP: Qt.CursorShape.SizeVerCursor,
    HandlePosition.TOP_RIGHT: Qt.CursorShape.SizeBDiagCursor,
    HandlePosition.RIGHT: Qt.CursorShape.SizeHorCursor,
    HandlePosition.BOTTOM_RIGHT: Qt.CursorShape.SizeFDiagCursor,
    HandlePosition.BOTTOM: Qt.CursorShape.SizeVerCursor,
    HandlePosition.BOTTOM_LEFT: Qt.CursorShape.SizeBDiagCursor,
    HandlePosition.LEFT: Qt.CursorShape.SizeHorCursor,
}


def _snap_even(value: int) -> int:
    return value + (value % 2)


def _clamp(val: int, lo: int, hi: int) -> int:
    return max(lo, min(val, hi))


class Selection:
    def __init__(self, bounds: QRect) -> None:
        self._bounds = bounds
        self._rect: QRect | None = None
        self._state = State.IDLE
        self._origin = QPoint()

        self._dash_offset = 0
        self._ant_timer = QTimer()
        self._ant_timer.setInterval(100)
        self._ant_timer.timeout.connect(self._advance_ants)

        self._active_handle: HandlePosition | None = None
        self._drag_start: QPoint | None = None
        self._drag_rect_start: QRect | None = None

    def on_animation_tick(self, callback: Callable[[], None]) -> None:
        self._ant_timer.timeout.connect(callback)

    @property
    def state(self) -> State:
        return self._state

    @property
    def rect(self) -> QRect | None:
        return self._rect

    def set_bounds(self, bounds: QRect) -> None:
        self._bounds = bounds
        if self._rect is not None:
            self._rect = self._rect.intersected(self._bounds)

    def mouse_press(self, pos: QPoint, button: Qt.MouseButton) -> bool:
        if button != Qt.MouseButton.LeftButton:
            return False

        if self._state == State.IDLE:
            self._origin = pos
            self._rect = QRect(pos, QSize(0, 0))
            self._state = State.DRAWING
            return True

        if self._state == State.ADJUSTING and self._rect is not None:
            handle = self._hit_handle(pos)
            if handle is not None:
                self._active_handle = handle
                self._drag_start = pos
                self._drag_rect_start = QRect(self._rect)
                return True

            if self._rect.contains(pos):
                self._active_handle = None
                self._drag_start = pos
                self._drag_rect_start = QRect(self._rect)
                return True

            self._origin = pos
            self._rect = QRect(pos, QSize(0, 0))
            self._state = State.DRAWING
            self._ant_timer.stop()
            return True

        return False

    def mouse_move(self, pos: QPoint) -> Qt.CursorShape | None:
        if self._state == State.DRAWING and self._rect is not None:
            self._rect = QRect(self._origin, pos).normalized()
            return None

        if self._state == State.ADJUSTING and self._rect is not None:
            if self._drag_start is not None and self._drag_rect_start is not None:
                delta = pos - self._drag_start
                if self._active_handle is not None:
                    self._resize_by_handle(self._active_handle, delta)
                else:
                    self._move_rect(delta)
                return None

            handle = self._hit_handle(pos)
            if handle is not None:
                return _HANDLE_CURSORS[handle]
            if self._rect.contains(pos):
                return Qt.CursorShape.SizeAllCursor
            return Qt.CursorShape.CrossCursor

        return None

    def mouse_release(self, button: Qt.MouseButton) -> bool:
        if button != Qt.MouseButton.LeftButton:
            return False

        if self._state == State.DRAWING and self._rect is not None:
            self._finalize_rect()
            if self._rect is not None and self._rect.width() >= MIN_SIZE and self._rect.height() >= MIN_SIZE:
                self._state = State.ADJUSTING
                self._ant_timer.start()
            else:
                self._state = State.IDLE
                self._rect = None
            return True

        if self._state == State.ADJUSTING:
            if self._drag_start is not None:
                self._finalize_rect()
            self._drag_start = None
            self._drag_rect_start = None
            self._active_handle = None
            return True

        return False

    def key_press(self, key: int, modifiers: Qt.KeyboardModifier | Qt.KeyboardModifiers) -> bool:
        if self._state != State.ADJUSTING or self._rect is None:
            return False

        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        step = 10 if shift else 1

        if key == Qt.Key.Key_Left:
            self._nudge(-step, 0)
            return True
        if key == Qt.Key.Key_Right:
            self._nudge(step, 0)
            return True
        if key == Qt.Key.Key_Up:
            self._nudge(0, -step)
            return True
        if key == Qt.Key.Key_Down:
            self._nudge(0, step)
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._state = State.CONFIRMED
            self._ant_timer.stop()
            return True

        return False

    def confirm(self) -> QRect | None:
        if self._rect is None:
            return None
        self._finalize_rect()
        if self._rect is None or self._rect.width() < MIN_SIZE or self._rect.height() < MIN_SIZE:
            return None
        self._state = State.CONFIRMED
        self._ant_timer.stop()
        return QRect(self._rect)

    def reset(self) -> None:
        self._state = State.IDLE
        self._rect = None
        self._ant_timer.stop()
        self._dash_offset = 0
        self._active_handle = None
        self._drag_start = None
        self._drag_rect_start = None

    def paint(self, painter: QPainter) -> None:
        if self._rect is None or self._state == State.IDLE:
            return

        rect = self._rect

        pen = QPen(QColor(255, 255, 255, 220), 2, Qt.PenStyle.DashLine)
        pen.setDashOffset(self._dash_offset)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)

        pen2 = QPen(QColor(0, 0, 0, 120), 2, Qt.PenStyle.DashLine)
        pen2.setDashOffset(self._dash_offset + 4)
        painter.setPen(pen2)
        painter.drawRect(rect)

        self._paint_dimensions(painter, rect)

        if self._state == State.ADJUSTING:
            self._paint_handles(painter, rect)

    def _paint_dimensions(self, painter: QPainter, rect: QRect) -> None:
        label = f"{rect.width()} x {rect.height()}"
        font = QFont("Segoe UI", 10)
        font.setBold(True)
        painter.setFont(font)
        fm = QFontMetrics(font)
        text_rect = fm.boundingRect(label)

        padding = 6
        bg_w = text_rect.width() + padding * 2
        bg_h = text_rect.height() + padding * 2
        bg_x = rect.right() - bg_w + 1
        bg_y = rect.bottom() + 4

        bg_x = _clamp(bg_x, self._bounds.left(), self._bounds.right() - bg_w)
        bg_y = _clamp(bg_y, self._bounds.top(), self._bounds.bottom() - bg_h)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 180))
        painter.drawRoundedRect(bg_x, bg_y, bg_w, bg_h, 4, 4)

        painter.setPen(QColor(255, 255, 255, 240))
        painter.drawText(bg_x + padding, bg_y + padding + fm.ascent(), label)

    def _paint_handles(self, painter: QPainter, rect: QRect) -> None:
        painter.setPen(QPen(QColor(255, 255, 255), 1))
        painter.setBrush(QColor(0, 120, 255, 200))
        for pos in HandlePosition:
            center = self._handle_center(rect, pos)
            painter.drawRect(
                center.x() - HANDLE_RADIUS,
                center.y() - HANDLE_RADIUS,
                HANDLE_SIZE,
                HANDLE_SIZE,
            )

    def _handle_center(self, rect: QRect, pos: HandlePosition) -> QPoint:
        cx, cy = rect.center().x(), rect.center().y()
        mapping: dict[HandlePosition, tuple[int, int]] = {
            HandlePosition.TOP_LEFT: (rect.left(), rect.top()),
            HandlePosition.TOP: (cx, rect.top()),
            HandlePosition.TOP_RIGHT: (rect.right(), rect.top()),
            HandlePosition.RIGHT: (rect.right(), cy),
            HandlePosition.BOTTOM_RIGHT: (rect.right(), rect.bottom()),
            HandlePosition.BOTTOM: (cx, rect.bottom()),
            HandlePosition.BOTTOM_LEFT: (rect.left(), rect.bottom()),
            HandlePosition.LEFT: (rect.left(), cy),
        }
        x, y = mapping[pos]
        return QPoint(x, y)

    def _hit_handle(self, pos: QPoint) -> HandlePosition | None:
        if self._rect is None:
            return None
        for hp in HandlePosition:
            center = self._handle_center(self._rect, hp)
            if abs(pos.x() - center.x()) <= HANDLE_RADIUS + 2 and abs(pos.y() - center.y()) <= HANDLE_RADIUS + 2:
                return hp
        return None

    def _resize_by_handle(self, handle: HandlePosition, delta: QPoint) -> None:
        if self._drag_rect_start is None:
            return
        r = QRect(self._drag_rect_start)
        dx, dy = delta.x(), delta.y()

        if handle in (HandlePosition.TOP_LEFT, HandlePosition.LEFT, HandlePosition.BOTTOM_LEFT):
            r.setLeft(r.left() + dx)
        if handle in (HandlePosition.TOP_LEFT, HandlePosition.TOP, HandlePosition.TOP_RIGHT):
            r.setTop(r.top() + dy)
        if handle in (HandlePosition.TOP_RIGHT, HandlePosition.RIGHT, HandlePosition.BOTTOM_RIGHT):
            r.setRight(r.right() + dx)
        if handle in (HandlePosition.BOTTOM_LEFT, HandlePosition.BOTTOM, HandlePosition.BOTTOM_RIGHT):
            r.setBottom(r.bottom() + dy)

        r = r.normalized().intersected(self._bounds)
        if r.width() >= MIN_SIZE and r.height() >= MIN_SIZE:
            self._rect = r

    def _move_rect(self, delta: QPoint) -> None:
        if self._drag_rect_start is None:
            return
        r = QRect(self._drag_rect_start)
        r.translate(delta)
        if r.left() < self._bounds.left():
            r.moveLeft(self._bounds.left())
        if r.top() < self._bounds.top():
            r.moveTop(self._bounds.top())
        if r.right() > self._bounds.right():
            r.moveRight(self._bounds.right())
        if r.bottom() > self._bounds.bottom():
            r.moveBottom(self._bounds.bottom())
        self._rect = r

    def _nudge(self, dx: int, dy: int) -> None:
        if self._rect is None:
            return
        r = QRect(self._rect)
        r.translate(dx, dy)
        if r.left() < self._bounds.left():
            r.moveLeft(self._bounds.left())
        if r.top() < self._bounds.top():
            r.moveTop(self._bounds.top())
        if r.right() > self._bounds.right():
            r.moveRight(self._bounds.right())
        if r.bottom() > self._bounds.bottom():
            r.moveBottom(self._bounds.bottom())
        self._rect = r

    def _finalize_rect(self) -> None:
        if self._rect is None:
            return

        r = self._rect.normalized().intersected(self._bounds)
        w = _snap_even(max(MIN_SIZE, r.width()))
        h = _snap_even(max(MIN_SIZE, r.height()))

        max_w = self._bounds.width()
        max_h = self._bounds.height()
        w = min(w, max_w)
        h = min(h, max_h)

        left = _clamp(r.left(), self._bounds.left(), self._bounds.right() - w + 1)
        top = _clamp(r.top(), self._bounds.top(), self._bounds.bottom() - h + 1)
        self._rect = QRect(left, top, w, h)

    def _advance_ants(self) -> None:
        self._dash_offset = (self._dash_offset + 1) % 16
