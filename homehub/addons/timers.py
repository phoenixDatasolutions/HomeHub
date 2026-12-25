"""Kitchen timers and alarms. They ring on every screen that shows the photo frame."""
import re
import threading
import time
import uuid

from homehub.addon import Addon, HubError, route

RING_FOR = 300
SNOOZE = 600


class Timers(Addon):
    id = "timers"
    name = "Timers and alarms"
    about = "Set a timer or an alarm from any device. It rings on the photo frame."
    page = "timers.html"

    def start(self):
        self.lock, self.run = threading.RLock(), object()
        self.timers, self.ringing, self.last = self.data.get("timers", []), None, None
        threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None
        self.hub.hide_notice(self)

    def alarms(self):
        return self.data.get("alarms", [])

    def watch(self, run):
        while self.run is run:
            self.check(time.time())
            time.sleep(.5)

    def check(self, now):
        with self.lock:
            due = [t for t in self.timers if t["end"] <= now]
            if due:
                self.timers = [t for t in self.timers if t["end"] > now]
                self.data.set("timers", self.timers)
                if now - due[-1]["end"] < RING_FOR:             # not after the computer slept through it
                    self.ring(due[-1]["label"] or "Time is up", now, due[-1].get("play", ""))
            minute = time.strftime("%Y-%m-%d %H:%M", time.localtime(now))
            if minute != self.last:
                self.last, day = minute, time.localtime(now).tm_wday
                hits = [a for a in self.alarms() if a["on"] and a["time"] == minute[-5:] and (not a["days"] or day in a["days"])]
                if hits:
                    self.ring(hits[0]["label"] or "Alarm", now, next((a["play"] for a in hits if a.get("play")), ""))
                    once = [a["id"] for a in hits if not a["days"]]
                    self.data.set("alarms", [dict(a, on=False) if a["id"] in once else a for a in self.alarms()])
            if self.ringing and now - self.ringing["since"] > RING_FOR:
                self.ring(None, now)

    def ring(self, label, now=0, play=""):
        """play: the favourites that start when the alarm is over."""
        after = "" if label else (self.ringing or {}).get("play", "")
        self.ringing = {"label": label, "since": now, "play": play} if label else None
        if label:
            self.hub.show_notice(self, label, sound=True, button="Stop", post="quiet", more={"label": "10 more minutes", "post": "snooze"})
        else:
            self.hub.hide_notice(self)
        if after:
            threading.Thread(target=self.hub.music.play_liked, args=(after,), daemon=True).start()
        self.changed()

    def changed(self):
        with self.lock:                     # two changes at once reach the pages in the order they happened
            self.hub.emit("timers", self.state())
        self.hub.emit("cards", {})

    def state(self):
        return {"timers": self.timers, "alarms": self.alarms(), "known": self.known(), "ringing": self.ringing, "next": self.coming(), "now": time.time()}

    def coming(self):
        """The alarm that rings next, also when that is days away."""
        t, found = time.localtime(), []
        for a in self.alarms():
            if a["on"]:
                for day in range(8):
                    at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + day, int(a["time"][:2]), int(a["time"][3:]), 0, 0, 0, -1))
                    if at > time.time() and (not a["days"] or time.localtime(at).tm_wday in a["days"]):
                        found.append({"at": at, "label": a["label"]})
                        break
        return min(found, key=lambda a: a["at"], default=None)

    def card(self):
        if self.ringing:
            return {"icon": "clock", "value": self.ringing["label"], "text": "Ringing now", "actions": [{"label": "Stop", "post": "quiet", "body": {}}]}
        rows = [{"text": t["label"] or "Timer", "until": t["end"]} for t in sorted(self.timers, key=lambda t: t["end"])]
        rows += [{"text": a["label"] or "Alarm", "value": a["time"]} for a in self.alarms() if a["on"]]
        return {"icon": "clock", "value": "Timers", "text": "" if rows else "Nothing is set", "rows": rows[:5],
                "actions": [{"label": f"{m} min", "post": "timer", "body": {"seconds": m * 60}} for m in (5, 10, 30)]}

    @route("GET", "state")
    def get_state(self, req):
        return self.state()

    @route("POST", "timer")
    def add_timer(self, req):
        self.add(req.json())

    def add(self, b):
        try:
            seconds = int(b.get("seconds", 0))
        except (TypeError, ValueError):
            seconds = 0
        if not 1 <= seconds <= 86400:
            raise HubError("A timer can be between 1 second and 24 hours")
        with self.lock:
            self.timers = self.timers + [{"id": uuid.uuid4().hex[:8], "label": str(b.get("label", "")).strip()[:60], "end": time.time() + seconds, "of": seconds}]
            self.data.set("timers", self.timers)
            label = self.timers[-1]["label"]
            if label:               # for next time
                self.data.set("known", [{"label": label, "seconds": seconds}, *(k for k in self.known() if k["label"].casefold() != label.casefold())][:12])
        self.changed()

    def known(self):
        return self.data.get("known", [])

    @route("POST", "forget")
    def forget(self, req):
        label = req.json().get("label")
        with self.lock:
            self.data.set("known", [k for k in self.known() if k["label"] != label])
        self.changed()

    @route("POST", "alarm")
    def add_alarm(self, req):
        self.plan(req.json())

    def plan(self, b):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(b.get("time", ""))):
            raise HubError("Pick a time")
        days = sorted({d for d in b.get("days") or [] if d in range(7)})
        with self.lock:
            self.data.set("alarms", self.alarms() + [{"id": uuid.uuid4().hex[:8], "time": b["time"], "days": days, "on": True,
                                                      "label": str(b.get("label", "")).strip()[:60], "play": str(b.get("play", ""))[:120]}])
        self.changed()

    @route("POST", "switch")
    def switch(self, req):
        self.flip(req.json().get("id"))

    def flip(self, id):
        with self.lock:
            self.data.set("alarms", [dict(a, on=not a["on"]) if a["id"] == id else a for a in self.alarms()])
        self.changed()

    @route("POST", "remove")
    def remove(self, req):
        self.drop(req.json().get("id"))

    def drop(self, id):
        with self.lock:
            self.timers = [t for t in self.timers if t["id"] != id]
            self.data.set("timers", self.timers)
            self.data.set("alarms", [a for a in self.alarms() if a["id"] != id])
        self.changed()

    def more(self, id):
        """One minute more."""
        with self.lock:
            self.timers = [dict(t, end=t["end"] + 60, of=t["of"] + 60) if t["id"] == id else t for t in self.timers]
            self.data.set("timers", self.timers)
        self.changed()

    @route("POST", "snooze")
    def snooze(self, req):
        """Ring again in ten minutes, with the same words."""
        with self.lock:
            if self.ringing:
                self.timers = self.timers + [{"id": uuid.uuid4().hex[:8], "label": self.ringing["label"], "end": time.time() + SNOOZE, "of": SNOOZE, "play": self.ringing.pop("play", "")}]
                self.data.set("timers", self.timers)
                self.ring(None)

    @route("POST", "quiet")
    def quiet(self, req):
        with self.lock:
            self.ring(None)
