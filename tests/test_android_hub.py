"""The Python side of the Android app, with a pretend phone in place of Android."""
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Android:
    """Answers like Device.java."""
    def __init__(self):
        self.asked, self.light, self.sound, self.follow, self.on = [], 80, 50, True, True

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
        elif path == "/app/state":
            return '{"saver": true, "home": false}'
        elif path == "/api/tts":
            return '{"error": "This phone has no voice installed"}'
        return "{}"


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
    sys.path.insert(0, os.path.join(ROOT, "android", "app", "src", "main", "python"))
    import phonehub
    phonehub.PORT = phonehub.Device.port = 18093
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
    r = urllib.request.Request(f"http://{host}:18093{path}", None if body is None else json.dumps(body).encode(), {"X-Hub": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=5) as a:
        d = a.read()
        return json.loads(d) if "json" in a.headers.get("Content-Type", "") else d.decode()


def test_the_app_starts_on_its_welcome_page(phone):
    hub, java, where = phone
    assert hub.first_page() == "/a/thisphone" and "Your hub is ready" in call("/a/thisphone")
    ids = [c["id"] for c in call("/api/home")["cards"]]
    assert "kiosk" in ids and "thisphone" in ids and "printer" not in ids
    assert call("/api/addons/thisphone/state")["shared"] is False
    call("/api/addons/thisphone/set", {"start": "standby", "boot": False})
    assert hub.first_page().startswith("/a/standby") and hub.wants_boot(str(where)) is False
    call("/api/addons/thisphone/set", {"start": "welcome", "boot": True})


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
    assert hub.run["server"].server_address[0] == "127.0.0.1"
    call("/api/addons/thisphone/set", {"shared": True})
    end = time.time() + 5
    while hub.run["server"].server_address[0] != "0.0.0.0":
        assert time.time() < end
        time.sleep(.05)
    time.sleep(.2)
    s = call("/api/addons/thisphone/state")
    assert s["shared"] and s["url"].endswith(":18093")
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
