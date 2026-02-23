from __future__ import annotations

import logging
import sys

from PyQt6.QtWidgets import QApplication

from one_click_gif_maker.app import AppController


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s.%(funcName)s:%(lineno)d %(message)s",
        datefmt="%H:%M:%S",
    )


def main() -> int:
    setup_logging()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    controller = AppController(app)
    app.aboutToQuit.connect(controller.shutdown)
    controller.start()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
