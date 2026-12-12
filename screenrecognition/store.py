"""Saves pictures of the table in a folder."""

from datetime import datetime
from pathlib import Path


class CaptureStore:
    def __init__(self, folder):
        self.folder = Path(folder)

    def save(self, image):
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f"{datetime.now():%Y-%m-%d %H-%M-%S-%f}.png"
        image.save(path, compress_level=1)  # quick to write, still exact
        return path
