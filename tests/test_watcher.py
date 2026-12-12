from types import SimpleNamespace

from PIL import Image

from screenrecognition.table.builder import FinalTable, Seat
from screenrecognition.table.watcher import TableWatcher

OVER = ["Dev wins $15. Everyone else folded.", "Rosa folds.", "You fold.", "Hand 2"]


class Screen:
    """Stands in for the picture reader: pictures are already lists of lines."""

    def __init__(self):
        self.tables_read = 0

    def look(self, shown):
        if shown is None:
            return None
        lines, chips = shown

        def read_table():
            self.tables_read += 1
            return FinalTable("You", [], 15, {
                "You": Seat(chips, ["2h", "7c"]), "Rosa": Seat(995, None),
                "Dev": Seat(1005, None)})
        return SimpleNamespace(log_lines=lambda: lines, read_table=read_table)


def watcher():
    screen, hands = Screen(), []
    return TableWatcher(screen, hands.append), screen, hands


def test_cards_and_dealer_hidden_by_folding_come_from_the_start_of_the_hand():
    def view(lines, dealer, cards):
        table = FinalTable(dealer, [], 15, {
            "You": Seat(1000, cards), "Rosa": Seat(995, None), "Dev": Seat(1005, None)})
        return SimpleNamespace(log_lines=lambda: lines, read_table=lambda: table,
                               read_start=lambda places: (dealer, cards))

    hands = []
    watch = TableWatcher(SimpleNamespace(look=lambda shown: shown), hands.append)
    watch.feed(view(["Hand 2"], "You", ["2h", "7c"]))
    watch.feed(view(OVER[1:], None, None))
    watch.feed(view(OVER, None, None))
    watch.feed(view(OVER, None, None))
    assert hands[0]["unclear"] == []
    assert hands[0]["players"][0]["cards"] == ["2h", "7c"]
    assert hands[0]["players"][0]["position"] == "button"


def test_nothing_is_reported_while_a_hand_is_being_played():
    watch, screen, hands = watcher()
    watch.feed((["Hand 2"], 1000))
    watch.feed((["You fold.", "Hand 2"], 1000))
    assert hands == [] and screen.tables_read == 0


def test_a_finished_hand_is_reported_once():
    watch, _, hands = watcher()
    watch.feed((OVER[1:], 1000))
    for _ in range(4):
        watch.feed((OVER, 1000))
    assert len(hands) == 1
    assert hands[0]["hand_number"] == 2 and hands[0]["unclear"] == []


def test_the_table_is_read_after_it_settles():
    watch, _, hands = watcher()
    watch.feed((OVER, 1))      # cards still turning over
    watch.feed((OVER, 1000))
    assert hands[0]["players"][0]["end_stack"] == 1000


def test_dealing_the_next_hand_at_once_does_not_lose_the_last_one():
    watch, _, hands = watcher()
    watch.feed((OVER, 1000))
    watch.feed((["Hand 3"] + OVER, 990))
    assert [h["hand_number"] for h in hands] == [2]
    assert hands[0]["players"][0]["end_stack"] == 1000


def test_hand_already_over_when_watching_starts_with_its_start_out_of_sight_is_skipped():
    watch, _, hands = watcher()
    watch.feed((OVER[:2], 1000))
    watch.feed((OVER[:2], 1000))
    assert hands == []


def test_covering_the_table_for_a_moment_is_harmless():
    watch, _, hands = watcher()
    watch.feed((OVER[1:], 1000))
    assert watch.feed(None) is False
    watch.feed((OVER, 1000))
    watch.feed((OVER, 1000))
    assert len(hands) == 1
