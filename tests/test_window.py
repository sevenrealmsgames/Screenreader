import pytest
from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from screenrecognition.settings import Settings
from screenrecognition.store import CaptureStore
from screenrecognition.window import MainWindow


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
    shared = []

    def open_source(*args):
        shared.append(SharedScreen(*args))
        return shared[-1]

    def start():
        window = MainWindow(Settings(tmp_path / "settings.json"),
                            CaptureStore(tmp_path / "pictures"), open_source)
        window.resize(900, 700)
        window.show()
        return window

    return start, shared, tmp_path / "pictures"


def share(window, shared, colour="red", token="t1"):
    window.choose_button.click()
    shared[-1].on_ready(token)
    shared[-1].picture = Image.new("RGB", (400, 200), colour)
    QApplication.processEvents()
    window.refresh()


def saved(folder):
    return sorted(folder.glob("*.png")) if folder.exists() else []


def test_capture_and_watch_wait_until_something_is_shared(setup):
    start, shared, _ = setup
    window = start()
    assert not window.capture_button.isEnabled()
    assert not window.watch_button.isEnabled()
    share(window, shared)
    assert window.capture_button.isEnabled()
    assert window.watch_button.isEnabled()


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
    assert again.recorder.box == window.recorder.box is not None
    again.clear_box_button.click()
    assert start().recorder.box is None


def test_a_stray_click_does_not_make_a_tiny_box(setup):
    start, shared, _ = setup
    window = start()
    share(window, shared)
    window.box_button.click()
    QTest.mouseClick(window.preview, Qt.LeftButton,
                     pos=window.preview.picture_area().center().toPoint())
    assert window.recorder.box is None


def test_watching_saves_changes_until_stopped(setup):
    start, shared, folder = setup
    window = start()
    share(window, shared)
    window.watch_button.click()
    window.refresh()
    window.refresh()
    assert len(saved(folder)) == 1
    shared[-1].picture = Image.new("RGB", (400, 200), "blue")
    window.refresh()
    assert len(saved(folder)) == 2
    window.watch_button.click()
    shared[-1].picture = Image.new("RGB", (400, 200), "lime")
    window.refresh()
    assert len(saved(folder)) == 2


def test_when_sharing_stops_it_says_why_and_stops_watching(setup):
    start, shared, _ = setup
    window = start()
    share(window, shared)
    window.watch_button.click()
    shared[-1].on_stopped("Sharing was stopped.")
    QApplication.processEvents()
    assert window.status.text() == "Sharing was stopped."
    assert not window.watch_button.isEnabled()
    assert not window.watch_button.isChecked()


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
