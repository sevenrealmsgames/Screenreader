# Screen Recognition

Watches the Hold'em practice table (your poker coach) while you play, writes
down each hand once it's finished, and sends it back to the coach for review.

It all runs on this PC. It needs no API keys and no Claude, and it works
without the internet.

## How to use it

1. Start **Screen Recognition** from the desktop or the app list.
2. Press **Open the coach**. The table opens in your web browser.
3. Press **Choose window or screen…** and pick the coach's window. Next time,
   **Same as last time** skips this.
4. Press **Record hands** and play.

Each finished hand appears under **Hands to review** in the coach, below the
advice. Open one to see what the coach thinks of each decision, or press **Play
this hand again** to try it with the same cards.

Closing the window while recording leaves it running in the tray.

## Good to know

- **Open the coach** opens a copy of your original page, with the hand log moved
  to the top and the hand reviews added.
- Your original web page can be recorded too: share its window instead. Its log
  sits lower down, so if the program can't see it, make the window bigger or zoom
  the page out with Ctrl and −. Reviews still appear in the copy, not there.
- Keep the window wide enough that the log sits beside the table, and don't
  minimise it.
- Tick **Read advice aloud** in the coach to hear it. If the browser has no voices,
  Screen Recognition speaks instead with Ubuntu's own voice.
- It records **finished** hands only, and never clicks or plays.
- Anything it can't read is marked unclear, never guessed. Unclear hands are
  listed but not reviewed.
- Everything is kept in the `data` folder here: `hands`, `pictures` and
  `settings.json`. None of it goes into git. [HANDS-FORMAT.md](HANDS-FORMAT.md)
  describes the hand files.

## Windows

Copy this folder to Windows and double-click **Set up on Windows.bat**. The
Windows version has been written but not yet tried on a real Windows PC.

## Not done yet

- Hotkeys that work while another window is in front.

## For developers

    .venv/bin/python -m pytest
    .venv/bin/python -m screenrecognition
    .venv/bin/python -m screenrecognition.shortcut   # adds the Ubuntu shortcuts

Ubuntu capture uses the desktop's ScreenCast portal and PipeWire through the
system's `python3-gi` and GStreamer packages, so `.venv` must be made with
`--system-site-packages`. `screenrecognition/table` reads the coach's page: if the
page's layout, colours or log wording change, look there first.

This merges two projects from December 2026: the poker screen reader and an
earlier, unbuilt "read the screen, feed another app" idea.
