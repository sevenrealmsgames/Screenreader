"""The main window."""

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QVBoxLayout, QWidget)

from .preview import Preview
from .recorder import Recorder

LOOK_EVERY_MS = 500


class MainWindow(QMainWindow):
    # Sharing reports back from another thread; signals bring it safely here.
    # The number says which choice it belongs to, so old ones can be ignored.
    _sharing_ready = Signal(int, object)
    _sharing_stopped = Signal(int, str)

    def __init__(self, settings, store, open_source):
        super().__init__()
        self.setWindowTitle("Screen Recognition")
        self.settings = settings
        self.recorder = Recorder(store)
        box = settings.get("box")
        self.recorder.box = tuple(box) if box else None
        self._open_source = open_source
        self._choice = 0

        self.choose_button = QPushButton("Choose window or screen…")
        self.again_button = QPushButton("Same as last time")
        self.box_button = QPushButton("Draw a box")
        self.clear_box_button = QPushButton("Remove box")
        self.capture_button = QPushButton("Capture now")
        self.watch_button = QPushButton("Start watching")
        self.watch_button.setCheckable(True)
        self.folder_button = QPushButton("Open pictures folder")
        self.preview = Preview()
        self.preview.message = ("Open your poker table, then press "
                                "“Choose window or screen…”.")
        self.preview.show_box(self.recorder.box)
        self.status = QLabel("Nothing shared yet.")
        self.status.setWordWrap(True)

        rows = QVBoxLayout()
        for buttons in (
            (self.choose_button, self.again_button, self.box_button, self.clear_box_button),
            (self.capture_button, self.watch_button, self.folder_button),
        ):
            row = QHBoxLayout()
            for button in buttons:
                button.setMinimumHeight(38)
                row.addWidget(button)
            row.addStretch()
            rows.addLayout(row)
        rows.addWidget(self.preview, 1)
        rows.addWidget(self.status)
        middle = QWidget()
        middle.setLayout(rows)
        self.setCentralWidget(middle)

        self.choose_button.clicked.connect(lambda: self._share(None))
        self.again_button.clicked.connect(
            lambda: self._share(self.settings.get("last_shared")))
        self.box_button.clicked.connect(self._draw_box)
        self.clear_box_button.clicked.connect(lambda: self._set_box(None))
        self.preview.box_drawn.connect(self._set_box)
        self.capture_button.clicked.connect(self._capture)
        self.watch_button.toggled.connect(self._watching_changed)
        self.folder_button.clicked.connect(self._open_folder)
        self._sharing_ready.connect(self._shared)
        self._sharing_stopped.connect(self._stopped)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(LOOK_EVERY_MS)
        self._update_buttons(sharing=False)

    # --- choosing what to look at

    def _share(self, token):
        self._close_source()
        self._update_buttons(sharing=False)
        choice = self._choice
        self.status.setText("Waiting for you to choose what to share…")
        try:
            self.recorder.source = self._open_source(
                token,
                lambda new_token: self._sharing_ready.emit(choice, new_token),
                lambda message: self._sharing_stopped.emit(choice, message))
        except NotImplementedError as error:
            self.status.setText(str(error))

    def _shared(self, choice, token):
        if choice != self._choice:
            return
        self.settings.set("last_shared", token)
        self._update_buttons(sharing=True)
        self.status.setText("Sharing. Draw a box if you only want part of the picture.")

    def _stopped(self, choice, message):
        if choice != self._choice:
            return
        self._close_source()
        self._update_buttons(sharing=False)
        self.status.setText(message)

    def _close_source(self):
        self._choice += 1
        self.watch_button.setChecked(False)
        if self.recorder.source:
            self.recorder.source.close()
            self.recorder.source = None
        self.preview.show_picture(None)

    def _update_buttons(self, sharing):
        for button in (self.box_button, self.capture_button, self.watch_button):
            button.setEnabled(sharing)
        self.again_button.setEnabled(bool(self.settings.get("last_shared")))
        self.clear_box_button.setEnabled(self.recorder.box is not None)

    # --- the box

    def _draw_box(self):
        self.preview.start_drawing()
        self.status.setText("Drag a box around the table in the picture below.")

    def _set_box(self, box):
        self.recorder.box = box
        self.settings.set("box", list(box) if box else None)
        self.preview.show_box(box)
        self.clear_box_button.setEnabled(box is not None)
        self.status.setText("Only the part inside the box will be saved." if box
                            else "The whole picture will be saved.")

    # --- saving pictures

    def refresh(self):
        if self.recorder.source and not self.isMinimized():
            self.preview.show_picture(self.recorder.source.latest())
        if self.watch_button.isChecked():
            self._save(self.recorder.watch)

    def _capture(self):
        if self._save(self.recorder.capture_now) is None and self.capture_button.isEnabled():
            if not self.status.text().startswith("Couldn't"):
                self.status.setText("No picture has arrived yet. Try again in a moment.")

    def _save(self, take):
        try:
            path = take()
        except OSError as error:
            self.watch_button.setChecked(False)
            self.status.setText(f"Couldn't save the picture: {error.strerror or error}")
            return None
        if path:
            self.status.setText(f"Saved {path.name}")
        return path

    def _watching_changed(self, on):
        self.watch_button.setText("Stop watching" if on else "Start watching")
        self.status.setText("Watching. A picture is saved each time the table changes."
                            if on else "Stopped watching.")

    def _open_folder(self):
        self.recorder.store.folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.recorder.store.folder)))

    def closeEvent(self, event):
        self._timer.stop()
        self._close_source()
        super().closeEvent(event)
