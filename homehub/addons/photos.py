"""Photos from a folder on this computer, plus the ones people add from their phone."""
import hashlib
import io
import os
import threading
import time
import uuid

from PIL import Image, ImageOps

from homehub.addon import HubError, PhotoSource, Setting, route
from homehub.tools import thumbnail

KINDS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff")
MAX_UPLOAD = 60 * 1024 ** 2
MOST = 3000


def look_at(path):
    """Shape and date of a picture. Reads the header only, so it is quick."""
    with Image.open(path) as im:
        w, h = im.size
        exif = im.getexif()
        if exif.get(274, 1) >= 5:               # turned on its side
            w, h = h, w
        when = exif.get_ifd(0x8769).get(36867) or exif.get(306) or ""
    try:
        taken = time.mktime(time.strptime(str(when)[:19], "%Y:%m:%d %H:%M:%S"))
    except (ValueError, OverflowError):
        taken = 0
    return {"ar": round(w / h, 3), "taken": int(taken)}


class Photos(PhotoSource):
    id = "photos"
    name = "Photos on this computer"
    about = "Shows the pictures in a folder, and lets anyone at home add photos from their phone."
    page = "photos.html"
    settings = [Setting("folder", "Extra folder with photos", "folder", help="For example D:\\Pictures or /home/me/Pictures. Subfolders count too. "
                                                                   "Nothing in it is ever changed.")]

    def start(self):
        self.found, self.run = {}, object()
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

    def scan(self, run=None):
        known, found, fresh = self.data.get("known", {}), {}, {}
        for folder in filter(None, (self.added, self.setting("folder"))):
            for base, dirs, files in os.walk(folder):
                dirs[:] = sorted(d for d in dirs if not d.startswith((".", "@", "$")))
                for name in sorted(files):
                    if not name.lower().endswith(KINDS) or name.startswith(".") or len(found) >= MOST:
                        continue
                    if run and self.run is not run:
                        return
                    path = os.path.join(base, name)
                    try:
                        key = f"{path}|{os.stat(path).st_mtime_ns}"
                        info = known.get(key) or look_at(path)
                    except Exception:
                        continue                # not a picture after all
                    fresh[key] = info
                    found[hashlib.sha256(key.encode()).hexdigest()[:20]] = dict(info, path=path)
        changed = set(found) != set(self.found)
        self.found = found
        if fresh != known:
            self.data.set("known", fresh)
        if changed:
            self.hub.emit("photos", {})

    def photos(self):
        return [{"id": k, "ar": v["ar"], "taken": v["taken"], "place": ""} for k, v in self.found.items()]

    def photo(self, id, width):
        p = self.found.get(id)
        return thumbnail(self.hub.path("cache", "photos"), id, p["path"], width) if p else None

    def card(self):
        n = len(self.found)
        return {"icon": "photo", "value": f"{n} photo" + ("" if n == 1 else "s"),
                "text": "Add some from your phone" if not n else "On the photo frame"}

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
                exif = im.getexif()
                exif.get_ifd(0x8769)
                exif.pop(0x8825, None)                  # leave out where the photo was taken
                exif[274] = 1
                out = io.BytesIO()
                pic = ImageOps.exif_transpose(im).convert("RGB")
                pic.thumbnail((3000, 3000))
                pic.save(out, "JPEG", quality=90, exif=exif)
        except Exception:
            raise HubError("This picture cannot be opened. Use JPEG, PNG or WebP.")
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
