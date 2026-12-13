"""One hold'em table for up to six friends, some of them helped by the coach.

Nothing here knows about the web. tick() must be called several times a second;
it moves the game along, plays for helped seats and for computer players.
"""

import random
import secrets
import time

from . import poker
from .poker import describe, evaluate, in_words, name

START = 1000
BLINDS = [(5, 10), (10, 20), (15, 30), (25, 50), (50, 100)]
CARE = 0.2              # how much surer the coach must be to risk everything. Over 300
                        # evenings this cut going broke from 41% to 29%; more cost too many wins
HANDS_A_LEVEL = 10      # how many hands before the blinds go up by themselves
SEATS = 6
AWAY_SECONDS = 90       # an unanswered turn is checked or folded after this long
HELP_SECONDS = (5, 60)  # how long the coach may wait before playing
SHORTEST_WAIT = 3        # when the wait varies, it's never shorter than this
NEXT_HAND_SECONDS = 7    # between a hand ending and the next dealing itself
LISTENING_SECONDS = 60   # the longest that waits for someone hearing the last hand
GONE_SECONDS = 45        # nobody looking for this long means everyone has left
STREETS = ["Before the flop", "Flop", "Turn", "River"]
# Name, how readily they call, and how often they raise: as on the practice table.
COMPUTERS = [("Rosa", .1, .3), ("Dev", .55, .95), ("Mika", .95, .15), ("Sam", .3, .6),
             ("Lou", .75, .7)]


class Refused(Exception):
    """The player asked for something that isn't allowed. The message says why."""


class Player:
    def __init__(self, label, style=None):
        self.name, self.style = label, style
        self.token = secrets.token_urlsafe(16)
        self.chips = START
        self.helped, self.wait, self.vary, self.ask_all_in = False, 12, True, False
        self.gone = False
        self.choices = self.raises = self.folds = 0  # what they've done, over all hands
        self.fun, self.careful = False, True
        self.seen = 0.0  # when their page last asked for the table
        self.new_hand(False)

    def new_hand(self, playing):
        self.playing = playing
        self.hole, self.bet, self.total = [], 0, 0
        self.folded, self.all_in = not playing, False
        self.shown, self.won, self.last = False, False, ""
        self.read = [1, 1]  # how strong their betting looks, before and after the flop

    @property
    def can_act(self):
        return self.playing and not self.folded and not self.all_in


class Table:
    def __init__(self, clock=time.monotonic, rng=None, advise=poker.advise):
        self._clock, self._rng = clock, rng or random.SystemRandom()
        self._advise = advise
        self.players, self.events = [], []
        self.version = 0
        self.hand, self.over = 0, True
        self.small, self.big = BLINDS[0]
        self.level, self.level_hands, self.rising = 0, 0, False
        self._dealer = None
        self._event = 0
        self.auto = False     # whether hands deal themselves
        self._over_at = 0.0
        self._listening = set()
        self._clear()

    def _clear(self):
        self.run, self.board, self.street = [], [], 0
        self.current, self.least = 0, self.big
        self.turn, self.plan = None, None
        self._to_act, self._since, self._next = [], 0.0, None

    # --- who is at the table

    def join(self, label, style=None):
        label = " ".join(label.split()) if isinstance(label, str) else ""
        if not 1 <= len(label) <= 16:
            raise Refused("Please give a name of up to 16 letters.")
        if any(p.name.lower() == label.lower() for p in self.players):
            raise Refused("Someone here already has that name.")
        if len(self.players) >= SEATS:
            raise Refused("The table is full.")
        player = Player(label, style)
        player.seen = self._clock()
        self.players.append(player)
        self._say(f"{label} joins the table.")
        return player.token

    def add_computer(self, token):
        self._player(token)
        taken = {p.name.lower() for p in self.players}
        free = next((c for c in COMPUTERS if c[0].lower() not in taken), None)
        if not free:
            raise Refused("There are no more computer players.")
        self.join(free[0], free[1:])

    def remove_computer(self, token):
        self._player(token)
        computer = next((p for p in reversed(self.players) if p.style and not p.gone), None)
        if not computer:
            raise Refused("There are no computer players here.")
        self._remove(computer)

    def leave(self, token):
        self._remove(self._player(token))

    def _remove(self, player):
        player.gone = True
        self._say(f"{player.name} leaves the table.")
        if self.over or not player.playing:
            self.players.remove(player)
        elif not player.folded:
            player.last = "Left"
            if player is self.turn:
                self._move(player, "fold")
            elif player.can_act:
                player.folded = True
                self._to_act = [p for p in self._to_act if p is not player]
                if sum(not p.folded for p in self.players) == 1:
                    self._finish()

    def help(self, token, on, wait=12, vary=True, ask_all_in=False,
             fun=False, careful=True):
        player = self._player(token)
        if not isinstance(wait, (int, float)) or isinstance(wait, bool):
            raise Refused("That isn't a number of seconds.")
        player.wait = max(HELP_SECONDS[0], min(HELP_SECONDS[1], wait))
        player.vary, player.ask_all_in, player.fun = bool(vary), bool(ask_all_in), bool(fun)
        player.careful = bool(careful)
        if bool(on) != player.helped:
            player.helped = bool(on)
            self._say(f"The coach is now helping {player.name}." if on
                      else f"The coach stopped helping {player.name}.")
        if player is self.turn:
            self.plan = None
            self._since = self._clock()
        self._changed()

    def _player(self, token):
        for player in self.players:
            if token and not player.style and secrets.compare_digest(player.token, str(token)):
                return player
        raise Refused("You aren't at this table any more. Please join again.")

    # --- playing a hand

    def deal(self, token):
        self._player(token)
        if not self.over:
            raise Refused("This hand isn't finished yet.")
        self._deal()

    def deal_by_itself(self, token, on):
        player = self._player(token)
        if bool(on) != self.auto:
            self.auto = bool(on)
            self._over_at = self._clock()
            self._say(f"{player.name} {'started' if on else 'paused'} the dealing.")

    def listening(self, token, on):
        """Someone is still hearing how the last hand ended, so don't deal yet."""
        player = self._player(token)
        (self._listening.add if on and self.over else self._listening.discard)(player)

    def _deal(self):
        self.players = [p for p in self.players if not p.gone]
        if len(self.players) < 2:
            raise Refused("You need at least two players. Add a computer player to try it out.")
        self._clear()
        self._listening.clear()
        self.hand, self.over = self.hand + 1, False
        self._say(f"Hand {self.hand}.")
        self._set_blinds()
        for player in self.players:
            if player.chips <= 0:
                player.chips = START
                self._say(f"{player.name} gets a fresh ${START}.")
            player.new_hand(True)
        seats = self.players
        at = seats.index(self._dealer) + 1 if self._dealer in seats else 0
        at %= len(seats)
        self._dealer = seats[at]
        deck = list(range(52))
        self._rng.shuffle(deck)
        for player in seats:
            player.hole = [deck.pop(), deck.pop()]
        self.run = [deck.pop() for _ in range(5)]
        order = seats[at + 1:] + seats[:at + 1]
        if len(seats) == 2:
            order.reverse()  # with two players, the dealer posts the small blind
        for player, blind, word in ((order[0], self.small, "small"),
                                    (order[1], self.big, "big")):
            self._put(player, blind)
            player.last = f"{word.capitalize()} blind"
        self.current = self.least = self.big
        self._to_act = [p for p in order[2:] + order[:2] if p.can_act]
        self._next_turn()

    def _set_blinds(self):
        if self.rising and self.level_hands >= HANDS_A_LEVEL and self.level < len(BLINDS) - 1:
            self.level += 1
            self.level_hands = 0
        self.level_hands += 1
        if (self.small, self.big) != BLINDS[self.level]:
            way = "up" if BLINDS[self.level][1] > self.big else "down"
            self.small, self.big = BLINDS[self.level]
            self._say(f"The blinds go {way} to {self.small} and {self.big}.")

    def change_blinds(self, token, step):
        """Move the blinds up or down a level, from the next hand."""
        self._player(token)
        self.level = max(0, min(len(BLINDS) - 1, self.level + (1 if step > 0 else -1)))
        self.level_hands = 0
        self._changed()

    def raise_blinds(self, token, on):
        self._player(token)
        self.rising, self.level_hands = bool(on), 0
        self._changed()

    def act(self, token, move, to=None):
        player = self._player(token)
        if player is not self.turn:
            raise Refused("It isn't your turn.")
        if move in ("check", "call"):
            move = "call"
        elif move == "raise":
            most, low = player.bet + player.chips, self.current + self.least
            if type(to) is not int or to > most or to <= self.current or to < low and to != most:
                raise Refused(f"Raise to between ${min(low, most)} and ${most}.")
        elif move != "fold":
            raise Refused("That isn't a move.")
        self._move(player, move, to)

    def go(self, token):
        """Play what the coach suggests, right now."""
        player = self._player(token)
        if player is not self.turn or not self.plan:
            raise Refused("The coach has nothing to play right now.")
        self._move(player, self.plan["move"], self.plan["to"])

    def hold(self, token):
        """Don't let the coach play yet. The player wants to think."""
        player = self._player(token)
        if player is self.turn and self.plan:
            self.plan["deadline"] = None
            self._changed()

    def reading(self, token, done=False):
        """The advice is being read aloud, so the countdown starts when that's done.
        Each half counts once a turn, so it can't hold up the game."""
        player = self._player(token)
        plan = self.plan
        stage = 2 if done else 1
        if player is self.turn and plan and plan["deadline"] and plan["read"] < stage:
            plan["read"] = stage
            plan["deadline"] = self._clock() + plan["wait"] + (0 if done else 30)
            self._changed()

    def _put(self, player, amount):
        amount = min(amount, player.chips)
        player.chips -= amount
        player.bet += amount
        player.total += amount
        player.all_in = player.chips == 0

    def _move(self, player, move, to=None):
        owe = self.current - player.bet
        self._judge(player, move, to)
        if move == "fold":
            player.folded, player.last = True, "Fold"
            self._say(f"{player.name} folds.")
        elif move in ("check", "call"):
            self._put(player, max(0, owe))
            done = "checks" if owe <= 0 else f"calls ${player.bet}"
            player.last = "Check" if owe <= 0 else f"Call ${player.bet}"
            self._say(f"{player.name} {done}{self._all_in(player)}.")
        else:
            before = self.current
            self._put(player, to - player.bet)
            self.least = max(self.least, player.bet - before)
            self.current = player.bet
            player.last = f"{'Raise to' if before else 'Bet'} ${player.bet}"
            self._say(f"{player.name} {'raises to' if before else 'bets'} "
                      f"${player.bet}{self._all_in(player)}.")
            at = self.players.index(player)
            self._to_act = [p for p in self.players[at + 1:] + self.players[:at] if p.can_act]
        self._to_act = [p for p in self._to_act if p is not player]
        self._next_turn()

    def _judge(self, player, move, to):
        """Note what this move suggests about their cards. It uses only what everyone
        at the table can see: who bet, how much, and how often they usually do."""
        later = int(self.street > 0)
        player.choices += 1
        player.folds += move == "fold"
        strength = 1
        if move == "raise":
            pot = sum(p.total for p in self.players)
            big = to - self.current >= pot * .6
            before = player.read[later]
            strength = 3 + (later and big) + (2 if before >= 3 else 0)
            often = player.raises / player.choices
            if player.choices > 10:
                strength += 1 if often < .1 else -1 if often > .3 else 0
            if player.choices > 10 and often > .6:
                strength -= 1
            player.raises += 1
        elif move in ("call", "check") and self.current - player.bet > 0:
            strength = 2 if later or self.current > self.big else 1
        player.read[later] = max(player.read[later], min(6, strength))

    @staticmethod
    def _all_in(player):
        return " and is all in" if player.all_in else ""

    def _next_turn(self):
        self.turn, self.plan = None, None
        self._since = self._clock()
        live = [p for p in self.players if not p.folded]
        if len(live) == 1:
            return self._finish()
        waiting = [p for p in self._to_act if p.can_act]
        # With everyone else all in, a player who owes nothing has nothing to decide.
        if len([p for p in live if p.can_act]) == 1 and waiting and \
                waiting[0].bet >= max(p.bet for p in live if p is not waiting[0]):
            waiting = []
        self._to_act = waiting
        if waiting:
            self.turn = waiting[0]
        else:
            self._next = self._clock() + 1.2
        self._changed()

    def _next_street(self):
        self._next = None
        if self.street == 3:
            return self._finish()
        for player in self.players:
            player.bet = 0
            if player.can_act:
                player.last = ""
        self.current, self.least = 0, self.big
        self.street += 1
        self.board = self.run[:self.street + 2]
        new = self.board if self.street == 1 else self.board[-1:]
        self._say(f"{STREETS[self.street]}: {', '.join(map(in_words, new))}.",
                  f"{STREETS[self.street]}: {' '.join(map(name, new))}")
        at = self.players.index(self._dealer) + 1 if self._dealer in self.players else 0
        self._to_act = [p for p in self.players[at:] + self.players[:at] if p.can_act]
        if len(self._to_act) < 2:
            self._to_act = []
        self._next_turn()

    def _finish(self):
        self.over, self.turn, self.plan, self._next = True, None, None, None
        self._over_at = self._clock()
        live = [p for p in self.players if not p.folded]
        # Chips nobody could match go straight back.
        top, second = sorted((p.total for p in self.players), reverse=True)[:2]
        for player in live:
            if player.total == top and top > second:
                player.chips += top - second
                player.total = second
        paid = {p: p.total for p in self.players}
        won = dict.fromkeys(live, 0)
        values = {p: evaluate(p.hole + self.board) for p in live} if len(live) > 1 else {}
        for player in values:
            player.shown = True
            self._say(f"{player.name} shows {describe(values[player])}.")
        while any(paid.values()):
            able = [p for p in live if paid[p] > 0] or live
            level = min((paid[p] for p in able if paid[p] > 0), default=max(paid.values()))
            pot = 0
            for player in paid:
                part = min(paid[player], level)
                paid[player] -= part
                pot += part
            best = max((values[p] for p in able), default=None) if values else None
            winners = [p for p in able if not values or values[p] == best]
            for i, player in enumerate(winners):
                won[player] += pot // len(winners) + (i < pot % len(winners))
        for player, amount in won.items():
            if amount:
                player.chips += amount
                player.won, player.last = True, f"Wins ${amount}"
                how = f" with {describe(values[player])}" if values else ""
                self._say(f"{player.name} wins ${amount}{how}.")
        self.pot = sum(won.values())
        for player in self.players:
            player.total = player.bet = 0
        self._changed()

    # --- things that happen by themselves

    def _deals_at(self):
        """When the next hand deals itself, or None if it won't."""
        here = [p for p in self.players if not p.gone]
        if not (self.auto and self.over and self.hand) or len(here) < 2:
            return None
        return self._over_at + (LISTENING_SECONDS if self._listening else NEXT_HAND_SECONDS)

    def tick(self):
        now = self._clock()
        deals_at = self._deals_at()
        if deals_at is not None and now >= deals_at and any(
                now - p.seen < GONE_SECONDS for p in self.players if not p.style):
            return self._deal()
        if self._next is not None and now >= self._next:
            self._next_street()
        player = self.turn
        if not player:
            return
        waited = now - self._since
        if player.style:
            if waited >= 1.2:
                self._computer(player)
            return
        if player.helped and not self.plan:
            advice = self._ask(player)
            wait = (self._rng.randint(SHORTEST_WAIT, round(player.wait)) if player.vary
                    else player.wait)
            asks = advice["all_in"] and player.ask_all_in
            self.plan = {**advice, "read": 0, "wait": wait, "asks": asks,
                         "deadline": None if asks else now + wait}
            self._changed()
        if self.plan and self.plan["deadline"] is not None and now >= self.plan["deadline"]:
            self._move(player, self.plan["move"], self.plan["to"])
        elif waited >= AWAY_SECONDS:
            self._say(f"{player.name} is taking a while.")
            self._move(player, "fold" if self.current > player.bet else "check")

    def _ask(self, player, **how):
        others = [p for p in self.players if p is not player and not p.folded]
        advice = self._advise(player.hole, self.board, len(others), player.bet, player.chips,
                              sum(p.total for p in self.players), self.current, self.least,
                              # One step less than the bets suggest. People bluff, and being
                              # less easily scared did as well or better over many hands.
                              reads=[tuple(max(1, r - 1) for r in p.read) for p in others],
                              big=self.big, care=CARE if player.careful else 0,
                              to_come=sum(min(max(0, self.current - p.bet), p.chips)
                                          for p in others), **how)
        if player.fun:
            self._have_fun(player, others, advice)
        strong = [p.name for p in others if max(p.read) >= 3]
        if strong:
            who = " and ".join(strong)
            advice["why"] += (f" {who} {'has' if len(strong) == 1 else 'have'} bet strongly, "
                              "so probably not with nothing.")
        return advice

    def _have_fun(self, player, others, advice):
        """Now and then, turn the advice into a bluff or a surprise big bet.

        Bluffs only work on people who might fold, and none of these risk more than a
        quarter of the player's chips unless the hand is strong."""
        pot = sum(p.total for p in self.players)
        owe, most = advice["owe"], player.bet + player.chips
        low = self.current + self.least
        if player.chips <= owe or advice["all_in"]:
            return

        def bet(part, limit, why):
            to = min(self.current + round((pot + owe) * part / 5) * 5, player.bet + limit)
            if low <= to < most:
                advice.update(move="raise", to=int(to), all_in=False)
                advice["why"] += why

        luck, quarter = self._rng.random(), player.chips // 4
        if advice["move"] == "raise":
            if advice["chance"] > .6 and luck < .2:
                bet(1.5, player.chips // 2, " You're well ahead, so go big.")
        elif advice["move"] == "check":
            weak = all(max(p.read) <= 2 for p in others)
            might_fold = all(p.choices < 10 or p.folds / p.choices > .2 for p in others)
            if self.street and len(others) <= 2 and weak and might_fold and luck < .22:
                bet(.6, quarter, " Nobody looks strong, so this is a bluff.")
            elif luck > .97:
                bet(1.2, quarter, " This one's a cheeky bluff, just for fun.")

    def _computer(self, player):
        """Plays like the practice table's characters."""
        loose, bold = player.style
        others = sum(not p.folded for p in self.players if p is not player)
        chance = poker.equity(player.hole, self.board, others, 300, self._rng)
        strength, luck = chance * (others + 1), self._rng.random()
        owe = min(self.current - player.bet, player.chips)
        pot = sum(p.total for p in self.players)
        most = player.bet + player.chips

        def size(part):
            wanted = self.current + int((pot + owe) * part / 5) * 5
            return min(most, max(self.current + self.least, wanted))

        if owe <= 0:
            if strength > 1.45 - bold * .25 and luck < .6 + bold * .35 or luck < .04 + bold * .1:
                return self._move(player, "raise", size(.5 + luck * .3))
            return self._move(player, "check")
        if strength > 1.9 - bold * .3 and luck < .35 + bold * .4 and player.chips > owe:
            return self._move(player, "raise", size(.7 + luck * .3))
        cheap = self.street == 0 and owe <= self.big and luck < loose * .5
        if chance + loose * .12 >= owe / (pot + owe) * (1 - loose * .25) or cheap:
            return self._move(player, "call")
        return self._move(player, "fold")

    # --- what people see

    def _changed(self):
        self.version += 1

    def _say(self, text, short=None):
        self._event += 1
        self.events = [*self.events, {"id": self._event, "text": text, "short": short}][-60:]
        self._changed()

    def view(self, token):
        """Everything one player may know. Other players' cards are never included."""
        try:
            me = self._player(token)
            me.seen = self._clock()
        except Refused:
            me = None
        players = []
        for p in self.players:
            mine = p is me or p.shown
            players.append({
                "name": p.name, "chips": p.chips, "bet": p.bet, "last": p.last,
                "cards": [name(c) if mine else "" for c in p.hole],
                "folded": p.folded and p.playing, "waiting": not p.playing,
                "turn": p is self.turn, "dealer": p is self._dealer, "won": p.won,
                "helped": p.helped, "computer": bool(p.style), "me": p is me})
        view = {"version": self.version, "hand": self.hand, "over": self.over,
                "street": STREETS[self.street], "board": [name(c) for c in self.board],
                "pot": self.pot if self.over and self.hand else sum(p.total for p in self.players),
                "players": players, "events": self.events, "joined": bool(me), "ask": None,
                "coach": None}
        deals_at = self._deals_at()
        view["auto"] = self.auto
        view["blinds"] = {"now": [self.small, self.big], "next": list(BLINDS[self.level]),
                          "rising": self.rising,
                          "left": max(0, HANDS_A_LEVEL - self.level_hands)
                          if self.level < len(BLINDS) - 1 else None}
        view["deals_in"] = (None if deals_at is None or self._listening
                            else max(0, round(deals_at - self._clock(), 1)))
        if me and me is self.turn:
            owe = min(self.current - me.bet, me.chips)
            most = me.bet + me.chips
            cards = " and ".join(map(in_words, me.hole))
            view["ask"] = {
                "owe": owe, "low": min(self.current + self.least, most), "most": most,
                "can_raise": me.chips > owe,
                "words": f"Your turn. You have {cards}. "
                         + (f"It costs {owe} to call." if owe else "You can check for free.")}
            if self.plan:
                left = self.plan["deadline"]
                move = self.plan["move"]
                words = {"raise": f"{'raise to' if self.current else 'bet'} {self.plan['to']}",
                         "call": f"call {owe}"}.get(move, move)
                if self.plan["all_in"]:
                    words = "go all in"
                view["coach"] = {
                    "move": move, "to": self.plan["to"], "words": words, "why": self.plan["why"],
                    "reading": self.plan["read"] == 1, "wait": self.plan["wait"],
                    "asks": self.plan["asks"], "all_in": self.plan["all_in"],
                    "left": None if left is None else max(0, round(left - self._clock(), 1))}
        return view
