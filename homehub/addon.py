"""What an add-on is. This file is the whole interface: see docs/ADDONS.md for a walk-through.

An add-on is a Python file with one class based on Addon. It can do any mix of these:

* show a card on the home page        -> card()
* have its own page                   -> page = "mypage.html"
* answer web requests                 -> @route("GET", "state")
* give photos to the photo frame      -> base it on PhotoSource
* give music to the player            -> base it on MusicSource
* do something in the background      -> start() and stop()
"""
from __future__ import annotations

import inspect
import os
import re
from dataclasses import asdict, dataclass, field


@dataclass
class Setting:
    """One field on the settings page. kind: text, address, folder, secret, number, toggle, choice or cities.

    The value of a secret is never sent back to a browser, only whether it is filled in. When an address
    changes, the add-on's secrets are forgotten, so that a saved key cannot be sent to somebody else's server.
    """
    key: str
    label: str
    kind: str = "text"
    default: object = ""
    help: str = ""
    choices: list = field(default_factory=list)     # [[value, label], ...] for kind="choice"
    low: float | None = None                        # limits for kind="number"
    high: float | None = None

    def clean(self, value):
        """Turn what the browser sent into a value of the right type, or raise ValueError."""
        if self.kind == "toggle":
            return bool(value)
        if self.kind == "number":
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise ValueError(f"{self.label}: type a number")
            if number != number or abs(number) > 1e12:
                raise ValueError(f"{self.label}: not a usable number")
            if (self.low is not None and number < self.low) or (self.high is not None and number > self.high):
                raise ValueError(f"{self.label}: " + (f"use {self.low} to {self.high}" if None not in (self.low, self.high)
                                                      else f"use {self.low} or more" if self.high is None else f"use {self.high} or less"))
            return int(number) if number.is_integer() else number
        if self.kind == "cities":
            if not isinstance(value, list) or not all(isinstance(c, dict) for c in value):
                raise ValueError(f"{self.label}: could not read the list")
            if len(value) > 8:
                raise ValueError(f"{self.label}: 8 is the most that fits on a screen")
            out = [{k: " ".join(str(c.get(k) or "").split())[:60] for k in ("name", "region", "zone")} for c in value]
            if not all(c["name"] and re.fullmatch(r"[A-Za-z][\w+-]*(/[\w+-]+){0,2}", c["zone"], re.A) for c in out):
                raise ValueError(f"{self.label}: a city needs a name and a time zone")
            return out
        value = str(value).strip()
        if len(value) > 2000:
            raise ValueError(f"{self.label}: too long")
        if self.kind == "address" and value and not value.startswith(("http://", "https://")):
            raise ValueError(f"{self.label}: start with http:// or https://")
        if self.kind == "folder" and value.startswith(("\\\\", "//")):
            # Windows would sign in to that computer, whoever it belongs to.
            raise ValueError(f"{self.label}: a network folder needs a drive letter or a mount first")
        if self.kind == "choice" and value not in [str(c[0]) for c in self.choices]:
            raise ValueError(f"{self.label}: pick one of the choices")
        return value

    def public(self, value):
        d = asdict(self)
        if self.kind == "secret":
            d["filled"], d["value"] = bool(value), ""
        else:
            d["value"] = value
        return d


class HubError(Exception):
    """Raise this for a problem the person can fix. The text is shown to them as it is."""

    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def route(method, path):
    """Answer requests to /api/addons/<id>/<path>. The function gets the request and returns
    a dict or list (sent as JSON), a string, a Response, or None for a plain "ok"."""
    def mark(fn):
        fn._route = (method.upper(), path.strip("/"))
        return fn
    return mark


class Addon:
    id = ""             # short, lower case, no spaces: used in addresses and file names
    name = ""
    about = ""          # one sentence for the settings page
    enabled = True      # on after a fresh install?
    settings: list[Setting] = []
    page = ""           # an HTML file next to the add-on; opens at /a/<id>

    def __init__(self, hub):
        self.hub = hub
        self.data = hub.store("addon-" + self.id)       # a dict-like file for the add-on's own data

    # -- override these ----------------------------------------------------
    def start(self):
        """Called when the hub starts, when the add-on is switched on and after its settings change."""

    def stop(self):
        """Called when the add-on is switched off, and before start() is called again."""

    def card(self):
        """What to show on the home page, or None. See docs/ADDONS.md for the fields."""
        return None

    def trouble(self):
        """One sentence when something needs attention, else an empty text. Shown by the Status add-on. Must be quick."""
        return ""

    def clocks(self):
        """Clocks for the photo frames: a list of {"name": "London", "zone": "Europe/London"}."""
        return []

    def today(self):
        """What is special about today, for under the date on the photo frames: a list of short texts such as "Diwali"."""
        return []

    def celebrated(self):
        """The names of the people whose day it is, such as "Maya". Photos of them come up more often today."""
        return []

    # -- use these ---------------------------------------------------------
    def setting(self, key):
        for s in self.settings:
            if s.key == key:
                return self.hub.addon_settings(self.id).get(key, s.default)
        raise KeyError(key)

    def routes(self):
        for _, fn in inspect.getmembers(self, callable):
            if hasattr(fn, "_route"):
                yield fn._route, fn

    @property
    def folder(self):
        return os.path.dirname(os.path.abspath(inspect.getfile(type(self))))


class PhotoSource(Addon):
    """Gives photos to the photo frame."""
    filler = False      # only shown while no other add-on has photos
    kind, icon = "photos", "photo"
    short = ""          # a few words for its line on the page with photos
    sites, hosts = (), ()

    def summary(self):
        """What its line on the page with photos says while it is on."""
        n = len(self.photos())
        return f"{n} photo" + "s" * (n != 1)

    def waiting(self):
        """True while photos are on their way, so that nothing else is shown in their place for a moment."""
        return False

    def photos(self):
        """A list of {"id": str, "ar": width/height, "taken": unix time or 0, "place": str}.

        "album": str lets every screen choose what it shows; without it, that is the name of the add-on.
        "people": ["Maya"] names who is on it, "caption": str is shown with the date.
        "live": True says that video() has a few moving seconds for this photo.
        "video": seconds makes it a video instead of a photo. Only the photo frame gets those."""
        return []

    def photo(self, id, width):
        """The picture as JPEG bytes, about `width` pixels wide, or None when it is gone."""
        return None

    def video(self, id):
        """The path of an MP4 or MOV file, or None."""
        return None


class MusicSource(Addon):
    """Gives music to the player. A track is a dict:

    {"id": str, "title": str, "artist": str, "art": address of a picture or "",
     "play": {"type": "audio", "url": "..."}}                        plain sound the browser can play
     "play": {"type": "script", "src": "...", ...}}                  your own player, see docs/ADDONS.md
    """
    kind, icon = "music", "music"
    short = ""          # a few words for its line on the music page, such as "Songs and playlists"
    sites = ()          # where people find a link to paste: (("Spotify", "https://open.spotify.com"),)
    hosts = ()          # links from these addresses are for this add-on, so the page can offer to switch it on

    def summary(self):
        """What its line on the music page says while it is on, such as "3 stations"."""
        return ""

    def search(self, text):
        """Tracks that fit the text. An empty text means: something to start with."""
        return []

    def open_link(self, link):
        """The track for a pasted link, a list of tracks, or None when the link is not for this add-on."""
        return None

    def songs_of(self, id):
        """The songs of a playlist of this source."""
        return []

    def similar(self, track):
        """Tracks that fit after this one, for when the list ends."""
        return []
