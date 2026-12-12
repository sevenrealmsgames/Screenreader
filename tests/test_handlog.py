from screenrecognition.table.handlog import HandLog, parse_lines


def test_reads_each_kind_of_line():
    lines = ["Hand 12", "Rosa is topped up to $1000.", "Mika calls $10.", "You raise to $1,040.",
             "Lou bets $20 (all-in).", "Dev folds.", "You check.", "Flop: Ad Ks 2s",
             "You show a pair of aces.", "You win $90 with a pair of aces."]
    assert parse_lines(lines) == [
        ("hand", 12), ("topup", "Rosa", 1000), ("call", "Mika", 10, False),
        ("raise", "You", 1040, False), ("bet", "Lou", 20, True), ("fold", "Dev"),
        ("check", "You"), ("street", "Flop"), ("show", "You", "a pair of aces"),
        ("win", "You", 90, "a pair of aces")]


def test_win_without_a_showdown():
    assert parse_lines(["Sam wins $45. Everyone else folded."]) == [("win", "Sam", 45, None)]


def test_small_reading_slips_are_forgiven():
    assert parse_lines(["Mika calls$10", "You  raise  to $4O.", "Dev checks,", "Flop A 7"]) == [
        ("call", "Mika", 10, False), ("raise", "You", 40, False), ("check", "Dev"),
        ("street", "Flop")]


def test_lines_wrapped_by_a_narrow_panel_are_joined():
    # Newest is at the top of the panel, but a wrapped line still reads downwards.
    log = HandLog()
    log.see(["Lou wins $345 with a full house,", "kings full of twos.", "Lou shows a full house,",
             "kings full of twos.", "Hand 3"])
    assert log.events == [("hand", 3), ("show", "Lou", "a full house, kings full of twos"),
                          ("win", "Lou", 345, "a full house, kings full of twos")]


def test_scrolling_panel_is_stitched_back_together():
    said = ["Hand 4", "Mika calls $10.", "You call $10.", "Rosa calls $10.", "Dev checks.",
            "Flop: 2 3 4", "Rosa checks.", "Dev checks.", "Mika checks.", "You check.",
            "Turn: 2 3 4 5", "Rosa checks.", "Dev checks.", "Mika bets $20."]
    log = HandLog()
    for end in range(2, len(said) + 1, 2):
        log.see(list(reversed(said[max(0, end - 6):end])))
    assert log.events == parse_lines(said)
    assert not log.gap


def test_missing_lines_are_noticed():
    log = HandLog()
    log.see(["Mika calls $10.", "Hand 4"])
    log.see(["Dev bets $50.", "Rosa checks."])
    assert log.gap


def test_next_hand_starts_a_fresh_log():
    log = HandLog()
    log.see(["Dev wins $15. Everyone else folded.", "Hand 4"])
    log.see(["Mika calls $10.", "Hand 5", "Dev wins $15. Everyone else folded.", "Hand 4"])
    assert log.events == [("hand", 5), ("call", "Mika", 10, False)]


def test_starting_in_the_middle_of_a_hand_is_a_gap():
    log = HandLog()
    log.see(["Rosa checks.", "Flop: 2 3 4"])
    assert log.gap
    log.see(["Hand 8", "Dev wins $15. Everyone else folded."])
    assert not log.gap


def test_end_of_the_last_hand_is_kept_when_the_next_is_dealt_at_once():
    log = HandLog()
    log.see(["Rosa folds.", "You fold.", "Hand 4"])
    log.see(["Hand 5", "Dev wins $15. Everyone else folded.", "Rosa folds.", "You fold."])
    assert log.events == [("hand", 5)]
    assert log.previous == [("hand", 4), ("fold", "You"), ("fold", "Rosa"),
                            ("win", "Dev", 15, None)]


def test_an_older_look_at_the_log_changes_nothing():
    # A preview running behind, or the panel being scrolled, shows older lines.
    said = ["Hand 1", "Mika raises to $30.", "You fold.", "Rosa folds.", "Dev calls $30.",
            "Flop: x", "Dev checks.", "Mika bets $40.", "Dev calls $40.", "Turn: x", "Dev checks."]
    log = HandLog()
    log.see(list(reversed(said[:8])))
    log.see(list(reversed(said[3:])))
    log.see(list(reversed(said[4:10])))
    log.see(list(reversed(said[6:10])))
    assert log.events == parse_lines(said) and not log.gap
    log.see(["Mika checks.", "Dev checks.", "Turn: x", "Dev calls $40."])
    assert log.events == parse_lines(said + ["Mika checks."]) and not log.gap
