"""Photos that come with Home Hub, so that a new photo frame is never empty."""
import json
import os

import homehub
from homehub.addon import PhotoSource, Setting, route
from homehub.tools import thumbnail

FOLDER = os.path.join(os.path.dirname(os.path.abspath(homehub.__file__)), "included")


class Included(PhotoSource):
    id = "included"
    name = "Included photos"
    about = "Planes and landscapes that come with Home Hub. They show until you have photos of your own. Click the name to see who took them."
    page = "included.html"
    icon, short = "sun", "Planes and landscapes"
    settings = [Setting("mix", "Show them next to my own photos too", "toggle", False)]

    def start(self):
        from PIL import Image
        self.items = {}
        with open(os.path.join(FOLDER, "credits.json"), encoding="utf-8") as f:
            self.credits = json.load(f)
        for c in self.credits:
            path = os.path.join(FOLDER, c["file"])
            with Image.open(path) as im:                # reads the header only
                self.items[c["file"][:-4]] = {"path": path, "ar": round(im.width / im.height, 3)}

    @property
    def filler(self):
        return not self.setting("mix")

    def photos(self):
        return [{"id": k, "ar": v["ar"], "taken": 0, "place": ""} for k, v in self.items.items()]

    def photo(self, id, width):
        p = self.items.get(id)
        return thumbnail(self.hub.path("cache", "included"), id, p["path"], width) if p else None

    @route("GET", "credits")
    def who(self, req):
        return [dict(c, id=c["file"][:-4]) for c in self.credits]
