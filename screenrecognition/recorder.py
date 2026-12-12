"""Takes pictures from a source and decides which ones to save."""

from .frames import crop, has_changed


class Recorder:
    def __init__(self, store, source=None):
        self.store = store
        self.source = source
        self.box = None
        self._last = None

    def picture(self):
        """The table as it looks now, cut to the box, or None if there's nothing yet."""
        image = self.source.latest() if self.source else None
        return None if image is None else crop(image, self.box)

    def capture_now(self):
        image = self.picture()
        return None if image is None else self.store.save(image)

    def watch(self):
        """Save the table if it changed since the last look."""
        image = self.picture()
        if image is None or not has_changed(self._last, image):
            return None
        self._last = image
        return self.store.save(image, auto=True)
