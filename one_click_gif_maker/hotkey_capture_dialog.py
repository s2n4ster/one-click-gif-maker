from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout

MODIFIER_PARTS = {
    Qt.Key.Key_Control: "<ctrl>",
    Qt.Key.Key_Shift: "<shift>",
    Qt.Key.Key_Alt: "<alt>",
    Qt.Key.Key_Meta: "<cmd>",
}

MODIFIER_ORDER = ["<ctrl>", "<shift>", "<alt>", "<cmd>"]

SPECIAL_KEYS = {
    Qt.Key.Key_Space: "space",
    Qt.Key.Key_Return: "enter",
    Qt.Key.Key_Enter: "enter",
    Qt.Key.Key_Tab: "tab",
    Qt.Key.Key_Backspace: "backspace",
    Qt.Key.Key_Escape: "esc",
}


class HotkeyCaptureDialog(QDialog):
    def __init__(self, current_hotkey: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("SnapGIF Hotkey")
        self.setModal(True)

        self.current_hotkey = current_hotkey
        self.captured_hotkey: str | None = None

        self._latched_mods: set[str] = set()
        self._held_mods: set[str] = set()

        self._title = QLabel("Press desired hotkey")
        self._hint = QLabel("Modifiers latch: tap Ctrl/Shift/Alt, then press a key")
        self._current = QLabel(f"Current: {current_hotkey}")
        self._preview = QLabel("Preview: -")

        clear_btn = QPushButton("Clear modifiers")
        clear_btn.clicked.connect(self._clear_modifiers)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)

        layout = QVBoxLayout()
        layout.addWidget(self._title)
        layout.addWidget(self._hint)
        layout.addWidget(self._current)
        layout.addWidget(self._preview)
        layout.addWidget(clear_btn)
        layout.addWidget(cancel_btn)
        self.setLayout(layout)
        self.resize(380, 180)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.isAutoRepeat():
            return

        key = event.key()
        mod = MODIFIER_PARTS.get(key)
        if mod is not None:
            self._held_mods.add(mod)
            self._latched_mods.add(mod)
            self._update_preview(None)
            return

        base = self._qt_key_to_hotkey_base(event)
        if base is None:
            return

        mods = self._ordered_mods(self._latched_mods | self._held_mods)
        combo = "+".join([*mods, base])
        self.captured_hotkey = combo
        self.accept()

    def keyReleaseEvent(self, event) -> None:  # noqa: N802
        if event.isAutoRepeat():
            return
        mod = MODIFIER_PARTS.get(event.key())
        if mod is not None:
            self._held_mods.discard(mod)
            self._update_preview(None)

    def _clear_modifiers(self) -> None:
        self._latched_mods.clear()
        self._held_mods.clear()
        self._update_preview(None)

    def _update_preview(self, base: str | None) -> None:
        mods = self._ordered_mods(self._latched_mods | self._held_mods)
        if base is None:
            preview = "+".join(mods) if mods else "-"
        else:
            preview = "+".join([*mods, base])
        self._preview.setText(f"Preview: {preview}")

    def _ordered_mods(self, mods: set[str]) -> list[str]:
        return [item for item in MODIFIER_ORDER if item in mods]

    def _qt_key_to_hotkey_base(self, event) -> str | None:
        special = SPECIAL_KEYS.get(event.key())
        if special is not None:
            return special

        text = event.text().lower().strip()
        if len(text) == 1 and text.isprintable() and text not in "+<>":
            return text
        return None
