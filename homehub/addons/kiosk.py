"""An Android phone or tablet that runs FreeKiosk (https://github.com/RushB-fr/freekiosk) as the screen."""
import dataclasses
import secrets
import threading
import time
import urllib.parse

from homehub.addon import Addon, HubError, Setting, route
from homehub.server import Handler, Response
from homehub.tools import fetch_json

NIGHT = {"soft": 35, "dim": 15, "dark": 5, "black": 1}     # the phone's own light, for each choice of "How dark at night"
LOW = 25
BLIND = "The camera is off. It can only be switched on at the phone itself."
DO = {"saver": "/api/screensaver/on", "wake": "/api/wake", "beep": "/api/audio/beep", "reload": "/api/reload"}


class Kiosk(Addon):
    id = "kiosk"
    name = "Kiosk phone"
    about = "Controls a phone or tablet with the free app FreeKiosk: battery, brightness, volume, screen, and opening the photo frame on it."
    page = "kiosk.html"
    enabled = False
    settings = [Setting("address", "Address of the phone", "address", help="For example http://192.168.1.30:8080. Switch on the REST API in FreeKiosk first."),
                Setting("key", "API key", "secret", help="Only when you have set one in FreeKiosk."),
                Setting("sensor", "Stay bright while the lamps are on", "toggle", True),
                Setting("own_light", "Turn down the phone's own screen light at night", "toggle", False)]

    def __init__(self, hub):
        super().__init__(hub)
        self.tickets, self.side = {}, ""
        if hub.device:                  # the hub runs on the phone itself, so there is nothing to fill in
            self.name, self.enabled = "This phone", True
            self.about = "Controls the phone the hub runs on: battery, brightness, volume, screen, and what it shows."
            self.settings = [dataclasses.replace(s, default=True) if s.key == "own_light" else s for s in self.settings if s.key not in ("address", "key")]

    def start(self):
        self.seen, self.lux, self.bright, self.run, self.felt = None, [], False, object(), 0
        if self.hub.device or self.setting("address"):
            threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None
        self.hub.lights.set_room(None)

    def ask(self, path, body=None):
        if self.hub.device:
            return self.hub.device.ask(path, body)
        if not self.setting("address"):
            raise HubError("Fill in the address of the phone in the settings")
        key = self.setting("key")
        d = fetch_json(self.setting("address").rstrip("/") + path, body, {"X-Api-Key": key} if key else {}, 6)
        d = d.get("data", d) if isinstance(d, dict) else None
        if not isinstance(d, dict):
            raise HubError("This address does not answer like FreeKiosk", 502)
        return d

    def status(self):
        d = self.ask("/api/status")
        battery, screen = d.get("battery") or {}, d.get("screen") or {}
        return {"battery": battery.get("level"), "charging": bool(battery.get("charging")), "warm": battery.get("temperature"),
                "brightness": screen.get("brightness"), "on": screen.get("on") is not False and not self.data.get("off"), "volume": (d.get("audio") or {}).get("volume"),
                "name": self.name, "follow": bool((d.get("autoBrightness") or {}).get("enabled")), "lux": (d.get("sensors") or {}).get("light"),
                "storage": (d.get("storage") or {}).get("usedPercent")}

    # -- in the background -----------------------------------------------------
    def watch(self, run):
        while self.run is run:
            self.look(run)
            night = self.hub.lights.night()
            for _ in range(10):
                time.sleep(1)
                if self.run is not run:
                    return
                if self.hub.lights.night() != night:        # do not wait when somebody pressed Night
                    break

    def stir(self, bed):
        """While StandBy is black, look at the sensors every second, so that a hand or a bump wakes it."""
        if time.time() - self.felt < .8:
            return
        self.felt = time.time()

        def look():
            try:
                v = self.ask("/api/sensors")
            except HubError:
                return                  # the phone may be off
            push = v.get("accelerometer") or {}
            bed.feel(v.get("light"), v.get("proximity"), [push[k] for k in "xyz"] if len(push) == 3 else None)
        threading.Thread(target=look, daemon=True).start()

    def look(self, run=None):
        try:
            seen = self.status()
            if run and self.run is not run:
                return
            self.feel(seen["lux"])
            self.night(seen)
        except HubError as e:
            if run and self.run is not run:
                return                  # the settings changed meanwhile, so this is about the old address
            seen = str(e)
            self.hub.lights.set_room(None)
        shown = self.card()
        self.seen = seen
        if self.card() != shown:
            self.hub.emit("cards", {})

    def feel(self, lux):
        """Is the room lit? The middle of three readings, so that a passing shadow changes nothing."""
        if not self.setting("sensor") or not isinstance(lux, (int, float)):
            self.lux, self.bright = [], False
        else:
            self.lux = (self.lux + [lux])[-3:]
            middle = sorted(self.lux)[len(self.lux) // 2]
            self.bright = middle > 15 if self.bright else middle > 40
        self.hub.lights.set_room({"bright": self.bright, "own": bool(self.setting("own_light"))})

    def night(self, seen):
        """Turn the phone's own light down for the night, and in the morning put it back as it was."""
        s, before = self.hub.lights.state(), self.data.get("before")
        bed = next((a for a in self.hub.active() if a.id == "standby" and hasattr(a, "bed")), None)      # it may still be starting
        rise = bed.dawn("phone") if bed else None
        if self.data.get("off"):
            if rise is None:
                return                                          # somebody switched the screen off, so leave it dark
            self.screen(True)
            seen = self.status()
        if rise is not None:                                    # the sunrise before an alarm
            want = max(5, round(100 * rise))
            if not before:
                before = {"brightness": seen["brightness"], "follow": seen["follow"], "night": None}
            if before["night"] is None or abs(want - before["night"]) >= 2:
                self.data.set("before", dict(before, night=want))
                self.light(want, seen["follow"])
            return
        dark = self.setting("own_light") and s["night"] and (s["by_hand"] or not self.bright)
        if dark and not before:
            self.data.set("before", {"brightness": seen["brightness"], "follow": seen["follow"], "night": NIGHT[s["level"]]})
            self.light(NIGHT[s["level"]], seen["follow"])
        elif dark and before["night"] not in NIGHT.values() and seen["brightness"] == before["night"]:     # after a sunrise in the middle of the night
            self.data.set("before", dict(before, night=NIGHT[s["level"]]))
            self.light(NIGHT[s["level"]], False)
        elif before and not dark:
            self.data.set("before", None)
            if seen["brightness"] == before["night"]:       # otherwise somebody chose another brightness, so leave it
                if before["follow"]:
                    self.follow(before["brightness"])
                elif before["brightness"] is not None:
                    self.light(before["brightness"], False)

    def follow(self, start=None):
        """The phone keeps its last brightness until the light changes, so never start from a dark one."""
        self.ask("/api/brightness", {"value": start if start and start > 10 else 45})
        self.ask("/api/autoBrightness/enable", {"min": 10, "max": 100})

    def screen(self, on):
        """FreeKiosk without extra rights only turns its own light to 0. It still says that the screen is on, and does not bring the light back by itself."""
        was = self.data.get("off")
        if not on:
            if not was and not self.hub.device:             # FreeKiosk inside this app has its screensaver for that
                s = self.status()
                self.data.set("off", {"brightness": s["brightness"] or 45, "follow": s["follow"]})
            self.ask("/api/screen/off", {})
            return
        self.ask("/api/screen/on", {})
        if was:
            self.follow(was["brightness"]) if was["follow"] else self.ask("/api/brightness", {"value": was["brightness"]})
            self.data.set("off", None)

    def light(self, value, follow):
        if follow:                      # or the phone would change it right back
            self.ask("/api/autoBrightness/disable", {})
        self.ask("/api/brightness", {"value": value})

    # -- pages -----------------------------------------------------------------
    def card(self):
        s = self.seen
        if not isinstance(s, dict):
            return {"icon": "phone", "value": self.name, "text": s or ("Looking for the phone" if self.hub.device or self.setting("address") else "Fill in its address in the settings")}
        if s["battery"] is None:
            return {"icon": "phone", "value": self.name, "text": "Connected"}
        return {"icon": "phone", "value": f"{s['battery']}%", "text": "Phone battery, " + (
            "charging" if s["charging"] else "low. Put it on its charger." if s["battery"] <= LOW else "not charging")}

    def trouble(self):
        s = self.seen
        if not isinstance(s, dict):
            return s or ""
        if s["battery"] is not None and s["battery"] <= LOW and not s["charging"]:
            return f"battery at {s['battery']}%, not charging"
        if (s["warm"] or 0) >= 46:
            return "the battery is hot"
        return f"storage is {s['storage']}% full" if (s["storage"] or 0) >= 90 else ""

    @route("GET", "status")
    def get_status(self, req):
        """With last=1: what the hub saw a few seconds ago, without asking the phone. So a page has its tile at once."""
        if "last" in req.query:
            if isinstance(self.seen, str):
                raise HubError(self.seen)
            return self.seen or {}
        return self.status()

    @route("POST", "set")
    def set(self, req):
        b = req.json()
        for what in ("brightness", "volume"):
            if what in b and (type(b[what]) is not int or not 0 <= b[what] <= 100):
                raise HubError("Use a number from 0 to 100")
        if b.get("mute"):
            loud = self.status()["volume"]
            if loud:
                self.data.set("loud", loud)
            b["volume"] = 0 if loud else self.data.get("loud") or 40
        if "volume" in b:
            self.ask("/api/volume", {"value": b["volume"]})
        if self.data.get("off") and ("brightness" in b or b.get("follow")):
            self.screen(True)
        if "brightness" in b:
            self.light(b["brightness"], self.status()["follow"])
        if "follow" in b:
            self.follow() if b["follow"] else self.ask("/api/autoBrightness/disable", {})
        if "on" in b:
            self.screen(bool(b["on"]))
        self.hub.emit("kiosk", {})                      # the other pages show it at once

    # Only on the phone the hub runs on. Whether anybody may look is a switch on that phone, and it shows a sign while somebody does.
    @route("POST", "look")
    def look_through(self, req):
        """A ticket for one look. A picture is asked for without the X-Hub header, so without it any web site open at home could start the camera."""
        if not self.sees():
            raise HubError(BLIND, 403)
        now = time.time()
        self.tickets = {t: end for t, end in self.tickets.items() if end > now}
        ticket = secrets.token_urlsafe(24)
        self.tickets[ticket] = now + 20
        return {"ticket": ticket}

    def sees(self):
        return bool(self.hub.device and self.hub.device.get("camera"))

    @route("GET", "camera")
    def camera(self, req):
        d = self.hub.device
        if not self.sees():
            raise HubError(BLIND, 403)
        if self.tickets.pop(req.query.get("ticket", ""), 0) < time.time():
            raise HubError("Open the camera on the page of the phone", 403)
        if req.method == "HEAD":
            return Response(type="image/jpeg")
        self.side = "back" if req.query.get("side") == "back" else "front"          # who else looks goes along
        try:
            r = d.camera(self.side)
        except OSError:
            raise HubError("The camera gives no picture. Is Home Hub open on the phone, and may it use the camera?", 502)
        with r:
            req.stream(r.headers.get("Content-Type", ""), r, lambda: d.get("camera"))

    @route("GET", "extras")
    def extras(self, req):
        return {"own": bool(self.hub.device), "camera": self.sees(), "side": self.side, "here": req.client in ("127.0.0.1", "::1")}

    @route("POST", "do")
    def do(self, req):
        what = req.json().get("what")
        if what not in DO:
            raise HubError("Unknown")
        self.ask(DO[what], {})

    @route("POST", "say")
    def say(self, req):
        text = str(req.json().get("text", "")).strip()[:300]
        if not text:
            raise HubError("Type something first")
        self.ask("/api/tts", {"text": text})

    @route("POST", "frame")
    def frame(self, req):
        if self.data.get("off"):
            self.screen(True)
        page = "/a/standby?screen=phone" if req.json().get("page") == "standby" else f"/frame?name={urllib.parse.quote(self.name)}&light=phone"
        self.ask("/api/url", {"url": page if self.hub.device else Handler.hub_address(req) + page})
