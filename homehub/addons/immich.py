"""Photos from an Immich server (https://immich.app). Only reads, never changes anything there."""
import datetime
import io
import re
import threading
import time

from homehub.addon import HubError, PhotoSource, Setting
from homehub.tools import fetch, fetch_json, is_screenshot, thumbnail, years_back

BATCH = 250


class Immich(PhotoSource):
    id = "immich"
    name = "Immich"
    about = "Shows photos from your own Immich server: everything, your favourites or one album."
    enabled = False
    icon, short = "server", "From your own photo server"
    settings = [
        Setting("address", "Address of Immich", "address", help="For example http://192.168.1.10:2283"),
        Setting("key", "API key", "secret", help="Make one in Immich under Account settings, API keys. It needs only: asset.read, asset.view, album.read."),
        Setting("which", "Which photos", "choice", "favourites", choices=[["favourites", "Favourites"], ["album", "One album"], ["all", "Everything"]]),
        Setting("album", "Name of the album", help="Only used for One album"),
        Setting("skip_shots", "Leave out screenshots", "toggle", True),
    ]

    def start(self):
        self.items, self.run = {}, object()
        threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None

    def ask(self, path, body=None):
        if not self.setting("address") or not self.setting("key"):
            raise HubError("Fill in the address and the API key")
        return fetch_json(self.setting("address").rstrip("/") + path, body, {"x-api-key": self.setting("key"), "Accept": "application/json"}, 20)

    def watch(self, run):
        while self.run is run:
            try:
                self.load()
                self.hub.problems.pop(self.id, None)
                wait = 3 * 3600         # then take another random handful
            except HubError as e:
                self.hub.problems[self.id], wait = str(e), 60
            for _ in range(wait):
                if self.run is not run:
                    return
                time.sleep(1)

    def load(self):
        body = {"type": "IMAGE", "size": BATCH, "withExif": True}
        if self.setting("which") == "favourites":
            body["isFavorite"] = True
        elif self.setting("which") == "album":
            wanted = self.setting("album").lower()
            album = next((a for a in self.ask("/api/albums") if a.get("albumName", "").lower() == wanted), None)
            if not album:
                raise HubError("There is no album with this name in Immich")
            body["albumIds"] = [album["id"]]
        items = {}
        for a in self.ask("/api/search/random", body) + self.earlier(body):
            ex = a.get("exifInfo") or {}
            w, h = ex.get("exifImageWidth") or 3, ex.get("exifImageHeight") or 4
            if str(ex.get("orientation")) in ("5", "6", "7", "8"):
                w, h = h, w
            if self.setting("skip_shots") and is_screenshot(a.get("originalFileName") or "", ex.get("make"), w / h):
                continue
            try:
                taken = time.mktime(time.strptime((a.get("localDateTime") or a.get("fileCreatedAt") or "")[:19], "%Y-%m-%dT%H:%M:%S"))
            except (ValueError, OverflowError):
                taken = 0
            if re.fullmatch(r"[0-9a-f\-]{36}", a.get("id", "")):
                items[a["id"]] = {"ar": round(w / h, 3), "taken": int(taken), "place": ex.get("city") or ""}
        if not items:
            raise HubError("Immich has no photos that fit this choice")
        self.items = items
        self.hub.emit("photos", {})

    def earlier(self, body):
        """This day in the last 15 years, which a random handful would mostly miss."""
        out = []
        for day, years in years_back(datetime.date.today()).items():
            if years > 15:
                continue
            start = datetime.datetime.combine(day, datetime.time()).astimezone(datetime.timezone.utc)
            when = [(start + datetime.timedelta(n)).strftime("%Y-%m-%dT%H:%M:%S.000Z") for n in (0, 1)]
            try:
                out += self.ask("/api/search/metadata", dict(body, size=20, takenAfter=when[0], takenBefore=when[1]))["assets"]["items"]
            except (HubError, KeyError, TypeError):
                break                       # another version of Immich, so do without
        return out

    def waiting(self):
        return bool(self.setting("address") and self.setting("key"))        # somebody wants their own photos here, also while Immich is away

    def photos(self):
        return [dict(v, id=k) for k, v in self.items.items()]

    def photo(self, id, width):
        if id not in self.items:
            return None
        address = f"{self.setting('address').rstrip('/')}/api/assets/{id}/thumbnail?size=preview"
        return thumbnail(self.hub.path("cache", "immich"), id,
                         lambda: io.BytesIO(fetch(address, headers={"x-api-key": self.setting("key")}, timeout=20)), min(width, 1600))
