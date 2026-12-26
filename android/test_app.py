"""Tries the app on a connected phone or emulator. usage: test_app.py <app.apk> [folder for pictures] [--real]
It removes the test version of the app first, never the real one, except with --update=<a later version of the real app, signed with the same key>:
this tries the real app, fills it with made-up data of every kind, and then puts the update over it. Use it only on an empty virtual phone.
--real is for a phone somebody uses: no restart, the volume goes back, and the app is stopped at the end and does not start by itself."""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from xml.etree import ElementTree

REAL = "--real" in sys.argv
UPDATE = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--update=")), None)
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
APK, SHOTS = ARGS[0], ARGS[1] if len(ARGS) > 1 else "shots"
APP, MAIN = "io.github.phoenixdatasolutions.homehub" + ("" if UPDATE else ".test"), "io.github.phoenixdatasolutions.homehub.MainActivity"
os.makedirs(SHOTS, exist_ok=True)


def adb(*a, binary=False, check=True):
    r = subprocess.run(["adb", *a], capture_output=True, timeout=180)
    if check and r.returncode:
        raise RuntimeError(f"adb {' '.join(a)}: {r.stderr.decode()}{r.stdout.decode()}")
    return r.stdout if binary else r.stdout.decode(errors="replace").strip()


def ours():
    """Is it the app under test that answers? The real app of somebody may be on the same phone, and as its home screen it starts by itself. It must never get test data."""
    line = next((x.split() for x in adb("shell", "cat /proc/net/tcp").splitlines()[1:] if x.split()[1].endswith(":1F9A") and x.split()[3] == "0A"), None)
    return bool(line) and int(line[7]) == uid


def call(path, body=None):
    if body is not None and not ours():
        raise SystemExit("Another app answers on port 8090, so the test stops here. That app was not changed.")
    r = urllib.request.Request("http://127.0.0.1:18090" + path, None if body is None else json.dumps(body).encode(), {"X-Hub": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=10) as a:
        d = a.read()
        return json.loads(d) if "json" in a.headers.get("Content-Type", "") else d.decode()


def wait(what, seconds, text):
    end = time.time() + seconds
    while True:
        try:
            v = what()
            if v:
                return v
        except (OSError, ValueError, RuntimeError, urllib.error.URLError):
            pass
        assert time.time() < end, f"Not in {seconds} seconds: {text}"
        time.sleep(.5)


def shot(name):
    try:
        picture = adb("exec-out", "screencap", "-p", binary=True)
    except RuntimeError as e:                   # an emulator sometimes drops the connection just here. If it is still there, one more try
        if gone():
            raise
        print(f"         the picture '{name}' needed a second try: {e}", flush=True)
        adb("forward", "tcp:18090", "tcp:8090")
        picture = adb("exec-out", "screencap", "-p", binary=True)
    with open(os.path.join(SHOTS, name + ".png"), "wb") as f:
        f.write(picture)


def step(text):
    print(f"{time.time() - T:6.1f} s  {text}", flush=True)


def listens():
    """Where the hub listens: 0100007F is only this phone, 00000000 is the whole network. 1F9A is port 8090."""
    return [line.split()[1].split(":")[0] for line in adb("shell", "cat /proc/net/tcp").splitlines()[1:] if line.split()[1].endswith(":1F9A") and line.split()[3] == "0A"]


def clear():
    """Close what Android laid over the app and what would catch the next touch: its tip about the whole screen, or the news that another app does not answer."""
    adb("shell", "uiautomator", "dump", "/data/local/tmp/window.xml", check=False)
    try:
        nodes = [n.attrib for n in ElementTree.fromstring(adb("shell", "cat", "/data/local/tmp/window.xml", check=False)).iter("node")]
    except ElementTree.ParseError:
        return
    button = next((n for n in nodes if n["text"] == "Got it" or n["resource-id"] in ("android:id/aerr_wait", "android:id/aerr_close")), None)
    if button:
        words = " / ".join(n["text"] for n in nodes if n["text"])
        assert "Home Hub" not in words or button["text"] == "Got it", f"Android says: {words}"
        print(f"         closed a message of Android: {words}", flush=True)
        l, t, r, b = map(int, re.findall(r"\d+", button["bounds"]))
        adb("shell", "input", "tap", str((l + r) // 2), str((t + b) // 2))
        time.sleep(1)


def healthy():
    """The messages about apps that stop or hang are hidden, so look for our own in the log."""
    log = adb("logcat", "-d", "-s", "AndroidRuntime:E", "HomeHub:E", "ActivityManager:E")
    assert f"Process: {APP}" not in log and f"ANR in {APP}" not in log, log[-3000:]          # Android names the app in every crash
    other = [line for line in log.splitlines() if "FATAL" in line or "Process: " in line]
    if other:
        print("Another program stopped, not Home Hub (uiautomator, which reads the screen for this test, does that):", *other[:4], sep="\n  ", flush=True)


def gone():
    """What adb says about a phone that is no longer there. Empty when it is."""
    for _ in range(10):
        r = subprocess.run(["adb", "get-state"], capture_output=True, timeout=60)
        if r.stdout.strip() == b"device":
            return ""
        time.sleep(3)
    return (r.stderr or r.stdout).decode(errors="replace").strip() or "no answer"


def lost():
    """Is the phone itself gone? The workflow starts one new virtual phone when it finds this file, and only then."""
    away = gone()
    if away:
        print(f"::error::The phone is gone (adb: {away}). That says nothing about the app. When it was a virtual phone, start this job again.", flush=True)
        with open(os.path.join(SHOTS, "phone-is-gone.txt"), "w", encoding="utf-8") as f:
            f.write(away)
    return bool(away)


def awake():
    if call("/api/addons/kiosk/status")["on"]:
        return True
    clear()
    adb("shell", "input", "tap", "200", "300")
    time.sleep(1)
    return call("/api/addons/kiosk/status")["on"]


def version():
    return re.search(r"versionName=(\S+)", adb("shell", f"dumpsys package {APP}"))[1]


def fill():
    """Made-up data of every kind, so that an update has something to lose."""
    hour = (int(adb("shell", "date +%H")) + 12) % 24
    call("/api/settings", {"home": "Test home", "seconds": 21, "look": "gallery", "night": False})
    call("/api/addon", {"id": "clocks", "settings": {"cities": [{"name": "Tokyo", "region": "Japan", "zone": "Asia/Tokyo"}, {"name": "Lima", "region": "Peru", "zone": "America/Lima"}]}})
    call("/api/addon", {"id": "messages", "on": False})
    call("/api/addons/timers/alarm", {"time": f"{hour:02d}:30", "days": [0, 2, 4], "label": "School"})
    call("/api/addons/lists/add", {"list": "shopping", "text": "Milk"})
    call("/api/addons/thisphone/wifi", {"name": "Made-up", "password": "not-a-real-one", "hidden": False})
    call("/api/screens", {"brightness": 70})
    call("/api/addons/kiosk/set", {"brightness": 40})
    assert call("/api/backup", {})["made"], "no backup was made"


def kept():
    """Everything an update must not change."""
    t, s, f = call("/api/addons/thisphone/state"), call("/api/settings"), call("/api/frame")
    alarms = call("/api/addons/timers/state")
    return {**{k: t[k] for k in ("photos", "own", "shared", "start", "boot", "home")}, "names of the photos": sorted(p["id"] for p in f["photos"]), "settings of the hub": f["settings"], "clocks": f["clocks"],
            "add-ons that are on": sorted(a["id"] for a in s["addons"] if a["on"]), "backups": [b["name"] for b in s["backups"]], "alarms": alarms["alarms"], "timers": alarms["timers"],
            "lists": call("/api/addons/lists/all"), "Wi-Fi code": call("/api/addons/thisphone/wifi?show=1")["code"], "light of the screens": f["screens"]["brightness"],
            "brightness": {k: call("/api/addons/kiosk/status")[k] for k in ("brightness", "follow")}}


def same(old, new):
    """Every value is still there and unchanged. A new version may add settings of its own."""
    if isinstance(old, dict) and isinstance(new, dict):
        return all(k in new and same(v, new[k]) for k, v in old.items())
    if isinstance(old, list) and isinstance(new, list):
        return len(old) == len(new) and all(map(same, old, new))
    return old == new


def words():
    """The texts Android shows now, with their places."""
    adb("shell", "uiautomator", "dump", "/data/local/tmp/window.xml", check=False)
    try:
        return [(n.get("text"), n.get("bounds")) for n in ElementTree.fromstring(adb("shell", "cat", "/data/local/tmp/window.xml", check=False)).iter("node") if n.get("text")]
    except ElementTree.ParseError:
        return []


def press(text):
    place = wait(lambda: next((b for t, b in words() if t.casefold() == text.casefold()), None), 20, f"'{text}' is on the screen")
    l, t, r, b = map(int, re.findall(r"\d+", place))
    adb("shell", "input", "tap", str((l + r) // 2), str((t + b) // 2))


def kiosk_settings(look):
    """Each group of the settings that come from FreeKiosk opens from the hub, and Back leaves it."""
    for group, title in (("display", "Screen"), ("security", "Lock"), ("assistant", "Home Assistant"), ("general", "Pages and apps"), ("dashboard", "Tiles"), ("advanced", "More")):
        call("/api/addons/thisphone/set", {"all": group})
        wait(lambda: {"This device", title} <= {t for t, _ in words()}, 30, f"the settings '{title}' open")
        time.sleep(1.5)
        shot(f"8 settings {title}, {look}")
        adb("shell", "input", "keyevent", "KEYCODE_BACK")
        press("Leave without saving")
        time.sleep(3)


def by_itself():
    """The Update button: a new version waits in the File box, the hub hands it to Android, and the person agrees on the screen."""
    with open(UPDATE, "rb") as f:
        r = urllib.request.Request("http://127.0.0.1:18090/api/addons/files/add?name=HomeHub-new.apk", f.read(), {"X-Hub": "1"})
    with urllib.request.urlopen(r, timeout=120):
        pass
    before, when = kept(), lambda: re.search(r"lastUpdateTime=(.*)", adb("shell", "dumpsys", "package", APP))[1].strip()
    old, file = when(), call("/api/update")["files"][0]["id"]
    adb("shell", "appops", "set", APP, "REQUEST_INSTALL_PACKAGES", "deny")
    call("/api/update", {"install": file})
    wait(lambda: "allow Home Hub" in call("/api/update")["problem"], 60, "the hub says that Android has to allow it once")
    time.sleep(3)
    shot("9 Android asks to allow it")
    adb("shell", "appops", "set", APP, "REQUEST_INSTALL_PACKAGES", "allow")
    adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
    time.sleep(3)
    call("/api/update", {"install": file})
    wait(lambda: any(t.casefold() == "update" for t, _ in words()), 60, "Android asks whether to update")
    shot("9 Android asks to update")
    assert when() == old, "nothing happens before the person agrees"
    press("Update")
    wait(lambda: when() != old, 90, "Android has put the new version over the old one")
    time.sleep(12)
    shot("9 after the update by itself")
    step("it opened again by itself" if any(APP in x for x in adb("shell", "dumpsys", "activity", "activities").splitlines() if "ResumedActivity" in x) else "Android did not let it open again by itself")
    adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
    wait(lambda: call("/api/addons/thisphone/state")["photos"] == 3, 90, "the photos are still there after the update by itself")
    wait(lambda: call("/api/addons/kiosk/status").get("brightness") is not None, 60, "the screen answers the hub after the update by itself")
    wait(lambda: all(call("/api/addons/kiosk/status")[k] == v for k, v in before["brightness"].items()), 30, "the brightness is the same after the update by itself")      # the screen says 50 until it has read its settings
    time.sleep(6)
    shot("9 opened after the update by itself")
    after = kept()
    before.pop("timers")                    # the one from the start may be over by now, and the first update has checked it
    lost_data = {k: (v, after[k]) for k, v in before.items() if (not set(v) <= set(after[k]) if k in ("add-ons that are on", "backups") else not same(v, after[k]))}
    assert not lost_data, f"The update by itself changed this: {lost_data}"
    call("/api/addons/files/remove", {"id": file})
    step("the Update button puts a new version over this one, and everything stays")


def tidy():
    """Leave a real phone as it was."""
    for path, body in (("/api/addons/kiosk/set", {"volume": loud}), ("/api/addons/thisphone/set", {"shared": False, "boot": False})):
        try:
            if loud is not None:
                call(path, body)
        except (OSError, SystemExit) as e:
            print("Not put back:", path, e)
    time.sleep(1)
    adb("shell", "am", "force-stop", APP, check=False)
    adb("forward", "--remove", "tcp:18090", check=False)


loud = uid = None
T, sdk = time.time(), int(adb("shell", "getprop ro.build.version.sdk"))
try:
    step(f"Android API {sdk}, {adb('shell', 'getprop ro.product.cpu.abi')}")
    adb("uninstall", APP, check=False)
    adb("install", "-r", APK)
    uid = int(re.search(r"(?:userId|appId)=(\d+)", adb("shell", f"dumpsys package {APP}"))[1])
    adb("logcat", "-c", check=False)
    adb("shell", "input", "keyevent", "KEYCODE_WAKEUP", check=False)
    if not REAL:
        adb("shell", "settings put secure immersive_mode_confirmations confirmed")        # the tip of Android about the whole screen catches the first tap
        adb("shell", "settings put global hide_error_dialogs 1")                          # "Pixel Launcher isn't responding" does, too. Android before 9 does not know this, see clear()
    if not REAL:
        shot("0 before the app")                # so that a phone that cannot even take a picture of itself is not mistaken for a fault of the app
        step("the phone takes pictures")
    adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
    adb("forward", "tcp:18090", "tcp:8090")
    started = time.time()
    home = wait(lambda: ours() and call("/api/home"), 90, "the hub of this app answers, and not another one on port 8090")
    step(f"the hub answers {time.time() - started:.1f} s after the start")
    wait(lambda: call("/api/addons/thisphone/state")["photos"] >= 20, 20, "the included photos show")
    ids = {c["id"] for c in home["cards"]}
    assert {"kiosk", "thisphone", "timers"} <= ids, ids
    assert not call("/api/settings")["broken"], call("/api/settings")["broken"]
    assert "0100007F" in listens() and "00000000" not in listens(), "at first only the phone itself may open the hub"
    time.sleep(6)
    shot("1 welcome")

    status = call("/api/addons/kiosk/status")
    step(f"this phone: {status}")
    loud = status["volume"]
    assert status["name"] == "This phone" and status["brightness"] is not None
    call("/api/addons/kiosk/set", {"brightness": 40, "volume": 60})
    status = call("/api/addons/kiosk/status")
    assert status["brightness"] == 40 and abs(status["volume"] - 60) <= 7 and not status["follow"], status
    step("brightness and volume work")

    from PIL import Image
    import io
    for i, colour in enumerate(((190, 90, 50), (50, 110, 150), (70, 130, 80))):
        im, out = Image.linear_gradient("L").resize((1600, 1000)), io.BytesIO()
        Image.merge("RGB", [im.point(lambda v, c=c: int(c * (.4 + .6 * v / 255))) for c in colour]).save(out, "JPEG")
        assert ours(), "another app answers"
        r = urllib.request.Request("http://127.0.0.1:18090/api/addons/photos/add", out.getvalue(), {"X-Hub": "1", "Content-Type": "image/jpeg"})
        urllib.request.urlopen(r, timeout=30).read()
    wait(lambda: call("/api/addons/thisphone/state")["photos"] == 3, 30, "three photos on the frame")
    call("/api/addons/thisphone/go", {"page": "frame"})
    modern = sdk >= 34                      # the browser inside an old emulator cannot be updated, on a real phone it can
    if modern:
        wait(lambda: any(s["kind"] == "frame" for s in call("/api/music")["screens"]), 40, "the photo frame is open")
    time.sleep(8)
    shot("2 photo frame")
    call("/api/addons/thisphone/go", {"page": "standby"})
    time.sleep(6)
    shot("3 standby")
    call("/api/addons/thisphone/go", {"page": "home"})
    time.sleep(6)
    shot("4 home page")
    step("photos, photo frame, StandBy and home page")

    if not REAL:
        clear()
    call("/api/addons/kiosk/set", {"on": False})
    time.sleep(1.5)
    shot("5 screen off")
    adb("shell", "input", "tap", "200", "300")
    time.sleep(1)
    wait(awake, 25, "a touch wakes the screen")
    step("the screen goes black, and a touch wakes it")

    call("/api/addons/thisphone/set", {"shared": True})
    wait(lambda: "00000000" in listens(), 15, "other devices are let in")
    s = wait(lambda: call("/api/addons/thisphone/state"), 10, "the hub answers again")
    assert s["shared"] and (not s["online"] or "<svg" in s["code"]), s
    call("/api/addons/thisphone/set", {"start": "frame"})
    step(f"sharing works: {s['url']}")

    call("/api/addons/timers/timer", {"seconds": 600, "label": "Tea"})
    adb("shell", *(["am", "start", "-a", "android.settings.SETTINGS"] if REAL else ["input", "keyevent", "KEYCODE_HOME"]))     # on a real phone the home screen may be the real hub
    time.sleep(25)
    assert [t["label"] for t in call("/api/addons/timers/state")["timers"]] == ["Tea"]
    step("it keeps running behind other apps")

    healthy()
    if UPDATE:
        fill()
        time.sleep(3)
        before, old = kept(), version()
        adb("install", "-r", UPDATE)
        assert version() != old, old
        adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
        wait(lambda: call("/api/addons/thisphone/state")["photos"] == 3, 90, "the photos are still there after the update")
        wait(lambda: call("/api/addons/kiosk/status").get("brightness") is not None, 60, "the screen answers the hub")
        time.sleep(8)
        shot("7 after the update")
        after = kept()
        lost_data = {k: (v, after[k]) for k, v in before.items() if (not set(v) <= set(after[k]) if k in ("add-ons that are on", "backups") else not same(v, after[k]))}
        assert not lost_data, f"The update changed this: {lost_data}"
        step(f"the update from {old} to {version()} keeps everything: {', '.join(before)}")
        call("/api/addons/kiosk/set", {"on": False})
        time.sleep(3)
        assert not call("/api/addons/kiosk/status")["on"]
        adb("shell", "input", "tap", "200", "300")
        wait(awake, 25, "a touch wakes the screen after the update")
        for look in ("light", "dark"):
            call("/api/settings", {"theme": look})
            for page in ("home", "standby"):
                call("/api/addons/thisphone/go", {"page": page})
                time.sleep(6)
                shot(f"7 {page}, {look}")
            kiosk_settings(look)
        step("all six groups of settings open in light and dark, and Back leaves them")
        healthy()
        by_itself()
        healthy()

    if REAL:
        adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
        time.sleep(8)
        shot("6 opened again")
        print("Everything works, without the restart", flush=True)
        sys.exit()
    adb("reboot")
    adb("wait-for-device")
    wait(lambda: adb("shell", "getprop sys.boot_completed") == "1", 150, "the phone has started again")
    adb("shell", "input", "keyevent", "82", check=False)
    wait(lambda: adb("forward", "tcp:18090", "tcp:8090") is not None and call("/api/home"), 120, "the hub starts by itself after a restart")
    s = call("/api/addons/thisphone/state")
    assert s["photos"] == 3 and s["shared"] and s["start"] == "frame", s
    step("after a restart the hub runs again, with its photos and settings")
    adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
    time.sleep(15)
    shot("6 after a restart")
    healthy()
    print("Everything works", flush=True)
except Exception:
    if lost():
        raise
    try:
        shot("problem")
        print(adb("logcat", "-d", "-t", "400", "python.stdout:V", "python.stderr:V", "AndroidRuntime:E", "HomeHub:V", "chromium:W", "*:S")[-9000:])
    except Exception as e:
        print("No log:", e)
        lost()              # a phone that freezes still answers adb at first, and is gone a moment later
    raise
finally:
    if REAL:
        tidy()
