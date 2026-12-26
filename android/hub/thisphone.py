"""Only in the Android app: the phone that shows the hub also runs it. Start page, sharing with the other devices at home, and staying on."""
import threading
import time

from homehub.addon import Addon, HubError, route
from homehub.link import write_code
from homehub.server import lan_address
from homehub.tools import day_times, qr_code, within

PAGES = {"frame": "/frame?name=This%20phone&light=phone", "standby": "/a/standby?screen=phone", "home": "/"}


def wifi_text(name, password, hidden):
    """What phones understand as "join this Wi-Fi"."""
    safe = lambda t: "".join("\\" + c if c in '\\;,:"' else c for c in t)
    return "WIFI:T:%s;S:%s;%s%s;" % ("WPA" if password else "nopass", safe(name), "P:%s;" % safe(password) if password else "", "H:true;" if hidden else "")


def only_here(req):
    """For the phone itself, not for the devices it lets in."""
    if req.client not in ("127.0.0.1", "::1"):
        raise HubError("This can only be changed on the phone the hub runs on", 403)
    if req.headers.get("Origin", "http://" + req.headers.get("Host", "")) != "http://" + req.headers.get("Host", ""):
        raise HubError("Another page cannot change this", 403)


class ThisPhone(Addon):
    id = "thisphone"
    name = "This phone is the hub"
    about = "Shows the address for your other devices, and keeps the hub running on this phone."

    def start(self):
        self.dark, self.loud, self.run = False, None, object()
        if self.hub.device:
            threading.Thread(target=self.watch_times, args=(self.run,), daemon=True, name="dark times").start()

    def stop(self):
        self.run = None

    def watch_times(self, run):
        while self.run is run:
            self.times()
            time.sleep(2)

    def times(self, now=None):
        """The screen of this phone is dark at set times. An order goes out only when a time begins or ends, so a touch in between counts. As a screen of another hub, that hub decides."""
        d = self.hub.device
        if d.screen.hub:
            self.dark = False
            return
        dark, loud = within(d.get("dark"), now), self.hub.loud()
        try:
            if dark != self.dark and not (dark and loud):       # first it rings to the end
                d.ask("/api/screen/" + ("off" if dark else "on"), {})
                self.dark = dark
            if loud and loud != self.loud:
                self.loud = loud
                d.ask("/app/ring", {})                  # a dark screen goes on for a while, and dark again by itself
        except HubError:
            pass                                        # the next look comes soon

    @property
    def page(self):
        s = self.hub.device and self.hub.device.screen
        return "joined.html" if s and (s.hub or s.offer or s.wrong) else "thisphone.html"

    def card(self):
        d = self.hub.device
        if not d:
            return None
        return {"icon": "phone", "value": "Running on this phone", "text": f"Other devices: {self.address()}" if d.get("shared") else "Only this phone can open it"}

    def address(self):
        return f"http://{lan_address()}:{self.hub.device.port}"

    @route("GET", "state")
    def state(self, req):
        d, url, photos = self.hub.device, self.address(), self.hub.photos()
        out = {"shared": d.get("shared"), "ready": bool(d.get("shared")) == (self.hub.listens == "0.0.0.0"), "url": url, "online": "127.0.0.1" not in url, "start": d.get("start"), "boot": d.get("boot"), "saver": d.get("saver"), "dark": d.get("dark"), "notes": d.get("notes"), "home": d.get("home"), "photos": len(photos), "own": any(not p["id"].startswith("included/") for p in photos), "code": "", "here": req.client in ("127.0.0.1", "::1")}
        if out["shared"] and out["online"]:
            out["code"] = qr_code(url)
        return out

    # The Wi-Fi password stays on this phone: it is in no backup, and other devices get neither the password nor the code.
    @route("GET", "wifi")
    def wifi(self, req):
        only_here(req)
        w = self.hub.device.wifi
        name = w.get("name", "")
        return {"name": name, "hidden": w.get("hidden", False), "open": not w.get("password"), "code": qr_code(wifi_text(name, w.get("password", ""), w.get("hidden", False))) if name and "show" in req.query else ""}

    @route("POST", "wifi")
    def keep_wifi(self, req):
        only_here(req)
        b, w = req.json(), self.hub.device.wifi
        name, password, hidden = b.get("name"), b.get("password"), b.get("hidden") is True
        if not isinstance(name, str) or not isinstance(password, str):
            raise HubError("Could not read the request")
        if not name:                        # forget it
            with w.lock:
                w.values.clear()
                w.save()
            return
        if len(name.encode()) > 32 or any(ord(c) < 32 for c in name + password):
            raise HubError("This is not a Wi-Fi name")
        if password and not 8 <= len(password.encode()) <= 64:
            raise HubError("A Wi-Fi password has at least 8 characters. Leave it empty for a Wi-Fi without a password.")
        with w.lock:
            w.values.update(name=name, password=password, hidden=hidden)
            w.save()

    @route("POST", "set")
    def set(self, req):
        only_here(req)
        b, d = req.json(), self.hub.device
        if b.get("start") == "welcome" or b.get("start") in PAGES:
            d.set("start", b["start"])
        if isinstance(b.get("boot"), bool):
            d.set("boot", b["boot"])
        if isinstance(b.get("home"), bool):
            d.ask("/app/home", {"on": b["home"]})
        if isinstance(b.get("notes"), bool):
            d.ask("/app/notes", {"ask": b["notes"]})      # True: Android asks the person
        if "dark" in b:
            d.set("dark", day_times(b["dark"]))
            self.times()
        if b.get("saver") is True:
            d.ask("/app/battery", {})           # Android asks the person
        if isinstance(b.get("shared"), bool) and b["shared"] != d.get("shared"):
            d.share(b["shared"])

    # -- this device as a screen of another hub ----------------------------------
    @route("GET", "role")
    def role(self, req):
        only_here(req)
        d, s = self.hub.device, self.hub.device.screen
        out = {"hub": s.hub and {"name": s.hub["name"], "url": s.hub["url"], "me": s.hub["me"]}, "ok": s.ok, "why": s.why, "wrong": s.wrong, "offer": s.offer and {"name": s.offer["name"], "url": s.offer["url"]}}
        if s.hub and not s.offer:
            try:
                out["eyes"] = d.eyes()
            except HubError:
                pass
        if not s.offer:
            try:
                out["moves"], out["notes"] = d.moves(), d.get("notes")
            except HubError:
                pass
        if s.offer:
            try:
                out["model"] = d.ask("/app/about").get("model", "")
            except HubError:
                out["model"] = ""
            timers = next((a for a in self.hub.active() if a.id == "timers"), None)
            out["stops"] = [f"{a['time']} {a['label']}".strip() for a in timers.alarms() if a["on"]] + [t["label"] or "Timer" for t in timers.timers] if timers else []
        return out

    @route("POST", "offer")
    def offer(self, req):
        """The code typed by hand, for a device without a camera."""
        only_here(req)
        b = req.json()
        letters = "".join(c for c in str(b.get("code") or "").upper() if c.isalnum())
        url = str(b.get("hub") or "").strip()
        self.hub.device.screen.read(write_code(url if "://" in url else "http://" + url, "the main hub", letters))

    @route("POST", "join")
    def join(self, req):
        only_here(req)
        s = self.hub.device.screen
        s.join(str(req.json().get("name") or "")[:40] or "Screen")
        self.hub.device.role()

    @route("POST", "no")
    def no(self, req):
        only_here(req)
        s = self.hub.device.screen
        s.offer, s.wrong = None, ""

    @route("POST", "leave")
    def leave(self, req):
        """Its own hub again. This works without the main hub."""
        only_here(req)
        self.hub.device.screen.leave()
        self.hub.device.role()

    @route("POST", "eyes")
    def eyes(self, req):
        """The camera of this device, for the main hub. Only somebody at this device can switch it on."""
        only_here(req)
        self.hub.device.look(req.json().get("on") is True)

    @route("POST", "moves")
    def moves(self, req):
        """The camera wakes the dark screen when somebody walks by. Only somebody at this device can switch it on."""
        only_here(req)
        self.hub.device.guard(req.json().get("on") is True)

    @route("POST", "again")
    def again(self, req):
        only_here(req)
        self.hub.device.screen.retry()

    @route("POST", "go")
    def go(self, req):
        if self.hub.device.screen.hub:
            only_here(req)
            return self.hub.device.show()
        page = req.json().get("page")
        if page not in PAGES:
            raise HubError("Unknown page")
        self.hub.device.ask("/api/url", {"url": PAGES[page]})
