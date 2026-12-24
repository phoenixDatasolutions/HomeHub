"""Plays the music files in a folder on this computer."""
import hashlib
import mimetypes
import os
import random
import re
import threading

from homehub.addon import HubError, MusicSource, Setting, route
from homehub.server import Response

KINDS = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".ogg": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac", ".wav": "audio/wav"}
COVERS = ("cover.jpg", "folder.jpg", "front.jpg", "cover.png", "folder.png")


class MusicFolder(MusicSource):
    id = "music_folder"
    name = "Music on this computer"
    about = "Plays the music files in a folder. Works without internet and without an account."
    settings = [Setting("folder", "Folder with music", "folder", help="Leave empty to use the folder 'music' inside the data folder.")]

    def start(self):
        self.files, self.art = {}, {}
        threading.Thread(target=self.scan, daemon=True).start()

    @property
    def folder_path(self):
        return self.setting("folder") or self.hub.path("music")

    def scan(self):
        files, art = {}, {}
        for base, dirs, names in os.walk(self.folder_path):
            dirs.sort()
            cover = next((n for n in names if n.lower() in COVERS), None)
            if cover:
                cover_id = hashlib.sha256(base.encode()).hexdigest()[:20]
                art[cover_id] = os.path.join(base, cover)
            for n in sorted(names):
                stem, ext = os.path.splitext(n)
                if ext.lower() not in KINDS or len(files) >= 50000:
                    continue
                path = os.path.join(base, n)
                rel = os.path.relpath(path, self.folder_path).split(os.sep)
                stem = re.sub(r"^\d{1,3}[ ._-]+", "", stem).replace("_", " ")      # "03 - Song" -> "Song"
                artist, dash, title = stem.partition(" - ")
                if not dash:
                    artist, title = " / ".join(rel[:-1][-2:]), stem
                id = hashlib.sha256("/".join(rel).encode()).hexdigest()[:20]
                files[id] = {"path": path, "title": title, "artist": artist, "words": " ".join(rel).lower(),
                             "art": "/api/addons/music_folder/art?id=" + cover_id if cover else ""}
        self.files, self.art = files, art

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

    @route("GET", "play")
    def play(self, req):
        f = self.files.get(req.query.get("id"))
        if not f:
            raise HubError("This file is gone", 404)
        return Response(file=f["path"], type=KINDS[os.path.splitext(f["path"])[1].lower()])

    @route("GET", "art")
    def cover(self, req):
        path = self.art.get(req.query.get("id"))
        if not path:
            raise HubError("No picture", 404)
        return Response(file=path, type=mimetypes.guess_type(path)[0], headers={"Cache-Control": "private, max-age=86400"})
