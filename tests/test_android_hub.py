"""The Python side of the Android app, with a pretend phone in place of Android."""
import base64
import http.client
import io
import json
import os
import shutil
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile

import pytest
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from browser import Browser, find_browser  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with socket.socket() as s:          # a free port, so that several test runs can go at the same time
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]


class Android:
    """Answers like Device.java."""
    def __init__(self):
        self.asked, self.light, self.sound, self.follow, self.on = [], 80, 50, True, True
        self.allowed, self.side, self.torch, self.notes, self.stuck = False, "", False, False, ""

    def canHeic(self):
        return False

    def ask(self, path, body):
        b = json.loads(body)
        self.asked.append((path, b))
        if path == "/api/status":
            return json.dumps({"battery": {"level": 90, "charging": True, "temperature": 30.0}, "screen": {"on": self.on, "brightness": self.light}, "audio": {"volume": self.sound},
                               "autoBrightness": {"enabled": self.follow}, "sensors": {"light": 100.0}, "storage": {"usedPercent": 40}})
        if path == "/api/brightness":
            self.light, self.follow = b["value"], False
        elif path == "/api/volume":
            self.sound = b["value"]
        elif path == "/app/about":
            return '{"model": "Pretend tablet", "android": "15", "version": "1.2.0", "wifi": 80, "page": "/frame", "front": true}'
        elif path == "/app/eyes":
            return json.dumps({"allowed": self.allowed, "sides": ["front", "back"], "side": self.side, "stuck": self.stuck, "torch": self.torch})
        elif path == "/app/eyes/open":
            self.side = b["side"]
        elif path == "/app/eyes/close":
            self.side = ""
        elif path == "/app/torch":
            self.torch = b["on"]
        elif path == "/app/state":
            return json.dumps({"saver": True, "home": False, "notes": self.notes})
        elif path == "/app/notes":
            self.notes = False
        elif path == "/api/tts":
            return '{"error": "This phone has no voice installed"}'
        return "{}"


@pytest.fixture(scope="module")
def phone(tmp_path_factory):
    where, before = tmp_path_factory.mktemp("android"), {k: v for k, v in sys.modules.items() if k.split(".")[0] == "homehub"}
    code = where / "code"
    shutil.copytree(os.path.join(ROOT, "homehub"), code / "homehub", ignore=shutil.ignore_patterns("__pycache__", "tests.*", "printer.*"))
    for f in os.listdir(os.path.join(ROOT, "android", "hub")):
        if f.startswith("__"):
            continue
        shutil.copy(os.path.join(ROOT, "android", "hub", f), code / "homehub" / "addons" / f)
    for k in before:
        del sys.modules[k]
    path = list(sys.path)
    sys.path.insert(0, os.path.join(ROOT, "android", "app", "src", "main", "python"))
    import phonehub
    phonehub.PORT = phonehub.Device.port = PORT
    java = Android()
    try:
        phonehub.start(java, str(code), str(where))
        yield phonehub, java, where
    finally:
        if phonehub.run["server"]:
            phonehub.run["server"].shutdown()
            phonehub.run["server"].server_close()
        sys.path[:] = path
        for k in [k for k in sys.modules if k.split(".")[0] in ("homehub", "phonehub")]:
            del sys.modules[k]
        sys.modules.update(before)


def call(path, body=None, host="127.0.0.1"):
    r = urllib.request.Request(f"http://{host}:{PORT}{path}", None if body is None else json.dumps(body).encode(), {"X-Hub": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=5) as a:
        d = a.read()
        return json.loads(d) if "json" in a.headers.get("Content-Type", "") else d.decode()


def until(ready, seconds=10):
    end = time.time() + seconds
    while True:
        try:
            if ready():
                return
        except OSError:                     # the hub is just changing its server
            pass
        assert time.time() < end, "it did not happen in time"
        time.sleep(.05)


def test_the_app_starts_on_its_welcome_page(phone):
    hub, java, where = phone
    assert hub.first_page() == "/a/thisphone" and "Your hub is ready" in call("/a/thisphone")
    ids = [c["id"] for c in call("/api/home")["cards"]]
    assert "kiosk" in ids and "thisphone" in ids and "printer" not in ids
    assert call("/api/addons/thisphone/state")["shared"] is False
    call("/api/addons/thisphone/set", {"start": "standby", "boot": False})
    assert hub.first_page().startswith("/a/standby") and hub.wants_boot(str(where)) is False
    call("/api/addons/thisphone/set", {"start": "welcome", "boot": True})
    assert hub.first_page() == "/a/thisphone" and hub.wants_boot(str(where)) is True, "back to the welcome page"


def test_the_controls_work_on_the_phone_itself(phone):
    hub, java, where = phone
    s = call("/api/addons/kiosk/status")
    assert s["name"] == "This phone" and s["battery"] == 90 and s["follow"]
    call("/api/addons/kiosk/set", {"brightness": 35, "volume": 20})
    assert (java.light, java.sound, java.follow) == (35, 20, False)
    call("/api/addons/kiosk/frame", {"page": "standby"})
    assert java.asked[-1] == ("/api/url", {"url": "/a/standby?screen=phone"})
    with pytest.raises(urllib.error.HTTPError) as e:
        call("/api/addons/kiosk/say", {"text": "Hello"})
    assert "no voice" in e.value.read().decode()
    assert "address" not in [x["key"] for a in call("/api/settings")["addons"] if a["id"] == "kiosk" for x in a["settings"]]


def test_other_devices_only_when_allowed(phone):
    hub, java, where = phone
    assert hub.run["server"].server_address[0] == "127.0.0.1" and call("/api/settings")["address"] == "", "no address that does not work"
    call("/api/addons/thisphone/set", {"shared": True})
    end = time.time() + 5
    while hub.run["server"].server_address[0] != "0.0.0.0":
        assert time.time() < end
        time.sleep(.05)
    time.sleep(.2)
    s = call("/api/addons/thisphone/state")
    assert s["shared"] and s["url"].endswith(f":{PORT}") and call("/api/settings")["address"] == s["url"]
    from homehub.server import lan_address
    me = lan_address()
    if me != "127.0.0.1":           # somebody else at home may look, but not change what only the phone may
        assert call("/api/home", host=me)["cards"]
        for path, body in (("/api/addons/thisphone/set", {"shared": False}), ("/api/settings", {})):
            with pytest.raises(urllib.error.HTTPError) as e:
                call(path, body, host=me)
            assert e.value.code == 403
    call("/api/addons/thisphone/set", {"shared": False})
    end = time.time() + 5
    while hub.run["server"].server_address[0] != "127.0.0.1":
        assert time.time() < end
        time.sleep(.05)


def test_sharing_off_ends_the_open_connections_too(phone):
    """A device that was connected could go on using the hub, because its connection stayed with the old server."""
    from homehub.server import lan_address
    me = lan_address()

    def ask(c, path="/api/settings"):
        c.request("GET", path, headers={"X-Hub": "1"})
        return json.loads(c.getresponse().read())
    own = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)
    try:
        assert ask(own)["address"] == ""
        call("/api/addons/thisphone/set", {"shared": True})
        until(lambda: call("/api/settings")["address"])
        assert ask(own)["address"], "the page on the phone hears the truth, although its connection is older"
        if me != "127.0.0.1":
            page, screen = http.client.HTTPConnection(me, PORT, timeout=5), socket.create_connection((me, PORT), timeout=5)
            assert ask(page, "/api/home")["cards"]
            screen.sendall(f"GET /api/events?id=x&name=X&kind=frame HTTP/1.1\r\nHost: {me}\r\n\r\n".encode())
            assert screen.recv(20).startswith(b"HTTP/1.1 200")
        call("/api/addons/thisphone/set", {"shared": False})
        until(lambda: not call("/api/settings")["address"])
        assert ask(own)["address"] == ""
        if me != "127.0.0.1":
            with pytest.raises((OSError, http.client.HTTPException)) as e:
                ask(page, "/api/home")
            assert not isinstance(e.value, TimeoutError)
            try:
                while screen.recv(4096):
                    pass
            except ConnectionError:
                pass
            page.close()
            screen.close()
    finally:
        own.close()
        call("/api/addons/thisphone/set", {"shared": False})
        until(lambda: not call("/api/settings")["address"])


def test_the_wifi_code_is_for_the_phone_only(phone):
    hub, java, where = phone
    wifi = "/api/addons/thisphone/wifi"
    assert call(wifi) == {"name": "", "hidden": False, "open": True, "code": ""}
    from homehub.addons.thisphone import wifi_text
    assert wifi_text("Home", "secret 12", False) == "WIFI:T:WPA;S:Home;P:secret 12;;"
    assert wifi_text('A;b,"c:\\', "", True) == 'WIFI:T:nopass;S:A\\;b\\,\\"c\\:\\\\;H:true;;'
    for wrong in ({"name": "Home", "password": "short"}, {"name": "x" * 33, "password": ""}, {"name": "a\nb", "password": ""}, {"name": 5, "password": ""}, {"name": "Home"}):
        with pytest.raises(urllib.error.HTTPError) as e:
            call(wifi, wrong)
        assert e.value.code == 400
    call(wifi, {"name": "Home", "password": "correct horse", "hidden": False})
    assert call(wifi) == {"name": "Home", "hidden": False, "open": False, "code": ""}, "the code only when somebody asks for it"
    assert "<svg" in call(wifi + "?show=1")["code"]

    call("/api/addons/thisphone/set", {"shared": True})
    end = time.time() + 5
    while hub.run["server"].server_address[0] != "0.0.0.0":
        assert time.time() < end
        time.sleep(.05)
    time.sleep(.2)
    from homehub.server import lan_address
    me = lan_address()
    if me != "127.0.0.1":
        assert call("/api/addons/thisphone/state", host=me)["here"] is False
        for body in (None, {"name": "Mine", "password": ""}):
            with pytest.raises(urllib.error.HTTPError) as e:
                call(wifi + ("?show=1" if body is None else ""), body, host=me)
            assert e.value.code == 403
    for path in ("/api/home", "/api/settings", "/api/addons/thisphone/state"):
        assert "correct horse" not in json.dumps(call(path)), path

    call("/api/backup", {})
    kept = {f for f in (where / "hub").rglob("*") if f.is_file()}
    for f in kept:
        if f.suffix == ".zip":
            with zipfile.ZipFile(f) as z:
                assert not any(b"correct horse" in z.read(n) for n in z.namelist())
        else:
            assert b"correct horse" not in f.read_bytes(), f
    call(wifi, {"name": "", "password": ""})
    assert call(wifi + "?show=1")["code"] == "" and "correct" not in (where / "wifi.json").read_text()
    call("/api/addons/thisphone/set", {"shared": False})
    end = time.time() + 5
    while hub.run["server"].server_address[0] != "127.0.0.1":
        assert time.time() < end
        time.sleep(.05)


@pytest.fixture(scope="module")
def browser():
    if not find_browser():
        pytest.skip("needs Chrome, Edge or Chromium")
    b = Browser()
    yield b
    b.close()


def seen(p, selector, text):
    """The code can be read from the screen: every square of it is where it belongs, dark on light."""
    import segno
    p.js(f"document.querySelector('{selector}').scrollIntoView({{block: 'center'}})")
    x, y, w, ratio = p.js(f"(r => [r.x + scrollX, r.y + scrollY, r.width, devicePixelRatio])(document.querySelector('{selector}').getBoundingClientRect())")
    im = Image.open(io.BytesIO(base64.b64decode(p.call("Page.captureScreenshot", format="png", captureBeyondViewport=True, clip={"x": x, "y": y, "width": w, "height": w, "scale": 1})["data"]))).convert("L")
    code = segno.make(text, micro=False)
    rows = [list(r) for r in code.matrix_iter(border=3)]
    step = im.width / len(rows)
    wrong = sum((im.getpixel((int((c + .5) * step), int((r + .5) * step))) < 128) != bool(v) for r, row in enumerate(rows) for c, v in enumerate(row))
    assert wrong == 0, f"{wrong} squares are wrong"


def wait(what):
    end = time.time() + 15
    while True:
        try:
            if what():
                return
        except OSError:
            pass                        # the hub starts again
        assert time.time() < end, "this did not happen in 15 seconds"
        time.sleep(.05)


def alone():
    """Only for this phone again, also when a test failed half way, so that the next one starts as it expects."""
    wait(lambda: call("/api/addons/thisphone/state")["ready"])
    if call("/api/addons/thisphone/state")["shared"]:
        call("/api/addons/thisphone/set", {"shared": False})
    wait(lambda: (lambda s: s["ready"] and not s["shared"])(call("/api/addons/thisphone/state")))


@pytest.mark.parametrize("size", ["hub phone upright", "small phone", "hub phone"])
def test_the_wifi_code_on_the_screen(phone, browser, size):
    hub, java, where = phone
    pytest.importorskip("segno")
    call("/api/addons/thisphone/wifi", {"name": "", "password": ""})
    p = browser.page(size).go(f"http://127.0.0.1:{PORT}/a/thisphone")
    try:
        p.until("document.querySelector('#join').hidden && !document.querySelector('#shared').checked")
        p.click("#shared")
        p.until("!document.querySelector('#join').hidden && document.querySelector('#code svg path') && !document.querySelector('#step1').hidden")
        assert p.js("document.querySelector('#step2').innerText") == "2. Open the remote"
        p.click("Add your Wi-Fi")
        p.fill("#wifi input[name=wifi]", "Home & garden")
        p.fill("#wifi input[name=password]", "correct horse")
        p.no_sideways()
        p.click("Save")
        p.click("Show the Wi-Fi code")
        p.until("document.querySelector('#wificode svg path')")
        p.no_sideways()
        a, b = p.js("['#wificode svg', '#code svg'].map(q => { const r = document.querySelector(q).getBoundingClientRect(); return [Math.round(r.top), Math.round(r.width)]; })")
        assert a == b and a[1] >= 130, "side by side, and large enough to scan"
        seen(p, "#wificode svg", "WIFI:T:WPA;S:Home & garden;P:correct horse;;")
        seen(p, "#code svg", p.js("document.querySelector('#url').textContent"))
        p.js("document.querySelector('#join').scrollIntoView()")
        p.shot(f"two codes in the app on the {size}")
        assert "correct horse" not in p.js("document.documentElement.outerHTML + [...document.querySelectorAll('input')].map(i => i.value).join()")
        p.click("#change")
        p.click("Forget this Wi-Fi")
        p.until("document.querySelector('#show').innerText === 'Add your Wi-Fi' && !document.querySelector('#wificode svg')")
        p.click("#shared")
        p.until("document.querySelector('#join').hidden")
    finally:
        p.close()
        alone()


def test_the_page_waits_until_other_devices_can_come_in(phone, browser, monkeypatch):
    """The hub starts again when it is shared. Before that, the page must not offer codes and forms: what is sent in that moment can get lost."""
    hub, java, where = phone
    go, serve = threading.Event(), hub.serve
    p = browser.page("hub phone").go(f"http://127.0.0.1:{PORT}/a/thisphone")
    try:
        p.until("document.querySelector('#join').hidden && !document.querySelector('#shared').checked")
        monkeypatch.setattr(hub, "serve", lambda: go.wait(20) and serve())
        p.click("#shared")
        p.until("document.querySelector('#shared').checked")
        wait(lambda: call("/api/addons/thisphone/state")["shared"])
        time.sleep(1)                   # the page has asked again in the meantime
        assert not call("/api/addons/thisphone/state")["ready"] and p.js("document.querySelector('#join').hidden")
        go.set()
        p.until("!document.querySelector('#join').hidden && document.querySelector('#code svg path')")
        assert call("/api/addons/thisphone/state")["ready"]
    finally:
        go.set()
        p.close()
        alone()


@pytest.fixture
def main_hub(phone, tmp_path, monkeypatch):
    """Another device at home, with the real hub."""
    from homehub.hub import Hub
    from homehub.server import make_server
    h = Hub(tmp_path / "main")
    h.load_addons()
    monkeypatch.setattr(sys.modules[type(h.addons["screens"]).__module__], "lan_address", lambda: "192.168.1.10")
    server = make_server(h, "127.0.0.1", 0)
    h.listens, h.url = "0.0.0.0", f"http://127.0.0.1:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
    yield h
    for a in h.active():
        a.stop()
    server.shutdown()
    server.server_close()


def refused(path, body=None, headers=None):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", None if body is None else json.dumps(body).encode(), headers or {"X-Hub": "1"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(r, timeout=5)
    return e.value.code


def test_a_screen_of_another_hub_and_back(phone, main_hub):
    """The camera of the tablet reads the code of the main hub. Nothing of the tablet is lost on the way there and back."""
    from homehub import link
    hub, java, where = phone
    own, role = hub.run["hub"], "/api/addons/thisphone/"
    timers, screens = own.addons["timers"], main_hub.addons["screens"]
    timers.data.set("alarms", [{"id": "a", "time": "06:30", "label": "School", "days": [], "on": True}])
    own.save_addon("youtube", on=True)
    keep = lambda: {n: (where / "hub" / n).read_bytes() for n in os.listdir(where / "hub") if n.endswith(".json") and n != "thisphone_app.json"}
    before, on = keep(), {a.id for a in own.active()}
    urllib.request.urlopen(urllib.request.Request(main_hub.url + "/api/addons/screens/code", b"{}", {"X-Hub": "1"}), timeout=5).close()
    code = link.write_code(main_hub.url, "Our home", screens.code["secret"])
    try:
        assert hub.offer(code) == "/a/thisphone" and "Yes, join" in call("/a/thisphone")
        s = call(role + "role")
        assert s["offer"] == {"name": "Our home", "url": main_hub.url} and s["stops"] == ["06:30 School"] and s["model"] == "Pretend tablet"
        assert not screens.known() and own.only is None, "only a question until the person says yes"
        call(role + "no", {})
        assert "Your hub is ready" in call("/a/thisphone")
        call(role + "offer", {"hub": main_hub.url[7:], "code": " ".join(screens.code["secret"][i:i + 4] for i in range(0, 16, 4)).lower()})       # typed by hand
        call(role + "join", {"name": "Kitchen"})
        until(lambda: call(role + "role")["ok"] and hub.run["server"].server_address[0] == "127.0.0.1")
        assert [a.id for a in own.active()] == ["thisphone"] and timers.run is None, "its alarms rest"
        assert hub.first_page() == main_hub.url + "/frame?name=Kitchen"
        call(role + "go", {})
        assert java.asked[-1] == ("/api/url", {"hub": main_hub.url, "url": "/frame?name=Kitchen"})
        state = lambda: screens.public(screens.known()[0])
        until(lambda: state()["state"].get("battery") == 90)
        assert state()["name"] == "Kitchen" and state()["state"]["page"] == "frame" and state()["state"]["android"] == "15"
        # Only the page to set it up answers, and only here.
        for path in ("/api/home", "/api/settings", "/api/frame", "/api/music", "/api/addons/timers/state", "/a/timers"):
            assert refused(path) == 409, path
        assert "Yes, join" in call("/"), "every page leads to the page of this device"
        assert refused(role + "leave", {}, {"X-Hub": "1", "Origin": main_hub.url}) == 403, "a page of the main hub cannot change it"
        assert refused(role + "role", None, {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors"}) == 403
        assert refused(role + "leave", {}, {"Origin": "null"}) == 403
        # Orders from the main hub.
        r = urllib.request.Request(main_hub.url + "/api/addons/screens/set", json.dumps({"id": screens.known()[0]["id"], "light": 22, "volume": 33, "page": "standby", "find": True, "on": False}).encode(), {"X-Hub": "1"})
        urllib.request.urlopen(r, timeout=5).close()
        until(lambda: java.light == 22 and java.sound == 33 and ("/api/screen/off", {}) in java.asked and ("/app/find", {}) in java.asked)
        assert ("/api/url", {"hub": main_hub.url, "url": "/a/standby?screen=" + screens.known()[0]["id"]}) in java.asked
        assert hub.first_page().startswith(main_hub.url + "/a/standby")
        # And back, without asking the main hub.
        old = hub.run["server"]
        call(role + "leave", {})
        until(lambda: hub.run["server"] is not old and call("/api/home")["cards"])
        assert {a.id for a in own.active()} == on and timers.run and keep() == before
        assert "Your hub is ready" in call("/a/thisphone")
        assert json.loads((where / "screen.json").read_text())["hub"] is None
    finally:
        if hub.run["hub"].device.screen.hub:
            hub.run["hub"].device.screen.leave()
            hub.run["hub"].device.role()
            time.sleep(.6)
        own.save_addon("youtube", on=False)
        timers.data.set("alarms", [])
        java.asked.clear()


def test_the_camera_of_the_tablet(phone, main_hub):
    """Off until somebody switches it on at the tablet and Android agrees. Stop on its screen ends it, and going back forgets it."""
    from homehub import link
    hub, java, where = phone
    role, screens, jpeg = "/api/addons/thisphone/", main_hub.addons["screens"], b"\xff\xd8" + b"room" * 60

    def main(what, body):
        with urllib.request.urlopen(urllib.request.Request(main_hub.url + "/api/addons/screens/" + what, json.dumps(body).encode(), {"X-Hub": "1"}), timeout=5) as r:
            return json.loads(r.read() or b"{}")
    assert refused(role + "eyes", {"on": True}) == 409, "there is no main hub yet"
    main("code", {})
    try:
        hub.offer(link.write_code(main_hub.url, "Our home", screens.code["secret"]))
        old = hub.run["server"]
        call(role + "join", {"name": "Kitchen"})
        until(lambda: hub.run["server"] is not old and call(role + "role")["ok"] and call(role + "role").get("eyes"))
        state = lambda: screens.public(screens.known()[0])["state"]
        id = screens.known()[0]["id"]
        until(lambda: state().get("torch") is False)
        assert state()["eyes"] == [] and call(role + "role")["eyes"]["on"] is False
        with pytest.raises(urllib.error.HTTPError):
            main("watch", {"id": id, "side": "back"})
        assert refused(role + "eyes", {"on": True}, {"X-Hub": "1", "Origin": main_hub.url}) == 403, "a page of the main hub cannot switch it on"
        until(lambda: state().get("cameras") == ["front", "back"] and state().get("moves") is False and state().get("front") is True)
        java.asked.clear()
        main("set", {"id": id, "setup": True})
        until(lambda: any(a == "/api/url" for a, _ in java.asked))
        assert [b for a, b in java.asked if a == "/api/url"] == [{"url": "/a/thisphone"}] and java.side == "" and not java.allowed, "only the page with the switch"
        # Even an order that is really from the main hub opens nothing.
        hub.run["hub"].device.obey({"camera": "back"})
        assert java.side == ""
        call(role + "eyes", {"on": True})
        assert java.asked[-1][0] != "/app/eyes/open" and ("/app/eyes/ask", {}) in java.asked and not call(role + "role")["eyes"]["on"], "Android asks first"
        hub.allowed(False)
        assert call(role + "role")["eyes"]["refused"] and not call(role + "role")["eyes"]["on"]
        java.allowed = True
        hub.allowed(True)
        assert call(role + "role")["eyes"] == {"on": True, "sides": ["front", "back"], "watched": False, "torch": False, "stuck": "", "refused": False}
        until(lambda: state()["eyes"] == ["front", "back"], 4)
        assert hub.picture(jpeg, "back", 90) is False, "nobody looks, so nothing is sent on"
        main("watch", {"id": id, "side": "back"})
        until(lambda: java.side == "back")
        assert ("/app/eyes/open", {"side": "back", "hub": call(role + "role")["hub"]["name"]}) in java.asked
        assert hub.picture(jpeg, "back", 90) is True and screens.live[id]["eye"]["jpeg"] == jpeg
        main("set", {"id": id, "torch": True})
        until(lambda: java.torch)
        java.stuck = "busy"             # another app took the camera: Java says that something is new
        hub.stuck()
        until(lambda: state().get("stuck") == "busy", 4)
        java.stuck = ""
        hub.stop_eyes()                 # Stop on the sign
        assert java.side == "" and hub.picture(jpeg, "back", 90) is False and not call(role + "role")["eyes"]["on"]
        until(lambda: state()["eyes"] == [] and "eye" not in screens.live[id], 4)
        call(role + "eyes", {"on": True})
        old = hub.run["server"]
        call(role + "leave", {})
        until(lambda: screens.one(id).get("left") and id not in screens.live, 4)
        until(lambda: hub.run["server"] is not old and call("/api/home")["cards"])
        assert json.loads((where / "screen.json").read_text()) == {"eyes": False, "hub": None}
        assert not any(b"roomroom" in open(os.path.join(d, f), "rb").read() for base in (where / "hub", main_hub.dir) for d, _, names in os.walk(base) for f in names)
    finally:
        java.allowed, java.side, java.torch = False, "", False
        if hub.run["hub"].device.screen.hub:
            hub.run["hub"].device.screen.leave()
            hub.run["hub"].device.role()
            time.sleep(.6)
        java.asked.clear()


def test_the_dark_screen_wakes_when_somebody_walks_by(phone, browser):
    """Off until somebody switches it on at this device and Android agrees. It is not the camera for the main hub, and it stays after a restart."""
    hub, java, where = phone
    role, d = "/api/addons/thisphone/", hub.run["hub"].device
    p = browser.page("hub phone upright").go(f"http://127.0.0.1:{PORT}/a/thisphone")
    try:
        p.until("!document.querySelector('#moves').hidden && !document.querySelector('#walk').checked")
        assert refused(role + "moves", {"on": True}, {"X-Hub": "1", "Origin": "http://192.168.1.10:8090"}) == 403
        java.asked.clear()
        p.click("#walk")
        until(lambda: ("/app/eyes/ask", {}) in java.asked)
        assert not any(a == "/app/motion" for a, _ in java.asked), "Android asks first"
        hub.allowed(False)
        p.until("!document.querySelector('#refused2').hidden && !document.querySelector('#walk').checked")
        java.allowed = True
        p.click("#walk")
        until(lambda: ("/app/motion", {"on": True}) in java.asked)
        p.until("document.querySelector('#walk').checked && document.querySelector('#refused2').hidden")
        p.no_sideways()
        p.js("document.querySelector('#moves').scrollIntoView({block: 'center'})")
        p.shot("wake the dark screen in the app")
        assert json.loads((where / "screen.json").read_text())["motion"] is True and not d.screen.store.get("eyes"), "nobody else may look because of this"
        assert not any(a == "/app/eyes/open" for a, _ in java.asked)
        # the same question of Android, now for the switch of the main hub: it must not change this one
        java.allowed = False
        assert call(role + "role")["moves"]["on"] is False, "taken back in the settings of Android"
        java.allowed = True
        p.click("#walk")
        until(lambda: java.asked and ("/app/motion", {"on": False}) in java.asked)
        p.go(f"http://127.0.0.1:{PORT}/addon-files/thisphone/thisphone-notices.txt")
        assert p.js("document.body.innerText.includes('Copyright (c) 2025 Rushb') && document.body.innerText.includes('WITHOUT WARRANTY OF ANY KIND')")
    finally:
        p.close()
        java.allowed = False
        d.screen.store.set("motion", False)
        java.asked.clear()


def test_dark_at_set_times_on_the_phone_itself(phone, browser):
    hub, java, where = phone
    here, timers = hub.run["hub"].addons["thisphone"], hub.run["hub"].addons["timers"]
    at = lambda hour, minute=0: here.times(time.mktime((2026, 12, 26, hour, minute, 0, 0, 0, -1)))
    orders = lambda: [a.split("/")[-1] for a, _ in java.asked if a.startswith("/api/screen/") or a == "/app/ring"]
    p = browser.page("hub phone upright").go(f"http://127.0.0.1:{PORT}/a/thisphone")
    try:
        here.run = None                                 # this test says what time it is
        time.sleep(2.2)
        java.asked.clear()
        assert refused("/api/addons/thisphone/set", {"dark": ["23:00", "23:00"]}) == 400
        p.click("#dark label.tick")
        p.until("!document.querySelector('#dark .hours').hidden")
        assert call("/api/addons/thisphone/state")["dark"] == ["23:00", "07:00"]
        p.no_sideways()
        java.asked.clear()
        here.dark = False
        at(22, 59)
        at(23)
        at(23, 1)
        assert orders() == ["off"]
        timers.ring("Medicine", time.time())
        at(23, 2)
        at(23, 3)
        timers.ring(None)
        at(23, 4)
        assert orders() == ["off", "ring"], "an alarm lights it for a while"
        at(7)
        assert orders() == ["off", "ring", "on"]
        at(23)
        p.click("#dark label.tick")
        p.until("document.querySelector('#dark .hours').hidden")
        assert call("/api/addons/thisphone/state")["dark"] is None and orders()[3:] == ["off", "on"], "without times it is lit again"
    finally:
        p.close()
        timers.ring(None)
        hub.run["hub"].device.set("dark", None)
        here.start()
        java.asked.clear()


def test_the_notification_is_asked_for_once(phone, browser):
    hub, java, where = phone
    p = browser.page("hub phone upright").go(f"http://127.0.0.1:{PORT}/a/thisphone")
    try:
        for button, ask in (("#noteyes", True), ("#noteno", False)):
            java.notes = True
            java.asked.clear()
            p.go(f"http://127.0.0.1:{PORT}/a/thisphone")
            p.until("!document.querySelector('#notes').hidden")
            p.no_sideways()
            assert not any(a == "/app/notes" for a, _ in java.asked), "not before somebody presses a button"
            p.click(button)
            until(lambda: ("/app/notes", {"ask": ask}) in java.asked)
            p.until("document.querySelector('#notes').hidden")
            assert call("/api/addons/thisphone/state")["notes"] is False
    finally:
        p.close()
        java.notes = False
        java.asked.clear()


def test_an_old_browser_that_says_nothing_about_the_other_website(phone):
    """Android 8 has browsers without Sec-Fetch-Site. Another website still cannot read or change anything."""
    hub, java, where = phone
    role, evil = "/api/addons/thisphone/", {"Origin": "http://evil.example"}
    assert refused(role + "role", None, evil) == 403 and refused(role + "wifi?show", None, evil) == 403
    for what in ("set", "offer", "join", "leave", "eyes", "moves", "go", "wifi"):
        assert refused(role + what, {}, evil) == 403, what
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)        # what a browser asks before it sends a header of its own
    c.request("OPTIONS", role + "eyes", headers={**evil, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "x-hub"})
    r = c.getresponse()
    r.read()
    assert r.status >= 400 and not r.getheader("Access-Control-Allow-Origin")
    c.request("GET", "/api/home", headers=evil)
    r = c.getresponse()
    r.read()
    assert not r.getheader("Access-Control-Allow-Origin"), "the page of the other website cannot read it"
    c.close()


def test_a_wrong_code_for_the_tablet(phone):
    from homehub import link
    hub, java, where = phone
    for code, says in (("homehub://join?v=1&hub=http%3A%2F%2Fevil.example&name=x#" + link.new_secret(), "not at home"), ("homehub://join?v=1", "not complete"),
                       (link.write_code(f"http://127.0.0.1:{PORT}", "Me", link.new_secret()), "this device itself")):
        hub.offer(code)
        s = call("/api/addons/thisphone/role")
        assert says in s["wrong"] and s["offer"] is None
        call("/api/addons/thisphone/no", {})
    assert "Your hub is ready" in call("/a/thisphone")
