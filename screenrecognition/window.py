"""The main window."""

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QMainWindow, QMenu,
                               QPushButton, QSystemTrayIcon, QVBoxLayout, QWidget)

from .preview import Preview
from .handstore import summary
from .recorder import HandRecorder, take_picture

LOOK_EVERY_MS = 500
START_HERE = ("Press “Open the coach”, then “Choose window or screen…” "
              "and pick the coach's window.")


class MainWindow(QMainWindow):
    # Sharing reports back from another thread; signals bring it safely here.
    # The number says which choice it belongs to, so old ones can be ignored.
    _sharing_ready = Signal(int, object)
    _sharing_stopped = Signal(int, str)
    _hand_saved = Signal(str)
    _recorder_said = Signal(str)
    closed = Signal()

    def __init__(self, settings, pictures, open_source, hands, coach_url, make_watcher,
                 friends):
        super().__init__()
        self.setWindowTitle("Screen Recognition")
        self.settings = settings
        self.pictures, self.hands = pictures, hands
        box = settings.get("box")
        self.box = tuple(box) if box else None
        self._source = None
        self._recorder = self._last_recorder = None
        self._make_watcher = make_watcher
        self._coach_url = coach_url
        self.friends = friends
        self._open_source = open_source
        self._choice = 0

        self.choose_button = QPushButton("Choose window or screen…")
        self.again_button = QPushButton("Same as last time")
        self.box_button = QPushButton("Draw a box")
        self.clear_box_button = QPushButton("Remove box")
        self.capture_button = QPushButton("Capture now")
        self.record_button = QPushButton("Record hands")
        self.record_button.setCheckable(True)
        self.coach_button = QPushButton("Open the coach")
        self.folder_button = QPushButton("Open hands folder")
        self.friends_button = QPushButton("Open the friends' table")
        self.wifi_button = QPushButton("Let friends on my Wi-Fi join")
        self.wifi_button.setCheckable(True)
        self.preview = Preview()
        self.preview.message = START_HERE
        self.preview.show_box(self.box)
        self.status = QLabel("Nothing shared yet.")
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.last_hand = QLabel("")

        rows = QVBoxLayout()
        for buttons in (
            (self.coach_button, self.choose_button, self.again_button, self.record_button),
            (self.box_button, self.clear_box_button, self.capture_button, self.folder_button),
            (self.friends_button, self.wifi_button),
        ):
            row = QHBoxLayout()
            for button in buttons:
                button.setMinimumHeight(38)
                row.addWidget(button)
            row.addStretch()
            rows.addLayout(row)
        rows.addWidget(self.preview, 1)
        rows.addWidget(self.status)
        rows.addWidget(self.last_hand)
        middle = QWidget()
        middle.setLayout(rows)
        self.setCentralWidget(middle)

        self._make_tray()

        self.choose_button.clicked.connect(lambda: self._share(None))
        self.again_button.clicked.connect(
            lambda: self._share(self.settings.get("last_shared")))
        self.box_button.clicked.connect(self._draw_box)
        self.clear_box_button.clicked.connect(lambda: self._set_box(None))
        self.preview.box_drawn.connect(self._set_box)
        self.capture_button.clicked.connect(self._capture)
        self.record_button.toggled.connect(self._recording_changed)
        self.coach_button.clicked.connect(self._open_coach)
        self.folder_button.clicked.connect(self._open_folder)
        self.friends_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(self.friends.url)))
        self.wifi_button.clicked.connect(self._wifi_changed)
        self._sharing_ready.connect(self._shared)
        self._sharing_stopped.connect(self._stopped)
        self._hand_saved.connect(self.last_hand.setText)
        self._recorder_said.connect(self._recorder_note)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(LOOK_EVERY_MS)
        self._update_buttons(sharing=False)

    # --- the tray icon

    def _make_tray(self):
        menu = QMenu(self)
        menu.addAction("Show window", self._show)
        self.record_action = QAction("Record hands", self, checkable=True)
        self.record_action.toggled.connect(self.record_button.setChecked)
        self.record_button.toggled.connect(self.record_action.setChecked)
        menu.addAction(self.record_action)
        menu.addAction("Open the coach", self._open_coach)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        self.tray = QSystemTrayIcon(QApplication.windowIcon(), self)
        self.tray.setToolTip("Screen Recognition")
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda why: self._show() if why == QSystemTrayIcon.Trigger else None)
        self.has_tray = QSystemTrayIcon.isSystemTrayAvailable()
        if self.has_tray:
            self.tray.show()

    def _show(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _wifi_changed(self, on):
        if not on:
            self.friends.close_wifi()
            self.status.setText("The friends' table is back to this PC only.")
            return
        link = self.friends.open_wifi()
        self.wifi_button.setChecked(bool(link))
        if link:
            QApplication.clipboard().setText(link)
            self.status.setText(f"Friends on your Wi-Fi can join at {link} (copied, so you can "
                                "paste it into a message). Press the button again to stop.")
        else:
            self.status.setText("This PC isn't on a network, so nobody else can join yet.")

    def _open_coach(self):
        QDesktopServices.openUrl(QUrl(self._coach_url))

    def quit(self):
        self.record_button.setChecked(False)
        # A hidden window ignores close(), so finish up here as well.
        self._finish()
        self.closed.emit()

    # --- choosing what to look at

    def _share(self, token):
        self._close_source()
        self._update_buttons(sharing=False)
        choice = self._choice
        self.status.setText("Waiting for you to choose what to share…")
        try:
            self._source = self._open_source(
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
        self.status.setText("Sharing. Press “Record hands” when you're ready to play.")

    def _stopped(self, choice, message):
        if choice != self._choice:
            return
        self._close_source()
        self._update_buttons(sharing=False)
        self.status.setText(message)

    def _close_source(self):
        self._choice += 1
        self.record_button.setChecked(False)
        if self._source:
            self._source.close()
            self._source = None
        self.preview.show_picture(None)

    def _update_buttons(self, sharing):
        for button in (self.box_button, self.capture_button, self.record_button,
                       self.record_action):
            button.setEnabled(sharing)
        self.again_button.setEnabled(bool(self.settings.get("last_shared")))
        self.clear_box_button.setEnabled(self.box is not None)

    # --- the box

    def _draw_box(self):
        self.preview.start_drawing()
        self.status.setText("Drag a box around the table in the picture below.")

    def _set_box(self, box):
        self.box = box
        self.settings.set("box", list(box) if box else None)
        self.preview.show_box(box)
        self.clear_box_button.setEnabled(box is not None)
        self.status.setText("Only the part inside the box will be read." if box
                            else "The whole picture will be read.")

    # --- recording

    def refresh(self):
        # When the whole screen is shared, a preview would be in the picture too,
        # running slightly behind, and could be read instead of the real table.
        if self._source and self.isVisible() and not self.isMinimized() and not self._recorder:
            self.preview.show_picture(self._source.latest())

    def _recording_changed(self, on):
        self.record_button.setText("Stop recording" if on else "Record hands")
        if on:
            self.status.setText("Getting ready to read the table…")
            self.preview.message = "Recording. The picture comes back when you stop."
            self.preview.show_picture(None)
            self._recorder = HandRecorder(
                lambda: take_picture(self._source, self.box), self._make_watcher,
                self._save_hand, self._recorder_said.emit)
            self._last_recorder = self._recorder
            self._recorder.start()
        elif self._recorder:
            self._recorder.stop()
            self._recorder = None
            self.status.setText("Stopped recording.")
            self.preview.message = START_HERE

    def _recorder_note(self, note):
        if not self._recorder:
            return  # said just before recording stopped
        self.status.setText({
            "seen": "Recording. Each hand is saved and sent to the coach when it ends.",
            "lost": "Can't see the coach's Hand log. Make the coach's window bigger, or zoom "
                    "its page out with Ctrl and −, until the log and table both show.",
        }.get(note, note))

    def _save_hand(self, hand):
        # Runs on the recorder's thread, so closing the window can't lose a hand.
        try:
            self.hands.save(hand)
        except OSError as error:
            self._hand_saved.emit(f"Couldn't save the hand: {error.strerror or error}")
        else:
            self._hand_saved.emit(f"{summary(hand)}. Saved and sent to the coach.")

    def _capture(self):
        picture = take_picture(self._source, self.box)
        if picture is None:
            self.status.setText("No picture has arrived yet. Try again in a moment.")
            return
        try:
            path = self.pictures.save(picture)
        except OSError as error:
            self.status.setText(f"Couldn't save the picture: {error.strerror or error}")
            return
        self.status.setText(f"Saved {path.name} in the pictures folder.")

    def _open_folder(self):
        self.hands.folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.hands.folder)))

    def closeEvent(self, event):
        if self._recorder and self.has_tray:
            self.hide()
            self.tray.showMessage("Screen Recognition", "Still recording hands. "
                                  "Use the tray icon to come back or quit.")
            event.ignore()
            return
        self._finish()
        super().closeEvent(event)
        self.closed.emit()

    def _finish(self):
        self._timer.stop()
        self._close_source()
        self.tray.hide()
        # Hands that just ended may still be being read.
        if self._last_recorder:
            self._last_recorder.stop(wait=True)
