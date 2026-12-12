"""Saves finished hands, once for programs (.json) and once for people (.txt)."""

import json
import os
from datetime import datetime
from pathlib import Path

SUITS = dict(zip("shdc", "♠♥♦♣"))


def _cards(cards):
    return " ".join("?" if c is None else c[0].replace("T", "10") + SUITS[c[1]] for c in cards)


def _you(hand):
    return next((p for p in hand["players"] if p["hero"]), None)


def summary(hand):
    """One line for the main window."""
    you = _you(hand)
    text = f"Hand {hand['hand_number']}"
    if you and you["cards"]:
        text += f": {_cards(you['cards'])}"
    if hand["unclear"]:
        return text + ", partly unclear"
    change = you["end_stack"] - you["start_stack"]
    return text + (f", {'up' if change > 0 else 'down'} ${abs(change):,}" if change
                   else ", no change")


def _move(move):
    you = move["player"] == "You"
    verb = move["action"] + ("" if you else "s")
    if move["action"] == "raise":
        verb += " to"
    amount = f" ${move['to']:,}" if "to" in move else ""
    return f"{move['player']} {verb}{amount}{' (all-in)' if move.get('all_in') else ''}"


def as_text(hand):
    lines = [f"Hand {hand['hand_number']}, {hand['table']}, {hand['recorded_at']}"]
    seats = []
    for p in hand["players"]:
        stack = f"${p['start_stack']:,}" if p["start_stack"] is not None else "chips unclear"
        seats.append(f"{p['name']} ({p['position'] or 'position unclear'}, {stack})")
    lines.append("Seats: " + ", ".join(seats))
    you = _you(hand)
    if you and you["cards"]:
        lines.append("Your cards: " + _cards(you["cards"]))
    lines.append("")
    if hand.get("everyone_posted"):
        lines.append(f"Everyone put in ${hand['everyone_posted']} and went to the flop")
    shown = {"preflop": slice(0, 0), "flop": slice(0, 3), "turn": slice(3, 4),
             "river": slice(4, 5)}
    for street in hand["streets"]:
        moves = ", ".join(_move(m) for m in street["actions"])
        if street["name"] == "preflop":
            if moves:
                lines.append("Before the flop: " + moves)
        else:
            cards = _cards(hand["board"][shown[street["name"]]])
            lines.append(f"{street['name'].capitalize()} {cards}" + (f": {moves}" if moves else ""))
    lines.append("")
    others = [f"{p['name']} {_cards(p['cards'])}" for p in hand["players"]
              if not p["hero"] and p["cards"]]
    if others:
        lines.append("Shown: " + ", ".join(others))
    for winner in hand["winners"]:
        how = f" with {winner['with']}" if winner["with"] else ", everyone else folded"
        verb = "win" if winner["player"] == "You" else "wins"
        lines.append(f"{winner['player']} {verb} ${winner['amount']:,}{how}")
    lines += ["Unclear: " + note for note in hand["unclear"]]
    return "\n".join(lines) + "\n"


class HandStore:
    def __init__(self, folder):
        self.folder = Path(folder)

    def save(self, hand):
        self.folder.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        # Milliseconds keep names unique and in order.
        name = f"{now:%Y-%m-%d %H-%M-%S}-{now.microsecond // 1000:03} hand {hand['hand_number']}"
        hand = {**hand, "id": name, "recorded_at": f"{now:%Y-%m-%dT%H:%M:%S}"}
        path = self.folder / f"{name}.json"
        path.with_suffix(".txt").write_text(as_text(hand), encoding="utf-8")
        # The coach looks for .json files, so that one appears last and complete.
        part = path.with_suffix(".part")
        part.write_text(json.dumps(hand, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(part, path)
        return path

    def latest(self, count=50):
        hands = []
        for path in sorted(self.folder.glob("*.json"), reverse=True):
            try:
                hand = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(hand, dict) and hand.get("format") == "poker-hand/1":
                hands.append(hand)
            if len(hands) == count:
                break
        return hands
