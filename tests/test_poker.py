import random

import pytest

from friendstable.poker import advise, card, describe, equity, evaluate, start_score


def cards(text):
    return [card(c) for c in text.split()]


@pytest.mark.parametrize("better,worse", [
    ("Ah Kh Qh Jh Th 2c 3d", "9c 9d 9h 9s Ac Kd 2h"),   # straight flush, four of a kind
    ("9c 9d 9h 9s 2c 3d 4h", "Ac Ad Ah Kc Kd 2h 3s"),   # four of a kind, full house
    ("2c 2d 2h 3c 3d 9h Js", "Ah Jh 9h 4h 2h Kc Kd"),   # full house, flush
    ("Ah Jh 9h 4h 2h Kc Qd", "Ac Kd Qh Js Tc 2h 3h"),   # flush, straight
    ("Ac 2d 3h 4s 5c Kd Kh", "Ac Ad Ah Kd Qs 9c 7h"),   # lowest straight, three of a kind
    ("6c 2d 3h 4s 5c Kd Kh", "Ac 2d 3h 4s 5c Kd Kh"),   # six high beats five high
    ("Ac Ad Kh Ks Qc 2d 3h", "Ac Ad Kh Ks Jc 2d 3h"),   # the kicker decides
    ("Ac Ad 8h 5s 4c 2d 3s", "Kc Kd Ah Qs Jc 2d 3h"),   # wheel beats a pair
])
def test_better_hands_win(better, worse):
    assert evaluate(cards(better)) > evaluate(cards(worse))


def test_same_hand_in_other_suits_is_a_tie():
    assert evaluate(cards("Ac Kd 8h 5s 4c")) == evaluate(cards("Ad Kh 8s 5c 4d"))


@pytest.mark.parametrize("hand,words", [
    ("Ah Ad 9c 5s 2d", "a pair of aces"), ("Ah Ad Ac 2s 2d", "a full house, aces full of twos"),
    ("Ah Kh Qh Jh Th", "a royal flush"), ("Ah 2d 3c 4s 5d", "a straight, five high"),
    ("Kh Kd 4c 4s 2d", "two pair, kings and fours"), ("Kh 9d 4c 3s 2d", "king high")])
def test_hands_in_words(hand, words):
    assert describe(evaluate(cards(hand))) == words


def test_chances_are_about_right():
    rng = random.Random(1)
    assert equity(cards("As Ah"), [], 1, 4000, rng) == pytest.approx(.85, abs=.03)
    assert equity(cards("Th 3d"), [], 3, 4000, rng) == pytest.approx(.19, abs=.03)
    board = cards("Ah Kh Qh Jh 2c")
    assert equity(cards("Th 3d"), board, 5, 200, rng) == 1


def ask(hole, board="", opp=1, bet=0, chips=1000, pot=15, current=10, least=10, reads=None):
    return advise(cards(hole), cards(board), opp, bet, chips, pot, current, least,
                  rng=random.Random(1), reads=reads)


def test_bad_hand_facing_a_bet_folds():
    advice = ask("Th 3d", opp=3, pot=615, current=200)
    assert advice["move"] == "fold" and "200" in advice["why"]


def test_bad_hand_checks_when_it_is_free():
    assert ask("7h 2d", "Ah Kd 9c", current=0, pot=40)["move"] == "check"


def test_strong_hand_raises_within_the_rules():
    advice = ask("As Ah", opp=3, pot=25, current=10)
    assert advice["move"] == "raise" and 20 <= advice["to"] <= 1000


def test_raise_for_everything_is_all_in():
    advice = ask("As Ah", opp=3, chips=60, pot=100, current=40, least=30)
    assert advice["move"] == "raise" and advice["to"] == 60 and advice["all_in"]


def test_call_for_the_last_chips_is_all_in():
    advice = ask("As Ah", chips=50, pot=400, current=200)
    assert advice["move"] == "call" and advice["all_in"]


# --- judging other people's hands from how they bet


def chance(hole, board="", reads=None, opp=1):
    return equity(cards(hole), cards(board), opp, 4000, random.Random(2), reads)


def test_starting_hands_are_ranked_sensibly():
    order = ["As Ah", "Kd Kh", "As Ks", "Td Th", "Ah Js", "Kh 9h", "Js 4d", "7h 2d"]
    scores = [start_score(*cards(hand)) for hand in order]
    assert scores == sorted(scores, reverse=True)


def test_stronger_betting_means_a_smaller_chance():
    quiet, called, raised, again = (chance("Ah Js", reads=[(k, 1)]) for k in (1, 2, 3, 5))
    assert quiet > called > raised > again
    assert quiet == pytest.approx(chance("Ah Js"), abs=.03)


def test_betting_on_the_flop_counts_too():
    board = "Kd 9h 5s"
    assert chance("Qs Qh", board, [(1, 4)]) < chance("Qs Qh", board, [(1, 1)]) - .1


def test_unbeatable_hands_stay_unbeatable():
    assert chance("Th 3d", "Ah Kh Qh Jh 2c", [(5, 5)]) == 1


def test_aces_before_the_flop_raise_at_a_full_table():
    for opp in range(1, 6):
        advice = ask("As Ah", opp=opp, pot=15 + 10 * (opp - 1), reads=[(1, 1)] * opp)
        assert advice["move"] == "raise", opp


def test_poor_hands_still_fold_to_a_raise():
    advice = ask("Qs 7h", opp=2, pot=75, current=40, least=30, reads=[(3, 1), (1, 1)])
    assert advice["move"] == "fold"


# --- protecting the chips


def careful(hole, board="", care=.3, **more):
    settings = dict(opponents=1, bet=0, chips=1000, pot=300, current=0, least=10, reads=[(2, 2)])
    return advise(cards(hole), cards(board), rng=random.Random(1), care=care,
                  **{**settings, **more})


def test_one_pair_does_not_call_off_the_whole_stack():
    shove = dict(pot=1300, current=1000, reads=[(1, 1)])
    assert careful("Ks 9d", "Kd 8c 4h 2s 6d", care=0, **shove)["move"] == "call"
    assert careful("9s 8d", "Ad 9c 4h 2s Kd", care=0, **shove)["move"] == "call"
    assert careful("9s 8d", "Ad 9c 4h 2s Kd", **shove)["move"] == "fold"


def test_the_best_hand_still_goes_all_the_way():
    board = "Kd Kc 4h 4s 2d"
    assert careful("Ks 4c", board, pot=1300, current=1000)["move"] == "call"
    assert careful("Ks 4c", board, pot=900)["to"] >= 400


def test_cheap_calls_are_not_affected():
    for hole in ("Ah Jd", "9s 8s", "7h 2d"):
        small = dict(pot=40, current=10)
        assert careful(hole, **small)["move"] == careful(hole, care=0, **small)["move"]


def test_middling_hands_keep_the_pot_small():
    big = careful("Ks 9d", "Kd 8c 4h", care=0, pot=900, reads=[(1, 1)], opponents=1)
    kept = careful("Ks 9d", "Kd 8c 4h", care=.45, pot=900, reads=[(1, 1)], opponents=1)
    assert big["to"] > 400 and kept["to"] <= 260


def test_nearly_out_of_chips_it_still_gambles():
    short = dict(chips=30, pot=45, current=30)
    assert careful("Ah 9d", reads=[(1, 1)], **short)["move"] != "fold"
