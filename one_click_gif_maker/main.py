from __future__ import annotations

import signal
import sys

from PyQt6.QtWidgets import QApplication

from .app import AppController


def main() -> int:
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QApplication(sys.argv)
    app.setApplicationName("SnapGIF")
    app.setApplicationDisplayName("SnapGIF - One-Click GIF Maker")
    app.setQuitOnLastWindowClosed(False)

    controller = AppController(app)
    app.aboutToQuit.connect(controller.shutdown)
    controller.start()

    return app.exec()
