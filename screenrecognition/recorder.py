"""Looks at the shared window every moment and records finished hands."""

import threading

from .frames import crop

# Looks without the hand log in a row before saying it's out of sight.
MISSES = 4
# Looks at an unchanged picture before waiting for it to change.
STILL = 3


def take_picture(source, box):
    """The table as it looks now, cut to the box, or None if there's nothing yet."""
    image = source.latest() if source else None
    return None if image is None else crop(image, box)


def _same(a, b):
    if a is None or b is None or a.size != b.size:
        return False
    return a is b or a.tobytes() == b.tobytes()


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
        last, repeats = None, 0
        while not self._stopping.wait(self._every):
            try:
                picture = self._take()
                # Reading a still table again tells us nothing new, except that
                # a finished table needs a second look once it has settled.
                repeats = repeats + 1 if _same(picture, last) else 0
                last = picture
                if picture is not None and repeats > STILL:
                    continue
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
