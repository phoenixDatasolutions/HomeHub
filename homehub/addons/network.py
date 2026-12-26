"""Which devices are on the home network, and which one is new? Only looks, never changes anything."""
import ipaddress
import os
import re
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from homehub.addon import Addon, HubError, route
from homehub.server import lan_address

EVERY, HERE = 300, 900
LINE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.]).*?(?<![0-9a-f:-])([0-9a-f]{1,2}(?:[:-][0-9a-f]{1,2}){5})(?![0-9a-f:-])", re.I)


def read_table(text):
    """{hardware address: IP address} from what Windows, macOS or Linux say about their neighbours."""
    out = {}
    for line in text.splitlines():
        m = LINE.search(line)
        if m:
            mac = ":".join(x.zfill(2) for x in re.split("[:-]", m[2].lower()))
            if mac != "00:00:00:00:00:00" and not int(mac[:2], 16) & 1:         # not an empty line, and not an address for everybody
                out[mac] = m[1]
    return out


def neighbours(own):
    """Knock at every address of the home network, then ask this computer who was there."""
    home = ipaddress.ip_network(own + "/24", strict=False)
    if not home.is_private or home.is_loopback or home.is_link_local:
        raise HubError("The hub is not on a home network")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        for ip in home.hosts():
            try:
                s.sendto(b"\0", (str(ip), 9))
            except OSError:
                pass
            time.sleep(.004)
    time.sleep(2)
    try:
        if sys.platform.startswith("linux"):
            with open("/proc/net/arp", encoding="ascii", errors="replace") as f:
                text = f.read()
        else:
            quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
            text = subprocess.run(["arp", "-a" if os.name == "nt" else "-an"], capture_output=True, text=True, errors="replace", timeout=30, **quiet).stdout
    except (OSError, subprocess.SubprocessError):
        raise HubError("This computer does not tell which devices are there")
    return {mac: ip for mac, ip in read_table(text).items() if ipaddress.ip_address(ip) in home}


def called(ip):
    try:
        return socket.gethostbyaddr(ip)[0].split(".")[0][:40]
    except (OSError, UnicodeError):
        return ""


class Network(Addon):
    id = "network"
    name = "Devices on the network"
    about = "Lists the devices on your home network and tells you when a new one turns up."
    enabled = False
    page = "network.html"

    def __init__(self, hub):
        super().__init__(hub)
        if hub.device:
            self.about = "Lists the devices on your home network. Android does not allow this, so it needs a hub on a computer."

    def start(self):
        self.lock, self.run, self.wrong = threading.RLock(), object(), ""
        if not self.hub.device:
            threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None

    def devices(self):
        return self.data.get("devices", {})

    def watch(self, run):
        while self.run is run:
            try:
                self.look(neighbours(lan_address()))
                self.wrong = ""
            except HubError as e:
                self.wrong = str(e)
            for _ in range(EVERY):
                time.sleep(1)
                if self.run is not run:
                    return

    def look(self, found, now=None):
        now, before = int(now or time.time()), self.devices()
        with ThreadPoolExecutor(8) as pool:
            names = dict(zip(found, pool.map(lambda mac: before.get(mac, {}).get("called") or called(found[mac]), found)))
        with self.lock:
            all = dict(self.devices())
            for mac, ip in found.items():
                d = all.get(mac) or {"first": now, "name": "", "new": bool(all)}           # whatever is there at the very first look is not new
                all[mac] = dict(d, ip=ip, seen=now, called=names[mac])
            first = not self.devices()
            if first:
                all = {k: dict(d, new=False) for k, d in all.items()}
            self.data.set("devices", all)
        self.tell()

    def tell(self):
        self.hub.emit("network", {})
        self.hub.emit("cards", {})

    @staticmethod
    def label(mac, d):
        return d["name"] or d.get("called") or ("Phone or tablet" if int(mac[:2], 16) & 2 else "Device") + " " + d["ip"].rpartition(".")[2]

    def card(self):
        if self.hub.device:
            return None
        all = self.devices()
        new, here = [self.label(m, d) for m, d in all.items() if d["new"]], sum(time.time() - d["seen"] < HERE for d in all.values())
        return {"icon": "server", "urgent": bool(new), "value": (f"{len(new)} new device" + "s" * (len(new) > 1)) if new else f"{here} devices" if all else "Devices",
                "text": "" if new else "On your home network now" if all else self.wrong or "Looking around", "rows": [{"text": n} for n in new[:4]]}

    @route("GET", "all")
    def all(self, req):
        now = time.time()
        rows = [{"id": m, "label": self.label(m, d), "name": d["name"], "ip": d["ip"], "here": now - d["seen"] < HERE, "seen": d["seen"], "first": d["first"], "new": d["new"]} for m, d in self.devices().items()]
        return {"devices": sorted(rows, key=lambda d: (not d["new"], not d["here"], [int(x) for x in d["ip"].split(".")])), "wrong": self.about if self.hub.device else self.wrong}

    def one(self, req, change):
        b = req.json()
        with self.lock:
            all = dict(self.devices())
            if b.get("id") not in all:
                raise HubError("This device is not in the list", 404)
            change(all, b["id"], b)
            self.data.set("devices", all)
        self.tell()

    @route("POST", "name")
    def rename(self, req):
        self.one(req, lambda all, id, b: all.update({id: dict(all[id], name=" ".join(str(b.get("name") or "").split())[:40], new=False)}))

    @route("POST", "known")
    def known(self, req):
        self.one(req, lambda all, id, b: all.update({id: dict(all[id], new=False)}))

    @route("POST", "forget")
    def forget(self, req):
        self.one(req, lambda all, id, b: all.pop(id))
