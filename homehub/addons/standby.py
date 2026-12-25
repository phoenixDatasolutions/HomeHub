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

    def dawn(self, screen):
        timers = self.other("timers")
        alarm = timers.coming() if timers else None
        return self.bed.dawn(screen, alarm and alarm["at"])

    @route("GET", "state")
    def state(self, req):
        screen = self.bed.screen(req.query.get("screen"))
        lights, kiosk, weather, timers = self.hub.lights.state(), self.other("kiosk"), self.other("weather"), self.other("timers")
        calendar, clocks, lists = self.other("calendar"), self.other("clocks"), self.other("lists")
        battery = kiosk.seen if kiosk and isinstance(kiosk.seen, dict) else None
        phone = battery if screen == "phone" else None
        if phone and req.query.get("asleep"):
            kiosk.stir(self.bed)
        self.bed.seen[screen] = time.time()
        notice, call = self.hub.notice, None
        if notice:
            at = f"/api/addons/{notice['addon']}/"
            call = {"title": notice["title"], "text": notice["text"], "sound": notice["sound"], "actions": [{"label": notice["button"], "url": at + notice["post"], "body": notice["body"]}]}
            if notice["more"]:
                call["actions"].append({"label": notice["more"]["label"], "url": at + notice["more"]["post"]})
        music = self.hub.music.state()
        song = music["queue"][music["index"]] if music["index"] < len(music["queue"]) else None
        return {"now": time.time(), "call": call,
                "music": {"title": song["title"], "artist": song["artist"], "art": song["art"], "playing": music["playing"], "pos": music["position"], "dur": music["duration"], "volume": music["volume"]} if song else None,
                 "watch": self.bed.data["watch"], "alarms": timers.alarms() if timers else [],
                "timers": sorted(({"id": t["id"], "label": t["label"], "end": t["end"], "len": t["of"]} for t in timers.timers), key=lambda t: t["end"]) if timers else [],
                "look": self.bed.look(screen), "stirs": self.bed.stirs, "can_feel": bool(phone),
                "night": lights["night"], "late": False, "lux": phone["lux"] if phone else None, "dimmed": bool(phone and kiosk.data.get("before")),
                "phone": {"battery": battery["battery"], "charging": battery["charging"], "warm": battery["warm"]} if battery else None,
                "today": self.hub.today(), "weather": weather.facts if weather else None, "alarm": timers.coming() if timers else None, "dawn": self.dawn(screen),
                "events": calendar.agenda.next(4) if calendar else [], "cities": clocks.setting("cities") if clocks else [],
                "todo": [{"id": i["id"], "text": i["text"]} for i in lists.items("todo") if not i["done"]] if lists else []}

    @route("GET", "photos")
    def photos(self, req):
        return {"photos": [{"id": p["id"], "ar": p["ar"]} for p in self.hub.photos()], "whole": self.hub.hub_settings()["whole"]}

    @route("POST", "do")
    def do(self, req):
        b = req.json()
        op, value = b.get("op"), b.get("value")
        try:
            if op == "look" and isinstance(value, dict):
                self.bed.change(b.get("screen"), value)
            elif op == "night":
                self.hub.lights.command({"night": bool(value)})
            elif op == "music" and value in ("resume", "pause", "next", "prev", "mute"):
                self.hub.music.command(value, {})
            elif op == "music" and isinstance(value, dict) and len(value) == 1 and next(iter(value)) in ("volume", "seek"):
                what, v = next(iter(value.items()))
                self.hub.music.command(what, {"volume" if what == "volume" else "position": v})
            elif op == "watch":
                self.bed.watch(value)
            elif op in ("timer", "timer_more", "timer_del", "alarm_add", "alarm_on", "alarm_del"):
                timers = self.hub.addon("timers")
                {"timer": lambda: timers.add({"seconds": value}), "timer_more": lambda: timers.more(value), "timer_del": lambda: timers.drop(value), "alarm_del": lambda: timers.drop(value),
                 "alarm_add": lambda: timers.plan(value if isinstance(value, dict) else {}), "alarm_on": lambda: timers.flip(value.get("id") if isinstance(value, dict) else None)}[op]()
            elif op == "done" and self.other("lists"):
                lists = self.other("lists")
                lists.keep("todo", [dict(i, done=True) if i["id"] == value else i for i in lists.items("todo")])
            else:
                raise ValueError("The hub does not know this button")
        except ValueError as e:
            raise HubError(str(e))
