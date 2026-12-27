"""The hub itself: storage, add-ons, connected screens and the music queue."""
from __future__ import annotations

import collections
import importlib.util
import json
import os
import queue
import re
import sys
import threading
import time
import traceback

from .addon import Addon, HubError, MusicSource, PhotoSource, Setting
from .backup import Backups
from .tools import on_this_day
from .update import Update

PLAYS = ["player", "frame"]         # the kinds of screens that can make sound, the first one is taken first
LOOKS = [["mix", "Mix of all"], ["wall", "Side by side"], ["film", "Moving film"], ["cinema", "Cinema"], ["gallery", "Gallery"]]

HUB_SETTINGS = [
    Setting("home", "Name of your home", default="Home"),
    Setting("scene", "Home page", "choice", "world", choices=[["world", "The earth"], ["photos", "Your photos"]]),
    Setting("look", "Photo style", "choice", "mix", choices=LOOKS),
    Setting("whole", "Show whole photos", "toggle", True, help="Off: photos fill the screen, and their edges may be cut off."),
    Setting("order", "Order of the photos", "choice", "mix", choices=[["mix", "Mixed"], ["date", "By date, oldest first"]]),
    Setting("seconds", "Seconds per photo", "number", 14, low=4, high=3600),
    Setting("clock", "Clock on the photos", "toggle", True),
    Setting("captions", "Date and place on the photos", "toggle", True),
    Setting("video", "Video of YouTube on the photos", "toggle", False, help="Off: only the name of the song and its buttons. Tap the name to see the video, for example to skip an advert."),
    Setting("memories", "On this day: photos from earlier years more often", "toggle", True),
    Setting("often", "Favourites and new photos more often", "toggle", True, help="Tap a photo on the photo frame to make it a favourite. New: from the last 7 days."),
    Setting("night", "Dim the photos at night", "toggle", True),
    Setting("night_level", "How dark at night", "choice", "dim", choices=[["soft", "Slightly dim"], ["dim", "Dim"], ["dark", "Very dark"], ["black", "Black"]]),
    Setting("night_from", "Dim from (hour)", "number", 22, low=0, high=23.75),
    Setting("night_to", "Dim until (hour)", "number", 6, low=0, high=23.75),
]


class Store:
    """A small dict kept in a JSON file. Safe to use from several threads."""

    def __init__(self, path):
        self.path, self.lock = path, threading.RLock()
        try:
            with open(path, encoding="utf-8") as f:
                self.values = json.load(f)
        except FileNotFoundError:
            self.values = {}
        except ValueError:
            os.replace(path, path + ".broken")      # keep it, so nothing is lost for good
            self.values = {}

    def get(self, key, default=None):
        with self.lock:
            return self.values.get(key, default)

    def set(self, key, value):
        with self.lock:
            self.values[key] = value
            self.save()

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.values, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)


class Music:
    """The queue. The sound itself comes from the browser that is picked as speaker."""

    def __init__(self, hub):
        self.hub, self.lock = hub, threading.RLock()
        self.queue, self.index, self.playing = [], 0, False
        self.volume = hub.config.get("volume", 60)
        self.before = 0             # the volume before it was muted
        self.sleep_at, self.fade = 0, 1
        self.position = self.duration = 0.0
        self.turn = 0               # goes up with every new song, so late reports about an old one are ignored
        self.seek = None
        self.speaker, self.away = None, 0            # away: since when the page that played is closed
        self.error = ""
        self.failed = 0
        self.moved = 0              # when the song last got further
        self.hushed = None          # the song that waits for the end of a chime
        self.kept = hub.store("music")          # the list, the favourites and what was played, also after a restart
        self.queue = [t for t in self.kept.get("queue", []) if isinstance(t, dict)]
        self.index = max(0, min(len(self.queue) - 1, int(self.kept.get("index", 0))))

    @property
    def similar(self):
        return self.hub.config.get("similar", True)

    def keep(self):
        if self.kept.get("queue", []) != self.queue or self.kept.get("index", 0) != self.index:
            with self.kept.lock:
                self.kept.values.update(queue=list(self.queue), index=self.index)
                self.kept.save()

    @staticmethod
    def same(a, b):
        return a.get("id") == b.get("id") and a.get("source") == b.get("source")

    def lists(self):
        return {"liked": self.kept.get("liked", []), "lately": self.kept.get("lately", [])}

    def like(self, t):
        """A favourite: a song or a playlist. The second time takes it away."""
        if t.get("list"):
            source = self.hub.addon(str(t.get("source", "")))
            if not isinstance(source, MusicSource) or not re.fullmatch(r"[\w-]{1,80}", str(t.get("id", ""))):
                raise HubError("This is not a playlist")
            art = str(t.get("art") or "")
            t = {"id": t["id"], "title": str(t.get("title", ""))[:300], "artist": str(t.get("artist", ""))[:300], "art": art if re.match(r"https?://|/(?!/)", art) else "", "source": source.id, "list": True}
        else:
            t = self.hub.check_track(t)
        liked = self.lists()["liked"]
        rest = [x for x in liked if not self.same(x, t)]
        self.kept.set("liked", rest if len(rest) < len(liked) else [t, *rest][:100])

    def played(self):
        now = {k: v for k, v in self.queue[self.index].items() if k != "auto"}
        lately = self.lists()["lately"]
        if not lately or not self.same(lately[0], now):
            self.kept.set("lately", [now, *(x for x in lately if not self.same(x, now))][:30])
            self.hub.emit("favourites", {})

    def hush(self, on):
        """A timer, an alarm or a message with a sound: the music waits, and goes on afterwards unless somebody touched it."""
        with self.lock:
            if on and self.playing:
                self.playing, self.hushed = False, self.turn
            elif not on and self.hushed == self.turn and not self.playing and self.queue:
                self.playing, self.hushed, self.moved = True, None, time.time()
            else:
                return
        self.tell()

    def play_liked(self, key):
        """Favourites by name, for an alarm: "songs" for all songs, or "source id" for one song or playlist."""
        liked = self.lists()["liked"]
        songs = [t for t in liked if not t.get("list")]
        one = next((t for t in liked if key == f"{t.get('source')} {t.get('id')}"), None)
        if one and one.get("list"):
            source = self.hub.addon(one["source"])
            songs = self.hub._guard(source, lambda: source.songs_of(one["id"]), []) if self.hub.is_on(source) else []
            songs = [dict(t, source=source.id) for t in songs or []]
        elif one:
            songs = [one]
        elif key != "songs":
            songs = []
        if songs:
            self.command("play", {"tracks": songs})

    def refill(self):
        """The last song plays: songs that fit go after it."""
        with self.lock:
            if not (self.similar and self.playing and self.queue and self.index == len(self.queue) - 1):
                return
            turn, last = self.turn, self.queue[self.index]
        source = self.hub.addons.get(last.get("source"))
        if not isinstance(source, MusicSource) or type(source).similar is MusicSource.similar or not self.hub.is_on(source):
            return
        found = self.hub._guard(source, lambda: source.similar(last), []) or []
        with self.lock:
            if turn != self.turn or self.index != len(self.queue) - 1:
                return              # somebody chose something else in the meantime
            new = [dict(t, source=source.id) for t in found if not any(self.same(dict(t, source=source.id), q) for q in self.queue)][:20]
            self.queue += [dict(self.hub.check_track(t), auto=True) for t in new]
            drop = max(0, self.index - 50)          # it can go on for days
            self.queue, self.index = self.queue[drop:], self.index - drop
        if new:
            self.tell()

    def stuck(self):
        """A player of a music service that does not get anywhere, also not after the longest adverts."""
        with self.lock:
            waits = self.playing and self.queue and self.speaker and self.queue[self.index].get("play", {}).get("type") == "script" and self.speaker in [s["id"] for s in self.hub.screens()]
            if not waits or not self.moved or time.time() - self.moved < 90:
                return
            self.moved, body = time.time(), {"turn": self.turn, "speaker": self.speaker, "error": "This song does not start", "skip": True}
        self.report(body)

    def lost(self):
        """The page that played was closed. After half a minute this is a pause, so that nothing says "playing" in a silent house. Play goes on from there."""
        with self.lock:
            if not self.playing or not self.speaker or self.speaker in [s["id"] for s in self.hub.screens()]:
                self.away = 0
                return
            self.away = self.away or time.time()
            if time.time() - self.away < 30:            # it may only have lost the Wi-Fi for a moment
                return
            self.playing, self.speaker, self.away = False, None, 0
        self.tell()

    def state(self):
        with self.lock:
            return {"similar": self.similar, "liked": [[t.get("source"), t.get("id")] for t in self.lists()["liked"]], "queue": self.queue, "index": self.index, "playing": self.playing, "volume": self.volume,
                    "position": self.position, "duration": self.duration, "turn": self.turn, "seek": self.seek,
                    "speaker": self.speaker, "error": self.error, "sleep_at": self.sleep_at, "screens": self.hub.screens()}

    def tell(self):
        with self.lock:
            self.keep()
        self.hub.emit("music", self.state())

    def pick_speaker(self):
        """Keep the chosen speaker while it is connected, else take a screen that shows the photo frame."""
        screens = self.hub.screens()
        if self.speaker not in [s["id"] for s in screens]:
            able = sorted((s for s in screens if s["kind"] in PLAYS), key=lambda s: PLAYS.index(s["kind"]))
            self.speaker = able[0]["id"] if able else None

    def go(self, index):
        self.index, self.position, self.duration, self.seek, self.error = index, 0.0, 0.0, None, ""
        self.turn += 1
        self.playing, self.moved = True, time.time()
        self.pick_speaker()
        if index == len(self.queue) - 1:
            threading.Thread(target=self.refill, daemon=True).start()

    def command(self, name, body):
        with self.lock:
            if name in ("pause", "resume", "clear"):
                self.hushed = None
            if name == "play":
                tracks = [self.hub.check_track(t) for t in (body.get("tracks") or [])[:500]]
                if not tracks:
                    raise HubError("Nothing to play")
                self.queue, self.failed = tracks, 0
                self.go(max(0, min(len(tracks) - 1, int(body.get("index", 0)))))
            elif name == "now":             # this song at once. What was chosen stays after it, what came by itself goes.
                track = self.hub.check_track(body.get("track") or {})
                past, coming = self.queue[:self.index + 1], [t for t in self.queue[self.index + 1:] if not t.get("auto")]
                self.queue, self.failed = [*past, track, *coming], 0
                self.go(len(past))
            elif name == "add":             # after what was chosen, before what came by itself
                tracks = [self.hub.check_track(t) for t in (body.get("tracks") or [body.get("track") or {}])[:100]]
                at = next((i for i in range(self.index + 1, len(self.queue)) if self.queue[i].get("auto")), len(self.queue))
                empty = not self.queue
                self.queue[at:at] = tracks
                if empty:
                    self.go(0)
            elif name == "remove" and 0 <= int(body.get("index", -1)) < len(self.queue):
                at, on = int(body["index"]), self.playing
                if len(self.queue) == 1:
                    return self.command("clear", {})
                del self.queue[at]
                if at < self.index:
                    self.index -= 1
                elif at == self.index:
                    self.go(min(at, len(self.queue) - 1))
                    self.playing = on
            elif name == "like":
                self.like(body.get("track") or {})
                self.hub.emit("favourites", {})
            elif name == "similar":
                self.hub.config.set("similar", bool(body.get("on")))
                if body.get("on"):
                    threading.Thread(target=self.refill, daemon=True).start()
                else:
                    self.queue = [t for i, t in enumerate(self.queue) if i <= self.index or not t.get("auto")]
            elif name == "jump" and 0 <= int(body.get("index", -1)) < len(self.queue):
                self.go(int(body["index"]))
            elif name == "resume" and self.queue:
                self.pick_speaker()
                self.playing, self.error, self.moved = True, "", time.time()
            elif name == "pause":
                self.playing = False
            elif name == "next":
                self.step(1)
            elif name == "prev":
                if self.position > 5 or self.index == 0:
                    self.go(self.index)
                else:
                    self.step(-1)
            elif name == "seek":
                self.position = max(0.0, float(body.get("position", 0)))
                self.seek = {"to": self.position, "n": time.time()}
            elif name == "volume":
                self.volume = max(0, min(100, int(body.get("volume", 60))))
                self.hub.config.set("volume", self.volume)
            elif name == "mute":
                if self.volume:
                    self.before, self.volume = self.volume, 0
                else:
                    self.volume = self.before or 60
                self.hub.config.set("volume", self.volume)
            elif name == "sleep":
                minutes = max(0, min(600, int(body.get("minutes", 0))))
                self.sleep_at = time.time() + minutes * 60 if minutes else 0
            elif name == "speaker":
                if body.get("id") not in [s["id"] for s in self.hub.screens()]:
                    raise HubError("That screen is not open any more")
                self.speaker = body["id"]
            elif name == "clear":
                self.queue, self.index, self.playing, self.position, self.duration = [], 0, False, 0.0, 0.0
                self.turn, self.sleep_at = self.turn + 1, 0
            else:
                raise HubError("Not possible right now", 409)
        self.tell()

    def doze(self):
        """Sleep timer: fade out, stop, and put the volume back for next time."""
        with self.lock:
            if not self.sleep_at or time.time() < self.sleep_at:
                return
            self.sleep_at, loud = 0, self.volume
        for i in range(7, -1, -1):
            with self.lock:
                if not self.playing or self.volume != loud * (i + 1) // 8:
                    break               # somebody is still awake and touched the controls
                self.volume = loud * i // 8
                if not i:
                    self.playing, self.volume = False, loud
            self.tell()
            time.sleep(self.fade if i else 0)
        else:
            return
        self.tell()

    def step(self, by):
        if 0 <= self.index + by < len(self.queue):
            self.go(self.index + by)
        else:
            self.playing = False

    def report(self, body):
        """The speaker tells how far it is."""
        with self.lock:
            if body.get("turn") != self.turn or body.get("speaker") != self.speaker:
                return
            if body.get("error"):
                self.error, self.failed = str(body["error"])[:200], self.failed + 1
                # Try the next song, but do not race through the whole queue when nothing works.
                if body.get("skip") and self.failed < 4 and self.index + 1 < len(self.queue):
                    message = self.error
                    self.step(1)
                    self.error = message
                else:
                    self.playing = False
            elif body.get("late"):
                where = next((s["name"] for s in self.hub.screens() if s["id"] == self.speaker), "The screen")
                self.error = f"{where} has not started this song yet"
            elif body.get("ended"):
                self.failed = 0
                self.step(1)
            else:
                if "position" in body:
                    if float(body.get("position") or 0) != self.position:
                        self.moved = time.time()
                    self.position, self.duration = float(body.get("position") or 0), float(body.get("duration") or 0)
                if self.position > 5 and self.queue:
                    self.failed, self.error = 0, ""
                    self.played()
                elif self.position and self.error.endswith(" has not started this song yet"):
                    self.error = ""
                    return self.tell()
                if isinstance(body.get("playing"), bool) and body["playing"] != self.playing:
                    self.playing = body["playing"]      # paused with the buttons of an embedded player
                else:
                    return self.hub.emit("position", {"position": self.position, "duration": self.duration})
        self.tell()


class Screens:
    """How bright the photo frames are, whether it is night, and whether the photos stand still."""

    def __init__(self, hub):
        self.hub, self.lock = hub, threading.RLock()
        self.room = None            # from a screen with a light sensor: {"bright": bool, "own": it dims itself at night}
        self.said = None
        self.load()

    def load(self):
        saved = self.hub.config.get("screens", {})
        self.brightness, self.paused = saved.get("brightness", 100), saved.get("paused", False)
        self.choice, self.until = saved.get("choice"), saved.get("until", 0)    # night picked by hand: True, False or None

    def planned(self, now):
        s, t = self.hub.hub_settings(), time.localtime(now)
        hour, a, b = t.tm_hour + t.tm_min / 60, s["night_from"], s["night_to"]
        return bool(s["night"]) and (hour >= a or hour < b if a > b else a <= hour < b)

    @staticmethod
    def next_time(hour, now):
        """The next moment the clock shows this hour. Correct on days when the clock changes too."""
        t = time.localtime(now)
        for day in (0, 1):
            at = time.mktime((t.tm_year, t.tm_mon, t.tm_mday + day, int(hour), round(hour % 1 * 60), 0, 0, 0, -1))
            if at > now:
                return at
        return now + 86400

    def night(self, now=None):
        now = now or time.time()
        with self.lock:
            if self.choice is not None and now >= self.until:
                self.choice = None          # a choice by hand never lasts longer than one night
            return self.planned(now) if self.choice is None else self.choice

    def state(self):
        with self.lock:
            night = self.night()
            return {"brightness": self.brightness, "paused": self.paused, "night": night, "by_hand": self.choice is not None,
                    "until": self.until if self.choice is not None else 0, "level": self.hub.hub_settings()["night_level"], "room": self.room}

    def command(self, body):
        with self.lock:
            if "brightness" in body:
                self.brightness = max(10, min(100, int(body["brightness"])))
            if "paused" in body:
                self.paused = bool(body["paused"])
            if "night" in body:
                now, s = time.time(), self.hub.hub_settings()
                self.choice = None if body["night"] is None or bool(body["night"]) == self.planned(now) else bool(body["night"])
                # Night by hand ends in the morning. Day by hand ends when the coming night begins.
                self.until = self.next_time(s["night_to"] if self.choice else s["night_from"], now)
            self.hub.config.set("screens", {"brightness": self.brightness, "paused": self.paused, "choice": self.choice, "until": self.until})
        self.tell()

    def set_room(self, room):
        if room != self.room:
            self.room = room
            self.tell()

    def tell(self):
        self.said = self.state()
        self.hub.emit("screens", self.said)

    def check(self):
        """Tell the open pages when the night begins or ends."""
        if self.state() != self.said:
            self.tell()


class Hub:
    def __init__(self, data_dir):
        self.dir = os.path.abspath(data_dir)
        os.makedirs(os.path.join(self.dir, "addons"), exist_ok=True)
        self._stores, self._clients, self._lock = {}, {}, threading.RLock()
        self._seen = collections.deque(maxlen=200)      # the screens that were open before: one that comes back is not a new one
        self.config = self.store("hub")
        self.marks = self.store("photo_marks")          # hidden photos and favourites, from every source
        self.addons: dict[str, Addon] = {}
        self.problems: dict[str, str] = {}
        self.music = Music(self)
        self.lights = Screens(self)
        self.backups = Backups(self)
        self.notices = {}               # one for each add-on, the newest last
        self.device = None              # in the Android app: the phone the hub runs on
        self.update = Update(self)

    # -- storage and settings ------------------------------------------------
    def store(self, name):
        with self._lock:
            if name not in self._stores:
                self._stores[name] = Store(os.path.join(self.dir, name + ".json"))
            return self._stores[name]

    def path(self, *parts):
        """A folder inside the data folder, made when it does not exist yet."""
        p = os.path.join(self.dir, *parts)
        os.makedirs(p, exist_ok=True)
        return p

    def hub_settings(self):
        saved = self.config.get("settings", {})
        return {s.key: saved.get(s.key, s.default) for s in HUB_SETTINGS}

    def addon_settings(self, id):
        return self.config.get("addons", {}).get(id, {}).get("settings", {})

    only = None         # the Android app as a screen of another hub: the add-ons that still work. Everything else rests, and nothing is deleted.

    def only_run(self, ids):
        """These add-ons and no others, or with None all of them again, as they were switched on."""
        was = self.active()
        if ids is not None and self.music.playing:
            self.music.command("pause", {})
        self.only = ids
        now = self.active()
        for a in was:
            if a not in now:
                self._guard(a, a.stop)
        for a in now:
            if a not in was:
                self._guard(a, a.start)

    def is_on(self, addon):
        if self.only is not None:
            return addon.id in self.only
        return self.config.get("addons", {}).get(addon.id, {}).get("on", addon.enabled)

    @staticmethod
    def _merge(fields, saved, new):
        out = dict(saved)
        for s in fields:
            if s.key in new and not (s.kind == "secret" and new[s.key] == ""):      # empty secret = keep the old one
                out[s.key] = s.clean(new[s.key]) if new[s.key] is not None else s.default
        if any(s.kind == "address" and saved.get(s.key) and out.get(s.key) != saved[s.key] for s in fields):
            for s in fields:
                if s.kind == "secret" and not new.get(s.key):
                    out.pop(s.key, None)
        return out

    def save_hub_settings(self, new):
        try:
            self.config.set("settings", self._merge(HUB_SETTINGS, self.config.get("settings", {}), new))
        except (TypeError, ValueError) as e:
            raise HubError(str(e))
        self.emit("settings", self.hub_settings())
        self.lights.tell()

    def save_addon(self, id, on=None, settings=None):
        addon = self.addons.get(id)
        if not addon:
            raise HubError("No such add-on", 404)
        with self._lock:
            every = dict(self.config.get("addons", {}))
            mine = dict(every.get(id, {}))
            if settings is not None:
                try:
                    mine["settings"] = self._merge(addon.settings, mine.get("settings", {}), settings)
                except (TypeError, ValueError) as e:
                    raise HubError(str(e))
            if on is not None:
                mine["on"] = bool(on)
            every[id] = mine
            was = self.is_on(addon)
            self.config.set("addons", every)
            if was:
                self._guard(addon, addon.stop)
            if self.is_on(addon):
                self.problems.pop(id, None)
                self._guard(addon, addon.start)
        self.emit("cards", {})
        self.emit("photos", {})

    def replace(self, files):
        """Take over the settings from a backup. Data the backup does not know about stays."""
        with self._lock:
            for addon in self.active():
                self._guard(addon, addon.stop)
            for name, values in files.items():
                if "/" in name:                         # belongs to an add-on that reads it when it starts
                    path = os.path.join(self.path(name.split("/")[0]), name.split("/")[1] + ".json")
                    with open(path + ".tmp", "w", encoding="utf-8") as f:
                        json.dump(values, f, ensure_ascii=False, indent=1)
                    os.replace(path + ".tmp", path)
                    continue
                store = self.store(name)
                with store.lock:
                    store.values = values
                    store.save()
            with self.lights.lock:
                self.lights.load()
            self.music.volume = self.config.get("volume", 60)
            self.problems = {k: v for k, v in self.problems.items() if k not in self.addons}
            for addon in self.active():
                self._guard(addon, addon.start)
        self.emit("settings", self.hub_settings())
        self.lights.tell()
        self.music.tell()
        self.emit("cards", {})
        self.emit("photos", {})

    # -- add-ons -------------------------------------------------------------
    def load_addons(self):
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "addons")
        for folder, prefix in ((here, "homehub.addons."), (os.path.join(self.dir, "addons"), "homehub_user.")):
            for entry in sorted(os.listdir(folder)):
                path = os.path.join(folder, entry)
                name = entry[:-3] if entry.endswith(".py") else entry
                if os.path.isdir(path):
                    path = os.path.join(path, "__init__.py")
                if name.startswith(("_", ".")) or not path.endswith(".py") or not os.path.isfile(path):
                    continue
                try:
                    self._load(prefix + name, path)
                except Exception as e:      # a broken add-on must never stop the hub
                    traceback.print_exc()
                    self.problems[name] = f"Could not be loaded: {e}"
        for addon in self.addons.values():
            if self.is_on(addon):
                self._guard(addon, addon.start)
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        while True:
            for job in (self.lights.check, self.music.doze, self.music.stuck, self.music.lost, self.backups.daily):
                try:
                    job()
                except Exception:
                    traceback.print_exc()
            time.sleep(5)

    def _load(self, module_name, path):
        spec = importlib.util.spec_from_file_location(module_name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        for cls in list(vars(module).values()):
            if isinstance(cls, type) and issubclass(cls, Addon) and cls.__module__ == module_name and cls.id:
                if not re.fullmatch(r"[a-z][a-z0-9_]{1,30}", cls.id):
                    raise ValueError(f"'{cls.id}' cannot be used as an id")
                if cls.id in self.addons:
                    raise ValueError(f"there is already an add-on with the id '{cls.id}'")
                self.addons[cls.id] = cls(self)

    def _guard(self, addon, fn, default=None):
        try:
            return fn()
        except HubError as e:
            self.problems[addon.id] = str(e)
        except Exception as e:
            traceback.print_exc()
            self.problems[addon.id] = f"{type(e).__name__}: {e}"
        return default

    def active(self, kind=Addon):
        return [a for a in self.addons.values() if isinstance(a, kind) and self.is_on(a)]

    def addon(self, id):
        a = self.addons.get(id)
        if not a or not self.is_on(a):
            raise HubError("This add-on is not switched on", 404)
        return a

    def cards(self):
        out = []
        for a in self.active():
            card = self._guard(a, a.card)
            if card:
                out.append(dict(card, id=a.id, name=a.name, page="/a/" + a.id if a.page else ""))
        return sorted(out, key=lambda c: not c.get("urgent"))

    def describe(self):
        """Everything the settings page needs. Secrets are left out."""
        saved = self.hub_settings()
        return {"hub": [s.public(saved[s.key]) for s in HUB_SETTINGS],
                "addons": [{"id": a.id, "name": a.name, "about": a.about, "on": self.is_on(a),
                            "page": "/a/" + a.id if a.page else "", "problem": self.problems.get(a.id, ""), "kind": getattr(a, "kind", ""),
                            "settings": [s.public(self.addon_settings(a.id).get(s.key, s.default)) for s in a.settings]}
                           for a in self.addons.values()],
                "broken": {k: v for k, v in self.problems.items() if k not in self.addons}}

    # -- photos and music from add-ons ----------------------------------------
    def sources(self, kind):
        """Everything that gives music or photos, on or off, with all that its line on the page needs. Secrets are left out."""
        wanted = {"music": MusicSource, "photos": PhotoSource}.get(kind)
        if not wanted:
            raise HubError("Not found", 404)
        return [{"id": a.id, "name": a.name, "about": a.about, "short": a.short, "icon": a.icon, "on": self.is_on(a), "problem": self.problems.get(a.id, ""),
                 "text": (self._guard(a, a.summary, "") or "") if self.is_on(a) else "", "page": "/a/" + a.id if a.page else "",
                 "sites": [{"name": n, "url": u} for n, u in a.sites], "hosts": list(a.hosts), "finds": getattr(a, "finds", True),
                 "settings": [s.public(self.addon_settings(a.id).get(s.key, s.default)) for s in a.settings]}
                for a in self.addons.values() if isinstance(a, wanted)]

    def photos(self, videos=False):
        own, filler, waiting = [], [], False
        for a in self.active(PhotoSource):
            (filler if a.filler else own).extend({"album": a.name, **p, "id": a.id + "/" + p["id"]} for p in self._guard(a, a.photos, []) or [])
            waiting = waiting or self._guard(a, a.waiting, False)
        hidden, liked, new = self.marks.get("hidden", {}), self.marks.get("liked", {}), time.time() - 7 * 86400
        kept = [[p for p in some if p["id"] not in hidden] for some in (own, filler)]
        for p in kept[0]:
            p.update({k: True for k, on in (("liked", p["id"] in liked), ("fresh", p.get("fresh") or (p.get("taken") or 0) > new)) if on})
        captions, names = self.marks.get("captions", {}), self.celebrated()
        for p in kept[0]:
            caption, people = captions.get(p["id"]) or p.pop("caption", ""), p.pop("people", None) or []
            if caption:
                p["caption"] = caption
            if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", " / ".join([*people, caption]), re.I) for n in names):
                p["party"] = True
        return on_this_day([p for p in kept[0] or ([] if waiting and not own else kept[1]) if videos or not p.get("video")])

    def celebrated(self):
        return [n for a in self.active() for n in self._guard(a, a.celebrated, []) or [] if n]

    def caption_photo(self, id, text):
        """A few words for one photo. Empty takes them away again."""
        text = " ".join(str(text or "").split())[:140]
        if not isinstance(id, str) or id not in [p["id"] for p in self.photos(videos=True)]:
            raise HubError("This photo is gone", 404)
        with self._lock:
            captions = {k: v for k, v in self.marks.get("captions", {}).items() if k != id}
            self.marks.set("captions", {**captions, id: text} if text else captions)
        self.emit("photos", {})

    def mark_photo(self, id, what):
        """From the photo frame: hide a photo or bring it back, or show it more often. The photo itself stays as it is."""
        name, on = {"hide": ("hidden", True), "show": ("hidden", False), "like": ("liked", True), "unlike": ("liked", False)}.get(what, ("", False))
        if not name or not isinstance(id, str):
            raise HubError("Could not read the request")
        if on and id not in [p["id"] for p in self.photos(videos=True)]:
            raise HubError("This photo is gone", 404)
        with self._lock:
            marks = {k: v for k, v in self.marks.get(name, {}).items() if k != id}
            self.marks.set(name, {**marks, id: int(time.time())} if on else marks)
        self.emit("photos", {})

    def photo_moved(self, old, new):
        """The same photo has another name now."""
        with self._lock:
            for name in ("hidden", "liked", "captions"):
                self.marks.set(name, {new if k == old else k: v for k, v in self.marks.get(name, {}).items()})

    def hidden_photos(self):
        """The newest first. Photos that no longer exist, or whose source is off, are left out."""
        hidden = self.marks.get("hidden", {})
        found = {f"{a.id}/{p['id']}": p for a in self.active(PhotoSource) for p in self._guard(a, a.photos, []) or []} if hidden else {}
        return [{"id": id, "ar": found[id]["ar"], "video": bool(found[id].get("video"))} for id in sorted(hidden, key=hidden.get, reverse=True) if id in found]

    def clocks(self):
        return [c for a in self.active() for c in self._guard(a, a.clocks, []) or []]

    def today(self):
        return [str(t)[:60] for a in self.active() for t in self._guard(a, a.today, []) or []][:3]

    def search_music(self, text, only=""):
        out = []
        for a in self.active(MusicSource):
            if only and a.id != only:
                continue
            found = self._guard(a, lambda: a.open_link(text) if "://" in text else a.search(text))
            for t in ([found] if isinstance(found, dict) else found or []):
                out.append(dict(t, source=a.id, source_name=a.name))
        return out[:200]

    def check_track(self, t):
        """Tracks come back from the browser, so keep only what the player needs."""
        play = t.get("play") if isinstance(t, dict) else None
        if not isinstance(play, dict) or play.get("type") not in ("audio", "script"):
            raise HubError("This is not a track")
        source = self.addon(str(t.get("source", "")))
        if not isinstance(source, MusicSource):
            raise HubError("This is not a track")
        for key in ("url", "src"):
            if key in play and not re.match(r"https?://|/(?!/)", str(play[key])):
                raise HubError("This is not a track")
        if play["type"] == "script" and not str(play.get("src", "")).startswith(f"/addon-files/{source.id}/"):
            raise HubError("This is not a track")
        art = str(t.get("art") or "")
        return {"id": str(t.get("id", ""))[:300], "title": str(t.get("title", ""))[:300], "artist": str(t.get("artist", ""))[:300],
                "art": art if re.match(r"https?://|/(?!/)", art) else "", "source": source.id, "play": play}

    # -- something everyone should see -------------------------------------------
    @property
    def notice(self):
        with self._lock:
            return list(self.notices.values())[-1] if self.notices else None

    def show_notice(self, addon, title, text="", sound=False, button="OK", post="", body=None, more=None):
        """Show a message over the photos on every screen, with one button that calls the add-on's route `post`. `more` is a second button: {"label", "post"}."""
        with self._lock:
            self.notices.pop(addon.id, None)
            self.notices[addon.id] = {"addon": addon.id, "title": title, "text": text, "sound": sound, "button": button, "post": post, "body": body or {}, "more": more}
        self.emit("notice", self.notice)
        if sound:
            self.music.hush(True)

    def hide_notice(self, addon):
        with self._lock:
            gone = self.notices.pop(addon.id, None)
        if gone:
            self.emit("notice", self.notice)        # another one may be waiting underneath
            if not any(n["sound"] for n in list(self.notices.values())):
                self.music.hush(False)

    # -- screens that are open now --------------------------------------------
    def connect(self, id, name, kind, own=False):
        """`own`: a page inside the app on the phone the hub runs on. There the music has a player of its own, which stays while the pages change."""
        q = queue.Queue(200)
        with self._lock:
            self._clients[q] = {"id": id, "name": name, "kind": kind, **({"own": True} if own else {})}
        m = self.music
        with m.lock:
            new = id not in self._seen
            self._seen.append(id)
            if m.playing and m.speaker is None:
                m.pick_speaker()                # Play was pressed before a photo frame was open
            elif m.playing and new and kind in PLAYS and m.speaker not in [s["id"] for s in self.screens()]:
                m.speaker = id                  # the page that played was closed, and this frame was opened instead
            elif kind == "player" and any(s["id"] == m.speaker and s.get("own") for s in self.screens()):
                m.speaker = id                  # the photo frame in the app was quicker than the player of the app
        self.music.tell()
        return q

    def disconnect(self, q):
        with self._lock:
            self._clients.pop(q, None)
        self.music.tell()

    def screens(self):
        with self._lock:
            return list({c["id"]: dict(c) for c in self._clients.values() if c["id"]}.values())

    def emit(self, event, data):
        """Send an event to every open page. Add-ons may use their own event names."""
        with self._lock:
            clients = list(self._clients)
        for q in clients:
            try:
                q.put_nowait((event, data))
            except queue.Full:
                pass            # that page is gone or asleep; it asks for the full state when it is back
