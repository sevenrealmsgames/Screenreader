import json
import threading
import urllib.error
import urllib.request

import pytest

from screenrecognition.coachlink import CoachLink
from screenrecognition.handstore import HandStore
from screenrecognition.speaker import Speaker


class Voice:
    """Stands in for the program that talks."""

    def __init__(self):
        self.said, self.stops, self.free = [], 0, threading.Event()
        self.free.set()

    def say(self, text, rate):
        self.said.append((text, rate))
        self.free.wait(5)

    def stop(self):
        self.stops += 1


def test_lines_are_said_one_after_another():
    voice = Voice()
    speaker = Speaker(voice)
    speaker.say("Flop.", 1.0)
    speaker.say("Call.", 1.2)
    speaker.wait()
    assert voice.said == [("Flop.", 1.0), ("Call.", 1.2)]


def test_stopping_drops_what_was_still_to_come():
    voice = Voice()
    voice.free.clear()
    speaker = Speaker(voice)
    speaker.say("one", 1)
    while not voice.said:
        pass
    speaker.say("two", 1)
    speaker.stop()
    voice.free.set()
    speaker.say("three", 1)
    speaker.wait()
    assert [text for text, _ in voice.said] == ["one", "three"] and voice.stops == 1


@pytest.fixture
def coach(tmp_path):
    (tmp_path / "index.html").write_text("coach")
    voice = Voice()
    speaker = Speaker(voice)
    link = CoachLink(tmp_path / "index.html", HandStore(tmp_path), port=0, speaker=speaker)
    link.start()
    yield link, speaker, voice
    link.stop()


def post(link, data, headers):
    body = data if isinstance(data, bytes) else json.dumps(data).encode()
    request = urllib.request.Request(link.url + "say", body, headers)
    return urllib.request.urlopen(request, timeout=5).status


def test_coach_page_can_speak_and_hush(coach):
    link, speaker, voice = coach
    assert post(link, {"text": "Fold.", "rate": 1.1}, {"X-Coach": "1"}) == 204
    speaker.wait()
    assert voice.said == [("Fold.", 1.1)]
    post(link, {"text": "", "stop": True}, {"X-Coach": "1"})
    assert voice.stops == 1


def test_other_web_pages_cannot_make_this_pc_talk(coach):
    link, _, voice = coach
    with pytest.raises(urllib.error.HTTPError) as error:
        post(link, {"text": "boo", "rate": 1}, {})
    assert error.value.code == 403 and voice.said == []


def test_nonsense_is_refused(coach):
    link, _, voice = coach
    for data in (b"not json", [1], {"text": 5}, {"text": "x" * 5000}, {"text": "a", "rate": "b"}):
        with pytest.raises(urllib.error.HTTPError) as error:
            post(link, data, {"X-Coach": "1"})
        assert error.value.code == 400
    assert voice.said == []
