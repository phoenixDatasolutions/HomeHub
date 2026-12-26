"""What the StandBy page remembers: how each screen looks, the stopwatch, and whether somebody stirred next to the phone.

The same file runs in Home Hub and in private hubs built on it, so it only uses the standard library."""
from __future__ import annotations

import json
import os
import re
import threading
import time

FACES = ["digital", "float", "flip", "analog", "solar", "words"]
COLORS = ["lamp", "coral", "rose", "violet", "sky", "leaf", "lime", "white"]
WIDGETS = ["clock", "calendar", "weather", "hours", "world", "todo", "air", "music", "phone", "timer"]
PAGES = ["clock", "widgets", "photos", "timers", "night"]
CHOICES = {"face": FACES, "color": COLORS, "page": PAGES, "left": WIDGETS, "right": WIDGETS, "hour24": [False, True],
           "red": ["auto", "never", "always"], "sleep": [0, 1, 5, 15, 60], "sleep_when": ["dark", "always"], "sunrise": [0, 10, 20, 30]}
START = {"face": "digital", "color": "lamp", "page": "clock", "left": "clock", "right": "weather", "hour24": False, "red": "auto", "sleep": 0, "sleep_when": "dark", "sunrise": 0}


class Bedside:
    def __init__(self, folder):
        self.file, self.lock = os.path.join(str(folder), "standby.json"), threading.RLock()
        self.data = {"looks": {}, "watch": {"from": 0, "sum": 0, "laps": []}}
        try:
            with open(self.file, encoding="utf-8") as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.stirs, self.last, self.felt = 0, None, 0
        self.seen, self.rises = {}, {}          # when each screen last asked, and the alarm its sunrise belongs to

    def save(self):
        with open(self.file + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(self.file + ".tmp", self.file)

    @staticmethod
    def screen(name):
        return re.sub(r"[^a-z0-9]", "", str(name or "").lower())[:12] or "main"

    def look(self, screen):
        saved = self.data["looks"].get(self.screen(screen), {})
        return {k: saved[k] if saved.get(k) in v and type(saved.get(k)) is type(START[k]) else START[k] for k, v in CHOICES.items()}

    def change(self, screen, new):
        """Keep what is allowed. Raises ValueError for anything else."""
        for k, v in new.items():
            if k not in CHOICES or v not in CHOICES[k] or type(v) is not type(START[k]):
                raise ValueError("This choice does not exist")
        with self.lock:
            screen = self.screen(screen)
            if screen not in self.data["looks"] and len(self.data["looks"]) >= 30:
                raise ValueError("There are already 30 screens")
            self.data["looks"][screen] = {**self.look(screen), **new}
            self.save()

    def watch(self, op, now=None):
        """The stopwatch runs on the hub, so every screen shows the same time."""
        now = now or time.time()
        with self.lock:
            w = self.data["watch"]
            total = w["sum"] + (now - w["from"] if w["from"] else 0)
            if op == "start" and not w["from"]:
                w["from"] = now
            elif op == "pause" and w["from"]:
                w.update({"from": 0, "sum": total})
            elif op == "lap" and w["from"]:
                w["laps"] = (w["laps"] + [total])[-50:]
            elif op == "reset":
                w.update({"from": 0, "sum": 0, "laps": []})
            self.save()

    def dawn(self, screen, alarm, now=None):
        """How far the sunrise on this screen is: 0 in the dark, 1 when the alarm rings, None when there is none.
        It is off until somebody chooses it, and only runs where StandBy is open. After the alarm it stays light for 10 minutes."""
        now, screen = now or time.time(), self.screen(screen)
        long = self.look(screen)["sunrise"] * 60
        if not long or now - self.seen.get(screen, 0) > 60:
            return None
        if 0 <= now - self.rises.get(screen, 0) < 600:
            return 1.0
        if alarm and 0 < alarm - now <= long:
            self.rises[screen] = alarm
            return round(1 - (alarm - now) / long, 3)
        self.rises.pop(screen, None)                # the alarm was switched off
        return None

    def feel(self, light=None, near=None, push=None):
        """Sensors of the phone: a hand over it, a bump against the table or a lamp that goes on wakes the screen."""
        now = {"light": light, "near": near, "push": push}
        was, self.last = self.last, now
        fresh, self.felt = time.time() - self.felt < 15, time.time()        # what it felt long ago says nothing about now
        if not was or not fresh:
            return False
        hand = near is not None and was["near"] is not None and near < 1 <= was["near"]
        bump = bool(push and was["push"]) and max(abs(a - b) for a, b in zip(push, was["push"])) > .5
        lamp = light is not None and was["light"] is not None and was["light"] <= 5 and light >= 12
        if hand or bump or lamp:
            self.stirs += 1
        return hand or bump or lamp


# What to ask Open-Meteo for, and what the page makes of the answer.
FORECAST = {"timezone": "auto", "forecast_days": 5, "hourly": "temperature_2m,weather_code,precipitation_probability",
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,is_day",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset"}


def weather(d, text, city="", aqi=None):
    now, day, hour = d["current"], d["daily"], d.get("hourly") or {"time": []}
    return {"city": city, "temp": round(now["temperature_2m"]), "feels": round(now["apparent_temperature"]), "code": now["weather_code"], "day": bool(now.get("is_day", 1)),
            "text": text, "aqi": None if aqi is None else round(aqi), "sunrise": day["sunrise"][0][11:16], "sunset": day["sunset"][0][11:16],
            "days": [{"date": x, "code": day["weather_code"][i], "high": round(day["temperature_2m_max"][i]), "low": round(day["temperature_2m_min"][i]),
                      "rain": day["precipitation_probability_max"][i] or 0} for i, x in enumerate(day["time"])],
            "hours": [{"at": x, "temp": round(hour["temperature_2m"][i]), "code": hour["weather_code"][i], "rain": hour["precipitation_probability"][i] or 0}
                      for i, x in enumerate(hour["time"][:48]) if hour["temperature_2m"][i] is not None]}
