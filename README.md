# Screen Recognition

Looks at a window or screen, works out what's on it, and passes the result to
another program. Its first job is poker: it records finished hands and sends
them to the Poker Coach.

Everything runs on this PC. It needs no internet, no API keys and no Claude.

## Rules it keeps

- It records and sends **finished** hands only. It never gives advice during a
  hand, and never clicks or plays.
- Anything it can't read is marked as unclear, never guessed.
- Your pictures, hands and settings stay in the `data` folder here and are
  never added to git.

## Progress

1. **Capture**: share a window or screen, draw a box, save pictures. *Ready to test on Ubuntu.*
2. **Teach and read**: show it where the cards, pot, stacks and names are.
3. **Put hands together** into a record plus a readable version.
4. **Send to the Poker Coach**, using a hand format written down in `HANDS-FORMAT.md`.
5. **Tray icon, hotkeys, and the Windows version.**

## Where this came from

Two projects were merged here on 12 December 2026: the poker screen reader, and
an earlier general "Screen recognition: read the screen, feed another app" chat,
which had not built anything. That chat's wider idea is why capture is kept
separate from the poker-specific parts: other screens can be added later.

## For developers

    .venv/bin/python -m pytest          # tests
    .venv/bin/python -m screenrecognition

Ubuntu capture uses the desktop's ScreenCast portal and PipeWire through the
system's `python3-gi` and GStreamer packages, because Wayland doesn't let
programs read the screen directly.
