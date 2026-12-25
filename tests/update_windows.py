"""Updates the published Windows version 0.7.2 to a new one, the ways people do it, and compares every photo, song, list and setting.

    python tests/update_windows.py dist/HomeHub-windows.zip [--old the-0.7.2.zip]

Windows only. Everything happens in a temporary folder. Data of a hub on this computer is not touched.
"""
import argparse
import hashlib
import io
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from PIL import Image

OLD = "https://github.com/phoenixDatasolutions/HomeHub/releases/download/v0.7.2/HomeHub-windows.zip"
SHA256 = "ed3c16ec01f6c4c205bf69491e7f7c408290debcf4ee57556c0f78cd044a74d9"
START = "Start Home Hub.bat"
T = time.time()


def step(text):
    print(f"{time.time() - T:6.1f} s  {text}", flush=True)


class Running:
    """The hub, started with the file people double-click."""

    def __init__(self, program, local, *more):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "HOMEHUB"))}
        env.update(LOCALAPPDATA=str(local), BROWSER="cmd.exe /c rem %s")      # opens no browser
        self.out = tempfile.TemporaryFile()
        self.p = subprocess.Popen([str(program / START), "--port", str(self.port), "--only-this-computer", *more], stdin=subprocess.DEVNULL, stdout=self.out, stderr=subprocess.STDOUT, env=env,
                                  creationflags=subprocess.CREATE_NO_WINDOW)

    def said(self):
        self.out.seek(0)
        return self.out.read().decode(errors="replace")

    def __enter__(self):
        self.wait(lambda: self.call("/api/home"), "the hub answers", 90)
        return self

    def __exit__(self, *_):
        subprocess.run(["taskkill", "/pid", str(self.p.pid), "/t", "/f"], capture_output=True)
        self.p.wait(20)

    def wait(self, what, text, seconds=30):
        end = time.time() + seconds
        while True:
            try:
                if v := what():
                    return v
            except OSError:
                pass
            assert time.time() < end, f"Not in {seconds} seconds: {text}\n{self.said()}"
            time.sleep(.3)

    def call(self, path, body=None):
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data, {"X-Hub": "1"}), timeout=20) as r:
            return json.loads(r.read() or b"null") if "json" in r.headers.get("Content-Type", "") else None

    def known(self):
        """What people would miss."""
        d, today = self.call("/api/settings"), time.strftime("%Y-%m-01")
        return {"home": [s["value"] for s in d["hub"] if s["key"] in ("home", "look", "seconds")], "on": {a["id"]: a["on"] for a in d["addons"] if a["id"] in ("youtube", "links", "door")},
                "key": [s.get("filled", s["value"]) for a in d["addons"] if a["id"] == "immich" for s in a["settings"] if s["key"] in ("address", "key")],
                "lists": self.call("/api/addons/lists/all"), "stations": self.call("/api/addons/radio/list"), "calendar": [e for e in self.call(f"/api/addons/calendar/month?from={today}&days=35")["events"] if e["title"] == "Dentist"],
                "phrases": self.call("/api/addons/messages/state")["phrases"], "songs": sorted((t["artist"], t["title"]) for t in self.call("/api/music/search?q=Lanterns&source=music_folder")), "own add-on": self.call("/api/addons/door/state")}


def photo(i):
    out = io.BytesIO()
    Image.linear_gradient("L").rotate(i * 37).resize((640 + i, 480)).save(out, "JPEG")
    return out.getvalue()


def everything(folder, *parts):
    return {f.relative_to(folder).as_posix(): (hashlib.sha256(f.read_bytes()).hexdigest(), int(f.stat().st_mtime)) for p in parts or [""] for f in sorted((folder / p).rglob("*")) if f.is_file()}


def extract(file, folder):
    with zipfile.ZipFile(file) as z:
        z.extractall(folder)
    return folder / "HomeHub"


def fill(hub, data):
    for i in range(12):
        hub.call("/api/addons/photos/add", photo(i))
    (data / "music" / "Blue Lanterns").mkdir(parents=True, exist_ok=True)
    for name in ("01 Morning Light.mp3", "02 Grüße aus Köln – नमस्ते.mp3"):
        (data / "music" / "Blue Lanterns" / name).write_bytes(os.urandom(200_000))
    (data / "addons" / "door.py").write_text("from homehub.addon import Addon, route\n\n\nclass Door(Addon):\n    id = 'door'\n    name = 'Door'\n    enabled = True\n\n    @route('GET', 'state')\n    def state(self, req):\n        return {'door': 'closed'}\n")
    hub.call("/api/settings", {"home": "Our house", "look": "film", "seconds": 23})
    hub.call("/api/addon", {"id": "youtube", "on": True})
    hub.call("/api/addon", {"id": "immich", "settings": {"address": "http://127.0.0.1:9", "key": "made-up-key"}})
    for which, text in (("todo", "Water the plants"), ("shopping", "Milk"), ("shopping", "Größere Töpfe")):
        hub.call("/api/addons/lists/add", {"list": which, "text": text})
    hub.call("/api/addons/radio/add", {"name": "Jazz at Night", "url": "http://127.0.0.1:9/jazz"})
    hub.call("/api/addons/messages/phrases", {"phrases": ["Dinner is ready", "Come down, please"]})
    hub.call("/api/addons/calendar/do", {"op": "add", "value": {"title": "Dentist", "date": time.strftime("%Y-%m-15"), "time": "09:30"}})
    hub.call("/api/backup", {})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("new")
    p.add_argument("--old")
    a = p.parse_args()
    if a.old:
        old_zip = pathlib.Path(a.old).read_bytes()
    else:
        with urllib.request.urlopen(OLD, timeout=120) as r:
            old_zip = r.read()
        assert hashlib.sha256(old_zip).hexdigest() == SHA256, "this is not the published 0.7.2"
    top = pathlib.Path(tempfile.mkdtemp(prefix="homehub update "))
    try:
        first = extract(io.BytesIO(old_zip), top / "first")
        data = first / "data"
        with Running(first, top / "none") as hub:
            step("0.7.2 runs")
            fill(hub, data)
        with Running(first, top / "none") as hub:           # with the songs and the add-on that were put there by hand
            hub.wait(lambda: len(hub.known()["songs"]) == 2, "0.7.2 finds the songs")
            hub.wait(lambda: len(hub.call("/api/addons/photos/mine")) == 12, "0.7.2 finds the photos")
            before = hub.known()
        step("0.7.2 is filled: " + json.dumps(before, ensure_ascii=True)[:400])
        assert sorted(map(str, before["home"])) == ["23", "Our house", "film"], before["home"]
        assert before["lists"]["todo"] and before["stations"] and before["calendar"] and before["songs"] and before["own add-on"], before
        same = ("photos", "music", "addons/door.py")
        for way in ("side by side", "over the old one", "data folder put next to it"):
            place = top / way
            shutil.copytree(first.parent, place / "HomeHub-windows")
            old, local = place / "HomeHub-windows" / "HomeHub", place / "Local"
            new = extract(a.new, {"side by side": place / "HomeHub-windows (1)", "over the old one": old.parent, "data folder put next to it": place / "another disk" / "deep" / "down"}[way])
            if way == "data folder put next to it":
                shutil.copytree(old / "data", new / "data")
            original = everything(old / "data")
            with Running(new, local) as hub:
                hub.wait(lambda: len(hub.known()["songs"]) == 2, "the new version finds the songs")
                hub.wait(lambda: len(hub.call("/api/addons/photos/mine")) == 12, "the new version finds the photos")
                after, safe = hub.known(), local / "HomeHub"
                assert after == before, f"{way}\nbefore: {before}\nafter:  {after}"
                assert str(safe) in hub.said(), hub.said()
                photos = lambda d: {k: v for k, v in everything(d).items() if k.startswith(same)}
                assert photos(safe) == photos(old / "data") and len([k for k in photos(safe) if k.startswith("photos/")]) == 12
                assert {k for k in everything(safe) if k.startswith("backups/")} >= {k for k in original if k.startswith("backups/")}
                hub.call("/api/addons/photos/add", photo(50))
                hub.call("/api/addons/lists/add", {"list": "todo", "text": "Written in the new version"})
                kept = hub.known()
            assert everything(old / "data") == original, f"{way}: the original was changed"
            shutil.rmtree(old)                              # people clean up
            shutil.rmtree(new, ignore_errors=True)
            with Running(extract(a.new, place / "the next version"), local) as hub:
                hub.wait(lambda: len(hub.known()["songs"]) == 2, "the next version finds the songs")
                assert hub.known() == kept and len(everything(safe, "photos")) == 13
                assert "Copying" not in hub.said(), hub.said()
            step(f"updated {way}: 12 photos, 2 songs, lists, settings and the own add-on are the same, the original is untouched, and deleting both versions loses nothing")
        print("An update keeps everything", flush=True)
    finally:
        shutil.rmtree(top, ignore_errors=True)


if __name__ == "__main__":
    if os.name != "nt":
        sys.exit("Only for Windows")
    main()
