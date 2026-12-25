"""A main hub and its screens: how they join, and what happens to wrong, old and changed messages."""
import json
import threading
import time

import pytest

from homehub import link
from homehub.addon import HubError
from homehub.hub import Hub, Store
from homehub.screen import PATH, Screen
from homehub.server import make_server


class Tablet:
    """A pretend device with the real Screen inside."""

    def __init__(self, folder, name="Tablet"):
        self.name, self.now = name, {"battery": 80, "charging": True, "light": 50, "volume": 30, "on": True, "follow": False, "page": "frame", "model": "Pretend"}
        self.done, self.changes = [], []
        self.store = Store(str(folder / (name + ".keys")))
        self.screen = Screen(self.store, lambda: dict(self.now), self.do, lambda: self.changes.append((self.screen.ok, self.screen.why)), wait=5)

    def do(self, orders):
        self.done.append(orders)
        self.now.update({k: v for k, v in orders.items() if k in self.now})


def until(what, s=6):
    end = time.time() + s
    while not what():
        assert time.time() < end, "this did not happen"
        time.sleep(.02)


@pytest.fixture
def main(tmp_path, monkeypatch):
    """A main hub that other devices can open."""
    monkeypatch.setattr("homehub.addons.screens.lan_address", lambda: "192.168.1.10", raising=False)
    h = Hub(tmp_path / "main")
    h.load_addons()
    import sys
    monkeypatch.setattr(sys.modules[type(h.addons["screens"]).__module__], "lan_address", lambda: "192.168.1.10")
    servers = []

    def serve(port=0):
        s = make_server(h, "127.0.0.1", port)
        h.listens = "0.0.0.0"
        threading.Thread(target=s.serve_forever, args=(.05,), daemon=True).start()
        servers.append(s)
        h.url = f"http://127.0.0.1:{s.server_address[1]}"
        return s
    h.serve, h.server = serve, serve()
    yield h
    for a in h.active():
        a.stop()
    for s in servers:
        s.shutdown()
        s.server_close()


@pytest.fixture
def tablet(tmp_path):
    t = Tablet(tmp_path)
    yield t
    t.screen.stop()


def ask(main, what, body, headers=None):
    import urllib.error
    import urllib.request
    r = urllib.request.Request(main.url + PATH + what, None if body is None else json.dumps(body).encode(), headers or {"X-Hub": "1"})
    try:
        with urllib.request.urlopen(r, timeout=8) as a:
            return a.status, json.loads(a.read())
    except urllib.error.HTTPError as e:
        with e:
            return e.code, json.loads(e.read())


def code(main):
    """What a camera reads from the page of the main hub."""
    got = ask(main, "code", {})[1]
    assert got["code"].startswith("<svg") and "secret" not in got and main.addons["screens"].code["secret"] not in json.dumps(got), "the letters are only in the picture"
    return link.write_code(main.url, "Our home", main.addons["screens"].code["secret"])


def joined(main, t):
    t.screen.read(code(main))
    t.screen.join(t.name)
    until(lambda: t.screen.ok and main.addons["screens"].known())
    until(lambda: any(s["name"] == t.name for s in main.addons["screens"].known()))
    return next(s["id"] for s in main.addons["screens"].known() if s["name"] == t.name)


def test_a_screen_joins_shows_its_battery_and_does_what_the_hub_says(main, tablet):
    offer = tablet.screen.read(code(main))
    assert offer == {"url": main.url, "name": "Our home"}
    assert not main.addons["screens"].known() and tablet.screen.hub is None, "nothing happens before the person says yes"
    tablet.screen.join("Kitchen tablet")
    until(lambda: tablet.screen.ok)
    s = ask(main, "list", None)[1]["screens"][0]
    assert s["name"] == "Kitchen tablet" and s["there"] and s["state"]["battery"] == 80 and s["state"]["model"] == "Pretend"
    assert "key" not in json.dumps(s)
    assert ask(main, "set", {"id": s["id"], "light": 20, "volume": 70, "page": "standby"})[1]["done"] == ["Kitchen tablet"]
    until(lambda: tablet.done)
    assert tablet.done == [{"light": 20, "volume": 70, "page": "standby"}]
    tablet.now["battery"] = 79
    ask(main, "set", {"id": "all", "on": False})
    until(lambda: ask(main, "list", None)[1]["screens"][0]["state"]["battery"] == 79)
    assert tablet.done[1:] == [{"on": False}], "every order once"


def test_only_what_a_screen_can_do(main, tablet):
    id = joined(main, tablet)
    for wrong in ({"light": 101}, {"light": True}, {"page": "http://example.com"}, {"page": "/settings"}, {"js": "alert(1)"}, {"on": 1}, {}):
        assert ask(main, "set", {"id": id, **wrong})[0] == 400
    assert ask(main, "set", {"id": "nobody", "on": True})[0] == 404
    time.sleep(.2)
    assert tablet.done == []


def test_the_code_is_only_shown_on_the_hub_itself(main, monkeypatch):
    s = main.addons["screens"]

    class Other:
        client, port = "192.168.1.55", 8090
    with pytest.raises(HubError) as e:
        s.new_code(Other())
    assert e.value.code == 403 and s.code is None
    assert s.list(Other())["here"] is False
    main.listens = "127.0.0.1"
    assert ask(main, "code", {})[0] == 409, "a hub only for this device cannot have screens"


def test_a_wrong_an_old_and_a_used_code(main, tablet, tmp_path):
    s = main.addons["screens"]
    good = code(main)
    tablet.screen.read(good[:-16] + link.new_secret())
    with pytest.raises(HubError) as e:
        tablet.screen.join("Tablet")
    assert e.value.code == link.UNKNOWN and tablet.screen.hub is None
    s.code["until"] = time.monotonic() - 1
    tablet.screen.read(good)
    with pytest.raises(HubError, match="too old"):
        tablet.screen.join("Tablet")
    good = code(main)
    tablet.screen.read(good)
    tablet.screen.join("Tablet")
    until(lambda: tablet.screen.ok)
    second = Tablet(tmp_path, "Second")
    second.screen.read(good)
    with pytest.raises(HubError, match="used"):
        second.screen.join("Second")
    assert [x["name"] for x in s.known()] == ["Tablet"]


def test_guessing_ends_after_ten_tries(main):
    good = code(main)
    secret = link.read_code(good)["secret"]
    wrong = link.seal(link.key(link.new_secret(), "join", "up"), "up", PATH + "join", {"code": link.name_of(secret), "random": link.number(), "name": "Guess"})
    assert [ask(main, "join", wrong)[0] for _ in range(12)] == [403] * 10 + [429] * 2
    assert not main.addons["screens"].known()


def test_a_changed_and_a_repeated_message(main, tablet, monkeypatch):
    sent, real = [], link.seal

    def seal(*a):
        out = real(*a)
        sent.append((a[1], a[2], out))
        return out
    monkeypatch.setattr(link, "seal", seal)
    id = joined(main, tablet)
    s = main.addons["screens"]
    waits = [m for way, path, m in sent if way == "up" and path.endswith("wait")]
    assert ask(main, "wait", waits[0])[0] == 403, "sent again"
    changed = dict(waits[0], body=waits[0]["body"].replace('"battery":80', '"battery":5'))
    assert ask(main, "wait", changed)[0] == 403, "changed on the way"
    assert ask(main, "wait", {"body": waits[0]["body"]})[0] == 403, "without a signature"
    assert ask(main, "wait", {"body": "x" * 20000, "sign": ""})[0] == 400 and ask(main, "wait", {"body": "[]", "sign": ""})[0] == 400
    before = s.live[id]["talk"]
    hello = next(m for way, path, m in sent if way == "up" and path.endswith("hello"))
    for _ in range(8):
        assert ask(main, "hello", hello)[0] == 200
    assert s.live[id]["talk"] is before and s.there(id), "an old hello, sent again, does not cut the real screen off"
    ask(main, "set", {"id": id, "light": 33})
    until(lambda: tablet.done == [{"light": 33}])


def test_an_answer_that_was_lost_comes_again(main, tablet):
    id = joined(main, tablet)
    s = main.addons["screens"]
    tablet.screen.stop()
    time.sleep(.1)
    with s.change:
        s.live[id]["sent"], s.live[id]["seen"] = ("never arrived", {"light": 12}), time.monotonic()
        s.live[id]["do"] = {"volume": 5}
    tablet.done.clear()
    tablet.screen.run = None
    tablet.screen.start()
    until(lambda: tablet.done)
    assert tablet.done == [{"light": 12, "volume": 5}]


def test_another_hub_at_the_old_address(main, tablet, tmp_path):
    """The router gave the address of the main hub to somebody else. That one cannot give orders."""
    joined(main, tablet)
    port = main.server.server_address[1]
    main.server.shutdown()
    main.server.leave()
    tablet.screen.retry()

    import http.server

    class Fake(http.server.BaseHTTPRequestHandler):
        asked = 0

        def do_POST(self):
            Fake.asked += 1
            b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            mine = link.look(b)
            out = json.dumps({"body": json.dumps({"yours": mine.get("random"), "random": link.number(), "talk": "x", "n": 1, "do": {"light": 100}}), "sign": b["sign"]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass
    fake = http.server.ThreadingHTTPServer(("127.0.0.1", port), Fake)
    threading.Thread(target=fake.serve_forever, args=(.05,), daemon=True).start()
    try:
        until(lambda: Fake.asked >= 1 and not tablet.screen.ok, 12)
        assert tablet.done == [] and tablet.screen.why == "silent"
    finally:
        fake.shutdown()
        fake.server_close()
    main.serve(port)
    tablet.screen.retry()
    until(lambda: tablet.screen.ok, 12)


def test_a_removed_screen_says_so_and_deletes_nothing(main, tablet):
    id = joined(main, tablet)
    ask(main, "remove", {"id": id})
    until(lambda: not tablet.screen.ok and tablet.screen.why == "unknown")
    assert tablet.screen.hub, "it keeps what it has: anybody could send this answer"
    assert not main.addons["screens"].known()
    tablet.screen.read(code(main))
    tablet.screen.join("Tablet again")
    until(lambda: tablet.screen.ok)
    tablet.screen.leave()
    assert tablet.screen.hub is None and not tablet.screen.ok


def test_after_a_restart_of_the_hub_the_screen_comes_back(main, tablet, tmp_path):
    id = joined(main, tablet)
    s = main.addons["screens"]
    s.stop()
    s.start()                               # as after a restart: only the file is left
    assert not s.there(id)
    tablet.screen.retry()
    until(lambda: s.there(id) and tablet.screen.ok, 12)
    main.config.set("volume", 40)            # something to keep
    assert main.backups.make()
    names = main.backups.read(main.backups.list()[0]["name"])
    assert not any("screens" in n or json.dumps(s.known()[0]["key"]).encode() in data for n, data in names.items()), "the keys are in no backup"


def test_a_code_from_a_message_or_a_web_page(tablet):
    good = link.write_code("http://192.168.1.10:8090", "Home", link.new_secret())
    assert tablet.screen.read(good)["url"] == "http://192.168.1.10:8090"
    for wrong in (good.replace("192.168.1.10", "203.0.113.5"), good.replace("192.168.1.10", "evil.example"), good.replace("8090", "8090/x"), good.replace("homehub:", "https:"),
                  good.replace("http%3A", "javascript%3A"), good[:-3], good.replace("v=1", "v=2"), good.replace("192.168.1.10", "192.168.1.10%40evil.example"), "", "hello"):
        with pytest.raises(HubError):
            tablet.screen.read(wrong)
    for fine in ("http://homehub.local:8090", "http://hub", "http://hub.tail1234.ts.net", "http://[fd00::1]:8090", "http://100.100.1.1:8090"):
        assert link.at_home(fine) == fine
