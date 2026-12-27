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
from fake_phone import PICTURE, FakePhone  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with socket.socket() as s:          # a free port, so that several test runs can go at the same time
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]


class Android:
    """Answers like Device.java. FreeKiosk, which is in the same app, answers for light, sound, screen and camera."""
    def __init__(self):
        self.asked, self.kiosk, self.sees = [], FakePhone(), True

    def canHeic(self):
        return False

    def port(self):
        return self.kiosk.port

    def key(self):
        return "secret"

    def ask(self, path, body):
        self.asked.append((path, json.loads(body)))
        return json.dumps({"saver": True, "home": False, "sees": self.sees}) if path == "/app/state" else "{}"


@pytest.fixture(scope="module")
def phone(tmp_path_factory):
    where, before = tmp_path_factory.mktemp("android"), {k: v for k, v in sys.modules.items() if k.split(".")[0] == "homehub"}
    code = where / "code"
    shutil.copytree(os.path.join(ROOT, "homehub"), code / "homehub", ignore=shutil.ignore_patterns("__pycache__", "tests.*", "printer.*"))
    for f in ("thisphone.py", "thisphone.html"):
        shutil.copy(os.path.join(ROOT, "android", "hub", f), code / "homehub" / "addons" / f)
    for k in before:
        del sys.modules[k]
    path = list(sys.path)
    sys.path.insert(0, os.path.join(ROOT, "android", "android", "app", "src", "main", "python"))
    import phonehub
    java = Android()
    try:
        phonehub.start(java, str(code), str(where), PORT)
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
    k = java.kiosk
    s = call("/api/addons/kiosk/status")
    assert s["name"] == "This phone" and s["battery"] == 64 and s["on"]
    call("/api/addons/kiosk/set", {"brightness": 35, "volume": 20})
    assert (k.state["screen"]["brightness"], k.state["audio"]["volume"], k.state["autoBrightness"]["enabled"]) == (35, 20, False)
    call("/api/addons/kiosk/set", {"on": False})
    assert k.state["screen"]["screensaverActive"] and not call("/api/addons/kiosk/status")["on"], "dark, and a touch ends it"
    call("/api/addons/kiosk/frame", {"page": "standby"})
    assert k.asked[-1] == ("/api/url", {"url": f"http://127.0.0.1:{PORT}/a/standby?screen=phone"}) and call("/api/addons/kiosk/status")["on"]
    call("/api/addons/kiosk/say", {"text": "Hello"})
    assert k.asked[-1] == ("/api/tts", {"text": "Hello"})
    for what, path in (("saver", "/api/screensaver/on"), ("beep", "/api/audio/beep"), ("wake", "/api/wake")):
        call("/api/addons/kiosk/do", {"what": what})
        assert k.asked[-1][0] == path
    call("/api/addons/thisphone/set", {"all": "assistant"})
    assert k.asked[-1][0] == "/api/open-settings" and java.asked[-1] == ("/app/settings", {"group": "assistant"})
    before = len(k.asked)
    call("/api/addons/thisphone/set", {"all": "../x"})
    assert len(k.asked) == before
    k.down = True
    with pytest.raises(urllib.error.HTTPError) as e:
        call("/api/addons/kiosk/say", {"text": "Hello"})
    assert "Open it there first" in e.value.read().decode()
    k.down = False
    assert "address" not in [x["key"] for a in call("/api/settings")["addons"] if a["id"] == "kiosk" for x in a["settings"]]


def test_update_from_github_and_from_the_file_box(phone, browser, monkeypatch, tmp_path):
    """The hub fetches the published file, checks it and hands it to Android. Another device can bring a file, but only this one installs it."""
    import hashlib
    hub, java, where = phone
    update, app, got = sys.modules["homehub.update"], b"PK pretend app" * 9999, []
    name, base = "HomeHub-android.apk", tmp_path.as_uri() + "/"
    (tmp_path / name).write_bytes(app)
    sums = {"right": f"{hashlib.sha256(app).hexdigest()}  {name}\n", "wrong": f"{'0' * 64}  {name}\n"}
    monkeypatch.setattr(update, "FILES", base)
    monkeypatch.setattr(update, "fetch_json", lambda url: {"tag_name": "v99.1.0", "assets": [{"name": n, "browser_download_url": base + n} for n in (name, "SHA256SUMS.txt")]})
    old = java.ask

    def ask(path, body):
        if path != "/app/install":
            return old(path, body)
        with open(json.loads(body)["path"], "rb") as f:
            got.append(f.read())
        return json.dumps({"error": says} if says else {})
    monkeypatch.setattr(java, "ask", ask)
    idle = lambda: not call("/api/update")["busy"]
    says = ""
    s = call("/api/update", {})
    assert s["here"] and s["found"] == {"version": "99.1.0", "newer": True}
    monkeypatch.setattr(update, "fetch", lambda url: sums["wrong"].encode())
    call("/api/update", {"install": ""})
    until(idle)
    assert not got and "completely" in call("/api/update")["problem"], "a file that is not the published one never reaches Android"
    monkeypatch.setattr(update, "fetch", lambda url: sums["right"].encode())
    call("/api/update", {"install": ""})
    until(idle)
    assert got == [app] and not call("/api/update")["problem"]
    assert not os.path.exists(os.path.join(update.tempfile.gettempdir(), "HomeHub-update.apk")), "nothing stays behind"

    r = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/addons/files/add?name=HomeHub-next.apk", b"PK another", {"X-Hub": "1"})
    urllib.request.urlopen(r, timeout=5).close()
    says = "Android asks once: allow Home Hub to install apps, go back and tap the button again"
    p = browser.page("hub phone").go(f"http://127.0.0.1:{PORT}/settings")
    try:
        p.until("document.querySelector('#files button')")
        p.js("document.querySelector('#update').scrollIntoView()")
        p.js("document.querySelector('#files button').click()")
        p.until("document.querySelector('#how').textContent.startsWith('Android asks once')")
        assert got[1:] == [b"PK another"]
        says = ""
        p.js("document.querySelector('#files button').click()")
        p.until("document.querySelector('#how').textContent.startsWith('Android asks on this screen')")
        until(lambda: len(got) == 3)
        p.js("new Promise(r => setTimeout(r, 1300))")
        assert p.js("document.querySelector('#how').textContent.startsWith('Android asks on this screen')"), "it stays there while Android waits for the answer"
        p.click("Look for an update")
        p.until("document.querySelector('#how').textContent === 'Home Hub 99.1.0 is out.'")
        p.no_sideways()
        p.shot("update on the phone")
        assert not p.errors
    finally:
        p.close()
    x = call("/api/update")["files"][0]
    away = hub.run["hub"].update.state(False)
    assert not away["here"] and away["files"] == [], "another device cannot install it"
    call("/api/addons/files/remove", {"id": x["id"]})
    assert call("/api/update")["files"] == []


def test_the_camera_is_off_until_it_is_switched_on_at_the_phone(phone):
    hub, java, where = phone
    look = f"http://127.0.0.1:{PORT}/api/addons/kiosk/camera?side=back"
    for on in (False, True, False):
        if on or java.asked[-1:] != []:
            call("/api/addons/thisphone/set", {"camera": on})
            assert java.asked[-1] == ("/app/camera", {"on": on})
        e = call("/api/addons/kiosk/extras")
        assert (e["own"], e["camera"], e["here"]) == (True, on, True) and call("/api/addons/thisphone/state")["camera"] is on
        if on:
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(look, timeout=5)
            assert e.value.code == 403, "a picture on another web site has no ticket"
            ticket = "&ticket=" + call("/api/addons/kiosk/look", {})["ticket"]
            with urllib.request.urlopen(look + ticket, timeout=5) as r:
                assert r.read(8) == PICTURE[:8]
            with pytest.raises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(look + ticket, timeout=5)
            assert e.value.code == 403, "one look for each ticket"
            hub.camera_off()                            # Stop, on the sign
        with pytest.raises(urllib.error.HTTPError) as e:
            call("/api/addons/kiosk/look", {})
        assert e.value.code == 403


@pytest.mark.skipif(not find_browser(), reason="needs Chrome or Edge")
def test_the_camera_is_on_the_home_page(phone, browser):
    """One tap for each camera, and one tap from one to the other."""
    hub, java, where = phone
    p = browser.page("hub phone upright").go(f"http://127.0.0.1:{PORT}/")
    shows = "document.querySelector('#c-camera img.on')?.src.includes('side=%s') && document.querySelectorAll('#c-camera img').length === 1"
    try:
        p.until("!document.querySelector('#c-camera').hidden && document.querySelector('#c-camera').textContent.includes('Switch the camera on')")
        p.click("Switch the camera on")
        p.until("document.querySelector('#c-camera').textContent.includes('Back camera')")
        assert java.asked[-1] == ("/app/camera", {"on": True})
        p.click("Front camera")
        p.until(shows % "front")
        p.click("Switch to the back camera")
        p.until(shows % "back")
        p.click("Switch to the front camera")
        p.until(shows % "front")
        assert call("/api/addons/kiosk/extras")["side"] == "front"
        p.no_sideways()
        p.click("Stop")
        p.until("document.querySelectorAll('#c-camera img').length === 0")
        p.click("Switch off")
        p.until("document.querySelector('#c-camera').textContent.includes('The camera is off')")
    finally:
        errors = list(p.errors)
        p.close()
        call("/api/addons/thisphone/set", {"camera": False})
    assert not errors


def test_a_photo_for_home_assistant_shows_a_sign():
    """The app itself runs only on a phone, so this reads its code: one way to the camera for photos, and the sign comes before the camera opens."""
    root = os.path.join(ROOT, "android", "android", "app", "src", "main", "java", "com", "freekiosk")
    code = {}
    for folder, _, names in os.walk(root):
        for n in names:
            if n.endswith(".kt"):
                with open(os.path.join(folder, n), encoding="utf-8") as f:
                    code[n] = f.read()
    assert sorted(n for n, t in code.items() if ".openCamera(" in t) == ["Camera2MjpegSource.kt", "CameraPhotoModule.kt"]
    body = code["CameraPhotoModule.kt"].split("fun capturePhoto(", 1)[1]
    assert "stays: Boolean = false" in body.split("{")[0] and 0 < body.index("if (!stays) io.github.phoenixdatasolutions.homehub.Device.photoSign()") < body.index(".openCamera(")
    asks = [line for t in code.values() for line in t.splitlines() if ".capturePhoto(" in line]
    assert len(asks) == 3 and sum("stays = true" in line for line in asks) == 1, "only motion detection, whose pictures stay on the device"


@pytest.fixture
def main(phone, tmp_path):
    """Another hub at home, the main one."""
    from homehub.hub import Hub
    from homehub.server import make_server
    keep = {k: v for k, v in sys.modules.items() if k.startswith("homehub.addons")}
    h = Hub(tmp_path / "main")
    h.config.set("settings", {"home": "Our home"})
    h.load_addons()
    sys.modules.update(keep)
    s = make_server(h, "127.0.0.1", 0)
    h.listens, h.url = "0.0.0.0", f"http://127.0.0.1:{s.server_address[1]}"
    threading.Thread(target=s.serve_forever, args=(.05,), daemon=True).start()

    def letters():
        from homehub import link
        screens = h.addons["screens"]
        secret = link.new_secret()
        screens.code = {"id": link.name_of(secret), "secret": secret, "until": time.monotonic() + 60}
        return secret
    h.letters, h.address = letters, h.url[7:]
    h.ask = lambda path, body=None: json.loads(urllib.request.urlopen(urllib.request.Request(h.url + path, None if body is None else json.dumps(body).encode(), {"X-Hub": "1"}), timeout=5).read())
    yield h
    role = phone[0].run["hub"].device.role
    role.screen.offer = None
    if role.main:
        phone[1].asked.clear()
        role.leave()
        until(lambda: ("/app/role", {}) in phone[1].asked)              # its server has started again
    for a in h.active():
        a.stop()
    s.shutdown()
    s.leave()
    s.server_close()


def link_it(phone, main):
    hub, java, where = phone
    java.asked.clear()
    call("/api/addons/thisphone/link", {"address": main.address, "letters": main.letters()})
    call("/api/addons/thisphone/link", {"join": True})
    until(lambda: hub.run["hub"].device.role.screen.ok and ("/app/role", {}) in java.asked)


def test_the_phone_becomes_a_screen_and_its_own_hub_again(phone, main):
    hub, java, where = phone
    own, role, api = hub.run["hub"], hub.run["hub"].device.role, "/api/addons/thisphone/"
    call("/api/addons/timers/alarm", {"time": "03:33", "days": [], "label": "Far away"})
    call("/api/addons/timers/timer", {"seconds": 5000, "label": "Bread"})
    before = {a.id for a in own.active()}
    try:
        assert hub.main_hub() == "" and call(api + "state")["main"] is None, "nobody becomes a screen by an update"
        java.asked.clear()
        call(api + "link", {"scan": True})
        assert ("/app/scan", {}) in java.asked
        hub.scanned("https://example.com/")
        assert "not the code of a hub" in call(api + "state")["wrong"] and not call(api + "state")["offer"]
        call(api + "link", {"address": main.address, "letters": main.letters().lower()})
        s = call(api + "state")
        assert s["offer"]["name"] == main.address
        assert s["offer"]["rests"] == "1 alarm and 1 timer" and s["wrong"] == "" and s["main"] is None, "it says what will not ring, and nothing has happened yet"
        call(api + "link", {"join": False})
        assert call(api + "state")["offer"] is None

        class Other:                    # somebody else in the Wi-Fi
            client = "192.168.1.55"
        with pytest.raises(Exception) as e:
            own.addons["thisphone"].link(Other())
        assert e.value.code == 403

        link_it(phone, main)
        until(lambda: call(api + "state")["main"]["ok"])
        assert hub.first_page() == main.url + "/frame?name=phone" and hub.main_hub() == main.url and hub.trouble() == ""
        assert {a.id for a in own.active()} == {"thisphone"} and hub.run["server"].server_address[0] == "127.0.0.1"
        assert "This device" in call("/") and "This device" in call("/frame"), "the pages of its own hub lead to the page of this device"
        for path in ("/api/home", "/api/settings", "/api/addons/photos/mine"):
            with pytest.raises(urllib.error.HTTPError) as e:
                call(path)
            assert e.value.code == 409
        with open(where / "screen.json", encoding="utf-8") as f:
            key = json.load(f)["hub"]["key"]
        own.backups.make()
        with open(own.backups.path(own.backups.list()[0]["name"]) if hasattr(own.backups, "path") else next((where / "hub").rglob("*.zip")), "rb") as f:
            z = zipfile.ZipFile(io.BytesIO(f.read()))
        assert len(key) == 64 and not any(key.encode() in z.read(n) for n in z.namelist()), "the key is in no backup"
        assert not any(key.encode() in p.read_bytes() for p in (where / "hub").rglob("*.json"))

        # the main hub sees it and can control it, with FreeKiosk's functions
        until(lambda: main.ask("/api/addons/screens/list")["screens"][0]["state"].get("battery") == 64)
        id, k = main.ask("/api/addons/screens/list")["screens"][0]["id"], java.kiosk
        do = lambda **o: main.ask("/api/addons/screens/set", {"id": id, **o})
        do(light=22, volume=11, say="Dinner is ready")
        until(lambda: ("/api/tts", {"text": "Dinner is ready"}) in k.asked)
        assert k.state["screen"]["brightness"] == 22 and k.state["audio"]["volume"] == 11
        do(page="standby")
        until(lambda: ("/api/url", {"url": main.url + "/a/standby"}) in k.asked)
        assert ("/app/page", {}) in java.asked and hub.first_page() == main.url + "/a/standby"
        until(lambda: main.ask("/api/addons/screens/list")["screens"][0]["state"].get("page") == "standby")
        do(setup=True)
        until(lambda: k.asked[-1] == ("/api/url", {"url": f"http://127.0.0.1:{PORT}/a/thisphone"}))
        call(api + "go", {"page": "frame"})
        assert k.asked[-1] == ("/api/url", {"url": main.url + "/frame?name=phone"})
        k.down = True                   # the app is not open on the screen: it stays connected
        do(volume=50)
        time.sleep(.5)
        assert role.screen.ok
        k.down = False

        java.asked.clear()
        call(api + "link", {"leave": True})
        until(lambda: ("/app/role", {}) in java.asked)
        assert hub.main_hub() == "" and hub.first_page() == "/a/thisphone" and {a.id for a in own.active()} == before
        t = call("/api/addons/timers/state")
        assert [a["label"] for a in t["alarms"]] == ["Far away"] and [x["label"] for x in t["timers"]] == ["Bread"], "they are back"
        until(lambda: main.ask("/api/addons/screens/list")["screens"][0]["left"])
    finally:
        java.kiosk.down = False
        t = own.addons["timers"]
        for x in [*t.alarms(), *t.timers]:
            t.drop(x["id"])


def test_the_phone_says_when_the_main_hub_is_gone(phone, main, monkeypatch):
    hub, java, where = phone
    import homehub.screen
    monkeypatch.setattr(homehub.screen, "PAUSE", .2)
    link_it(phone, main)
    role = hub.run["hub"].device.role
    role.screen.near = lambda: []
    java.asked.clear()
    main.ask("/api/addons/screens/remove", {"id": role.main["screen"]})
    until(lambda: hub.trouble() == "Our home has removed this device")
    until(lambda: ("/app/main", {"text": "Our home has removed this device"}) in java.asked)
    assert role.main, "anybody could say that, so the person decides"


def test_a_shared_hub_closes_while_it_is_a_screen(phone, main):
    """Other devices used the hub of this phone. While it is a screen of another one, nobody reaches it, and afterwards they can again."""
    hub, java, where = phone
    at = lambda: hub.run["server"].server_address[0]
    call("/api/addons/thisphone/set", {"shared": True})
    until(lambda: at() == "0.0.0.0")
    try:
        java.asked.clear()
        link_it(phone, main)
        assert at() == "127.0.0.1"
        java.asked.clear()
        call("/api/addons/thisphone/link", {"leave": True})
        until(lambda: ("/app/role", {}) in java.asked)
        assert at() == "0.0.0.0"
    finally:
        call("/api/addons/thisphone/set", {"shared": False})
        until(lambda: at() == "127.0.0.1")
        until(lambda: call("/api/settings")["address"] == "")


def test_after_a_restart_it_is_still_a_screen(phone, main):
    hub, java, where = phone
    link_it(phone, main)
    own = hub.run["hub"]
    own.device.role.screen.stop()
    from homehub.hub import Store
    again = hub.Role(own, Store(str(where / "screen.json")))
    assert again.main["url"] == main.url and again.url() == main.url + "/frame?name=phone"


def test_freekiosk_never_listens_without_a_key():
    """The app itself runs only on a phone, so this reads its code."""
    root = os.path.join(ROOT, "android", "android", "app", "src", "main", "java")
    with open(os.path.join(root, "com", "freekiosk", "api", "HttpServerModule.kt"), encoding="utf-8") as f:
        code = f.read()
    assert code.count("KioskHttpServer(") == 1 and "val key = io.github.phoenixdatasolutions.homehub.Device.key(" in code and "apiKey = key," in code


@pytest.mark.skipif(not find_browser(), reason="needs Chrome or Edge")
@pytest.mark.parametrize("size", ["hub phone upright", "small phone", "hub phone"])
def test_joining_on_the_page_of_the_phone(phone, main, browser, size):
    hub, java, where = phone
    java.asked.clear()
    p = browser.page(size).go(f"http://127.0.0.1:{PORT}/a/thisphone")
    try:
        p.until("!document.querySelector('#role').hidden && document.querySelector('nav')")
        p.click("Type it")
        p.fill("#typed input[name=address]", main.address)
        p.fill("#typed input[name=letters]", main.letters())
        p.no_sideways()
        p.click("Go on")
        p.until("document.querySelector('#which').textContent.includes('127.0.0.1:') && !document.querySelector('#offer').hidden")
        p.no_sideways()
        p.js("document.querySelector('#role').scrollIntoView()")
        p.shot(f"joining a main hub on the {size}")
        java.asked.clear()
        p.click("Yes, join")
        until(lambda: ("/app/role", {}) in java.asked)
        p.until("document.body.classList.contains('linked') && document.querySelector('#how').textContent.startsWith('Screen of')", 15)
        assert not p.js("[...document.querySelectorAll('main>.card')].some(c => c.offsetParent && !['role', 'device'].includes(c.id))"), "only what still works"
        p.go(f"http://127.0.0.1:{PORT}/a/thisphone").until("!document.querySelector('#joined').hidden")
        assert not p.js("!!document.querySelector('nav')"), "the pages of its own hub rest"
        p.no_sideways()
        p.shot(f"a screen of another hub on the {size}")
    finally:
        errors = [e for e in p.errors if "409" not in e]
        p.close()
    assert not errors


@pytest.mark.skipif(not find_browser(), reason="needs Chrome or Edge")
@pytest.mark.parametrize("size", ["hub phone upright", "small phone", "computer"])
def test_the_page_of_the_main_hub(phone, main, browser, size):
    pytest.importorskip("segno")
    hub, java, where = phone
    p = browser.page(size).go(main.url + "/a/screens")
    try:
        p.until("!document.querySelector('#none').hidden && document.querySelector('#new').offsetParent")
        p.click("#new")
        p.until("document.querySelector('#code svg path') && document.querySelector('#letters').textContent.length >= 16")
        p.no_sideways()
        p.shot(f"the code for a screen on the {size}")
        call("/api/addons/thisphone/link", {"address": main.address, "letters": p.js("document.querySelector('#letters').textContent")})
        java.asked.clear()
        call("/api/addons/thisphone/link", {"join": True})
        until(lambda: ("/app/role", {}) in java.asked)                  # both changes of the role tell the app, a moment later
        p.until("document.querySelector('#code').hidden && document.querySelector('[data-screen] .who p')?.textContent.includes('Battery 64%')")
        p.no_sideways()
        p.js("document.querySelector('[data-screen]').scrollIntoView()")
        p.shot(f"a screen on the page of the main hub on the {size}")
        p.click("[data-screen] [data-page=standby]")
        until(lambda: ("/api/url", {"url": main.url + "/a/standby"}) in java.kiosk.asked)
        p.until("document.querySelector('[data-screen] [data-page=standby]').getAttribute('aria-pressed') === 'true'", 15)
        java.asked.clear()
        call("/api/addons/thisphone/link", {"leave": True})
        until(lambda: ("/app/role", {}) in java.asked)
        p.until("document.querySelector('[data-screen] .who p').textContent.startsWith('It left')")
        p.no_sideways()
    finally:
        errors = list(p.errors)
        p.close()
    assert not errors


@pytest.mark.skipif(not find_browser(), reason="needs Chrome or Edge")
@pytest.mark.parametrize("path", ["/settings", "/a/thisphone"])
def test_every_group_of_settings_of_the_device_opens(phone, browser, path):
    hub, java, where = phone
    p = browser.page("hub phone upright").go(f"http://127.0.0.1:{PORT}{path}")
    try:
        p.until("document.querySelectorAll('#device .go').length === 6")
        p.no_sideways()
        p.js("document.querySelector('#device').scrollIntoView()")
        p.shot(f"settings of this device on {path.strip('/').replace('/', ' ')}")
        for i, group in enumerate(("display", "security", "assistant", "general", "dashboard", "advanced")):
            p.js(f"document.querySelectorAll('#device .go')[{i}].click()")
            until(lambda: java.asked[-1] == ("/app/settings", {"group": group}))
    finally:
        errors = list(p.errors)
        p.close()
    assert not errors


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
