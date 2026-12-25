"""Internet radio. Any station with a direct stream address works."""
import hashlib
import urllib.parse

from homehub.addon import HubError, MusicSource, route


class Radio(MusicSource):
    id = "radio"
    name = "Internet radio"
    about = "Keep a list of radio stations and play them like any song."
    page = "radio.html"
    icon, short = "radio", "Stations from all over the world"

    def summary(self):
        n = len(self.stations())
        return f"{n} station" + "s" * (n != 1) if n else "No stations yet"

    def stations(self):
        return self.data.get("stations", [])

    def track(self, s):
        return {"id": s["id"], "title": s["name"], "artist": "Radio", "art": "", "play": {"type": "audio", "url": s["url"], "live": True}}

    def search(self, text):
        return [self.track(s) for s in self.stations() if text.lower() in s["name"].lower()]

    @route("GET", "list")
    def list(self, req):
        return self.stations()

    @route("POST", "add")
    def add(self, req):
        b = req.json()
        name, url = str(b.get("name", "")).strip()[:80], str(b.get("url", "")).strip()[:500]
        if not name or urllib.parse.urlsplit(url).scheme not in ("http", "https"):
            raise HubError("Give the station a name and an address that starts with http:// or https://")
        id = hashlib.sha256(url.encode()).hexdigest()[:12]
        self.data.set("stations", [s for s in self.stations() if s["id"] != id] + [{"id": id, "name": name, "url": url}])

    @route("POST", "remove")
    def remove(self, req):
        id = req.json().get("id")
        self.data.set("stations", [s for s in self.stations() if s["id"] != id])
