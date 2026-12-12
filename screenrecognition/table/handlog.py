"""Understands the coach's hand log, read from the screen.

The panel shows the newest line at the top and only about eight lines at once,
so a whole hand is stitched together from several looks at it.

Events are tuples: ("hand", 12), ("call", "Mika", 10, all_in), ("fold", "Dev"),
("street", "Flop"), ("show", "You", "a pair of aces"), ("win", "Sam", 45, None)...
"""

import difflib
import re

# Everyone who can sit at the coach's table, in clockwise order.
PLAYERS = ["You", "Rosa", "Dev", "Mika", "Sam", "Lou"]

_AMOUNT = r"[$S]?\s*([\dOoIl][\dOoIl,.]*)"
_NAME = re.compile(r"^\s*([A-Z][a-z]{2,3})(?=[^a-z]|$)")
_STREET = re.compile(r"^\s*(Flop|Turn|River)\b\W*\S")
_HAND = re.compile(r"^\s*Hand\s*(\d+)\s*$")
_POSTED = re.compile(r"^\s*Everyone puts in\s*" + _AMOUNT)
_MOVES = [
    ("fold", re.compile(r"^folds?\b")),
    ("check", re.compile(r"^checks?\b")),
    ("call", re.compile(r"^calls?\s*" + _AMOUNT)),
    ("raise", re.compile(r"^raises?\s*to\s*" + _AMOUNT)),
    ("bet", re.compile(r"^bets?\s*" + _AMOUNT)),
    ("topup", re.compile(r"^(?:is|are)\s*topped up to\s*" + _AMOUNT)),
    ("win", re.compile(r"^wins?\s*" + _AMOUNT + r"(.*)")),
    ("show", re.compile(r"^shows?\s+(.+)")),
]


def _number(text):
    digits = re.sub(r"[^\d]", "", text.translate(str.maketrans("OoIl", "0011")))
    return int(digits) if digits else None


def _player(line):
    """Returns (name, rest of the line), or None if it doesn't start with a player."""
    found = _NAME.match(line)
    close = found and difflib.get_close_matches(found[1], PLAYERS, 1, 0.65)
    return (close[0], line[found.end():].strip()) if close else None


def _parse(line):
    if found := _HAND.match(line):
        return "hand", int(found[1])
    if found := _STREET.match(line):
        return "street", found[1]
    if found := _POSTED.match(line):
        return "everyone_posts", _number(found[1])
    player = _player(line)
    if not player:
        return None
    name, rest = player
    for move, pattern in _MOVES:
        found = pattern.match(rest)
        if not found:
            continue
        if move in ("fold", "check"):
            return move, name
        if move == "show":
            return move, name, found[1].strip(" .,")
        amount = _number(found[1])
        if amount is None:
            return None
        if move == "win":
            how = re.match(r"\W*with\s+(.+)", found[2])
            return move, name, amount, how[1].strip(" .,") if how else None
        if move == "topup":
            return move, name, amount
        return move, name, amount, bool(re.search(r"all.?in", rest))
    return None


def parse_lines(lines):
    return [event for event in map(_parse, lines) if event]


def _starts_a_line(line):
    return bool(_HAND.match(line) or _STREET.match(line) or _POSTED.match(line)
                or line.lstrip().startswith("Using your") or _player(line))


def _overlap(old, new):
    """How many of the last `old` events are the first ones in `new`."""
    for size in range(min(len(old), len(new)), 0, -1):
        if old[-size:] == new[:size]:
            return size
    return 0


def _inside(part, whole):
    size = len(part)
    return any(whole[i:i + size] == part for i in range(len(whole) - size + 1))


class HandLog:
    def __init__(self):
        self.events = []
        self.gap = False  # True when some lines of this hand were never seen
        self.previous = []  # the hand before this one, with any lines that came late

    def see(self, lines):
        """Take in the panel's lines, read from top to bottom."""
        whole = []
        for line in lines:
            if _starts_a_line(line):
                whole.append(line)
            elif whole:
                whole[-1] += " " + line
        seen = parse_lines(reversed(whole))
        heads = [i for i, event in enumerate(seen) if event[0] == "hand"]
        if heads:
            # The start of the hand is in view, so this is all of it so far.
            older, seen = seen[:heads[-1]], seen[heads[-1]:]
            # The log only grows, so a finished hand that's unfinished again means
            # the page was reloaded and is counting from the start.
            reloaded = (self.events[-1:] and self.events[-1][0] == "win"
                        and seen[-1][0] != "win")
            if self.events[:1] != seen[:1] or reloaded:
                self._add(older[heads[-2]:] if len(heads) > 1 else older)
                self.previous, self.events, self.gap = self.events, seen, False
            elif self.gap or len(seen) >= len(self.events):
                self.events, self.gap = seen, False
        else:
            self._add(seen)

    def _add(self, seen):
        if seen[:1] == self.events[:1] and len(seen) >= len(self.events):
            self.events = seen
            return
        # An older look at the panel adds nothing. Moves repeat from street to street,
        # so only trust this when there's enough to tell them apart.
        for part in (seen, seen[1:]):
            if (len(part) >= 4 or any(e[0] == "street" for e in part)) and _inside(
                    part, self.events):
                return
        # The oldest line may be cut off by the panel's edge, so also try without it.
        for part in (seen, seen[1:]):
            size = _overlap(self.events, part)
            if size:
                self.events = self.events + part[size:]
                return
        if seen:
            self.events = self.events + seen
            self.gap = True
