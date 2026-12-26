"""Morning, evening and good night: several things at once, at a set time or with one tap."""
import re
import threading
import time

from homehub.addon import Addon, HubError, route

START = {
    "morning": {"name": "Morning", "on": False, "time": "07:00", "days": [0, 1, 2, 3, 4], "night": False, "light": 100, "volume": None, "music": "", "brief": True},
    "evening": {"name": "Evening", "on": False, "time": "19:00", "days": list(range(7)), "night": None, "light": 60, "volume": None, "music": "", "brief": False},
    "night": {"name": "Good night", "on": False, "time": "22:30", "days": list(range(7)), "night": True, "light": None, "volume": None, "music": "stop", "brief": False}}
STAYS = 180                     # seconds that the overview stays on the photo frames
LATE = 600                      # the computer slept through it: a routine still starts within these seconds


class Routines(Addon):
    id = "routines"
    name = "Routines"
    about = "Morning, evening and good night: light, music, sound and an overview of the day, at a set time or with one tap."
    page = "routines.html"

    def start(self):
        self.lock, self.run, self.shown = threading.RLock(), object(), None
        threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None
        self.hub.hide_notice(self)

    def all(self):
        saved = self.data.get("routines", {})
        return {k: {**r, **saved.get(k, {})} for k, r in START.items()}

    def card(self):
        coming = [f"{r['name']} at {r['time']}" for r in self.all().values() if r["on"] and r["days"]]
        return {"icon": "sun", "value": "Routines", "text": ", ".join(coming) or "One tap for light, music and the day",
                "actions": [{"label": r["name"], "post": "start", "body": {"id": k}} for k, r in self.all().items()]}

    # ---- the clock ----
    def watch(self, run):
        while self.run is run:
            self.check(time.time())
            time.sleep(5)

    def check(self, now):
        t = time.localtime(now)
        for id, r in self.all().items():
            due = time.mktime((*t[:3], int(r["time"][:2]), int(r["time"][3:]), 0, 0, 0, -1))
            day = time.strftime("%Y-%m-%d", t)
            if r["on"] and t.tm_wday in r["days"] and due <= now < due + LATE and self.data.get("done", {}).get(id) != day + r["time"]:
                self.data.set("done", {**self.data.get("done", {}), id: day + r["time"]})
                self.go(id)

    def go(self, id):
        r, music = self.all()[id], self.hub.music
        lights = {k: v for k, v in (("night", r["night"]), ("brightness", r["light"])) if v is not None}
        if lights:
            self.hub.lights.command(lights)
        if r["volume"] is not None:
            music.command("volume", {"volume": r["volume"]})
        if r["music"] == "stop":
            if music.playing:
                music.command("pause", {})
        elif r["music"]:
            threading.Thread(target=self.hub._guard, args=(self, lambda: music.play_liked(r["music"])), daemon=True).start()
        if r["brief"]:
            self.brief()

    # ---- the overview of the day ----
    def words(self, now=None):
        """What there is to say about today, one sentence each."""
        t = time.localtime(now)
        out = [f"It is {time.strftime('%A', t)}, {time.strftime('%B', t)} {t.tm_mday}."]
        active = {a.id: a for a in self.hub.active()}
        weather = active.get("weather") and self.hub._guard(self, active["weather"].card)
        if weather and active["weather"].setting("city"):
            out.append(f"{weather['value'].rstrip('°')} degrees. {weather['text']}.")
        special = self.hub.today()
        if special:
            out.append("Today: " + ", ".join(special) + ".")
        if "calendar" in active:
            day = time.strftime("%Y-%m-%d", t)
            plans = [f"{e['title']} at {e['time']}" if e["time"] else e["title"] for e in self.hub._guard(self, lambda: active["calendar"].agenda.next(8), []) or []
                     if e["day"] == day and e["kind"] in ("own", "calendar")]
            if plans:
                out.append("In your calendar: " + ", ".join(plans[:4]) + ".")
        if "lists" in active:
            todo = [i["text"] for i in active["lists"].items("todo") if not i["done"]]
            if todo:
                out.append("To do: " + ", ".join(todo[:5]) + ".")
        news = [x["title"].rstrip(". ") for x in self.hub._guard(self, active["news"].items, []) or []] if "news" in active else []
        if news:
            out.append("In the news: " + ". ".join(news[:3]) + ".")
        return out

    def brief(self):
        words, hour = self.words(), time.localtime().tm_hour
        title = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
        self.hub.show_notice(self, title, "\n".join(words), button="OK", post="seen")
        self.shown = mine = object()
        t = threading.Timer(STAYS, lambda: self.shown is mine and self.hub.hide_notice(self))
        t.daemon = True
        t.start()
        phone = next((a for a in self.hub.active() if a.id == "kiosk"), None)
        if phone and self.data.get("aloud"):
            threading.Thread(target=self.say, args=(phone, f"{title}. " + " ".join(words)), daemon=True).start()

    def say(self, phone, text):
        """Read it out on the phone on the wall. The music waits as long as that takes."""
        music = self.hub.music
        waits = music.playing
        music.hush(True)
        try:
            phone.ask("/api/tts", {"text": text[:900]})
            if waits:
                time.sleep(2 + len(text) / 12)
        except HubError as e:
            print("The overview could not be read out:", e)
        finally:
            music.hush(False)

    # ---- for the page ----
    @route("GET", "state")
    def state(self, req):
        return {"routines": self.all(), "aloud": bool(self.data.get("aloud")), "can_speak": any(a.id == "kiosk" for a in self.hub.active()), "words": self.words()}

    @route("POST", "set")
    def set(self, req):
        b = req.json()
        if "aloud" in b:
            self.data.set("aloud", bool(b["aloud"]))
        if "id" in b:
            if b["id"] not in START:
                raise HubError("There is no such routine", 404)
            new = {k: self.clean(k, v) for k, v in b.items() if k in START["morning"] and k != "name"}
            with self.lock:
                saved = self.data.get("routines", {})
                self.data.set("routines", {**saved, b["id"]: {**saved.get(b["id"], {}), **new}})
                r, t = self.all()[b["id"]], time.localtime()
                if ("time" in new or new.get("on")) and r["time"] <= time.strftime("%H:%M", t):        # just over: it begins the next time
                    self.data.set("done", {**self.data.get("done", {}), b["id"]: time.strftime("%Y-%m-%d", t) + r["time"]})
        self.hub.emit("cards", {})
        return self.state(req)

    @staticmethod
    def clean(key, v):
        if key in ("on", "brief"):
            return bool(v)
        if key == "night" and v in (None, True, False):
            return v
        if key == "music":
            return str(v or "")[:120]
        if key == "time" and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(v)):
            return v
        if key == "days" and isinstance(v, list):
            return sorted({d for d in v if type(d) is int and 0 <= d < 7})
        if key in ("light", "volume") and (v is None or type(v) in (int, float) and 0 <= v <= 100):
            return v if v is None else max(10 if key == "light" else 0, int(v))
        raise HubError("Could not read the request")

    @route("POST", "start")
    def begin(self, req):
        id = req.json().get("id")
        if id not in START:
            raise HubError("There is no such routine", 404)
        self.go(id)

    @route("POST", "seen")
    def seen(self, req):
        self.hub.hide_notice(self)
