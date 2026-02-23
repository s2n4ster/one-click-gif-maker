from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QByteArray, QMimeData, QUrl
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication


def copy_gif_to_clipboard(path: Path) -> None:
    data = path.read_bytes()

    mime = QMimeData()
    mime.setData("image/gif", QByteArray(data))
    mime.setUrls([QUrl.fromLocalFile(str(path))])

    preview = QImage(str(path))
    if not preview.isNull():
        mime.setImageData(preview)

    QApplication.clipboard().setMimeData(mime)
