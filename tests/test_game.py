import random

import pytest

from friendstable.game import AWAY_SECONDS, Refused, Table
from friendstable.poker import card


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def make(*names, advise=None, seed=1):
    clock = Clock()
    table = Table(clock, random.Random(seed), advise or (lambda *a, **k: FOLD))
    seats = [table.join(name) for name in names]
    return table, seats, clock


FOLD = {"move": "fold", "to": 0, "owe": 10, "chance": .1, "need": .3, "why": "Weak.", "all_in": False}
CALL = {**FOLD, "move": "call", "why": "Cheap."}
SHOVE = {**FOLD, "move": "raise", "to": 1000, "why": "Strong.", "all_in": True}


def run(table, clock, seconds, step=.25):
    for _ in range(int(seconds / step)):
        clock.now += step
        table.tick()


def turn(table):
    return next((p for p in table.players if p is table.turn), None)


def deal(table, clock, holes=None, board=None):
    table.deal(table.players[0].token)
    for player, hole in zip(table.players, holes or []):
        player.hole = [card(c) for c in hole.split()]
    if board:
        table.run = [card(c) for c in board.split()]
    table.tick()


def total(table):
    return sum(p.chips + p.total for p in table.players)


def test_blinds_and_first_turn_with_three_players():
    table, seats, clock = make("Ann", "Bob", "Cat")
    deal(table, clock)
    a, b, c = table.players
    assert (a.chips, b.chips, c.chips) == (1000, 995, 990) and turn(table) is a


def test_two_players_dealer_posts_small_and_acts_first():
    table, seats, clock = make("Ann", "Bob")
    deal(table, clock)
    a, b = table.players
    assert (a.bet, b.bet) == (5, 10) and turn(table) is a


def test_everyone_folding_wins_the_pot():
    table, (a, b, c), clock = make("Ann", "Bob", "Cat")
    deal(table, clock)
    table.act(a, "fold")
    table.act(b, "fold")
    assert table.over and table.players[2].chips == 1005 and total(table) == 3000
    assert all(not p.shown for p in table.players)


def test_best_hand_wins_at_the_end():
    table, (a, b), clock = make("Ann", "Bob")
    deal(table, clock, ["As Ah", "7c 2d"], "Kd 9h 5s 3c Jd")
    table.act(a, "raise", 100)
    table.act(b, "call")
    run(table, clock, 3)
    for _ in range(3):
        table.act(b, "call")
        table.act(a, "call")
        run(table, clock, 3)
    assert table.over and [p.chips for p in table.players] == [1100, 900]
    assert "Ann wins $200 with a pair of aces." in [e["text"] for e in table.events]


def test_side_pots_and_spare_chips_go_to_the_right_players():
    table, (a, b, c), clock = make("Ann", "Bob", "Cat")
    table.players[0].chips, table.players[1].chips = 100, 400
    deal(table, clock, ["As Ah", "Ks Kh", "2c 7d"], "Qd 9h 5s 3c Jd")
    table.act(a, "raise", 100)
    table.act(b, "raise", 400)
    table.act(c, "raise", 1000)
    run(table, clock, 12)
    # Ann can only win 100 from each; Bob wins the rest up to 400; Cat's extra 600 returns.
    assert table.over and [p.chips for p in table.players] == [300, 600, 600]


def test_equal_hands_split():
    table, (a, b), clock = make("Ann", "Bob")
    deal(table, clock, ["As Kh", "Ad Kc"], "Qd Jh Ts 3c 2d")
    table.act(a, "raise", 1000)
    table.act(b, "call")
    run(table, clock, 12)
    assert [p.chips for p in table.players] == [1000, 1000]


@pytest.mark.parametrize("who,move,to", [
    (1, "fold", None), (0, "raise", 15), (0, "raise", 5000), (0, "raise", None),
    (0, "raise", True), (0, "dance", None)])
def test_moves_that_break_the_rules_are_refused(who, move, to):
    table, seats, clock = make("Ann", "Bob", "Cat")
    deal(table, clock)
    with pytest.raises(Refused):
        table.act(seats[who], move, to)
    assert total(table) == 3000


def test_nobody_is_sent_anyone_elses_cards():
    table, (a, b), clock = make("Ann", "Bob")
    deal(table, clock)
    seen = {p["name"]: p["cards"] for p in table.view(a)["players"]}
    assert len(seen["Ann"]) == 2 and seen["Bob"] == ["", ""]
    assert {p["name"]: p["cards"] for p in table.view(None)["players"]}["Ann"] == ["", ""]
    assert b not in str(table.view(a)) and a not in str(table.view(a))


# --- the helped seat


def helped(advice, *, wait=10):
    table, (a, b), clock = make("Ann", "Bob", advise=lambda *args, **kw: advice)
    table.help(a, True, wait)
    deal(table, clock)
    return table, a, b, clock


def test_coach_plays_if_nothing_is_chosen():
    table, a, b, clock = helped(CALL)
    assert table.view(a)["coach"]["move"] == "call"
    run(table, clock, 8)
    assert turn(table).name == "Ann"
    run(table, clock, 3)
    assert table.players[0].bet == 10 and turn(table).name == "Bob"


def test_their_own_choice_beats_the_coach():
    table, a, b, clock = helped(CALL)
    run(table, clock, 2)
    table.act(a, "fold")
    assert table.over and table.players[0].folded


def test_coach_can_be_told_to_go_ahead_or_to_wait():
    table, a, b, clock = helped(CALL)
    table.hold(a)
    run(table, clock, 30)
    assert turn(table).name == "Ann"
    table.go(a)
    assert turn(table).name == "Bob"


def test_coach_never_goes_all_in_without_a_yes():
    table, a, b, clock = helped(SHOVE)
    assert table.view(a)["coach"]["asks"]
    run(table, clock, 40)
    assert turn(table).name == "Ann" and table.players[0].chips > 0
    table.go(a)
    assert table.players[0].all_in


def test_no_answer_to_an_all_in_folds_in_the_end_instead():
    table, a, b, clock = helped(SHOVE)
    run(table, clock, AWAY_SECONDS + 2)
    assert table.players[0].folded and not table.players[0].all_in


def test_everyone_can_see_who_has_the_coach_but_not_what_it_says():
    table, a, b, clock = helped(CALL)
    view = table.view(b)
    assert [p["helped"] for p in view["players"]] == [True, False] and view["coach"] is None
    assert any("coach" in e["text"] for e in view["events"])


def test_turning_help_off_stops_it():
    table, a, b, clock = helped(CALL)
    table.help(a, False)
    run(table, clock, 20)
    assert turn(table).name == "Ann" and table.view(a)["coach"] is None


def test_someone_who_walks_away_does_not_hold_up_the_game():
    table, (a, b), clock = make("Ann", "Bob")
    deal(table, clock)
    run(table, clock, AWAY_SECONDS + 2)
    assert table.over and table.players[0].folded


# --- people coming and going


def test_joining_mid_hand_waits_for_the_next_one():
    table, (a, b), clock = make("Ann", "Bob")
    deal(table, clock)
    c = table.join("Cat")
    assert not table.players[2].playing
    table.act(a, "fold")
    table.deal(b)
    assert table.players[2].playing


def test_leaving_folds_and_frees_the_seat():
    table, (a, b, c), clock = make("Ann", "Bob", "Cat")
    deal(table, clock)
    table.leave(a)
    assert turn(table).name == "Bob"
    table.act(b, "fold")
    table.deal(b)
    assert [p.name for p in table.players] == ["Bob", "Cat"]


def test_names_are_tidied_and_must_be_different():
    table, _, _ = make("Ann")
    for name in ("", "   ", "ann", "x" * 40, 5):
        with pytest.raises(Refused):
            table.join(name)


def test_table_is_full_at_six():
    table, *_ = make(*"ABCDEF")
    with pytest.raises(Refused):
        table.join("G")


def test_broke_players_are_topped_up():
    table, (a, b), clock = make("Ann", "Bob")
    table.players[0].chips = 0
    deal(table, clock)
    assert table.players[0].chips + table.players[0].bet == 1000


@pytest.mark.parametrize("seed", range(40))
def test_chips_never_appear_or_vanish_in_random_games(seed):
    rng = random.Random(seed)
    table, seats, clock = make(*"ABCDEF"[:rng.randint(2, 6)], seed=seed)
    for player in table.players:
        player.chips = rng.choice([5, 8, 40, 333, 1000])
    for _ in range(12):
        table.deal(seats[0])
        before = total(table)
        for _ in range(400):
            run(table, clock, 1)
            if table.over:
                break
            player = turn(table)
            if not player:
                continue
            most, low = player.bet + player.chips, table.current + table.least
            move = rng.choice(["fold", "call", "call", "raise"])
            if move == "raise" and most > table.current:
                table.act(player.token, "raise", most if most < low else rng.randint(low, most))
            elif move != "raise":
                table.act(player.token, move)
            assert total(table) == before
        assert table.over and sum(p.chips for p in table.players) == before


def test_countdown_starts_after_the_advice_has_been_read_aloud():
    table, a, b, clock = helped(CALL)
    table.reading(a)
    run(table, clock, 15)           # still listening
    assert turn(table).name == "Ann"
    table.reading(a, done=True)
    run(table, clock, 8)
    assert turn(table).name == "Ann"
    table.reading(a)                # asking again can't put it off for ever
    run(table, clock, 4)
    assert turn(table).name == "Bob"
