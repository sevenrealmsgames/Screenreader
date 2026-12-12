"""Looks at the shared window every moment and records finished hands."""

import threading

from .frames import crop

# Looks without the hand log in a row before saying it's out of sight.
MISSES = 4


def take_picture(source, box):
    """The table as it looks now, cut to the box, or None if there's nothing yet."""
    image = source.latest() if source else None
    return None if image is None else crop(image, box)


class HandRecorder:
    """Runs on its own thread, so reading never holds up the window.

    on_note gets "seen" and "lost" as the table comes into and out of sight, or
    a message when something went wrong.
    """

    def __init__(self, take, make_watcher, on_hand, on_note, every=.2):
        self._take, self._make_watcher = take, make_watcher
        self._on_hand, self._on_note, self._every = on_hand, on_note, every
        self._stopping = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self, wait=False):
        """Stop looking. A hand that just ended is still read and passed on."""
        self._stopping.set()
        if wait:
            self._thread.join(timeout=15)

    def _run(self):
        try:
            watcher = self._make_watcher(self._on_hand)
        except Exception as error:
            self._on_note(f"The text reader couldn't start: {error}")
            return
        seen, misses, trouble = None, 0, None
        while not self._stopping.wait(self._every):
            try:
                picture = self._take()
                found = picture is not None and watcher.feed(picture)
            except Exception as error:
                # One odd picture shouldn't end the recording. Say so once.
                if str(error) != trouble:
                    trouble = str(error)
                    self._on_note(f"Had trouble reading a picture: {error}")
                continue
            misses = 0 if found else misses + 1
            if found and seen is not True:
                seen = True
                self._on_note("seen")
            elif misses == MISSES and seen is not False:
                seen = False
                self._on_note("lost")
        watcher.finish()
