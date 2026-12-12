"""Shows the live picture and lets the user drag a box on it."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

# A box smaller than this share of the picture is a stray click, not a box.
SMALLEST_BOX = 0.02


class Preview(QWidget):
    box_drawn = Signal(tuple)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(480, 270)
        self.message = ""
        self._pixmap = None
        self._box = None
        self._drawing = False
        self._start = self._end = None

    def sizeHint(self):
        return QSize(960, 540)

    def show_picture(self, image):
        if image is None:
            self._pixmap = None
        else:
            w, h = image.size
            data = image.tobytes()
            self._pixmap = QPixmap.fromImage(
                QImage(data, w, h, w * 3, QImage.Format_RGB888))
        self.update()

    def has_picture(self):
        return self._pixmap is not None

    def show_box(self, box):
        self._box = box
        self.update()

    def start_drawing(self):
        self._drawing = True
        self.setCursor(Qt.CrossCursor)

    def picture_area(self):
        """Where the picture sits inside this widget."""
        if self._pixmap is None:
            return QRectF(self.rect())
        size = self._pixmap.size().scaled(self.size(), Qt.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2,
                      (self.height() - size.height()) / 2,
                      size.width(), size.height())

    def mousePressEvent(self, event):
        if self._drawing and event.button() == Qt.LeftButton:
            self._start = self._end = event.position()

    def mouseMoveEvent(self, event):
        if self._start is not None:
            self._end = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        if self._start is None or event.button() != Qt.LeftButton:
            return
        box = self._as_fractions(self._start, event.position())
        self._start = self._end = None
        if box[2] - box[0] >= SMALLEST_BOX and box[3] - box[1] >= SMALLEST_BOX:
            self._drawing = False
            self.unsetCursor()
            self.box_drawn.emit(box)
        self.update()

    def _as_fractions(self, a, b):
        area = self.picture_area()
        xs = sorted(min(1.0, max(0.0, (p.x() - area.x()) / area.width())) for p in (a, b))
        ys = sorted(min(1.0, max(0.0, (p.y() - area.y()) / area.height())) for p in (a, b))
        return xs[0], ys[0], xs[1], ys[1]

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#1c1f24"))
        if self._pixmap is None:
            painter.setPen(QColor("#c9ced6"))
            painter.drawText(self.rect().adjusted(24, 24, -24, -24),
                             Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        area = self.picture_area()
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(area, self._pixmap, QRectF(self._pixmap.rect()))
        box = (self._as_fractions(self._start, self._end)
               if self._start is not None else self._box)
        if box:
            corner = lambda x, y: QPointF(area.x() + x * area.width(),
                                          area.y() + y * area.height())
            painter.setPen(QPen(QColor("#ffb020"), 3))
            painter.drawRect(QRectF(corner(*box[:2]), corner(*box[2:])))
