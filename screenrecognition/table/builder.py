"""Turns a finished hand's log and final table into one hand record.

The record's layout is described in HANDS-FORMAT.md. Anything that can't be
read, or that doesn't add up, is listed under "unclear" instead of guessed.
"""

from dataclasses import dataclass, field

from .handlog import PLAYERS

SMALL_BLIND, BIG_BLIND = 5, 10


@dataclass
class Seat:
    chips: int | None
    cards: list | None  # two cards, None for one that couldn't be read


@dataclass
class FinalTable:
    dealer: str | None
    board: list
    pot: int | None
    seats: dict = field(default_factory=dict)
    places: dict = field(default_factory=dict)  # where each name is in the picture


def _positions(names, dealer):
    if dealer not in names:
        return {}
    start = names.index(dealer)
    order = names[start:] + names[:start]
    if len(order) == 2:
        return dict(zip(order, ["button", "big blind"]))
    last = ["under the gun", "hijack", "cutoff"]
    rest = {0: [], 1: last[2:], 2: [last[0], last[2]], 3: last}[len(order) - 3]
    return dict(zip(order, ["button", "small blind", "big blind", *rest]))


def build_hand(events, table, gap=False):
    unclear = []
    if gap:
        unclear.append("Part of the hand log was missed.")
    names = [name for name in PLAYERS if name in table.seats]
    absent = {e[1] for e in events if e[0] not in ("hand", "street", "everyone_posts")}
    for name in sorted(absent - set(names)):
        unclear.append(f"{name}'s seat could not be read.")

    positions = _positions(names, table.dealer)
    if not positions:
        unclear.append("The dealer button could not be read.")

    # How much each player has put in: earlier streets, and this one.
    before = dict.fromkeys(names, 0)
    now = dict.fromkeys(names, 0)
    everyone = next((e[1] for e in events if e[0] == "everyone_posts"), None)
    blinds = []
    if everyone:
        now = dict.fromkeys(names, everyone)
    elif positions:
        small = "button" if len(names) == 2 else "small blind"
        for name in names:
            if positions[name] in (small, "big blind"):
                now[name] = BIG_BLIND if positions[name] == "big blind" else SMALL_BLIND
                blinds.append(name)

    streets = [{"name": "preflop", "actions": []}]
    winners, acted = [], set()
    for event in events:
        kind = event[0]
        if kind == "street":
            for name in names:
                before[name] += now[name]
                now[name] = 0
            streets.append({"name": event[1].lower(), "actions": []})
        elif kind in ("fold", "check"):
            streets[-1]["actions"].append({"player": event[1], "action": kind})
            if kind == "check":
                acted.add(event[1])
        elif kind in ("call", "bet", "raise"):
            _, name, amount, all_in = event
            streets[-1]["actions"].append(
                {"player": name, "action": kind, "to": amount, "all_in": all_in})
            now[name] = amount
            acted.add(name)
        elif kind == "win":
            winners.append({"player": event[1], "amount": event[2], "with": event[3]})

    put_in = {name: before[name] + now[name] for name in names}
    won = dict.fromkeys(names, 0)
    for winner in winners:
        won[winner["player"]] = won.get(winner["player"], 0) + winner["amount"]
    pot, paid = sum(put_in.values()), sum(won.values())

    # The log doesn't say when someone was too short to post a full blind, but
    # the pot comes up short by the difference.
    short = [name for name in blinds if name not in acted]
    if paid < pot and len(short) == 1 and pot - paid < put_in[short[0]]:
        put_in[short[0]] -= pot - paid
        pot = paid
    if not winners:
        unclear.append("The winner could not be read.")
    elif pot != paid or (table.pot is not None and table.pot != paid):
        unclear.append(f"The bets add up to {pot}, but the pot paid out {paid}.")
    adds_up = positions and winners and pot == paid and not gap

    wanted = {1: 0, 2: 3, 3: 4, 4: 5}.get(len(streets))
    if len(table.board) != wanted or None in table.board:
        unclear.append("The board could not be read fully.")

    players = []
    for name in names:
        seat = table.seats[name]
        if seat.chips is None:
            unclear.append(f"{name}'s chips could not be read.")
        hero = name == "You"
        if (hero and not seat.cards) or None in (seat.cards or []):
            unclear.append("Your cards could not be read." if hero
                           else f"{name}'s cards could not be read.")
        known = adds_up and seat.chips is not None
        players.append({
            "name": name, "hero": hero, "position": positions.get(name),
            "start_stack": seat.chips + put_in[name] - won[name] if known else None,
            "end_stack": seat.chips, "cards": seat.cards})

    cards = [c for c in table.board if c]
    cards += [c for p in players for c in p["cards"] or [] if c]
    for card in sorted({c for c in cards if cards.count(c) > 1}):
        unclear.append(f"{card} was read twice.")

    hand = {"format": "poker-hand/1", "table": "Hold'em practice table",
            "hand_number": next((e[1] for e in events if e[0] == "hand"), None),
            "blinds": {"small": SMALL_BLIND, "big": BIG_BLIND}, "players": players,
            "board": list(table.board), "streets": streets, "pot": paid,
            "winners": winners, "unclear": unclear}
    if everyone:
        hand["everyone_posted"] = everyone
    return hand
