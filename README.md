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

## Friends' table

A play-money table for two to six people, made for playing with a friend who can't
see, hear or press the buttons easily. Press **Open the friends' table** to join
from this PC, and **Let friends on my Wi-Fi join** to get a link for everyone else.
It works without the internet, and closes to others when you press the button again.

Anyone can tick these for their own seat:

- **Coach plays for me unless I choose**: the coach says what it would do, waits,
  then does it. The wait changes each turn, from 3 to 12 seconds, unless you set it
  otherwise. Any other choice wins. Once started, the game needs no input. Tick
  **Ask me before going all in** to have it wait for a yes; with no answer for 90
  seconds it checks or folds instead.
- **Read the game aloud**, **Very big words**, and on Android phones **Buzz this
  phone**: one buzz is fold, two check or call, three bet or raise, one long all in.

This coach also judges what others may hold from how they bet, how much, and how often
they usually raise. It never sees hidden cards. **Protect my chips** keeps it out
of huge pots unless it's very sure. **Throw in some
bluffs and big bets** adds the odd surprise, and is off unless ticked. The practice table's coach doesn't do this.

Hands deal themselves after a few seconds. Anyone can pause that or deal sooner.

The blinds stay at 5 and 10. Anyone can have them go up every 10 hands, to 50 and 100, or
raise and lower them by hand. The coach allows for their size.

Keys: F fold, C check or call, R raise, Space do what the coach says, W wait, H hear
it again. Everyone sees a "Coach helping" badge on helped seats.

Ubuntu's firewall blocks friends until port 47825 is allowed from your network.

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

`friendstable` is the friends' table: `poker.py` ranks hands and gives advice,
`game.py` runs the table, and `server.py` with `page.html` puts it in the browser.

This merges two projects from December 2026: the poker screen reader and an
earlier, unbuilt "read the screen, feed another app" idea.
