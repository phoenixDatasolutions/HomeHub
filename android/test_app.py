"""Tries the app on a connected phone or emulator. usage: test_app.py <app.apk> [folder for pictures] [--real]
It removes the test version of the app first, never the real one, except with --update=<a later version of the real app, signed with the same key>:
this tries the real app and then the update, so use it only on an empty virtual phone.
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
PORT = 8090 if UPDATE else 8091           # the test version runs next to the real one
os.makedirs(SHOTS, exist_ok=True)


def adb(*a, binary=False, check=True):
    r = subprocess.run(["adb", *a], capture_output=True, timeout=180)
    if check and r.returncode:
        raise RuntimeError(f"adb {' '.join(a)}: {r.stderr.decode()}{r.stdout.decode()}")
    return r.stdout if binary else r.stdout.decode(errors="replace").strip()


def ours():
    """Is it the app under test that answers? The real app of somebody may be on the same phone, and as its home screen it starts by itself. It must never get test data."""
    line = next((x.split() for x in adb("shell", "cat /proc/net/tcp").splitlines()[1:] if x.split()[1].endswith(f":{PORT:04X}") and x.split()[3] == "0A"), None)
    return bool(line) and int(line[7]) == uid


def call(path, body=None):
    if body is not None and not ours():
        raise SystemExit("Another app answers on this port, so the test stops here. That app was not changed.")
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
        adb("forward", "tcp:18090", f"tcp:{PORT}")
        picture = adb("exec-out", "screencap", "-p", binary=True)
    with open(os.path.join(SHOTS, name + ".png"), "wb") as f:
        f.write(picture)


def step(text):
    print(f"{time.time() - T:6.1f} s  {text}", flush=True)


def listens():
    """Where the hub listens: 0100007F is only this phone, 00000000 is the whole network. The number behind it is the port."""
    return [line.split()[1].split(":")[0] for line in adb("shell", "cat /proc/net/tcp").splitlines()[1:] if line.split()[1].endswith(f":{PORT:04X}") and line.split()[3] == "0A"]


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
    assert "FATAL" not in log and f"ANR in {APP}" not in log, log[-3000:]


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
    adb("forward", "tcp:18090", f"tcp:{PORT}")
    started = time.time()
    home = wait(lambda: ours() and call("/api/home"), 90, "the hub of this app answers, and not another one on its port")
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
        adb("install", "-r", UPDATE)
        adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
        wait(lambda: call("/api/addons/thisphone/state")["photos"] == 3, 90, "the photos are still there after the update")
        assert call("/api/addons/thisphone/state")["shared"] and "later" in adb("shell", f"dumpsys package {APP} | grep versionName")
        step("an update keeps the photos and the settings")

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
    wait(lambda: adb("forward", "tcp:18090", f"tcp:{PORT}") is not None and call("/api/home"), 120, "the hub starts by itself after a restart")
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
