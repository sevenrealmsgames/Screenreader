# Hand file format

Screen Recognition saves each finished hand in `data/hands` as two files with
the same name: a `.json` file for programs and a `.txt` file for people. The
coach shows every `.json` file in that folder, so another program can add hands
by putting files there in this format.

```json
{
  "format": "poker-hand/1",
  "id": "2026-12-13 14-05-22 hand 7",
  "recorded_at": "2026-12-13T14:05:22",
  "table": "Hold'em practice table",
  "hand_number": 7,
  "blinds": {"small": 5, "big": 10},
  "players": [
    {"name": "You", "hero": true, "position": "button",
     "start_stack": 1000, "end_stack": 1205, "cards": ["Ah", "Qd"]},
    {"name": "Rosa", "hero": false, "position": "small blind",
     "start_stack": 1000, "end_stack": 995, "cards": null}
  ],
  "board": ["Ad", "Ks", "2s", "7h", "3c"],
  "streets": [
    {"name": "preflop", "actions": [
      {"player": "You", "action": "raise", "to": 40, "all_in": false},
      {"player": "Rosa", "action": "fold"}]}
  ],
  "pot": 395,
  "winners": [{"player": "You", "amount": 395, "with": "a pair of aces"}],
  "unclear": []
}
```

- **Cards** are a rank (`2`-`9`, `T`, `J`, `Q`, `K`, `A`) and a suit (`s`, `h`, `d`, `c`).
- **players** are in clockwise order. `hero` marks you. `cards` is `null` when
  they were never shown.
- **position** is `button`, `small blind`, `big blind`, `under the gun`,
  `hijack` or `cutoff`. With two players, the button posts the small blind.
- **streets** are `preflop`, `flop`, `turn` and `river`, as far as the hand went.
- **action** is `fold`, `check`, `call`, `bet` or `raise`. `to` is the player's
  total for that street, not the extra chips added.
- **with** is `null` when everyone else folded.
- **everyone_posted** appears only when the hand skipped straight to the flop.
  It is what each player put in, and replaces the blinds.
- **unclear** lists anything that couldn't be read or didn't add up. Values that
  aren't known are `null`. The coach shows these hands but doesn't review them.
