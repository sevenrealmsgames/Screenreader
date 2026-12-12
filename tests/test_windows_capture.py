"""Checks the Windows capture logic with a pretend Windows, so it runs anywhere."""

from PIL import Image

from screenrecognition.capture.windows import WindowsSource

PICTURE = Image.new("RGB", (30, 20), "red")


class Desktop:
    def __init__(self, windows):
        self.windows, self.minimised, self.grabbed = windows, False, []

    def list(self):
        return list(self.windows)

    def grab(self, handle):
        self.grabbed.append(handle)
        return None if self.minimised else PICTURE


def make(desktop, token=None, pick=None):
    ready, stopped = [], []
    source = WindowsSource(token, ready.append, stopped.append, desktop,
                           pick or (lambda names: names[0]))
    return source, ready, stopped


def test_shares_the_window_that_was_picked():
    desktop = Desktop([("Entire screen", None), ("Coach - Firefox", 42)])
    source, ready, stopped = make(desktop, pick=lambda names: names[1])
    assert ready == ["Coach - Firefox"] and stopped == []
    assert source.latest() is PICTURE and desktop.grabbed == [42]


def test_same_as_last_time_does_not_ask_again():
    def never(names):
        raise AssertionError("asked")
    source, ready, _ = make(Desktop([("Entire screen", None), ("Coach", 42)]), "Coach", never)
    assert ready == ["Coach"] and source.latest() is PICTURE


def test_asks_if_last_times_window_is_gone():
    _, ready, _ = make(Desktop([("Entire screen", None)]), "Coach")
    assert ready == ["Entire screen"]


def test_cancelling_shares_nothing():
    source, ready, stopped = make(Desktop([("Entire screen", None)]), pick=lambda names: None)
    assert ready == [] and stopped == ["Nothing was shared."] and source.latest() is None


def test_minimised_window_keeps_the_last_picture():
    desktop = Desktop([("Coach", 42)])
    source, *_ = make(desktop)
    source.latest()
    desktop.minimised = True
    assert source.latest() is PICTURE


def test_closing_the_window_stops_sharing_once():
    desktop = Desktop([("Coach", 42)])
    source, _, stopped = make(desktop)
    desktop.windows = []
    assert source.latest() is None and source.latest() is None
    assert stopped == ["The shared window was closed."]


def test_nothing_is_captured_after_closing():
    desktop = Desktop([("Coach", 42)])
    source, _, stopped = make(desktop)
    source.close()
    assert source.latest() is None and desktop.grabbed == [] and stopped == []


def test_a_failed_grab_keeps_the_last_picture():
    desktop = Desktop([("Coach", 42)])
    source, _, stopped = make(desktop)
    source.latest()

    def fail(handle):
        raise OSError("screen grab failed")
    desktop.grab = fail
    assert source.latest() is PICTURE and stopped == []
