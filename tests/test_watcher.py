import threading
from concurrent.futures import ThreadPoolExecutor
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


def view(lines, dealer, cards):
    def read_table():
        return FinalTable(dealer, [], 15, {
            "You": Seat(1000, cards), "Rosa": Seat(995, None), "Dev": Seat(1005, None)})
    return SimpleNamespace(log_lines=lambda: lines, read_table=read_table)


def watcher():
    screen, hands = Screen(), []
    return TableWatcher(screen, hands.append), screen, hands


def test_cards_and_dealer_hidden_by_folding_come_from_the_start_of_the_hand():
    hands = []
    watch = TableWatcher(SimpleNamespace(look=lambda shown: shown), hands.append)
    watch.feed(view(["Hand 2"], "You", ["2h", "7c"]))
    watch.feed(view(OVER[1:], None, None))
    watch.feed(view(OVER, None, None))
    watch.feed(view(OVER, None, None))
    assert hands[0]["unclear"] == []
    assert hands[0]["players"][0]["cards"] == ["2h", "7c"]
    assert hands[0]["players"][0]["position"] == "button"


def test_start_of_hand_is_tried_again_if_the_first_picture_was_still_fading_in():
    hands = []
    watch = TableWatcher(SimpleNamespace(look=lambda shown: shown), hands.append)
    watch.feed(view(["Hand 2"], None, None))
    watch.feed(view(["Hand 2"], "You", [None, "7c"]))
    watch.feed(view(["Hand 2"], None, ["2h", "7c"]))
    for _ in range(2):
        watch.feed(view(OVER, None, None))
    assert hands[0]["unclear"] == []
    assert hands[0]["players"][0]["cards"] == ["2h", "7c"]


def test_reading_the_table_does_not_hold_up_the_next_hand():
    free, hands = threading.Event(), []

    def slow_table():
        free.wait(5)
        return view(OVER, "You", ["2h", "7c"]).read_table()

    over = SimpleNamespace(log_lines=lambda: OVER, read_table=slow_table)
    watch = TableWatcher(SimpleNamespace(look=lambda shown: shown), hands.append,
                         ThreadPoolExecutor(1))
    watch.feed(over)
    watch.feed(over)
    watch.feed(view(["Hand 3"], "Rosa", None))
    assert hands == []
    free.set()
    watch.finish()
    assert [h["hand_number"] for h in hands] == [2]


def test_stopping_right_after_a_hand_still_reports_it():
    watch, _, hands = watcher()
    watch.feed((OVER, 1000))
    assert hands == []
    watch.finish()
    assert len(hands) == 1


def test_a_hand_is_never_lost_even_if_its_table_cannot_be_read():
    def broken():
        raise ValueError("odd picture")
    hands = []
    watch = TableWatcher(SimpleNamespace(look=lambda shown: shown), hands.append)
    for _ in range(2):
        watch.feed(SimpleNamespace(log_lines=lambda: OVER, read_table=broken))
    assert hands[0]["hand_number"] == 2 and hands[0]["unclear"]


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


def test_a_hand_whose_end_was_never_seen_is_saved_as_unclear():
    watch, _, hands = watcher()
    watch.feed((OVER[1:], 1000))
    watch.feed((["Hand 3"] + OVER, 990))
    watch.feed((["Hand 3"] + OVER, 990))
    assert [h["hand_number"] for h in hands] == [2]
    assert any("finished table" in note for note in hands[0]["unclear"])
    you = hands[0]["players"][0]
    assert you["cards"] == ["2h", "7c"] and you["end_stack"] is None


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


def test_a_hand_already_saved_with_a_gap_is_not_saved_again():
    watch, _, hands = watcher()
    watch.feed((["Hand 2"], 1000))
    for _ in range(2):  # the middle of the hand was never in view
        watch.feed((OVER[:1], 1000))
    watch.feed((["Hand 3"] + OVER, 990))
    assert len(hands) == 1


def test_reloading_the_page_starts_again_at_the_same_number():
    watch, _, hands = watcher()
    for lines in (["Hand 2"], OVER, OVER, ["Hand 2"], OVER[1:], OVER, OVER, OVER):
        watch.feed((lines, 1000))
    assert len(hands) == 2
