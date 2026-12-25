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


def call(path, body=None):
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
    with open(os.path.join(SHOTS, name + ".png"), "wb") as f:
        f.write(adb("exec-out", "screencap", "-p", binary=True))


def step(text):
    print(f"{time.time() - T:6.1f} s  {text}", flush=True)


def listens():
    """Where the hub listens: 0100007F is only this phone, 00000000 is the whole network. 1F9A is port 8090."""
    return [line.split()[1].split(":")[0] for line in adb("shell", "cat /proc/net/tcp").splitlines()[1:] if line.split()[1].endswith(":1F9A") and line.split()[3] == "0A"]


def got_it():
    """Close the tip of Android about the whole screen. It lies over the app and catches the first touch."""
    adb("shell", "uiautomator", "dump", "/data/local/tmp/window.xml", check=False)
    m = re.search(r'text="Got it"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', adb("shell", "cat", "/data/local/tmp/window.xml", check=False) or "")
    if m:
        l, t, r, b = map(int, m.groups())
        adb("shell", "input", "tap", str((l + r) // 2), str((t + b) // 2))
        time.sleep(1)


def awake():
    if call("/api/addons/kiosk/status")["on"]:
        return True
    got_it()
    adb("shell", "input", "tap", "200", "300")
    time.sleep(1)
    return call("/api/addons/kiosk/status")["on"]


def tidy():
    """Leave a real phone as it was."""
    for path, body in (("/api/addons/kiosk/set", {"volume": loud}), ("/api/addons/thisphone/set", {"shared": False, "boot": False})):
        try:
            if loud is not None:
                call(path, body)
        except (OSError, urllib.error.URLError) as e:
            print("Not put back:", path, e)
    time.sleep(1)
    adb("shell", "am", "force-stop", APP, check=False)
    adb("forward", "--remove", "tcp:18090", check=False)


loud = None
T, sdk = time.time(), int(adb("shell", "getprop ro.build.version.sdk"))
try:
    step(f"Android API {sdk}, {adb('shell', 'getprop ro.product.cpu.abi')}")
    adb("uninstall", APP, check=False)
    adb("install", "-r", APK)
    adb("logcat", "-c", check=False)
    adb("shell", "input", "keyevent", "KEYCODE_WAKEUP", check=False)
    if not REAL:
        adb("shell", "settings put secure immersive_mode_confirmations confirmed")        # the tip of Android about the whole screen catches the first tap
    adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
    adb("forward", "tcp:18090", "tcp:8090")
    started = time.time()
    home = wait(lambda: call("/api/home"), 90, "the hub answers")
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
        r = urllib.request.Request(f"http://127.0.0.1:18090/api/addons/photos/add", out.getvalue(), {"X-Hub": "1", "Content-Type": "image/jpeg"})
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
    adb("shell", "input", "keyevent", "KEYCODE_HOME")
    time.sleep(25)
    assert [t["label"] for t in call("/api/addons/timers/state")["timers"]] == ["Tea"]
    step("it keeps running behind other apps")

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
    wait(lambda: adb("forward", "tcp:18090", "tcp:8090") is not None and call("/api/home"), 120, "the hub starts by itself after a restart")
    s = call("/api/addons/thisphone/state")
    assert s["photos"] == 3 and s["shared"] and s["start"] == "frame", s
    step("after a restart the hub runs again, with its photos and settings")
    adb("shell", "am", "start", "-W", "-n", f"{APP}/{MAIN}")
    time.sleep(15)
    shot("6 after a restart")
    log = adb("logcat", "-d", "-s", "AndroidRuntime:E", "HomeHub:E")
    assert "FATAL" not in log, log[-3000:]
    print("Everything works", flush=True)
except Exception:
    try:
        shot("problem")
        print(adb("logcat", "-d", "-t", "400", "python.stdout:V", "python.stderr:V", "AndroidRuntime:E", "HomeHub:V", "chromium:W", "*:S")[-9000:])
    except Exception as e:
        print("No log:", e)
    raise
finally:
    if REAL:
        tidy()
