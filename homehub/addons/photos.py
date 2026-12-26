"""Photos from a folder on this computer, plus the ones people add from their phone."""
import datetime
import hashlib
import io
import json
import os
import random
import threading
import time
import uuid

from PIL import Image, ImageOps

from homehub.addon import HubError, PhotoSource, Setting, route
from homehub import clips, tools
from homehub.tools import closed, is_screenshot, thumbnail, years_back

KINDS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff")
IPHONE = (".heic", ".heif")
LIVE = 6                    # the moving part of a Live Photo is never longer than this, in seconds
MAX_UPLOAD = 60 * 1024 ** 2
MOST = 30000                # files to look at
SHOWN = 3000                # photos on the frame. When there are more, it gets others every day


def look_at(path):
    """Shape and date of a picture. Reads the header only, so it is quick."""
    with Image.open(path) as im:
        w, h = im.size
        exif = im.getexif()
        if exif.get(274, 1) >= 5:               # turned on its side
            w, h = h, w
        more = exif.get_ifd(0x8769)
        when, note = more.get(36867) or exif.get(306) or "", more.get(37510) or b""
        shot = is_screenshot(os.path.basename(path), exif.get(271), w / h, note.decode("latin-1") if isinstance(note, bytes) else note)
    try:
        taken = time.mktime(time.strptime(str(when)[:19], "%Y:%m:%d %H:%M:%S"))
    except (ValueError, OverflowError):
        taken = 0
    return {"ar": round(w / h, 3), "taken": int(taken), **({"shot": True} if shot else {})}


class Photos(PhotoSource):
    id = "photos"
    name = "Your photos"
    about = "Shows the pictures in a folder, and lets anyone at home add photos from their phone."
    page = "photos.html"
    short = "From your phone, or from a folder"
    settings = [Setting("folder", "Extra folder with photos", "folder", help="For example D:\\Pictures or /home/me/Pictures. Subfolders count too. "
                                                                   "Nothing in it is ever changed."),
                Setting("videos", "Show videos too, without sound", "toggle", True),
                Setting("skip_shots", "Leave out screenshots", "toggle", True),
                Setting("live", "Live Photos move for a moment", "toggle", True)]

    def summary(self):
        return self.card()["value"]

    def start(self):
        self.found, self.unread, self.shots, self.run = {}, 0, 0, object()
        self.known, self.busy, self.looked = None, threading.Lock(), False
        threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None

    @property
    def added(self):
        return self.hub.path("photos")

    def watch(self, run):
        while self.run is run:
            self.scan(run)
            for _ in range(300):
                if self.run is not run:
                    return
                time.sleep(1)

    @property
    def index(self):
        return os.path.join(self.hub.path("cache", "photos"), "index.json")

    def scan(self, run=None):
        with self.busy:                             # an upload may come while the folder is being looked at
            self.look_around(run)

    def look_around(self, run):
        if self.known is None:
            try:
                with open(self.index, encoding="utf-8") as f:
                    self.known = json.load(f)
            except (OSError, ValueError):
                self.known = {}
            if self.data.get("known"):          # kept here by earlier versions
                self.data.set("known", {})
        known, found, fresh, unread, shots, shown = self.known, {}, {}, 0, 0, time.time()
        kinds = KINDS + IPHONE if tools.HEIC else KINDS
        for folder in filter(None, (self.added, self.setting("folder"))):
            for base, dirs, files in os.walk(folder):
                dirs[:] = sorted(d for d in dirs if not d.startswith((".", "@", "$")))
                stills = {}                     # name without its ending -> the photo, to find the video that belongs to a Live Photo
                for name in sorted(files, key=lambda n: (n.lower().endswith(clips.KINDS), n)):
                    stem, end = os.path.splitext(name.lower())
                    unread += end in IPHONE and not tools.HEIC and not name.startswith(".")
                    if end not in kinds + clips.KINDS or name.startswith(".") or len(found) >= MOST:
                        continue
                    if run and self.run is not run:
                        return
                    path = os.path.join(base, name)
                    try:
                        key = f"{path}|{os.stat(path).st_mtime_ns}"
                        info = known.get(key) or (clips.look_at if end in clips.KINDS else look_at)(path)
                    except Exception:
                        continue                # not a picture after all
                    fresh[key] = info
                    if info.get("shot") and folder != self.added and self.setting("skip_shots"):
                        shots += 1
                        continue
                    id = hashlib.sha256(key.encode()).hexdigest()[:20]
                    if "secs" not in info:
                        found[id] = stills[stem] = dict(info, path=path)
                    elif stem in stills and info["secs"] <= LIVE:
                        if self.setting("live"):
                            stills[stem]["clip"] = path
                    elif self.setting("videos"):
                        found[id] = dict(info, path=path)
                    if run and time.time() - shown > 10:                # the first look at a large folder takes minutes, so show what is there
                        self.found, shown = dict(found), time.time()
                        self.hub.emit("photos", {})
        changed = {(k, v.get("clip")) for k, v in found.items()} != {(k, v.get("clip")) for k, v in self.found.items()}
        self.found, self.unread, self.shots = found, unread, shots
        changed, self.looked = changed or not self.looked, True         # now it is sure that there are none, or not
        if fresh != known:
            self.known = fresh
            with open(self.index + ".tmp", "w", encoding="utf-8") as f:
                json.dump(fresh, f, ensure_ascii=False)
            os.replace(self.index + ".tmp", self.index)
        if changed:
            self.hub.emit("photos", {})

    def waiting(self):
        return not self.looked

    def photos(self):
        found, today = self.found, datetime.date.today()
        if len(found) > SHOWN:
            then = years_back(today, 3)
            some = set(random.Random(today.toordinal()).sample(list(found), SHOWN))
            found = {k: v for k, v in found.items() if k in some or v["taken"] and datetime.date.fromtimestamp(v["taken"]) in then}
        return [{"id": k, "ar": v["ar"], "taken": v["taken"], "place": "", **({"video": v["secs"]} if "secs" in v else {"live": True} if "clip" in v else {})}
                for k, v in found.items()]

    def photo(self, id, width):
        p = self.found.get(id)
        return thumbnail(self.hub.path("cache", "photos"), id, p["path"], width) if p and "secs" not in p else None

    def video(self, id):
        p = self.found.get(id, {})
        return p.get("clip") or ("secs" in p and p["path"]) or None

    def trouble(self):
        if closed(self.hub, self.setting("folder"), any(not v["path"].startswith(self.added) for v in self.found.values())):
            return "Android does not let the app read the extra folder with photos. Use Choose photos instead."
        return "" if not self.unread else f"{self.unread} iPhone photo{'s' * (self.unread > 1)} cannot be shown yet. Install the free package once: python -m pip install pi-heif"

    def card(self):
        films = sum("secs" in v for v in self.found.values())
        n = len(self.found) - films
        return {"icon": "photo", "value": f"{n} photo" + ("" if n == 1 else "s") + (f", {films} video" + ("" if films == 1 else "s") if films else ""),
                "text": "Add some from your phone" if not self.found else f"{self.shots} screenshot{'s' * (self.shots > 1)} left out" if self.shots else "On the photo frame"}

    @route("GET", "mine")
    def mine(self, req):
        inside = os.path.realpath(self.added) + os.sep
        return [dict(id=k, ar=v["ar"]) for k, v in self.found.items() if os.path.realpath(v["path"]).startswith(inside)][::-1]

    @route("POST", "add")
    def add(self, req):
        raw = os.path.join(self.added, "." + uuid.uuid4().hex)
        req.save_to(raw, MAX_UPLOAD)
        try:
            with Image.open(raw) as im:
                pic = ImageOps.exif_transpose(im).convert("RGB")        # first: the next lines change what it goes by
                exif = im.getexif()
                exif.get_ifd(0x8769)
                exif.pop(0x8825, None)                  # leave out where the photo was taken
                exif[274] = 1
                out = io.BytesIO()
                pic.thumbnail((3000, 3000))
                pic.save(out, "JPEG", quality=90, exif=exif)
        except Exception:
            raise HubError("This picture cannot be opened. Use JPEG, PNG, WebP or a photo from an iPhone.")
        finally:
            os.remove(raw)
        with open(os.path.join(self.added, time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6] + ".jpg"), "wb") as f:
            f.write(out.getvalue())
        self.scan()

    @route("POST", "remove")
    def remove(self, req):
        """Only photos that were added here can be removed, never files in the person's own folder."""
        id = req.json().get("id")
        if id not in [p["id"] for p in self.mine(req)]:
            raise HubError("Only photos that were added here can be removed", 404)
        os.remove(self.found[id]["path"])
        self.scan()
