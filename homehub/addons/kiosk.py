"""An Android phone or tablet that runs FreeKiosk (https://github.com/RushB-fr/freekiosk) as the screen."""
import threading
import time

from homehub.addon import Addon, HubError, Setting, route
from homehub.server import Handler
from homehub.tools import fetch_json


class Kiosk(Addon):
    id = "kiosk"
    name = "Kiosk phone"
    about = "Controls a phone or tablet with the free app FreeKiosk: battery, brightness, volume, and opening the photo frame on it."
    page = "kiosk.html"
    enabled = False
    settings = [Setting("address", "Address of the phone", "address", help="For example http://192.168.1.30:8080. Switch on the REST API in FreeKiosk first."),
                Setting("key", "API key", "secret", help="Only when you have set one in FreeKiosk.")]

    def start(self):
        self.seen, self.seen_at = None, 0.0

    def ask(self, path, body=None):
        if not self.setting("address"):
            raise HubError("Fill in the address of the phone in the settings")
        key = self.setting("key")
        d = fetch_json(self.setting("address").rstrip("/") + path, body, {"X-Api-Key": key} if key else {}, 6)
        return d.get("data", d)

    def status(self):
        d = self.ask("/api/status")
        battery, screen = d.get("battery") or {}, d.get("screen") or {}
        return {"battery": battery.get("level"), "charging": bool(battery.get("charging")), "warm": battery.get("temperature"),
                "brightness": screen.get("brightness"), "volume": (d.get("audio") or {}).get("volume")}

    def card(self):
        if time.time() - self.seen_at > 30:             # the home page asks often, the phone need not answer each time
            self.seen_at = time.time()
            threading.Thread(target=self.look, daemon=True).start()
        s = self.seen
        if not isinstance(s, dict):
            return {"icon": "phone", "value": "Kiosk phone", "text": s or "Looking for the phone"}
        if s["battery"] is None:
            return {"icon": "phone", "value": "Kiosk phone", "text": "Connected"}
        return {"icon": "phone", "value": f"{s['battery']}%", "text": "Phone battery, " + ("charging" if s["charging"] else "not charging")}

    def look(self):
        try:
            seen = self.status()
        except HubError as e:
            seen = str(e)
        changed, self.seen = seen != self.seen, seen
        if changed:
            self.hub.emit("cards", {})

    @route("GET", "status")
    def get_status(self, req):
        return self.status()

    @route("POST", "set")
    def set(self, req):
        for what, value in req.json().items():
            if what not in ("brightness", "volume") or not isinstance(value, int) or not 0 <= value <= 100:
                raise HubError("Not possible")
            self.ask("/api/" + what, {"value": value})

    @route("POST", "frame")
    def frame(self, req):
        self.ask("/api/url", {"url": Handler.hub_address(req) + "/frame?name=Kiosk%20phone"})
