"""Send a message to every photo frame at home."""
import time
import threading

from homehub.addon import Addon, HubError, Setting, route

STAYS = 900
SCREENS = ("frame", "standby")


class Messages(Addon):
    id = "messages"
    name = "Messages"
    about = "Shows a message on every photo frame, such as: dinner is ready."
    page = "messages.html"
    settings = [Setting("bell", "Ring a bell with a message", "toggle", True)]

    def start(self):
        self.shown = None

    def stop(self):
        self.shown = None
        self.hub.hide_notice(self)

    def phrases(self):
        return self.data.get("phrases", ["Dinner is ready", "Time to go", "Please come downstairs"])

    def card(self):
        c = {"icon": "chat", "value": "Messages", "text": f"On the screens now: {self.shown['text']}" if self.shown else "Tap one to show it on every photo frame",
             "actions": [{"label": p, "post": "send", "body": {"text": p}} for p in self.phrases()[:3]]}
        if self.shown:
            c["actions"] = [{"label": "Take it off", "post": "seen", "body": {}}]
        return c

    @route("GET", "state")
    def state(self, req):
        return {"phrases": self.phrases(), "shown": self.shown, "frames": sum(s["kind"] in SCREENS for s in self.hub.screens())}

    def tell(self):
        self.hub.emit("messages", {})
        self.hub.emit("cards", {})

    @route("POST", "send")
    def send(self, req):
        text = " ".join(str(req.json().get("text", "")).split())[:140]
        if not text:
            raise HubError("Type something first")
        if not any(s["kind"] in SCREENS for s in self.hub.screens()):
            raise HubError("No photo frame is open, so nobody would see it")
        self.shown = mine = {"text": text, "at": time.time()}
        self.hub.show_notice(self, text, time.strftime("%H:%M"), sound=self.setting("bell"), button="OK", post="seen")
        t = threading.Timer(STAYS, lambda: self.shown is mine and self.seen(None))     # nobody at home? Then the photos come back
        t.daemon = True
        t.start()
        self.tell()

    @route("POST", "seen")
    def seen(self, req):
        self.shown = None
        self.hub.hide_notice(self)
        self.tell()

    @route("POST", "phrases")
    def keep(self, req):
        wanted = req.json().get("phrases")
        if not isinstance(wanted, list):
            raise HubError("Could not read the request")
        self.data.set("phrases", list(dict.fromkeys(p for p in (" ".join(str(x).split())[:140] for x in wanted[:12]) if p)))
        self.tell()
