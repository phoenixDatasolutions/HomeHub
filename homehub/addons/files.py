"""A box for files and texts that go from one device at home to another."""
import os
import re
import shutil
import threading
import time
import urllib.parse
import uuid

from homehub.addon import Addon, HubError, route
from homehub.server import Response

LARGEST, SPARE, MOST = 2 * 1024 ** 3, 2 * 1024 ** 3, 200


class Files(Addon):
    id = "files"
    name = "File box"
    about = "Put a file or a text in on one device and take it out on another. Everything stays on the hub."
    page = "files.html"

    def start(self):
        self.lock = threading.RLock()
        folder = self.hub.path("files")
        for name in os.listdir(folder):                     # what an upload left behind when the hub was switched off
            if name.startswith("."):
                os.remove(os.path.join(folder, name))

    def items(self):
        return self.data.get("items", [])

    def file(self, id):
        return os.path.join(self.hub.path("files"), id)

    def card(self):
        items = self.items()
        return {"icon": "down", "value": "File box", "text": "" if items else "Send files and texts from one device to another", "rows": [{"text": (x.get("name") or x["text"])[:80]} for x in items[:3]]}

    def tell(self):
        self.hub.emit("files", {})
        self.hub.emit("cards", {})

    def put(self, item):
        with self.lock:
            self.data.set("items", [dict(item, at=int(time.time()))] + self.items())
        self.tell()

    def room(self):
        if len(self.items()) >= MOST:
            raise HubError(f"The box is full with {MOST} things. Take something out first.")

    @route("GET", "all")
    def all(self, req):
        return self.items()

    @route("POST", "text")
    def text(self, req):
        text = str(req.json().get("text") or "").strip()[:5000]
        if not text:
            raise HubError("Type something first")
        self.room()
        self.put({"id": uuid.uuid4().hex, "text": text})

    @route("POST", "add")
    def add(self, req):
        self.room()
        if shutil.disk_usage(self.hub.dir).free < req.length + SPARE:
            raise HubError("There is not enough room left on the disk of the hub")
        name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", str(req.query.get("name") or "").strip())[-120:].strip(". ") or "File"
        id = uuid.uuid4().hex
        raw = self.file("." + id)
        req.save_to(raw, LARGEST)
        os.replace(raw, self.file(id))
        self.put({"id": id, "name": name, "size": os.path.getsize(self.file(id))})

    @route("GET", "get")
    def get(self, req):
        """Always as a download, so that a page somebody put in cannot run as a part of the hub."""
        x = next((x for x in self.items() if x["id"] == req.query.get("id") and "name" in x), None)
        if not x or not os.path.isfile(self.file(x["id"])):
            raise HubError("This file is gone", 404)
        return Response(file=self.file(x["id"]), type="application/octet-stream", headers={"Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(x["name"], safe="")})

    @route("POST", "remove")
    def remove(self, req):
        with self.lock:
            x = next((x for x in self.items() if x["id"] == req.json().get("id")), None)
            if not x:
                raise HubError("This is already gone", 404)
            self.data.set("items", [y for y in self.items() if y["id"] != x["id"]])
        if "name" in x and os.path.exists(self.file(x["id"])):
            os.remove(self.file(x["id"]))
        self.tell()
