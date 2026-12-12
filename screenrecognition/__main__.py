import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .capture import open_source
from .settings import Settings
from .store import CaptureStore
from .window import MainWindow

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Screen Recognition")
    app.setDesktopFileName("screen-recognition")
    app.setWindowIcon(QIcon(str(HERE / "icon.svg")))
    window = MainWindow(Settings(DATA / "settings.json"),
                        CaptureStore(DATA / "pictures"), open_source)
    window.resize(1100, 800)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
