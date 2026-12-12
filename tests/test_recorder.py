from PIL import Image

from screenrecognition.recorder import Recorder
from screenrecognition.store import CaptureStore


class Screen:
    """Stands in for a captured window: shows whatever picture we put on it."""

    def __init__(self, picture=None):
        self.picture = picture

    def latest(self):
        return self.picture


def plain(colour, size=(64, 48)):
    return Image.new("RGB", size, colour)


def test_capture_now_saves_the_picture_exactly(tmp_path):
    rec = Recorder(CaptureStore(tmp_path), Screen(plain((1, 2, 3))))
    path = rec.capture_now()
    assert Image.open(path).getcolors() == [(64 * 48, (1, 2, 3))]


def test_capture_now_saves_only_the_box(tmp_path):
    rec = Recorder(CaptureStore(tmp_path), Screen(plain("red")))
    rec.box = (0, 0, 0.5, 0.5)
    assert Image.open(rec.capture_now()).size == (32, 24)


def test_nothing_is_saved_before_the_first_picture_arrives(tmp_path):
    rec = Recorder(CaptureStore(tmp_path), Screen(None))
    assert rec.capture_now() is None
    assert rec.watch() is None
    assert list(tmp_path.iterdir()) == []


def test_watching_saves_only_when_the_table_changes(tmp_path):
    screen = Screen(plain("red"))
    rec = Recorder(CaptureStore(tmp_path), screen)
    assert rec.watch() is not None
    assert rec.watch() is None
    screen.picture = plain("blue")
    assert rec.watch() is not None
    assert len(list(tmp_path.glob("*.png"))) == 2


def test_changes_outside_the_box_are_ignored(tmp_path):
    screen = Screen(plain("red"))
    rec = Recorder(CaptureStore(tmp_path), screen)
    rec.box = (0, 0, 0.5, 0.5)
    rec.watch()
    other = plain("red")
    other.paste("blue", (40, 30, 64, 48))
    screen.picture = other
    assert rec.watch() is None


def test_two_captures_in_the_same_moment_are_both_kept(tmp_path):
    rec = Recorder(CaptureStore(tmp_path), Screen(plain("red")))
    assert rec.capture_now() != rec.capture_now()


def test_old_automatic_pictures_go_but_hand_taken_ones_stay(tmp_path):
    screen = Screen(plain("white"))
    rec = Recorder(CaptureStore(tmp_path, keep_auto=3), screen)
    mine = rec.capture_now()
    autos = []
    for colour in ("red", "blue", "lime", "black", "yellow"):
        screen.picture = plain(colour)
        autos.append(rec.watch())
    assert mine.exists()
    assert [p.exists() for p in autos] == [False, False, True, True, True]
