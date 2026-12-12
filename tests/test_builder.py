from screenrecognition.table.builder import FinalTable, Seat, build_hand
from screenrecognition.table.handlog import parse_lines


def table(dealer="You", board=(), pot=None, **seats):
    return FinalTable(dealer=dealer, board=list(board), pot=pot, seats={
        name: Seat(chips=chips, cards=cards) for name, (chips, cards) in seats.items()})


FULL = ["Hand 7", "Mika calls $10.", "You raise to $40.", "Rosa folds.", "Dev calls $40.",
        "Mika folds.", "Flop: x", "Dev checks.", "You bet $50.", "Dev calls $50.", "Turn: x",
        "Dev checks.", "You check.", "River: x", "Dev bets $100.", "You call $100.",
        "You show a pair of aces.", "Dev shows king high.", "You win $395 with a pair of aces."]
BOARD = ["Ad", "Ks", "2s", "7h", "3c"]


def full(**changes):
    seats = dict(You=(1205, ["Ah", "Qd"]), Rosa=(995, None), Dev=(810, ["Kd", "Jd"]),
                 Mika=(990, None))
    return table(board=BOARD, pot=395, **{**seats, **changes})


def test_whole_hand():
    hand = build_hand(parse_lines(FULL), full())
    assert hand["hand_number"] == 7
    assert hand["board"] == BOARD
    assert hand["pot"] == 395
    assert hand["winners"] == [{"player": "You", "amount": 395, "with": "a pair of aces"}]
    assert hand["unclear"] == []
    you = hand["players"][0]
    assert you == {"name": "You", "hero": True, "position": "button",
                   "start_stack": 1000, "end_stack": 1205, "cards": ["Ah", "Qd"]}
    assert [(p["name"], p["position"], p["start_stack"]) for p in hand["players"]] == [
        ("You", "button", 1000), ("Rosa", "small blind", 1000), ("Dev", "big blind", 1000),
        ("Mika", "cutoff", 1000)]
    assert [s["name"] for s in hand["streets"]] == ["preflop", "flop", "turn", "river"]
    assert hand["streets"][0]["actions"][1] == {
        "player": "You", "action": "raise", "to": 40, "all_in": False}
    assert hand["streets"][2]["actions"][1] == {"player": "You", "action": "check"}


def test_everyone_folds_before_the_flop():
    events = parse_lines(["Hand 2", "You fold.", "Rosa folds.",
                          "Dev wins $15. Everyone else folded."])
    hand = build_hand(events, table(pot=15, You=(1000, ["2h", "7c"]), Rosa=(995, None),
                                    Dev=(1005, None)))
    assert hand["unclear"] == []
    assert hand["board"] == []
    assert [p["start_stack"] for p in hand["players"]] == [1000, 1000, 1000]


def test_heads_up_the_dealer_posts_the_small_blind():
    events = parse_lines(["Hand 2", "You fold.", "Rosa wins $15. Everyone else folded."])
    hand = build_hand(events, table(pot=15, You=(995, ["2h", "7c"]), Rosa=(1005, None)))
    assert [p["position"] for p in hand["players"]] == ["button", "big blind"]
    assert [p["start_stack"] for p in hand["players"]] == [1000, 1000]


def test_skipping_to_the_flop_everyone_puts_in_the_big_blind():
    events = parse_lines(["Hand 2", "Using your set-up.",
                          "Everyone puts in $10 and goes straight to the flop.", "Flop: x",
                          "Rosa checks.", "You bet $20.", "Rosa folds.",
                          "You win $40. Everyone else folded."])
    hand = build_hand(events, table(pot=40, board=BOARD[:3], You=(1010, ["Ah", "Qd"]),
                                    Rosa=(990, None)))
    assert hand["unclear"] == []
    assert hand["everyone_posted"] == 10


def test_a_pot_that_does_not_add_up_is_marked_unclear():
    missing_call = [line for line in FULL if line != "Dev calls $50."]
    assert any("pot" in note for note in build_hand(parse_lines(missing_call), full())["unclear"])


def test_unread_cards_are_marked_and_not_guessed():
    hand = build_hand(parse_lines(FULL), full(You=(1205, ["Ah", None])))
    assert hand["players"][0]["cards"] == ["Ah", None]
    assert any("your cards" in note.lower() for note in hand["unclear"])


def test_the_same_card_twice_is_marked_unclear():
    hand = build_hand(parse_lines(FULL), full(You=(1205, ["Ad", "Qd"])))
    assert any("twice" in note for note in hand["unclear"])


def test_short_board_is_marked_unclear():
    t = full()
    t.board = BOARD[:4]
    assert any("board" in note for note in build_hand(parse_lines(FULL), t)["unclear"])


def test_unread_dealer_is_marked_unclear():
    t = full()
    t.dealer = None
    hand = build_hand(parse_lines(FULL), t)
    assert hand["players"][0]["position"] is None
    assert hand["players"][0]["start_stack"] is None
    assert any("dealer" in note for note in hand["unclear"])


def test_short_stack_posts_only_what_it_has():
    # Dev had $6 left, so the big blind is $6 and the pot still adds up.
    events = parse_lines(["Hand 2", "You fold.", "Rosa calls $10.", "Flop: x", "Turn: x",
                          "River: x", "Rosa shows king high.", "Dev shows a pair of twos.",
                          "Dev wins $12 with a pair of twos.", "Rosa wins $4 with king high."])
    hand = build_hand(events, table(pot=16, board=BOARD, You=(1000, ["9h", "9c"]),
                                    Rosa=(994, ["Kd", "Jd"]), Dev=(12, ["2h", "5d"])))
    assert hand["unclear"] == []
    assert [p["start_stack"] for p in hand["players"]] == [1000, 1000, 6]
