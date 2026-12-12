import time

import pytest
from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from screenrecognition.handstore import HandStore
from screenrecognition.settings import Settings
from screenrecognition.store import CaptureStore
from screenrecognition.window import MainWindow
from tests.test_handstore import hand


class Watcher:
    """Stands in for the table reader: blue means a hand just finished."""

    def __init__(self, on_hand):
        self.on_hand, self.before = on_hand, None

    def feed(self, picture):
        colour = picture.getpixel((0, 0))
        if colour == (0, 0, 255) != self.before:
            self.on_hand(hand())
        self.before = colour
        return colour != (0, 0, 0)

    def finish(self):
        pass


class Friends:
    """Stands in for the friends' table."""

    url, wifi_url, offline = "http://127.0.0.1:2/", None, False

    def open_wifi(self):
        self.wifi_url = None if self.offline else "http://192.168.1.5:47825/?code=abc234"
        return self.wifi_url

    def close_wifi(self):
        self.wifi_url = None


def wait_for(check):
    for _ in range(300):
        QApplication.processEvents()
        if check():
            return True
        time.sleep(.01)
    return False


class SharedScreen:
    """Stands in for Ubuntu's screen sharing."""

    def __init__(self, token, on_ready, on_stopped):
        self.token, self.on_ready, self.on_stopped = token, on_ready, on_stopped
        self.picture = None
        self.closed = False

    def latest(self):
        return self.picture

    def close(self):
        self.closed = True


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def setup(app, tmp_path):
    shared, windows = [], []

    def open_source(*args):
        shared.append(SharedScreen(*args))
        return shared[-1]

    def start():
        window = MainWindow(Settings(tmp_path / "settings.json"),
                            CaptureStore(tmp_path / "pictures"), open_source,
                            HandStore(tmp_path / "hands"), "http://127.0.0.1:1/", Watcher,
                            Friends())
        window.resize(900, 700)
        window.show()
        windows.append(window)
        return window

    yield start, shared, tmp_path / "pictures"
    for window in windows:
        window.close()


def share(window, shared, colour="red", token="t1"):
    window.choose_button.click()
    shared[-1].on_ready(token)
    shared[-1].picture = Image.new("RGB", (400, 200), colour)
    QApplication.processEvents()
    window.refresh()


def saved(folder):
    return sorted(folder.glob("*.png")) if folder.exists() else []


def test_capture_and_record_wait_until_something_is_shared(setup):
    start, shared, _ = setup
    window = start()
    assert not window.capture_button.isEnabled()
    assert not window.record_button.isEnabled()
    share(window, shared)
    assert window.capture_button.isEnabled()
    assert window.record_button.isEnabled()


def test_capture_now_saves_a_picture_and_says_so(setup):
    start, shared, folder = setup
    window = start()
    share(window, shared)
    window.capture_button.click()
    assert len(saved(folder)) == 1
    assert "Saved" in window.status.text()


def test_dragging_a_box_limits_what_is_saved_and_is_remembered(setup):
    start, shared, folder = setup
    window = start()
    share(window, shared)
    window.box_button.click()
    area = window.preview.picture_area()
    at = lambda fx, fy: QPoint(round(area.x() + fx * area.width()),
                               round(area.y() + fy * area.height()))
    QTest.mousePress(window.preview, Qt.LeftButton, pos=at(0.25, 0.25))
    QTest.mouseMove(window.preview, at(0.5, 0.5))
    QTest.mouseRelease(window.preview, Qt.LeftButton, pos=at(0.75, 0.75))
    window.capture_button.click()
    w, h = Image.open(saved(folder)[0]).size
    assert abs(w - 200) <= 2 and abs(h - 100) <= 2

    window.close()
    again = start()
    assert again.box == window.box is not None
    again.clear_box_button.click()
    assert start().box is None


def test_a_stray_click_does_not_make_a_tiny_box(setup):
    start, shared, _ = setup
    window = start()
    share(window, shared)
    window.box_button.click()
    QTest.mouseClick(window.preview, Qt.LeftButton,
                     pos=window.preview.picture_area().center().toPoint())
    assert window.box is None


def test_recording_saves_finished_hands_and_shows_the_last_one(setup, tmp_path):
    start, shared, _ = setup
    window = start()
    share(window, shared)
    window.record_button.click()
    assert window.record_button.text() == "Stop recording"
    assert wait_for(lambda: "Recording" in window.status.text())
    assert not (tmp_path / "hands").exists()
    shared[-1].picture = Image.new("RGB", (400, 200), "blue")
    assert wait_for(lambda: "Hand 7: A♥ Q♦, up $205" in window.last_hand.text())
    assert len(list((tmp_path / "hands").glob("*.json"))) == 1
    window.record_button.click()
    assert window.record_button.text() == "Record hands"


def test_preview_is_off_while_recording_so_it_cannot_be_read_by_mistake(setup):
    start, shared, _ = setup
    window = start()
    share(window, shared)
    assert window.preview.has_picture()
    window.record_button.click()
    window.refresh()
    assert not window.preview.has_picture()
    window.record_button.click()
    window.refresh()
    assert window.preview.has_picture()


def test_recording_says_when_it_cannot_see_the_table(setup):
    start, shared, _ = setup
    window = start()
    share(window, shared, colour="black")
    window.record_button.click()
    assert wait_for(lambda: "Can't see the coach's Hand log" in window.status.text())


def test_when_sharing_stops_it_says_why_and_stops_recording(setup):
    start, shared, _ = setup
    window = start()
    share(window, shared)
    window.record_button.click()
    shared[-1].on_stopped("Sharing was stopped.")
    QApplication.processEvents()
    assert window.status.text() == "Sharing was stopped."
    assert not window.record_button.isEnabled()
    assert not window.record_button.isChecked()


def test_last_choice_can_be_reused_after_a_restart(setup):
    start, shared, _ = setup
    window = start()
    assert not window.again_button.isEnabled()
    share(window, shared, token="remember-me")
    window.close()
    assert shared[-1].closed
    window = start()
    window.again_button.click()
    assert shared[-1].token == "remember-me"
    window.choose_button.click()
    assert shared[-1].token is None


def test_late_message_from_an_old_choice_is_ignored(setup):
    start, shared, _ = setup
    window = start()
    share(window, shared)
    old = shared[-1]
    share(window, shared, colour="blue", token="t2")
    assert old.closed
    old.on_stopped("Sharing was stopped.")
    QApplication.processEvents()
    assert window.capture_button.isEnabled()


def test_full_disk_is_reported_instead_of_crashing(setup):
    start, shared, folder = setup
    window = start()
    share(window, shared)
    folder.write_text("a file is in the way")
    window.capture_button.click()
    assert "Couldn't save" in window.status.text()


def test_closing_while_recording_keeps_going_in_the_tray(setup):
    start, shared, _ = setup
    window = start()
    window.has_tray = True
    share(window, shared)
    window.record_button.click()
    window.close()
    assert not window.isVisible() and not shared[-1].closed
    assert window.record_button.isChecked()
    window.quit()
    assert shared[-1].closed and not window.record_button.isChecked()


def test_closing_when_not_recording_quits(setup):
    start, shared, _ = setup
    window = start()
    window.has_tray = True
    share(window, shared)
    window.close()
    assert shared[-1].closed


def test_tray_menu_follows_the_record_button(setup):
    start, shared, _ = setup
    window = start()
    assert not window.record_action.isEnabled()
    share(window, shared)
    assert window.record_action.isEnabled()
    window.record_action.trigger()
    assert window.record_button.isChecked()
    window.record_button.click()
    assert not window.record_action.isChecked()


def test_wifi_is_closed_until_asked_and_the_link_is_shown(setup):
    start, *_ = setup
    window = start()
    assert window.friends.wifi_url is None and not window.wifi_button.isChecked()
    window.wifi_button.click()
    assert window.friends.wifi_url in window.status.text()
    assert QApplication.clipboard().text() == window.friends.wifi_url
    window.wifi_button.click()
    assert window.friends.wifi_url is None


def test_wifi_button_explains_when_there_is_no_network(setup):
    start, *_ = setup
    window = start()
    window.friends.offline = True
    window.wifi_button.click()
    assert not window.wifi_button.isChecked() and "network" in window.status.text()
