"""A bedside screen: clock faces for a phone or tablet on its charger, red and dim in the dark."""
import time

from homehub.addon import Addon, HubError, route
from homehub.bedside import Bedside


class StandBy(Addon):
    id = "standby"
    name = "StandBy"
    about = "A bedside clock for a phone or tablet on its charger. It turns red and dim in the dark."
    page = "standby.html"

    def start(self):
        self.bed = Bedside(self.hub.path("standby"))

    def card(self):
        return {"icon": "moon", "value": "StandBy", "text": "A bedside clock for a phone or tablet on its charger", "link": "/a/standby"}

    def other(self, id):
        return next((a for a in self.hub.active() if a.id == id), None)

    @route("GET", "state")
    def state(self, req):
        screen = self.bed.screen(req.query.get("screen"))
        lights, kiosk, weather, timers = self.hub.lights.state(), self.other("kiosk"), self.other("weather"), self.other("timers")
        calendar, clocks, lists = self.other("calendar"), self.other("clocks"), self.other("lists")
        phone = kiosk.seen if kiosk and screen == "phone" and isinstance(kiosk.seen, dict) else None
        if phone and req.query.get("asleep"):
            kiosk.stir(self.bed)
        return {"now": time.time(), "look": self.bed.look(screen), "stirs": self.bed.stirs, "can_feel": bool(phone),
                "night": lights["night"], "late": False, "lux": phone["lux"] if phone else None, "dimmed": bool(phone and kiosk.data.get("before")),
                "phone": {"battery": phone["battery"], "charging": phone["charging"], "warm": phone["warm"]} if phone else None,
                "today": self.hub.today(), "weather": weather.facts if weather else None, "alarm": timers.coming() if timers else None,
                "events": calendar.agenda.next(4) if calendar else [], "cities": clocks.setting("cities") if clocks else [],
                "todo": [{"id": i["id"], "text": i["text"]} for i in lists.items("todo") if not i["done"]] if lists else []}

    @route("GET", "photos")
    def photos(self, req):
        return {"photos": [{"id": p["id"], "ar": p["ar"]} for p in self.hub.photos()]}

    @route("POST", "do")
    def do(self, req):
        b = req.json()
        op, value = b.get("op"), b.get("value")
        try:
            if op == "look" and isinstance(value, dict):
                self.bed.change(b.get("screen"), value)
            elif op == "night":
                self.hub.lights.command({"night": bool(value)})
            elif op == "done" and self.other("lists"):
                lists = self.other("lists")
                lists.keep("todo", [dict(i, done=True) if i["id"] == value else i for i in lists.items("todo")])
            else:
                raise ValueError("The hub does not know this button")
        except ValueError as e:
            raise HubError(str(e))
