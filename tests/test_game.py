import random

import pytest

from friendstable.game import AWAY_SECONDS, BLINDS, NEXT_HAND_SECONDS, Refused, Table
from friendstable import poker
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
    table.help(a, True, wait, vary=False, ask_all_in=True, fun=False)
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


def test_wait_is_different_each_turn_between_three_seconds_and_the_longest():
    table, (a, b), clock = make("Ann", "Bob", advise=lambda *args, **kw: CALL)
    table.help(a, True, 12)
    waits = []
    for _ in range(60):
        table.deal(a)
        while not table.over:
            if turn(table) is table.players[0]:
                start, shown = clock.now, None
                while turn(table) is table.players[0]:
                    run(table, clock, .25)
                    shown = shown or table.view(a)["coach"]
                waits.append(clock.now - start)
                assert abs(shown["wait"] - waits[-1]) <= .5
            elif turn(table):
                table.act(b, "call")
            else:
                run(table, clock, .25)
    assert 3 <= min(waits) < 4 and 11 < max(waits) <= 12.5
    assert len({round(w) for w in waits}) >= 8


def test_varied_wait_still_starts_after_reading_aloud():
    table, (a, b), clock = make("Ann", "Bob", advise=lambda *args, **kw: CALL)
    table.help(a, True, 12)
    deal(table, clock)
    wait = table.view(a)["coach"]["wait"]
    table.reading(a)
    run(table, clock, 20)
    assert turn(table).name == "Ann"
    table.reading(a, done=True)
    run(table, clock, wait - .5)
    assert turn(table).name == "Ann"
    run(table, clock, 1)
    assert turn(table).name == "Bob"


# --- dealing by itself


def finished_hand():
    table, (a, b), clock = make("Ann", "Bob")
    table.auto = True
    deal(table, clock)
    table.act(a, "fold")
    return table, a, b, clock


def test_next_hand_deals_itself_after_a_pause():
    table, a, b, clock = finished_hand()
    assert 0 < table.view(a)["deals_in"] <= NEXT_HAND_SECONDS
    run(table, clock, NEXT_HAND_SECONDS - 1)
    assert table.over
    run(table, clock, 2)
    assert table.hand == 2 and not table.over


def test_first_hand_waits_for_someone_to_start():
    table, _, clock = make("Ann", "Bob")
    table.auto = True
    run(table, clock, 60)
    assert table.hand == 0 and table.view(None)["deals_in"] is None


def test_dealing_can_be_paused_and_started_again():
    table, a, b, clock = finished_hand()
    table.deal_by_itself(b, False)
    run(table, clock, 30)
    assert table.over and table.view(a)["deals_in"] is None
    table.deal_by_itself(a, True)
    run(table, clock, NEXT_HAND_SECONDS + 1)
    assert table.hand == 2


def test_next_hand_waits_while_the_last_one_is_still_being_read_aloud():
    table, a, b, clock = finished_hand()
    table.listening(a, True)
    run(table, clock, NEXT_HAND_SECONDS + 10)
    assert table.over
    table.listening(a, False)
    run(table, clock, 1)
    assert table.hand == 2


def test_listening_cannot_hold_up_the_game_for_ever():
    table, a, b, clock = finished_hand()
    table.listening(a, True)
    for _ in range(65):
        table.view(a)  # their page is still open
        run(table, clock, 1)
    assert table.hand == 2


def test_dealing_stops_when_everyone_has_closed_the_page():
    table, a, b, clock = finished_hand()
    run(table, clock, 200, step=60)  # nobody has looked at the table for a long time
    assert table.hand == 1
    table.view(a)                    # someone is back
    run(table, clock, NEXT_HAND_SECONDS + 1)
    assert table.hand == 2


def test_nothing_deals_itself_to_one_player():
    table, a, b, clock = finished_hand()
    table.leave(b)
    run(table, clock, 30)
    assert table.hand == 1 and table.view(a)["deals_in"] is None


def test_with_no_input_the_coach_goes_all_in_by_itself():
    table, (a, b), clock = make("Ann", "Bob", advise=lambda *args, **kw: SHOVE)
    table.help(a, True, 12)
    deal(table, clock)
    coach = table.view(a)["coach"]
    assert coach["all_in"] and not coach["asks"] and coach["left"] <= 12
    run(table, clock, 13)
    assert table.players[0].all_in


def test_an_all_in_can_still_be_overruled():
    table, (a, b), clock = make("Ann", "Bob", advise=lambda *args, **kw: SHOVE)
    table.help(a, True, 12)
    deal(table, clock)
    run(table, clock, 2)
    table.act(a, "fold")
    assert table.players[0].folded and not table.players[0].all_in


def test_the_game_runs_for_hours_with_no_input_at_all():
    clock = Clock()
    table = Table(clock, random.Random(3))
    table.auto = True
    a = table.join("Friend")
    table.help(a, True, 12)
    for _ in range(5):
        table.add_computer(a)
    table.deal(a)
    chips = []
    while clock.now < 2 * 3600:
        table.view(a)
        run(table, clock, 1, step=.5)
        if table.over and (not chips or chips[-1][0] != table.hand):
            chips.append((table.hand, sum(p.chips for p in table.players)))
    assert table.hand > 60
    assert all(total % 5 == 0 and total >= 6000 for _, total in chips)


# --- what the coach makes of everyone's betting


def asked_with(table, player):
    """What the coach is told when this player asks."""
    told = {}

    def advise(*args, **how):
        told.update(how)
        return CALL
    table._advise = advise
    table._ask(player)
    return told["reads"]


def test_betting_is_judged_player_by_player():
    table, (a, b, c), clock = make("Ann", "Bob", "Cat")
    deal(table, clock)
    ann, bob, cat = table.players
    table.act(a, "raise", 40)
    table.act(b, "call")
    (ann_start, _), (bob_start, _) = asked_with(table, cat)
    assert ann_start > bob_start >= 1
    table.act(c, "raise", 120)
    table.act(a, "raise", 400)
    assert asked_with(table, bob)[0][0] > ann_start  # raising again says more


def test_bets_after_the_flop_are_judged_by_size():
    def flop_bet(amount):
        table, (a, b), clock = make("Ann", "Bob")
        deal(table, clock)
        table.act(a, "call")
        table.act(b, "check")
        run(table, clock, 2)
        table.act(b, "raise", amount) if amount else table.act(b, "check")
        return asked_with(table, table.players[0])[0][1]
    assert flop_bet(0) == 1 < flop_bet(10) < flop_bet(200)


def test_someone_who_raises_all_the_time_is_believed_less():
    def read(raises, calls):
        table, (a, b), clock = make("Ann", "Bob")
        deal(table, clock)
        table.players[0].raises, table.players[0].choices = raises, raises + calls
        table.act(a, "raise", 40)
        return asked_with(table, table.players[1])[0][0]
    assert read(1, 20) > read(5, 15) > read(15, 5)


def test_judgement_never_depends_on_hidden_cards():
    def advice(hole):
        table, (a, b), clock = make("Ann", "Bob", advise=poker.advise)
        deal(table, clock, ["7c 2d", hole][::-1])
        table.act(a, "raise", 60)
        table.players[1].hole = [card("Ah"), card("Js")]
        return table._ask(table.players[1], rng=random.Random(4))
    assert advice("As Ad") == advice("3c 4d")


def test_reason_says_who_is_thought_to_be_strong():
    table, (a, b), clock = make("Ann", "Bob", advise=poker.advise)
    table.help(b, True, 10, fun=False)
    deal(table, clock)
    table.act(a, "raise", 60)
    table.tick()
    assert "Ann" in table.view(b)["coach"]["why"]


# --- a bit of fun: bluffs and surprise big bets

CHECK = {**FOLD, "move": "check", "owe": 0, "why": "Weak."}
GOOD = {**FOLD, "move": "raise", "to": 30, "chance": .8, "why": "Strong."}


def fun_moves(advice, *, fun=True, before=None, tries=400):
    """What the helped player is told, many times over, first to act on the flop."""
    out = []
    for seed in range(tries):
        table, (a, b), clock = make("Ann", "Bob", advise=lambda *args, **kw: dict(advice),
                                    seed=seed)
        table.help(b, True, 10, fun=fun)
        deal(table, clock)
        table.act(a, "call")
        table.act(b, "check")
        run(table, clock, 1.25)
        if before:
            before(table)
        out.append(table._ask(table.players[1]))
    return out


def test_sometimes_bluffs_when_everyone_looks_weak():
    bluffs = [a for a in fun_moves(CHECK) if a["move"] == "raise"]
    assert .1 < len(bluffs) / 400 < .4
    assert all(10 <= a["to"] <= 250 and not a["all_in"] and "bluff" in a["why"] for a in bluffs)


def test_does_not_bluff_into_strength_or_at_people_who_never_fold():
    def strong(table):
        table.players[0].read = [3, 1]

    def sticky(table):
        table.players[0].choices, table.players[0].folds = 40, 1
    for before in (strong, sticky):
        bluffs = [a for a in fun_moves(CHECK, before=before) if a["move"] == "raise"]
        assert len(bluffs) / 400 < .06  # only the rare silly one


def test_good_hands_sometimes_bet_much_bigger():
    sizes = {a["to"] for a in fun_moves(GOOD)}
    assert 30 in sizes and max(sizes) > 30


def test_fun_can_be_turned_off():
    assert {a["move"] for a in fun_moves(CHECK, fun=False)} == {"check"}
    assert {a["to"] for a in fun_moves(GOOD, fun=False)} == {30}


def test_good_pairs_are_not_scared_off_by_a_small_raise():
    table, (a, b), clock = make("Ann", "Bob", advise=poker.advise)
    table.help(b, True, 10, fun=False)
    deal(table, clock, ["Kd 3c", "Js Jh"])
    table.act(a, "raise", 35)
    table.tick()
    assert table.plan["move"] in ("call", "raise")


# --- first to act at a full table


def first_to_act(hole, big=10):
    table, seats, clock = make(*"ABCDEF", advise=poker.advise)
    table.level = [b for _, b in BLINDS].index(big)
    for player in table.players:
        player.chips = 100 * big
    deal(table, clock)
    player = table.turn
    player.hole, player.fun = [card(c) for c in hole.split()], False
    return table._ask(player, rng=random.Random(5), tries=3000)["move"]


@pytest.mark.parametrize("hole", ["Ah Jd", "Qs Qh", "Js Jh", "Th Td", "Ks Qs", "Ad Kc"])
def test_good_hands_are_played_when_first_to_act(hole):
    assert first_to_act(hole) in ("call", "raise")


@pytest.mark.parametrize("hole", ["7h 2d", "Qd 6c", "9s 4h", "Jc 3d"])
def test_poor_hands_still_fold_when_first_to_act(hole):
    assert first_to_act(hole) == "fold"


@pytest.mark.parametrize("hole", ["Ah Jd", "Qs Qh", "7h 2d", "Qd 6c"])
def test_coach_plays_the_same_way_when_the_blinds_are_bigger(hole):
    assert first_to_act(hole, big=100) == first_to_act(hole, big=10)


# --- blinds going up


def play_out(table, clock):
    while not table.over:
        if table.turn:
            table.act(table.turn.token, "fold")
        else:
            run(table, clock, .25)


def test_blinds_go_up_every_ten_hands_and_everyone_is_told():
    table, (a, b), clock = make("Ann", "Bob")
    table.raise_blinds(a, True)
    seen = []
    for _ in range(45):
        table.deal(a)
        seen.append((table.small, table.big))
        assert sorted(p.bet for p in table.players) == [table.small, table.big]
        play_out(table, clock)
        for player in table.players:
            player.chips = 1000
    assert [seen[i] for i in (0, 9, 10, 20, 30, 40, 44)] == [
        (5, 10), (5, 10), (10, 20), (15, 30), (25, 50), (50, 100), (50, 100)]
    assert any("The blinds go up to 50 and 100." == e["text"] for e in table.events)


def test_smallest_raise_follows_the_blinds():
    table, (a, b), clock = make("Ann", "Bob")
    table.change_blinds(a, 1)
    table.deal(a)
    assert (table.big, table.view(a)["ask"]["low"]) == (20, 40)


def test_blinds_can_be_changed_by_hand_from_the_next_hand():
    table, (a, b), clock = make("Ann", "Bob")
    deal(table, clock)
    for _ in range(9):
        table.change_blinds(a, 1)
    assert table.big == 10 and table.view(a)["blinds"]["next"] == [50, 100]
    play_out(table, clock)
    table.deal(b)
    assert table.big == 100
    for _ in range(9):
        table.change_blinds(b, -1)
    play_out(table, clock)
    table.deal(b)
    assert table.big == 10


def test_rising_blinds_can_be_turned_off():
    table, (a, b), clock = make("Ann", "Bob")
    table.raise_blinds(a, False)
    for _ in range(25):
        table.deal(a)
        play_out(table, clock)
    assert table.big == 10


def test_coach_is_told_the_blinds():
    table, (a, b), clock = make("Ann", "Bob")
    table.change_blinds(a, 1)
    told = {}
    table._advise = lambda *args, **how: told.update(how) or dict(CALL)
    table.deal(a)
    table._ask(table.turn)
    assert told["big"] == 20
