import json
import urllib.error
import urllib.request

import pytest

from screenrecognition.coachlink import CoachLink
from screenrecognition.handstore import HandStore, summary
from screenrecognition.table.builder import build_hand
from screenrecognition.table.handlog import parse_lines
from tests.test_builder import FULL, full


def hand(number=7):
    return {**build_hand(parse_lines(FULL), full()), "hand_number": number}


def test_each_hand_is_saved_for_programs_and_for_people(tmp_path):
    path = HandStore(tmp_path / "hands").save(hand())
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["hand_number"] == 7 and saved["id"] == path.stem and saved["recorded_at"]
    assert path.with_suffix(".txt").read_text(encoding="utf-8").split("\n", 1)[1] == """\
Seats: You (button, $1,000), Rosa (small blind, $1,000), Dev (big blind, $1,000), Mika (cutoff, $1,000)
Your cards: A♥ Q♦

Before the flop: Mika calls $10, You raise to $40, Rosa folds, Dev calls $40, Mika folds
Flop A♦ K♠ 2♠: Dev checks, You bet $50, Dev calls $50
Turn 7♥: Dev checks, You check
River 3♣: Dev bets $100, You call $100

Shown: Dev K♦ J♦
You win $395 with a pair of aces
"""


def test_newest_hands_come_first_and_damaged_files_are_skipped(tmp_path):
    store = HandStore(tmp_path)
    for number in (1, 2, 3):
        store.save(hand(number))
    (tmp_path / "broken.json").write_text("{")
    assert [h["hand_number"] for h in store.latest(2)] == [3, 2]


def test_summary_says_how_it_went():
    assert summary(hand()) == "Hand 7: A♥ Q♦, up $205"
    lost = hand()
    lost["players"][0]["end_stack"] = 960
    assert summary(lost) == "Hand 7: A♥ Q♦, down $40"
    lost["unclear"] = ["The board could not be read fully."]
    assert summary(lost) == "Hand 7: A♥ Q♦, partly unclear"


@pytest.fixture
def link(tmp_path):
    page = tmp_path / "index.html"
    page.write_text("<h1>the coach</h1>")
    store = HandStore(tmp_path / "hands")
    link = CoachLink(page, store, port=0)
    link.start()
    yield link, store
    link.stop()


def get(url, host=None):
    request = urllib.request.Request(url, headers={"Host": host} if host else {})
    with urllib.request.urlopen(request, timeout=5) as reply:
        return reply.read().decode()


def test_coach_page_gets_the_saved_hands(link):
    link, store = link
    assert "the coach" in get(link.url)
    assert json.loads(get(link.url + "hands.json")) == []
    store.save(hand())
    assert json.loads(get(link.url + "hands.json"))[0]["hand_number"] == 7


def test_nothing_else_on_this_pc_is_served(link):
    link, _ = link
    for path in ("settings.json", "../README.md", "hands/"):
        with pytest.raises(urllib.error.HTTPError) as error:
            get(link.url + path)
        assert error.value.code == 404


def test_other_websites_cannot_reach_in(link):
    link, _ = link
    with pytest.raises(urllib.error.HTTPError) as error:
        get(link.url + "hands.json", host="evil.example")
    assert error.value.code == 403
    assert link.url.startswith("http://127.0.0.1:")
