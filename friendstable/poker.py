"""Hand ranking and the coach's advice, following the practice table's rules.

Cards are numbers from 0 to 51: rank is n % 13 (two to ace), suit is n // 13.
"""

import random

RANKS, SUITS = "23456789TJQKA", "shdc"
ONE = ["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
       "jack", "queen", "king", "ace"]
MANY = ["twos", "threes", "fours", "fives", "sixes", "sevens", "eights", "nines", "tens",
        "jacks", "queens", "kings", "aces"]
SUIT_WORDS = ["spades", "hearts", "diamonds", "clubs"]
BIG_BLIND = 10


def card(text):
    return RANKS.index(text[0]) + 13 * SUITS.index(text[1])


def name(number):
    return RANKS[number % 13] + SUITS[number // 13]


def in_words(number):
    return f"{ONE[number % 13]} of {SUIT_WORDS[number // 13]}"


def _straight(mask):
    for high in range(12, 3, -1):
        if (mask >> (high - 4)) & 31 == 31:
            return high
    return 3 if mask & 0b1000000001111 == 0b1000000001111 else -1


def evaluate(cards):
    """The best five-card hand as (kind, ranks...). Bigger is better."""
    counts, suits, mask = [0] * 13, [0, 0, 0, 0], 0
    for c in cards:
        rank = c % 13
        counts[rank] += 1
        suits[c // 13] |= 1 << rank
        mask |= 1 << rank
    flush = next((s for s in suits if s.bit_count() >= 5), 0)
    if flush and (high := _straight(flush)) >= 0:
        return 8, high
    ones, pairs, threes, fours = [], [], [], []
    for rank in range(12, -1, -1):
        if counts[rank]:
            (ones, pairs, threes, fours)[counts[rank] - 1].append(rank)
    if fours:
        return 7, fours[0], next(r for r in range(12, -1, -1) if counts[r] and r != fours[0])
    if threes and (pairs or len(threes) > 1):
        return 6, threes[0], max(threes[1:2] + pairs[:1])
    if flush:
        return 5, *[r for r in range(12, -1, -1) if flush >> r & 1][:5]
    if (high := _straight(mask)) >= 0:
        return 4, high
    if threes:
        return 3, threes[0], *ones[:2]
    if len(pairs) > 1:
        return 2, pairs[0], pairs[1], max(pairs[2:3] + ones[:1])
    if pairs:
        return 1, pairs[0], *ones[:3]
    return 0, *ones[:5]


def describe(value):
    kind, first, *rest = value
    return [lambda: f"{ONE[first]} high", lambda: f"a pair of {MANY[first]}",
            lambda: f"two pair, {MANY[first]} and {MANY[rest[0]]}",
            lambda: f"three {MANY[first]}", lambda: f"a straight, {ONE[first]} high",
            lambda: f"a flush, {ONE[first]} high",
            lambda: f"a full house, {MANY[first]} full of {MANY[rest[0]]}",
            lambda: f"four {MANY[first]}",
            lambda: "a royal flush" if first == 12
            else f"a straight flush, {ONE[first]} high"][kind]()


def start_score(a, b):
    """How good two cards are to start with (Bill Chen's well-known points)."""
    high, low = max(a % 13, b % 13), min(a % 13, b % 13)
    points = {12: 10, 11: 8, 10: 7, 9: 6}.get(high, (high + 2) / 2)
    if high == low:
        return max(5, points * 2)
    gap = high - low - 1
    points -= (0, 1, 2, 4, 5)[min(gap, 4)]
    if gap < 2 and high < 10:
        points += 1
    # The cards' own ranks settle ties.
    return points + 2 * (a // 13 == b // 13) + high / 50 + low / 1000


def _likely_hand(deck, board, read, rng):
    """Two cards someone might hold, given how they've bet.

    Someone who bets strongly is dealt several hands and keeps the best, which makes
    good hands likelier without ruling out a bluff. `read` is how many hands to
    choose from before the flop, and after it.
    """
    start, later = read
    if start == later == 1:
        return rng.sample(deck, 2)
    best, best_value = None, None
    for _ in range(later if board else 1):
        dealt = rng.sample(deck, 2 * start)
        hand = max((dealt[i:i + 2] for i in range(0, len(dealt), 2)),
                   key=lambda pair: start_score(*pair))
        value = evaluate(hand + board) if board and later > 1 else None
        if best is None or value > best_value:
            best, best_value = hand, value
    return best


def equity(hole, board, opponents, tries, rng=random, reads=None):
    """How often this hand wins when the rest is dealt out many times.

    `reads` has one (start, later) pair for each opponent, from how they've bet.
    Without it, everyone's cards are taken as completely random.
    """
    used = {*hole, *board}
    deck = [c for c in range(52) if c not in used]
    need = 5 - len(board)
    won = 0.0
    for _ in range(tries):
        if reads:
            left, others = deck, []
            for read in reads:
                hand = _likely_hand(left, board, read, rng)
                others.append(hand)
                left = [c for c in left if c not in hand]
            full = board + rng.sample(left, need)
        else:
            dealt = rng.sample(deck, need + 2 * opponents)
            full = board + dealt[:need]
            others = [dealt[i:i + 2] for i in range(need, len(dealt), 2)]
        mine, ties = evaluate(hole + full), 1
        for hand in others:
            other = evaluate(hand + full)
            if other > mine:
                break
            ties += other == mine
        else:
            won += 1 / ties
    return won / tries


def _fives(amount):
    return int(amount / 5 + .5) * 5


def advise(hole, board, opponents, bet, chips, pot, current, least, tries=1500, rng=random,
           reads=None, big=BIG_BLIND, to_come=0, care=0.0):
    """What the coach would do. `current` is the bet to match, `bet` what this player
    has in already, and `least` the smallest raise. Amounts are totals for the street.

    Without `reads` this is exactly the practice table's coach. With them, it allows
    for how people have bet and is readier to raise good hands. `to_come` is what the
    others would still add by calling: winning against all of them pays that as well.
    `care` is how much surer it must be to risk its whole stack: 0.3 asks for 30% more.
    """
    chance = equity(hole, board, opponents, tries, rng, reads)
    fair = 1 / (opponents + 1)
    bet_from = raise_from = min(.6, fair * 1.7)
    if not reads:
        bet_from, raise_from = max(.5, fair * 1.7), max(.55, fair * 2)
    owe = min(current - bet, chips)
    price = owe / (pot + owe + (to_come if reads else 0)) if owe > 0 else 0
    if reads and not board:
        price *= 1.15  # someone may yet raise
    facing = owe > 0 and current > (big if not board else 0)
    need = min(.95, price + (.04 if facing and not reads else 0)) if owe > 0 else 0
    most = bet + chips
    # With only a few blinds left, waiting costs as much as gambling.
    care *= min(1, chips / (15 * big))
    if owe > 0:
        need = min(.95, need + care * owe / chips)

    def allowed(amount):
        return max(min(current + least, most), min(most, amount))

    to = 0
    if owe <= 0:
        if chance > bet_from:
            move, to = "raise", allowed(_fives(max(big, pot * .6)))
        else:
            move = "check"
    elif chance > need and chance > raise_from and chips > owe:
        move, to = "raise", allowed(current + _fives((pot + owe) * .75))
    else:
        move = "call" if chance >= need else "fold"
    if move == "raise" and care and chance < .5 + care:
        # Good, but not good enough to build a huge pot with.
        small = int(bet + max(chips * .25, big))
        if to > small:
            to = allowed(small)
        if to - bet > chips * .5:
            move, to = ("call" if chance >= need else "fold") if owe > 0 else "check", 0
    percent = round(chance * 100)
    why = f"You win about {percent} percent of the time"
    why += f", and need {round(need * 100)} percent to call {owe}." if owe > 0 else "."
    return {"move": move, "to": to, "owe": owe, "chance": chance, "need": need, "why": why,
            "all_in": move == "raise" and to >= most or move == "call" and owe >= chips}
