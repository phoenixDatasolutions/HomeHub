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
PAGES = ["clock", "widgets", "photos", "timers"]
CHOICES = {"face": FACES, "color": COLORS, "page": PAGES, "left": WIDGETS, "right": WIDGETS, "seconds": [False, True], "hour24": [False, True],
           "red": ["auto", "never", "always"], "sleep": [0, 1, 5, 15, 60], "sleep_when": ["dark", "always"]}
START = {"face": "digital", "color": "lamp", "page": "clock", "left": "clock", "right": "weather", "seconds": False, "hour24": False, "red": "auto", "sleep": 0, "sleep_when": "dark"}


class Bedside:
    def __init__(self, folder):
        self.file, self.lock = os.path.join(str(folder), "standby.json"), threading.RLock()
        self.data = {"looks": {}, "watch": {"from": 0, "sum": 0, "laps": []}}
        try:
            with open(self.file, encoding="utf-8") as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.stirs, self.last = 0, None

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

    def feel(self, light=None, near=None, push=None):
        """Sensors of the phone: a hand over it, a bump against the table or a lamp that goes on wakes the screen."""
        now = {"light": light, "near": near, "push": push}
        was, self.last = self.last, now
        if not was:
            return False
        hand = near is not None and was["near"] is not None and near < 1 <= was["near"]
        bump = bool(push and was["push"]) and max(abs(a - b) for a, b in zip(push, was["push"])) > .5
        lamp = light is not None and was["light"] is not None and was["light"] <= 5 and light >= 12
        if hand or bump or lamp:
            self.stirs += 1
        return hand or bump or lamp
