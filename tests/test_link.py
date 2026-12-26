"""A main hub and its screens: how they join, and what happens to wrong, old and changed messages."""
import json
import threading
import time
import urllib.error
import urllib.request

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
    assert got["code"].startswith("<svg") and got["letters"].replace(" ", "") == main.addons["screens"].code["secret"] and got["address"].startswith("192.168.1.10:")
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
    until(lambda: len(tablet.done) > 1 and ask(main, "list", None)[1]["screens"][0]["state"]["battery"] == 79)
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


JPEG = b"\xff\xd8" + b"pretend" * 50 + b"\xff\xd9"


def test_the_camera_only_when_it_is_on_there(main, tablet):
    """Off until somebody switches it on at the device. Then only while a page watches, and only the newest picture is there."""
    id, s = joined(main, tablet), main.addons["screens"]
    code_, said = ask(main, "watch", {"id": id, "side": "front"})
    assert code_ == 403 and "at the device itself" in said["error"] and s.live[id].get("eye") is None and tablet.done == []
    tablet.now["eyes"] = ["front"]
    ask(main, "set", {"id": id, "on": True})
    until(lambda: s.live[id]["state"]["eyes"] == ["front"])
    assert ask(main, "watch", {"id": id, "side": "back"})[0] == 403
    assert ask(main, "watch", {"id": id, "side": "front"})[0] == 200
    until(lambda: {"camera": "front"} in tablet.done)
    assert tablet.screen.picture(JPEG, "front", 90) is True
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(main.url + PATH + f"camera?id={id}", timeout=8)
    assert e.value.code == 403, "another website could show it without the header"
    look = lambda: urllib.request.urlopen(urllib.request.Request(main.url + PATH + f"camera?id={id}", headers={"X-Hub": "1"}), timeout=12)
    with look() as r:
        assert r.read() == JPEG and r.headers["X-Turn"] == "90" and r.headers["X-Number"] == "1" and r.headers["Cache-Control"] == "no-store"
    assert tablet.screen.picture(JPEG, "back", 0) is False, "nobody asked for this one"
    s.live[id]["eye"]["until"] = time.monotonic() - 1
    assert tablet.screen.picture(JPEG, "front", 0) is False and "eye" not in s.live[id], "nobody watches any more, and the picture is gone"
    with look() as r:
        assert r.status == 204 and r.read() == b""
    # Somebody still watches, but a picture was lost and the camera stopped: it is asked again.
    ask(main, "watch", {"id": id, "side": "front"})
    assert tablet.screen.picture(JPEG, "front", 0) is True
    tablet.done.clear()
    ask(main, "watch", {"id": id, "side": "front", "more": True})
    assert "camera" not in s.live[id]["do"]
    s.live[id]["eye"]["last"] -= 5
    ask(main, "watch", {"id": id, "side": "front", "more": True})
    until(lambda: {"camera": "front"} in tablet.done)
    # Switched off at the device: the main hub knows it at once, and has no picture any more.
    tablet.now["eyes"] = []
    tablet.screen.news()
    until(lambda: "eye" not in s.live[id], 3)
    assert ask(main, "watch", {"id": id, "side": "front", "more": True})[0] == 403
    tablet.now["eyes"] = ["front", "back"]
    tablet.screen.news()
    until(lambda: s.live[id]["state"]["eyes"] == ["front", "back"], 3)
    assert ask(main, "watch", {"id": id, "side": "back"})[1]["side"] == "back"
    assert ask(main, "watch", {"id": id, "side": "front", "more": True})[1]["side"] == "back", "who watched before follows"
    assert ask(main, "watch", {"id": id, "side": "front"})[1]["side"] == "front"
    ask(main, "watch", {"id": id, "side": None})
    assert tablet.screen.picture(JPEG, "front", 0) is False
    import os
    assert not any(JPEG[:20] in open(os.path.join(d, f), "rb").read() for d, _, names in os.walk(main.dir) for f in names), "no picture is ever written to disk"


def test_dark_at_set_times(main, tablet):
    """Only when a time begins or ends, so what somebody chooses by hand in between stays."""
    s, id = main.addons["screens"], joined(main, tablet)
    s.run = None                                    # this test says what time it is
    at = lambda hour, minute=0: s.times(time.mktime((2026, 12, 26, hour, minute, 0, 0, 0, -1)))
    orders = lambda: [d for d in tablet.done if "on" in d]
    for wrong in (["23:00"], ["23:00", "23:00"], ["24:00", "07:00"], ["7:00", "08:00"], "23:00", [23, 7], ["23:00\n", "07:00"]):
        assert ask(main, "times", {"id": id, "dark": wrong})[0] == 400, wrong
    assert ask(main, "times", {"id": "nobody", "dark": None})[0] == 404
    s.edit(id, dark=["23:00", "07:00"])
    assert ask(main, "list", None)[1]["screens"][0]["dark"] == ["23:00", "07:00"]
    at(22, 59)
    at(23)
    until(lambda: orders() == [{"on": False}])
    ask(main, "set", {"id": id, "on": True})        # somebody still reads
    until(lambda: orders() == [{"on": False}, {"on": True}])
    at(23, 5)
    at(3)
    at(6, 59)
    time.sleep(.2)
    assert len(orders()) == 2
    s.live[id]["seen"] -= 60                        # away while the time ends
    s.live[id]["talk"] = None
    at(7)
    tablet.screen.retry()
    until(lambda: s.there(id) and s.live[id].get("talk"))
    at(7, 1)
    until(lambda: orders()[2:] == [{"on": True}])
    at(23, 30)
    until(lambda: orders()[3:] == [{"on": False}])
    s.live[id]["back"] = True                       # the app was started again in the night, and then its screen is lit
    at(23, 40)
    until(lambda: orders()[4:] == [{"on": False}])
    s.edit(id, dark=["13:00", "14:30"])             # within one day
    at(23, 50)
    until(lambda: orders()[5:] == [{"on": True}])
    at(14, 29)
    until(lambda: orders()[6:] == [{"on": False}])
    s.edit(id, dark=None)
    at(14, 29)
    until(lambda: orders()[7:] == [{"on": True}])


def test_an_alarm_lights_a_dark_screen(main, tablet):
    """The device decides: one that is dark goes on for a while. So the order is the same for each screen, and comes once."""
    s, id, timers = main.addons["screens"], joined(main, tablet), main.addons["timers"]
    s.run = None
    at = lambda hour, minute=0: s.times(time.mktime((2026, 12, 26, hour, minute, 0, 0, 0, -1)))
    s.edit(id, dark=["23:00", "07:00"])
    main.show_notice(timers, "No sound")
    at(22, 50)
    main.hide_notice(timers)
    timers.ring("Medicine", time.time())
    at(22, 59)
    until(lambda: tablet.done == [{"ring": True}])
    at(23)
    at(23, 1)
    time.sleep(.2)
    assert len(tablet.done) == 1, "it does not go dark while it rings"
    timers.ring(None)
    at(23, 2)
    until(lambda: tablet.done[1:] == [{"on": False}])
    timers.ring("Wake up", time.time())
    at(6, 30)
    until(lambda: tablet.done[2:] == [{"ring": True}])
    at(6, 31)
    timers.ring(None)
    at(6, 32)
    time.sleep(.2)
    assert len(tablet.done) == 3, "it goes dark again by itself"
    at(7)
    until(lambda: tablet.done[3:] == [{"on": True}])


def test_the_switches_of_a_device_can_be_shown_but_not_pressed(main, tablet):
    id = joined(main, tablet)
    assert ask(main, "set", {"id": "all", "setup": True})[0] == 400
    for wrong in ("/settings", "http://example.com", 1, False):
        assert ask(main, "set", {"id": id, "setup": wrong})[0] == 400
    for wrong in ({"eyes": ["back"]}, {"moves": True}, {"cameras": ["back"]}):
        assert ask(main, "set", {"id": id, **wrong})[0] == 400
    assert ask(main, "set", {"id": id, "setup": True})[0] == 200
    until(lambda: tablet.done == [{"setup": True}])


def test_a_screen_that_leaves_says_so_at_once(main, tablet, tmp_path):
    """Somebody made the phone its own hub again, and the page offered its camera for 40 seconds more and waited for a picture for ever."""
    tablet.now["eyes"] = ["front", "back"]
    id, s = joined(main, tablet), main.addons["screens"]
    listed = lambda: ask(main, "list", None)[1]["screens"]
    ask(main, "times", {"id": id, "dark": ["01:00", "01:01"]})
    assert ask(main, "watch", {"id": id, "side": "back"})[0] == 200
    until(lambda: {"camera": "back"} in tablet.done)
    # Nobody else can say it: not without the key, not with the keys of another message, and not with an old message again.
    h, talk, up, down = tablet.screen.line
    assert ask(main, "bye", {"id": id})[0] >= 400
    assert ask(main, "bye", link.seal(link.number().encode(), "up", PATH + "bye", {"screen": id, "talk": talk, "n": 99}))[0] == 403
    assert ask(main, "bye", link.seal(up, "up", PATH + "wait", {"screen": id, "talk": talk, "n": 99}))[0] == 403
    assert listed()[0]["there"] and not listed()[0]["left"]
    assert tablet.screen.picture(JPEG, "back", 0) is True
    assert ask(main, "bye", link.seal(up, "up", PATH + "bye", {"screen": id, "talk": talk, "n": 1}))[0] == 403, "a number that was used already"
    began = time.monotonic()
    tablet.screen.leave()
    assert time.monotonic() - began < .5 and tablet.screen.hub is None
    until(lambda: listed()[0]["left"], 2)
    assert not listed()[0]["there"] and id not in s.live and s.card() is None
    assert ask(main, "watch", {"id": id, "side": "back", "more": True})[0] == 409 and ask(main, "set", {"id": id, "on": True})[0] == 409
    assert ask(main, "set", {"id": "all", "on": True})[0] == 404, "it is not one of all any more"
    # It comes back with a new code, in its old place and with its times.
    new = joined(main, tablet)
    assert new != id and [(x["id"], x["left"], x["dark"]) for x in listed()] == [(new, False, ["01:00", "01:01"])]


def test_leaving_works_when_the_main_hub_is_off(main, tablet):
    joined(main, tablet)
    main.server.shutdown()
    main.server.server_close()
    began = time.monotonic()
    tablet.screen.leave()
    assert time.monotonic() - began < .5 and tablet.screen.hub is None and tablet.store.get("hub") is None


def test_why_a_camera_gives_no_picture(main, tablet):
    tablet.now.update(eyes=["back"], stuck="closed")
    id, s = joined(main, tablet), main.addons["screens"]
    assert ask(main, "watch", {"id": id, "side": "back"})[1] == {"side": "back", "stuck": ""}, "what was the matter the last time says nothing about now"
    until(lambda: ask(main, "watch", {"id": id, "side": "back", "more": True})[1] == {"side": "back", "stuck": "closed"}, 2)
    # The app is on the screen again: the camera is asked for at once, and not only with the next question of the page.
    until(lambda: {"camera": "back"} in tablet.done)
    tablet.done.clear()
    s.live[id]["eye"]["last"] = time.monotonic()
    tablet.now["stuck"] = ""
    tablet.screen.news()
    until(lambda: {"camera": "back"} in tablet.done, 2)
    until(lambda: s.live[id]["sent"] is None)       # it has said that the order arrived
    tablet.done.clear()
    tablet.screen.news()
    time.sleep(.5)
    assert tablet.done == [], "only once"
    for wrong in ("<b>", 7, None, ["busy"]):
        tablet.now["stuck"] = wrong
        tablet.now["battery"] = tablet.now["battery"] - 1
        tablet.screen.news()
        until(lambda: s.live[id]["state"].get("battery") == tablet.now["battery"])
        assert "stuck" not in s.live[id]["state"]


def test_a_picture_during_a_new_connection(main, tablet, monkeypatch):
    """The picture was refused, and the camera stopped for some seconds."""
    tablet.now["eyes"] = ["back"]
    id, s = joined(main, tablet), main.addons["screens"]
    ask(main, "watch", {"id": id, "side": "back"})
    until(lambda: {"camera": "back"} in tablet.done and s.live[id]["sent"] is None)
    real, tries = tablet.screen.ask, []

    def slow(url, what, *rest):
        if what == "picture":
            tries.append(what)
            if len(tries) == 1:
                old = s.live[id]["talk"]
                tablet.screen.news()
                until(lambda: s.live[id]["talk"] is not old)
        return real(url, what, *rest)
    monkeypatch.setattr(tablet.screen, "ask", slow)
    assert tablet.screen.picture(JPEG, "back", 0) is True and len(tries) == 2 and s.live[id]["eye"]["jpeg"] == JPEG


def test_find_it_is_only_for_one(main, tablet):
    id = joined(main, tablet)
    assert ask(main, "set", {"id": "all", "find": True})[0] == 400 and ask(main, "set", {"id": id, "find": True, "torch": True})[0] == 200
    until(lambda: {"find": True, "torch": True} in tablet.done)


def test_the_camera_has_to_be_allowed_for_each_main_hub(main, tablet):
    joined(main, tablet)
    tablet.store.set("eyes", True)
    tablet.screen.leave()
    assert tablet.store.get("eyes") is False
    tablet.store.set("eyes", True)
    joined(main, tablet)
    assert tablet.store.get("eyes") is False


def test_a_forged_picture(main, tablet):
    id, s = joined(main, tablet), main.addons["screens"]
    tablet.now["eyes"] = ["front"]
    ask(main, "set", {"id": id, "on": True})
    until(lambda: s.live[id]["state"].get("eyes") == ["front"])
    ask(main, "watch", {"id": id, "side": "front"})
    h, talk, up, down = tablet.screen.line
    good = link.seal_picture(up, PATH + "picture", {"screen": h["screen"], "talk": talk, "n": 5, "side": "front", "turn": 0}, JPEG)

    def send(data):
        import urllib.error
        import urllib.request
        try:
            with urllib.request.urlopen(urllib.request.Request(main.url + PATH + "picture", data, {"X-Hub": "1"}), timeout=8) as r:
                return r.status
        except urllib.error.HTTPError as e:
            with e:
                return e.code
    assert send(good.replace(b"pretend", b"another", 1)) == 403, "another picture under the same signature"
    good = link.seal_picture(up, PATH + "picture", {"screen": h["screen"], "talk": talk, "n": 6, "side": "front", "turn": 0}, JPEG)
    assert send(good) == 200 and send(good) == 403, "the same one again"
    assert send(link.seal_picture(link.number().encode(), PATH + "picture", {"screen": h["screen"], "talk": talk, "n": 7, "side": "front", "turn": 0}, JPEG)) == 403
    assert send(b"no picture") == 400 and send(b"x" * 700_000) == 413
    assert s.live[id]["eye"]["n"] == 1


def test_a_code_from_a_message_or_a_web_page(tablet):
    good = link.write_code("http://192.168.1.10:8090", "Home", link.new_secret())
    assert tablet.screen.read(good)["url"] == "http://192.168.1.10:8090"
    for wrong in (good.replace("192.168.1.10", "203.0.113.5"), good.replace("192.168.1.10", "evil.example"), good.replace("8090", "8090/x"), good.replace("homehub:", "https:"),
                  good.replace("http%3A", "javascript%3A"), good[:-3], good.replace("v=1", "v=2"), good.replace("192.168.1.10", "192.168.1.10%40evil.example"), "", "hello"):
        with pytest.raises(HubError):
            tablet.screen.read(wrong)
    for fine in ("http://homehub.local:8090", "http://hub", "http://hub.tail1234.ts.net", "http://[fd00::1]:8090", "http://100.100.1.1:8090"):
        assert link.at_home(fine) == fine
