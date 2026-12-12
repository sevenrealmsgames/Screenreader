"""Finds the coach's table on the screen and reads it.

Reading the whole screen takes seconds, so this looks for the green panels,
reads only the hand log, and leaves the rest until a hand is over.
"""

import difflib
import logging
import re

import cv2
import numpy as np

from .builder import FinalTable, Seat
from .cards import find_cards, rank_of, rank_picture, suit_of
from .handlog import PLAYERS

PANEL = np.array([17, 48, 31])


class TextReader:
    """The offline text reader. Loading it takes a couple of seconds."""

    def __init__(self):
        from rapidocr import RapidOCR
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        # Not the whole processor, so the game and everything else stay smooth.
        self._engine = RapidOCR(params={
            "Global.log_level": "warning",
            "EngineConfig.onnxruntime.intra_op_num_threads": 3})

    def lines(self, pictures):
        """Read pictures that hold one line of text each."""
        if not pictures:
            return []
        return list(self._engine.recognize_txt(
            [cv2.cvtColor(p, cv2.COLOR_RGB2BGR) for p in pictures]).txts)

    def find(self, picture):
        """Returns (text, x, y, width, height) for all the text in a picture."""
        found = self._engine(cv2.cvtColor(picture, cv2.COLOR_RGB2BGR), use_cls=False)
        if found.boxes is None:
            return []
        out = []
        for corners, text in zip(found.boxes, found.txts):
            x, y = corners.min(0)
            right, bottom = corners.max(0)
            out.append((text, float(x), float(y), float(right - x), float(bottom - y)))
        return out


def _runs(flags):
    """Start and end of each unbroken run of True."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], flags.astype(np.int8), [0]))))
    return list(zip(edges[::2], edges[1::2]))


def _panels(picture):
    """The coach's dark green panels, as (x, y, width, height)."""
    step = max(1, picture.shape[1] // 1000)
    small = picture[::step, ::step]
    mask = (np.abs(small.astype(int) - PANEL).max(2) <= 5).astype(np.uint8)
    outlines, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = [cv2.boundingRect(outline) for outline in outlines]
    return sorted(tuple(int(v) * step for v in box) for box in boxes
                  if box[2] > 120 and box[3] > 40)


class CoachScreen:
    """Uses two text readers, so that reading a finished table in the background
    never delays following the log of the next hand."""

    def __init__(self):
        self._log_reader = self._table_reader = None
        self._heading = None  # what the words "Hand log" look like, once found
        self._known = {}      # lines already read, so each is only read once

    def log_reader(self):
        if self._log_reader is None:
            self._log_reader = TextReader()
        return self._log_reader

    def table_reader(self):
        if self._table_reader is None:
            self._table_reader = TextReader()
        return self._table_reader

    def look(self, image):
        """Returns a View of the coach's table, or None if its log isn't in sight."""
        picture = np.asarray(image.convert("RGB"))
        panels = _panels(picture)
        log = self._find_log(picture, panels)
        return View(self, picture, panels, log) if log else None

    def _find_log(self, picture, panels):
        # Biggest first: a preview of the table may also be on the screen.
        tops = {}
        for panel in sorted(panels, key=lambda p: p[2] * p[3], reverse=True):
            lines = _lines_of_text(picture, panel)
            if lines:
                tops[panel] = lines[0]
        if self._heading is not None:
            for panel, (x, y, w, h) in tops.items():
                part = picture[y:y + h, x:x + w]
                if part.shape == self._heading.shape and np.abs(
                        part.astype(int) - self._heading).mean() < 6:
                    return panel
        order = list(tops)
        texts = self.log_reader().lines(
            [_padded(picture, tops[panel]) for panel in order]) if order else []
        for panel, text in zip(order, texts):
            if re.fullmatch(r"\W*Hand\s*log\W*", text, re.I):
                x, y, w, h = tops[panel]
                self._heading = picture[y:y + h, x:x + w].copy()
                return panel
        return None

    def read_lines(self, pictures):
        keys = [(p.shape, p.tobytes()) for p in pictures]
        new = {k: p for k, p in zip(keys, pictures) if k not in self._known}
        if len(self._known) > 400:
            self._known = {k: v for k, v in self._known.items() if k in keys}
        self._known.update(zip(new, self.log_reader().lines(list(new.values()))))
        return [self._known[k] for k in keys]


def _lines_of_text(picture, panel):
    """Boxes around each line of text in a panel, from top to bottom."""
    x, y, w, h = panel
    inside = picture[y:y + h, x:x + w]
    bright = inside.max(2) > 95
    # A scroll bar is a tall bright stripe; text never fills a whole column.
    bright[:, bright.mean(0) > .5] = False
    boxes = []
    for top, bottom in _runs(bright.any(1)):
        across = np.flatnonzero(bright[top:bottom].any(0))
        if bottom - top >= 6 and across[-1] - across[0] >= 12:
            boxes.append((int(x + across[0]), int(y + top),
                          int(across[-1] - across[0] + 1), int(bottom - top)))
    return boxes


def _padded(picture, box, edge=.3):
    x, y, w, h = box
    pad = max(2, round(h * edge))
    return picture[max(0, y - pad):y + h + pad, max(0, x - pad):x + w + pad]


class View:
    """One look at the table."""

    def __init__(self, screen, picture, panels, log):
        self._screen, self._picture, self._panels = screen, picture, panels
        self._log = log

    def log_picture(self):
        x, y, w, h = self._log
        return self._picture[y:y + h, x:x + w]

    def log_lines(self):
        boxes = _lines_of_text(self._picture, self._log)[1:]
        if not boxes:
            return []
        # Skip slivers of lines cut off by the panel's edge.
        usual = float(np.median([h for *_, h in boxes]))
        boxes = [box for box in boxes if box[3] > usual * .6]
        return self._screen.read_lines([_padded(self._picture, box) for box in boxes])

    def read_table(self):
        """Read everything on the felt. Only worth doing once a hand is over."""
        area = self._felt()
        texts = self._screen.table_reader().find(area)
        names = {}
        for text, x, y, w, h in texts:
            close = difflib.get_close_matches(text.strip(" .,"), PLAYERS, 1, .7)
            if close and close[0] not in names:
                names[close[0]] = (x + w / 2, y + h / 2, h)
        pot = next((found for text, *_ in texts
                    if (found := re.match(r"\W*Pot\s*[$S]?\s*([\d,.]+)", text))), None)
        cards = self._cards(area, names)
        seats = {}
        for name, at in names.items():
            chips = self._chips(texts, at)
            if chips is None:
                chips = self._look_closer(area, at)
            seats[name] = Seat(chips, cards.get(name))
        return FinalTable(dealer=self._dealer(area, names), board=cards.get("board", []),
                          pot=_whole_number(pot[1]) if pot else None, seats=seats)

    def _felt(self):
        log_x = self._log[0]
        left = [p for p in self._panels if p[0] + p[2] <= log_x and p[2] > log_x * .2]
        bottom = min((p[1] for p in left), default=self._picture.shape[0])
        start = min((p[0] for p in left), default=0)
        coach = min((p[1] for p in self._panels if p[0] >= log_x - 10), default=0)
        margin = round((log_x - start) * .03)
        return self._picture[max(0, coach - margin):bottom, max(0, start - margin):log_x]

    @staticmethod
    def _chips(texts, seat):
        seat_x, seat_y, size = seat
        below = [(y, text) for text, x, y, w, h in texts
                 if abs(x + w / 2 - seat_x) < size * 1.5 and 0 < y - seat_y < size * 8
                 and re.fullmatch(r"\W*[$S]?\s*\d[\d,.]*\W*", text)
                 and ("$" in text or "S" in text or len(re.sub(r"\D", "", text)) > 2)]
        return _whole_number(min(below)[1]) if below else None

    def _look_closer(self, area, seat):
        """Finding text can miss something as small as "$0", so read each line
        under the name directly."""
        x, y, size = seat
        left, top = max(0, round(x - size * 1.6)), round(y + size * .6)
        strip = area[top:round(y + size * 8), left:round(x + size * 1.6)]
        light = strip.max(2)
        bright = light > max(90, np.percentile(light, 50) + 40)
        lines = []
        for start, end in _runs(bright.any(1)):
            across = np.flatnonzero(bright[start:end].any(0))
            if size * .35 < end - start < size * 1.3:
                lines.append(_padded(strip, (int(across[0]), int(start),
                                             int(across[-1] - across[0] + 1), int(end - start))))
        for text in self._screen.table_reader().lines(lines):
            if found := re.fullmatch(r"\W*[$S]\s*([\dO][\dO,.]*)\W*", text):
                return _whole_number(found[1].replace("O", "0"))
        return None

    @staticmethod
    def _dealer(area, names):
        white = (area.min(2) >= 250).astype(np.uint8)
        outlines, _ = cv2.findContours(white, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for outline in sorted(outlines, key=cv2.contourArea, reverse=True):
            x, y, w, h = cv2.boundingRect(outline)
            if w < 12 or not .85 < w / h < 1.18:
                continue
            filled = cv2.drawContours(np.zeros((h, w), np.uint8), [outline - (x, y)], -1, 1, -1)
            if not .7 < filled.mean() < .86:  # a circle fills 79% of its box
                continue
            # The button sits on the top right corner of its seat.
            near = {name: (x + w / 2 - sx) + abs(y + h / 2 - sy)
                    for name, (sx, sy, _) in names.items()
                    if 0 < x + w / 2 - sx < w * 7 and abs(y + h / 2 - sy) < w * 2}
            if near:
                return min(near, key=near.get)
        return None

    def _cards(self, area, names):
        boxes = find_cards(area)
        faces = [area[y:y + h, x:x + w] for x, y, w, h in boxes]
        corners = [rank_picture(face) for face in faces]
        read = iter(self._screen.table_reader().lines([c for c in corners if c is not None]))
        out = {}
        for (x, y, w, h), face, corner in zip(boxes, faces, corners):
            rank, suit = rank_of(next(read)) if corner is not None else None, suit_of(face)
            card = rank + suit if rank and suit else None
            out.setdefault(self._owner(x + w / 2, y, w, names), []).append(card)
        out.pop(None, None)
        return out

    @staticmethod
    def _owner(x, y, width, names):
        """Cards just below a name belong to that seat; the rest are the board."""
        for name, (seat_x, seat_y, size) in names.items():
            if abs(x - seat_x) < width * 1.3 and 0 < y - seat_y < size * 3:
                return name
        return "board"


def _whole_number(text):
    digits = re.sub(r"\D", "", text)
    return int(digits) if digits else None
