"""A newer Home Hub: is there one, and on Android also fetch it and hand it to Android to install.
Nothing here happens by itself. GitHub hears from the hub only when somebody taps the button."""
import hashlib
import os
import re
import tempfile
import threading
import urllib.request

from . import __version__
from .addon import HubError
from .tools import fetch, fetch_json

NEWEST = "https://api.github.com/repos/phoenixDatasolutions/HomeHub/releases/latest"
FILES = "https://github.com/phoenixDatasolutions/HomeHub/releases/download/"
PAGE = "https://phoenixdatasolutions.github.io/HomeHub/versions.html"
APP, LARGEST = "HomeHub-android.apk", 400 * 1024 ** 2


def number(version):
    """1.10.0 is newer than 1.9.2, so not as text."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(version))
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


class Update:
    def __init__(self, hub):
        self.hub, self.lock = hub, threading.Lock()
        self.found, self.busy, self.part, self.problem = None, "", 0, ""

    def boxed(self):
        """New versions that somebody put in the File box from another device."""
        box = self.hub.addons.get("files")
        return [{"id": x["id"], "name": x["name"], "at": x["at"]} for x in (box.items() if box else []) if str(x.get("name", "")).lower().endswith(".apk")]

    def state(self, here):
        d = self.hub.device
        return {"version": __version__, "found": self.found and {k: self.found[k] for k in ("version", "newer")}, "page": PAGE, "app": bool(d), "here": bool(d and here),
                "files": self.boxed() if d and here else [], "busy": self.busy, "part": self.part, "problem": self.problem}

    def look(self):
        r = fetch_json(NEWEST)
        v = str(r.get("tag_name", "")).removeprefix("v")
        if number(v) == (0, 0, 0):
            raise HubError("The answer could not be read. Try again later.", 502)
        self.found = {"version": v, "newer": number(v) > number(__version__), "files": {a["name"]: a["browser_download_url"] for a in r.get("assets", [])}}

    def install(self, file=None):
        """The newest version, or a file from the File box. Android asks the person on its own screen, and takes only a version with the same signature."""
        if not self.hub.device:
            raise HubError("Only the Android app can do this")
        if file:
            if file not in [x["id"] for x in self.boxed()]:
                raise HubError("This file is gone", 404)
            path = self.hub.addons["files"].file(file)
            return self.once(lambda: self.hand_over(path))
        if not self.found or not self.found["newer"]:
            raise HubError("There is no newer version")
        self.once(self.download)

    def once(self, work):
        with self.lock:
            if self.busy:
                raise HubError("This is already on its way")
            self.busy, self.part, self.problem = "start", 0, ""

        def run():
            try:
                work()
            except HubError as e:
                self.problem = str(e)
            except OSError:
                self.problem = "The new version did not arrive completely. Try again."
            finally:
                self.busy = ""
        threading.Thread(target=run, daemon=True).start()

    def hand_over(self, path):
        self.busy = "install"
        self.hub.device.ask("/app/install", {"path": path})

    def download(self):
        self.busy, files = "download", self.found["files"]
        if not all(files.get(n, "").startswith(FILES) for n in (APP, "SHA256SUMS.txt")):
            raise HubError("The new version is not ready for Android yet. Try again later.")
        want = re.search(r"([0-9a-f]{64}) [ *]" + re.escape(APP) + r"\s", fetch(files["SHA256SUMS.txt"]).decode("utf-8", "replace") + "\n")
        path, sum, got = os.path.join(tempfile.gettempdir(), "HomeHub-update.apk"), hashlib.sha256(), 0
        try:
            with urllib.request.urlopen(urllib.request.Request(files[APP], headers={"User-Agent": "HomeHub"}), timeout=30) as r, open(path, "wb") as f:
                size = int(r.headers.get("Content-Length") or 0)
                while part := r.read(1 << 18):
                    got += len(part)
                    if got > LARGEST:
                        raise OSError("too large")
                    f.write(part)
                    sum.update(part)
                    self.part = got * 100 // size if size else 0
            if not want or sum.hexdigest() != want[1]:
                raise OSError("not the file that was published")
            self.hand_over(path)
        finally:
            if os.path.exists(path):
                os.remove(path)
