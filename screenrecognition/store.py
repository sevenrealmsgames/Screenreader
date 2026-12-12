"""Saves pictures of the table in a folder."""

from datetime import datetime
from pathlib import Path


class CaptureStore:
    def __init__(self, folder, keep_auto=300):
        self.folder = Path(folder)
        self._keep_auto = keep_auto

    def save(self, image, auto=False):
        self.folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H-%M-%S-%f")
        kind = "auto" if auto else "manual"
        path = self.folder / f"{stamp} {kind}.png"
        image.save(path, compress_level=1)  # quick to write, still exact
        if auto:
            for old in sorted(self.folder.glob("* auto.png"))[: -self._keep_auto]:
                old.unlink()
        return path
