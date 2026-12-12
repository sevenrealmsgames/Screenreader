"""Follows the table and reports each hand once it's over."""

import logging

from .builder import FinalTable, build_hand
from .handlog import HandLog


class TableWatcher:
    """With an executor, finished tables are read on another thread, so that slow
    step doesn't hold up following the next hand.
    """

    def __init__(self, screen, on_hand, executor=None):
        self._screen = screen
        self._on_hand = on_hand
        self._executor = executor
        self._log = HandLog()
        self._starts = []      # views from before you folded: the first two and the latest
        self._hand = None      # the event that started the hand being followed
        self._ended = None     # (view, events, gap, starts) of a hand that just finished
        self._reported = None  # the event that started the last hand reported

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
            self._hand_over(view if same else self._ended[0])
        if events and events[0] != self._hand:
            missed = self._log.previous
            if (missed and missed[0] != self._reported and missed[0] == self._hand
                    and missed[0][0] == "hand" and missed[-1][0] == "win"):
                self._ended = None, missed, False, self._starts
                self._hand_over(None)
            self._hand, self._starts = events[0], []
        if events and events[-1][0] != "win" and events[0] == self._reported:
            self._reported = None  # the page was reloaded, so this is a new hand
            self._starts = []
        if ("fold", "You") not in events or not self._starts:
            self._starts = [*self._starts[:2], view]
        if (events and events[0][0] == "hand" and events[-1][0] == "win"
                and events[0] != self._reported):
            self._ended = view, events, self._log.gap, self._starts
        return True

    def finish(self):
        """Report anything still waiting. Call this when recording stops."""
        if self._ended:
            self._hand_over(self._ended[0])
        if self._executor:
            self._executor.shutdown(wait=True)

    def _hand_over(self, view):
        _, events, gap, starts = self._ended
        self._ended, self._reported = None, events[0]
        if self._executor:
            self._executor.submit(self._report, view, events, gap, starts)
        else:
            self._report(view, events, gap, starts)

    def _report(self, view, events, gap, starts):
        table = FinalTable(None, [], None)
        try:
            if view:
                table = view.read_table()
            elif starts:
                # The finished table was never seen, so its chips and board
                # aren't known. Only the names, dealer and your cards are.
                table = starts[-1].read_table()
                table.board, table.pot = [], None
                for seat in table.seats.values():
                    seat.chips = None
            self._fill_in(table, starts)
        except Exception:
            # Keep the hand anyway. What's missing gets marked as unclear.
            logging.exception("Could not read the finished table")
        hand = build_hand(events, table, gap)
        if not view:
            hand["unclear"].insert(0, "The finished table was never in view.")
        self._on_hand(hand)

    @staticmethod
    def _fill_in(table, starts):
        """A seat that folds turns see-through, so use the hand's start for the
        dealer and your cards. The very first picture may still be fading in, so
        it isn't the first choice."""
        you = table.seats.get("You")
        for start in starts[1:] + starts[:1]:
            missing = you and (not you.cards or None in you.cards)
            if table.dealer and not missing:
                return
            early = start.read_table()
            table.dealer = table.dealer or early.dealer
            if missing and "You" in early.seats:
                you.cards = early.seats["You"].cards or you.cards
