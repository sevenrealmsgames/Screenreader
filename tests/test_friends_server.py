import json
import time
import urllib.error
import urllib.request

import pytest

from friendstable.server import FriendsServer


@pytest.fixture
def server():
    server = FriendsServer(port=0)
    server.start()
    yield server
    server.stop()


def ask(server, path, data=None, seat=None, headers=None, base=None):
    headers = {"X-Table": "1", **({"X-Seat": seat} if seat else {}), **(headers or {})}
    body = None if data is None else data if isinstance(data, bytes) else json.dumps(data).encode()
    request = urllib.request.Request((base or server.url) + path, body, headers)
    with urllib.request.urlopen(request, timeout=10) as reply:
        return json.loads(reply.read() or b"null")


def refused(*args, **kwargs):
    with pytest.raises(urllib.error.HTTPError) as error:
        ask(*args, **kwargs)
    return error.value.code, error.value.read().decode()


def join(server, name, **more):
    return ask(server, "api/join", {"name": name, **more})["seat"]


def test_two_friends_can_play_a_hand(server):
    ann, bob = join(server, "Ann"), join(server, "Bob")
    ask(server, "api/deal", {}, ann)
    state = ask(server, "api/state", seat=ann)
    assert state["ask"]["owe"] == 5 and len([c for c in state["players"][0]["cards"] if c]) == 2
    ask(server, "api/act", {"move": "fold"}, ann)
    state = ask(server, "api/state", seat=bob)
    assert state["over"] and state["players"][1]["chips"] == 1005


def test_helped_seat_is_played_by_the_coach(server):
    ann, bob = join(server, "Ann"), join(server, "Bob")
    ask(server, "api/help", {"on": True, "wait": 5}, ann)
    ask(server, "api/deal", {}, ann)
    time.sleep(.6)
    assert ask(server, "api/state", seat=ann)["coach"]["words"]
    ask(server, "api/go", {}, ann)
    assert ask(server, "api/state", seat=ann)["ask"] is None


def test_state_waits_for_something_to_change(server):
    ann = join(server, "Ann")
    version = ask(server, "api/state", seat=ann)["version"]
    start = time.time()
    server.wait_seconds = .5
    ask(server, f"api/state?since={version}", seat=ann)
    assert time.time() - start >= .45


def test_breaking_the_rules_is_explained(server):
    ann, bob = join(server, "Ann"), join(server, "Bob")
    ask(server, "api/deal", {}, ann)
    assert refused(server, "api/act", {"move": "fold"}, bob) == (
        409, '{"error": "It isn\'t your turn."}')
    assert refused(server, "api/act", {"move": "fold"}, "made-up")[0] == 409


def test_nonsense_and_other_websites_are_refused(server):
    assert refused(server, "api/join", b"nope")[0] == 400
    assert refused(server, "api/join", [1])[0] == 400
    assert refused(server, "api/join", {"name": "x" * 5000})[0] == 400
    assert refused(server, "api/join", {"name": "Ann"}, headers={"X-Table": ""})[0] == 403
    assert refused(server, "api/state", headers={"Host": "evil.example"})[0] == 403
    assert refused(server, "../README.md")[0] == 404


def test_only_this_pc_can_connect_until_wifi_is_opened(server):
    assert server.url.startswith("http://127.0.0.1:") and server.wifi_url is None


def test_friends_on_wifi_need_the_code(server):
    url = server.open_wifi("127.0.0.1")  # stands in for the Wi-Fi address
    base, code = url.split("?code=")
    assert len(code) == 6 and base != server.url
    assert refused(server, "api/join", {"name": "Eve"}, base=base)[0] == 409
    assert refused(server, "api/join", {"name": "Eve", "code": "000"}, base=base)[0] == 409
    assert ask(server, "api/join", {"name": "Bob", "code": code}, base=base)["seat"]
    server.close_wifi()
    assert server.wifi_url is None
    with pytest.raises(urllib.error.URLError):
        ask(server, "api/state", base=base)


def test_guessing_the_code_is_stopped(server):
    base, code = server.open_wifi("127.0.0.1").split("?code=")
    for _ in range(10):
        refused(server, "api/join", {"name": "Eve", "code": "nope"}, base=base)
    assert "wrong" in refused(server, "api/join", {"name": "Bob", "code": code}, base=base)[1]


def test_only_this_pc_can_make_it_speak():
    said = []

    class Speaker:
        def say(self, text, rate): said.append(text)
        def stop(self): said.append("stop")
    server = FriendsServer(port=0, speaker=Speaker())
    server.start()
    try:
        ask(server, "api/say", {"text": "Your turn.", "rate": 1, "stop": True})
        assert said == ["stop", "Your turn."]
        base, _ = server.open_wifi("127.0.0.1").split("?code=")
        assert refused(server, "api/say", {"text": "boo"}, base=base)[0] == 404
    finally:
        server.stop()


def test_page_needs_nothing_from_the_internet(server):
    with urllib.request.urlopen(server.url, timeout=5) as reply:
        page = reply.read().decode()
    assert "Friends" in page and "http://" not in page and "https://" not in page
