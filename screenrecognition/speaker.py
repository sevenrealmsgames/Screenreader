"""Reads the coach's advice aloud with Ubuntu's own voice.

Firefox on Ubuntu often has no voices of its own, so the coach page asks for
this instead. On Windows the browser's voices are used.
"""

import queue
import shutil
import subprocess
import threading


class UbuntuVoice:
    def say(self, text, rate):
        # spd-say counts speed from -100 to 100, with 0 as normal.
        speed = max(-100, min(100, round((rate - 1) * 80)))
        subprocess.run(["spd-say", "--wait", "-l", "en", "-r", str(speed), "--", text],
                       check=False, timeout=60)

    def stop(self):
        subprocess.run(["spd-say", "--cancel"], check=False, timeout=5)


class Speaker:
    """Says one thing at a time, in order, without holding anything up."""

    def __init__(self, voice):
        self._voice = voice
        self._waiting = queue.Queue()
        threading.Thread(target=self._run, daemon=True).start()

    def say(self, text, rate):
        self._waiting.put((text, rate))

    def stop(self):
        try:
            while True:
                self._waiting.get_nowait()
                self._waiting.task_done()
        except queue.Empty:
            pass
        self._voice.stop()

    def wait(self):
        self._waiting.join()

    def _run(self):
        while True:
            line = self._waiting.get()
            try:
                self._voice.say(*line)
            except (OSError, subprocess.SubprocessError):
                pass  # no sound is better than no coach
            finally:
                self._waiting.task_done()


def make_speaker():
    """A speaker, or None if this PC has no voice for us to use."""
    return Speaker(UbuntuVoice()) if shutil.which("spd-say") else None
