import itertools
import time

from PIL import Image

from screenrecognition.recorder import HandRecorder, take_picture
from screenrecognition.store import CaptureStore


def plain(colour, size=(64, 48)):
    return Image.new("RGB", size, colour)


class Screen:
    def __init__(self, picture=None):
        self.picture = picture

    def latest(self):
        return self.picture


def test_picture_is_cut_to_the_box():
    assert take_picture(Screen(plain("red")), (0, 0, .5, .5)).size == (32, 24)
    assert take_picture(Screen(None), None) is None
    assert take_picture(None, None) is None


def test_capture_is_saved_exactly(tmp_path):
    path = CaptureStore(tmp_path).save(plain((1, 2, 3)))
    assert Image.open(path).getcolors() == [(64 * 48, (1, 2, 3))]


def run(feed, seconds=.25, changing=True):
    hands, notes = [], []

    class Watcher:
        def __init__(self, on_hand):
            self.on_hand = on_hand

        def feed(self, picture):
            return feed(self, picture)

        def finish(self):
            self.on_hand("finished")

    shades = itertools.cycle(range(200)) if changing else itertools.repeat(9)
    recorder = HandRecorder(lambda: plain((next(shades), 0, 0)), Watcher, hands.append,
                            notes.append, every=.01)
    recorder.start()
    time.sleep(seconds)
    recorder.stop(wait=True)
    return hands, notes


def test_finished_hands_are_passed_on():
    def feed(watcher, _picture):
        watcher.on_hand({"hand_number": 1})
        return True
    hands, _ = run(feed)
    assert hands[0] == {"hand_number": 1}


def test_hands_still_being_read_are_finished_when_stopping():
    hands, _ = run(lambda *_: True, .05)
    assert hands == ["finished"]


def test_says_when_the_table_is_out_of_sight_and_when_it_is_back():
    looks = iter([True, False, False, False, False, False, False, False, True])
    _, notes = run(lambda *_: next(looks, True))
    assert notes == ["seen", "lost", "seen"]


def test_one_bad_picture_does_not_stop_recording():
    looks = iter([1, 0])

    def feed(watcher, _picture):
        if next(looks, 1) == 0:
            raise ValueError("could not read")
        return True
    _, notes = run(feed)
    assert notes[0] == "seen" and any("could not read" in n for n in notes)


def test_stop_really_stops():
    count = []
    run(lambda *_: count.append(1) or True, .1)
    before = len(count)
    time.sleep(.1)
    assert len(count) == before


def test_a_still_table_is_not_read_over_and_over():
    looks = []
    run(lambda _watcher, picture: looks.append(picture) or True, .3, changing=False)
    assert len(looks) == 4  # enough for a finished table to settle and be read


def test_a_table_that_changes_is_read_again():
    shown, looks = [plain("red")], []

    class Watcher:
        def __init__(self, on_hand): pass
        def feed(self, picture): looks.append(picture.getpixel((0, 0))); return True
        def finish(self): pass

    recorder = HandRecorder(lambda: shown[0], Watcher, print, lambda note: None, every=.01)
    recorder.start()
    time.sleep(.1)
    shown[0] = plain("blue")
    time.sleep(.1)
    recorder.stop(wait=True)
    assert looks[-1] == (0, 0, 255)
