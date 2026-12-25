"""Plays the music files in a folder on this computer."""
import hashlib
import mimetypes
import os
import random
import re
import threading
import uuid

from homehub.addon import HubError, MusicSource, Setting, route
from homehub.server import Response
from homehub.tools import closed

KINDS = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac", ".wav": "audio/wav"}
MAX_UPLOAD = 300 * 1024 ** 2
COVERS = ("cover.jpg", "folder.jpg", "front.jpg", "cover.png", "folder.png")


def kind_of(start):
    """The ending that fits the first bytes of a music file, or None. The name alone does not make it music."""
    if start[:3] == b"ID3" or len(start) > 1 and start[0] == 0xFF and start[1] & 0xE6 in (0xE2, 0xE4, 0xE6):
        return ".mp3"
    if len(start) > 1 and start[0] == 0xFF and start[1] & 0xF6 == 0xF0:
        return ".aac"
    if start[4:8] == b"ftyp":
        return ".m4a"
    if start[:4] == b"RIFF" and start[8:12] == b"WAVE":
        return ".wav"
    return {b"OggS": ".ogg", b"fLaC": ".flac"}.get(start[:4])


class MusicFolder(MusicSource):
    id = "music_folder"
    name = "Your songs"
    about = "Plays the music files in a folder, and songs you add from your phone. Works without internet and without an account."
    page = "music_folder.html"
    short = "Songs of your own"
    settings = [Setting("folder", "Folder with music", "folder", help="Leave empty to use only the folder 'music' inside the data folder.")]

    def start(self):
        self.files, self.art = {}, {}
        threading.Thread(target=self.scan, daemon=True).start()

    @property
    def added(self):
        return self.hub.path("music")

    def trouble(self):
        folder = self.setting("folder")
        if closed(self.hub, folder, any(not f["added"] for f in self.files.values())):
            return "Android does not let the app read the folder with music. Use Choose music instead."
        return "The folder with music cannot be found" if folder and not os.path.isdir(folder) else ""

    def summary(self):
        n = len(self.files)
        return self.trouble() or (f"{n} song" + "s" * (n != 1) if n else "No songs yet")

    def scan(self):
        files, art = {}, {}
        own = self.setting("folder")
        for folder in filter(None, (own, self.added)):
            self.look_in(folder, files, art, "" if folder == own or not own else "added/")
        self.files, self.art = files, art

    def look_in(self, folder, files, art, before):
        for base, dirs, names in os.walk(folder):
            dirs.sort()
            cover = next((n for n in names if n.lower() in COVERS), None)
            if cover:
                cover_id = hashlib.sha256(base.encode()).hexdigest()[:20]
                art[cover_id] = os.path.join(base, cover)
            for n in sorted(names):
                stem, ext = os.path.splitext(n)
                if ext.lower() not in KINDS or n.startswith(".") or len(files) >= 50000:
                    continue
                path = os.path.join(base, n)
                rel = os.path.relpath(path, folder).split(os.sep)
                stem = re.sub(r"^\d{1,3}[ ._-]+", "", stem).replace("_", " ")      # "03 - Song" -> "Song"
                artist, dash, title = stem.partition(" - ")
                if not dash:
                    artist, title = " / ".join(rel[:-1][-2:]), stem
                id = hashlib.sha256((before + "/".join(rel)).encode()).hexdigest()[:20]
                files[id] = {"path": path, "added": folder == self.added, "title": title, "artist": artist, "folder": " / ".join(rel[:-1]), "by": artist if dash else (rel[:-1][-2:] or [""])[0], "words": " ".join(rel).lower(),
                             "art": "/api/addons/music_folder/art?id=" + cover_id if cover else ""}

    def track(self, id):
        f = self.files[id]
        return {"id": id, "title": f["title"], "artist": f["artist"], "art": f["art"],
                "play": {"type": "audio", "url": "/api/addons/music_folder/play?id=" + id}}

    def search(self, text):
        words = text.lower().split()
        if not words:
            threading.Thread(target=self.scan, daemon=True).start()     # pick up new files
            return [self.track(i) for i in random.sample(list(self.files), min(50, len(self.files)))]
        return [self.track(i) for i, f in self.files.items() if all(w in f["words"] for w in words)][:100]

    def group(self, by, name=None):
        if by not in ("folder", "by"):
            raise HubError("Choose folder or by")
        return [(i, f) for i, f in self.files.items() if name is None or f[by] == name]

    @route("GET", "groups")
    def groups(self, req):
        """The folders or the artists, with how many songs each has."""
        by, out = req.query.get("by", ""), {}
        for i, f in self.group(by):
            g = out.setdefault(f[by], {"name": f[by], "songs": 0, "art": ""})
            g["songs"], g["art"] = g["songs"] + 1, g["art"] or f["art"]
        return sorted(out.values(), key=lambda g: (not g["name"], g["name"].casefold()))[:2000]

    @route("GET", "songs")
    def songs(self, req):
        """The songs of one folder or artist, in order. With mix=1: all songs, mixed."""
        if "mix" in req.query:
            ids = random.sample(list(self.files), len(self.files))
        else:
            ids = [i for i, f in self.group(req.query.get("by", ""), req.query.get("name", ""))]
        return [dict(self.track(i), source=self.id, source_name=self.name) for i in ids[:500]]

    @route("GET", "play")
    def play(self, req):
        f = self.files.get(req.query.get("id"))
        if not f:
            raise HubError("This file is gone", 404)
        return Response(file=f["path"], type=KINDS[os.path.splitext(f["path"])[1].lower()])

    @route("GET", "mine")
    def mine(self, req):
        return {"tracks": [self.track(i) for i, f in self.files.items() if f["added"]], "problem": self.trouble()}

    @route("POST", "add")
    def add(self, req):
        raw = os.path.join(self.added, "." + uuid.uuid4().hex)
        req.save_to(raw, MAX_UPLOAD)
        try:
            with open(raw, "rb") as f:
                kind = kind_of(f.read(16))
            if not kind:
                raise HubError("This is not a music file the hub can play. Use MP3, M4A, AAC, OGG, Opus, FLAC or WAV.")
            stem, end = os.path.splitext(re.split(r"[\\/]", req.query.get("name") or "")[-1])
            stem = re.sub(r'[<>:"|?*\x00-\x1f\x7f]', " ", stem).strip(" .")[:120] or "Song"
            if re.fullmatch(r"(?i)con|prn|aux|nul|(com|lpt)\d", stem):         # Windows keeps these names for itself
                stem += "_"
            name = stem + (end.lower() if end.lower() in KINDS else kind)
            n = 1
            while os.path.exists(os.path.join(self.added, name)):
                if os.path.getsize(os.path.join(self.added, name)) == os.path.getsize(raw):
                    raise HubError("You have already added this song")
                n += 1
                name = f"{stem} ({n})" + (end.lower() if end.lower() in KINDS else kind)
            os.rename(raw, os.path.join(self.added, name))
        finally:
            if os.path.exists(raw):
                os.remove(raw)
        self.scan()

    @route("POST", "remove")
    def remove(self, req):
        """Only songs that were added here can be removed, never files in the person's own folder."""
        f = self.files.get(req.json().get("id"))
        if not f or not f["added"]:
            raise HubError("Only songs that were added here can be removed", 404)
        os.remove(f["path"])
        self.scan()

    @route("GET", "art")
    def cover(self, req):
        path = self.art.get(req.query.get("id"))
        if not path:
            raise HubError("No picture", 404)
        return Response(file=path, type=mimetypes.guess_type(path)[0], headers={"Cache-Control": "private, max-age=86400"})
