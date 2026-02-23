"""Global hotkey listener using pynput with thread-safe Qt signal emission."""

from __future__ import annotations

import logging

from pynput import keyboard
from PyQt6.QtCore import QMetaObject, QObject, Qt, Q_ARG, pyqtSignal

logger = logging.getLogger(__name__)


class HotkeyManager(QObject):
    """Manages a global hotkey that emits a Qt signal when pressed.

    The pynput listener runs in a daemon thread. The activated signal
    is always emitted on the Qt main thread via QMetaObject.invokeMethod.
    """

    activated = pyqtSignal()

    def __init__(self, hotkey: str = "<ctrl>+<shift>+g") -> None:
        super().__init__()
        self._hotkey = hotkey
        self._listener: keyboard.GlobalHotKeys | None = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def hotkey(self) -> str:
        """Currently registered hotkey combo string."""
        return self._hotkey

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start listening for the global hotkey."""
        if self._listener is not None:
            logger.debug("Hotkey listener already running")
            return
        try:
            self._listener = keyboard.GlobalHotKeys(
                {self._hotkey: self._on_hotkey}
            )
            self._listener.daemon = True
            self._listener.start()
            logger.info("Hotkey listener started: %s", self._hotkey)
        except Exception:
            self._listener = None
            logger.exception("Failed to start hotkey listener for '%s'", self._hotkey)

    def stop(self) -> None:
        """Stop the hotkey listener and release resources."""
        if self._listener is None:
            return
        try:
            self._listener.stop()
        except Exception:
            logger.debug("Error stopping hotkey listener", exc_info=True)
        finally:
            self._listener = None
            logger.info("Hotkey listener stopped")

    # ------------------------------------------------------------------
    # Hotkey configuration
    # ------------------------------------------------------------------

    def set_hotkey(self, value: str) -> tuple[bool, str]:
        """Validate and apply a new hotkey combo.

        Args:
            value: Hotkey string like ``<ctrl>+<shift>+g``.

        Returns:
            Tuple of (success, normalized_hotkey_or_error_message).
        """
        valid, result = self.validate_hotkey(value)
        if not valid:
            return False, result

        was_running = self._listener is not None
        self.stop()
        self._hotkey = result
        if was_running:
            self.start()
        logger.info("Hotkey changed to: %s", self._hotkey)
        return True, result

    @staticmethod
    def validate_hotkey(value: str) -> tuple[bool, str]:
        """Check whether a hotkey string is parseable by pynput.

        Args:
            value: Raw hotkey string.

        Returns:
            Tuple of (is_valid, normalized_string_or_error).
        """
        candidate = value.strip().lower()
        if not candidate:
            return False, "Hotkey cannot be empty"

        # Must contain at least one modifier and one key
        parts = [p.strip() for p in candidate.split("+")]
        if len(parts) < 2:
            return False, "Hotkey must include a modifier and a key (e.g. <ctrl>+<shift>+g)"

        try:
            keyboard.HotKey.parse(candidate)
        except ValueError as exc:
            return False, f"Invalid hotkey format: {exc}. Example: <ctrl>+<shift>+g"
        except Exception as exc:
            return False, f"Hotkey parsing error: {exc}"

        return True, candidate

    # ------------------------------------------------------------------
    # Internal callback
    # ------------------------------------------------------------------

    def _on_hotkey(self) -> None:
        """Called from pynput's daemon thread — marshal to Qt main thread."""
        QMetaObject.invokeMethod(
            self,
            "_emit_activated",
            Qt.ConnectionType.QueuedConnection,
        )

    def _emit_activated(self) -> None:
        """Slot invoked on the main thread to safely emit the signal."""
        logger.debug("Hotkey activated: %s", self._hotkey)
        self.activated.emit()