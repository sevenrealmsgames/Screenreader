import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from friendstable.server import FriendsServer

from .capture import open_source
from .coachlink import CoachLink
from .handstore import HandStore
from .settings import Settings
from .speaker import make_speaker
from .store import CaptureStore
from .window import MainWindow

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"


def make_watcher(on_hand):
    # Loading the text reader takes a moment, so it waits until it's needed.
    from .table.screen import CoachScreen
    from .table.watcher import TableWatcher
    screen = CoachScreen()
    screen.log_reader(), screen.table_reader()
    return TableWatcher(screen, on_hand, ThreadPoolExecutor(1))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Screen Recognition")
    app.setDesktopFileName("screen-recognition")
    app.setWindowIcon(QIcon(str(HERE / "icon.svg")))
    hands = HandStore(DATA / "hands")
    speaker = make_speaker()
    coach = CoachLink(HERE.parent / "coach" / "index.html", hands, speaker=speaker)
    coach.start()
    friends = FriendsServer(speaker=speaker)
    friends.start()
    window = MainWindow(Settings(DATA / "settings.json"), CaptureStore(DATA / "pictures"),
                        open_source, hands, coach.url, make_watcher, friends)
    window.resize(1100, 800)
    # Hiding the window in the tray while recording mustn't end the program.
    app.setQuitOnLastWindowClosed(not window.has_tray)
    window.closed.connect(app.quit)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
