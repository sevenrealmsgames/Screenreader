"""Follows the table and reports each hand once it's over."""

from .builder import build_hand
from .handlog import HandLog


class TableWatcher:
    def __init__(self, screen, on_hand):
        self._screen = screen
        self._on_hand = on_hand
        self._log = HandLog()
        self._first = None     # (hand event, view) from the start of this hand
        self._ended = None     # (view, events, gap) of a hand that just finished
        self._reported = None  # events of the last hand reported

    def feed(self, image):
        """Take in a picture. Returns False if the coach's hand log isn't in it."""
        view = self._screen.look(image)
        if view is None:
            return False
        self._log.see(view.log_lines())
        events = self._log.events
        if self._ended:
            # The table gets a moment to settle. If the next hand has already
            # been dealt, use the picture from before.
            same = events == self._ended[1]
            self._report(view if same else self._ended[0], *self._ended[1:])
        if events and (self._first is None or self._first[0] != events[0]):
            self._first = events[0], view
        if (not self._ended and events and events[0][0] == "hand" and events[-1][0] == "win"
                and events != self._reported):
            self._ended = view, events, self._log.gap
        return True

    def _report(self, view, events, gap):
        self._ended, self._reported = None, events
        table = view.read_table()
        you = table.seats.get("You")
        if table.dealer is None or not you or not you.cards:
            # A seat that folds turns see-through, so use the start of the hand.
            hand, first = self._first
            if hand == events[0]:
                early = first.read_table()
                table.dealer = table.dealer or early.dealer
                if you and not you.cards and "You" in early.seats:
                    you.cards = early.seats["You"].cards
        self._on_hand(build_hand(events, table, gap))
