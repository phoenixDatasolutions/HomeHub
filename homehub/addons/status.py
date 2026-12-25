"""Is everything at home all right? Open screens, disk space, devices you want to keep an eye on, and trouble in other add-ons."""
import shutil
import socket
import threading
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor

from homehub.addon import Addon, HubError, Setting, route

EVERY = 60


def read_address(text):
    """'192.168.1.10', 'nas.local:5000' or 'http://...' -> (host, port). Port 0 means that any sign of life will do."""
    text = str(text or "").strip()
    try:
        u = urllib.parse.urlsplit(text if "://" in text else "//" + text)
        port = u.port or {"http": 80, "https": 443}.get(u.scheme, 0)
    except ValueError:
        raise HubError("This address cannot be read")
    if not u.hostname or len(text) > 200 or " " in text:
        raise HubError("Use an address such as 192.168.1.10 or nas.local:5000")
    return u.hostname, port


def answers(host, port, wait=3):
    try:
        socket.create_connection((host, port or 80), wait).close()
        return True
    except ConnectionRefusedError:
        return not port             # it is switched on, only nothing listens there
    except (OSError, UnicodeError):
        return False


class Status(Addon):
    id = "status"
    name = "Status"
    about = "Tells you when something needs attention: a full disk, a device that stopped answering, or trouble in another add-on."
    page = "status.html"
    settings = [Setting("internet", "Check the internet connection", "toggle", False, help="Opens a connection to 1.1.1.1 every minute. Nothing is sent.")]

    def start(self):
        self.up, self.missed, self.began, self.run = {}, {}, time.time(), object()
        threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None

    def devices(self):
        return self.data.get("devices", [])

    def watch(self, run):
        while self.run is run:
            self.check()
            for _ in range(EVERY):
                time.sleep(1)
                if self.run is not run:
                    return

    def check(self):
        before, jobs = self.troubles(), [(d["id"], d["name"], d["host"], d["port"]) for d in self.devices()]
        if self.setting("internet"):
            jobs.append(("internet", "Internet", "1.1.1.1", 443))
        if jobs:
            with ThreadPoolExecutor(8) as pool:
                results = list(pool.map(lambda j: answers(j[2], j[3]), jobs))
            for (id, name, _, _), ok in zip(jobs, results):
                self.missed[id] = 0 if ok else self.missed.get(id, 0) + 1
                # One missed answer happens. Two in a row is news.
                if ok or self.missed[id] >= 2 or id not in self.up:
                    if id in self.up and self.up[id] != ok:
                        self.data.set("events", ([{"at": int(time.time()), "name": name, "up": ok}] + self.data.get("events", []))[:20])
                    self.up[id] = ok
        self.hub.emit("status", {})
        if self.troubles() != before:
            self.hub.emit("cards", {})

    def disk(self):
        d = shutil.disk_usage(self.hub.dir)
        return {"free": d.free, "total": d.total}

    def troubles(self):
        out = [d["name"] + " does not answer" for d in self.devices() if self.up.get(d["id"]) is False]
        if self.setting("internet") and self.up.get("internet") is False:
            out.insert(0, "No internet connection")
        disk = self.disk()
        if disk["free"] < min(disk["total"] * .05, 5 * 1024 ** 3):
            out.append(f"The disk is almost full: {disk['free'] / 1024 ** 3:.1f} GB left")
        for a in self.hub.active():
            text = self.hub.problems.get(a.id) or self.hub._guard(a, a.trouble)
            if text:
                out.append(f"{a.name}: {text}")
        return out

    def card(self):
        t = self.troubles()
        if not t:
            n = len(self.devices())
            return {"icon": "house", "value": "All is well", "text": f"{n} device{'' if n == 1 else 's'} watched" if n else "Nothing needs your attention"}
        return {"icon": "house", "urgent": True, "value": "1 thing needs attention" if len(t) == 1 else f"{len(t)} things need attention", "rows": [{"text": x} for x in t[:5]]}

    @route("GET", "all")
    def all(self, req):
        return {"troubles": self.troubles(), "disk": self.disk(), "since": self.began, "events": self.data.get("events", []),
                "screens": [{"name": s["name"], "kind": s["kind"]} for s in self.hub.screens()],
                "internet": self.up.get("internet") if self.setting("internet") else None,
                "devices": [dict(d, up=self.up.get(d["id"])) for d in self.devices()]}

    @route("POST", "add")
    def add(self, req):
        b = req.json()
        host, port = read_address(b.get("address"))
        name = str(b.get("name") or "").strip()[:40] or host
        if len(self.devices()) >= 30:
            raise HubError("There are already 30 devices")
        self.data.set("devices", self.devices() + [{"id": uuid.uuid4().hex[:8], "name": name, "host": host, "port": port}])
        self.check()

    @route("POST", "remove")
    def remove(self, req):
        id = req.json().get("id")
        self.data.set("devices", [d for d in self.devices() if d["id"] != id])
        self.hub.emit("status", {})
        self.hub.emit("cards", {})
