"""Runs the Home Hub inside the Android app, which is FreeKiosk with this hub in it. HubService (Java) calls start(). Light, sound, screen and
camera are FreeKiosk's: Device.ask() talks to its REST API on this device, so the add-on for a kiosk phone works for this phone too."""
import io
import json
import os
import socket
import sys
import threading
import urllib.request

PORT = 8090
run = {"server": None, "hub": None}


class Device:
    port = PORT

    def __init__(self, java, store, wifi):
        self.java, self.store, self.wifi = java, store, wifi
        self.defaults = {"shared": False, "start": "welcome", "boot": True, "camera": False}

    # Without special rights Android lets no app switch the screen off. FreeKiosk's screensaver is black, and a touch ends it.
    SAME = {"/api/screen/off": "/api/screensaver/on", "/api/screen/on": "/api/screensaver/off"}

    def link(self, path):
        return f"http://127.0.0.1:{self.java.port()}{path}", {"X-Api-Key": self.java.key()}

    def kiosk(self, path, body):
        """FreeKiosk, in this same app."""
        from homehub.addon import HubError
        from homehub.tools import fetch
        if path == "/api/url":
            self.kiosk("/api/wake", {})
            body = {"url": f"http://127.0.0.1:{self.port}{body['url']}"}
        url, key = self.link(self.SAME.get(path, path))
        try:
            d = json.loads(fetch(url, body, key, 6))["data"]
        except (HubError, ValueError, KeyError):
            raise HubError("Home Hub is not open on this phone. Open it there first.", 502)
        if d.get("error"):
            raise HubError(d["error"], 502)
        if path == "/api/status":
            d["screen"]["on"] = d["screen"]["on"] and not d["screen"].get("screensaverActive")
        return d

    def camera(self, side):
        """The live picture of FreeKiosk's camera, as it comes in."""
        url, key = self.link(f"/api/camera/stream?camera={side}")
        return urllib.request.urlopen(urllib.request.Request(url, headers=key), timeout=15)

    def ask(self, path, body=None):
        from homehub.addon import HubError
        if path.startswith("/api/"):
            return self.kiosk(path, body)
        d = json.loads(self.java.ask(path, json.dumps(body or {})))
        if d.get("error"):
            raise HubError(d["error"], 502)
        return d

    def get(self, key):
        return self.ask("/app/state").get(key) if key in ("saver", "home", "sees") else self.store.get(key, self.defaults.get(key))

    def set(self, key, value):
        self.store.set(key, value)

    def share(self, on):
        """Answer the other devices too, or only this phone. The answer to this request goes out first."""
        self.set("shared", on)
        threading.Timer(.4, serve).start()


def serve():
    from homehub.server import make_server
    old, hub = run["server"], run["hub"]
    if old:
        old.leave()
    shared = hub.device.get("shared")
    run["server"] = make_server(hub, "0.0.0.0" if shared else "127.0.0.1", Device.port, locked=True)
    threading.Thread(target=run["server"].serve_forever, daemon=True).start()


def iphone_photos(java):
    """Android can open HEIC photos by itself, so the hub needs no extra package for them."""
    from PIL import Image
    import homehub.tools

    def accept(start):
        return start[4:8] == b"ftyp" and start[8:12] in (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1", b"avif")

    def open_it(file, name=None):
        file.seek(0)
        made = java.jpeg(file.read())
        if not made:
            raise SyntaxError("Android cannot open this photo")
        return Image.open(io.BytesIO(bytes(made)))
    Image.register_open("PHONE", open_it, accept)
    homehub.tools.HEIC = True


def start(java, code, data, port=PORT):
    """code: the folder with the homehub package. data: where the settings and photos are."""
    if run["server"]:
        return Device.port
    with socket.socket() as s:
        s.settimeout(2)
        if s.connect_ex(("127.0.0.1", port)) == 0:          # before anything is opened: the address stays the same, so only one can run
            raise RuntimeError("Another Home Hub is running on this phone. Stop it first: pull down the notifications and tap Stop at the other Home Hub.")
    Device.port = port
    if code not in sys.path:
        sys.path.insert(0, code)
    from homehub.hub import Hub, Store
    try:
        if java.canHeic():
            iphone_photos(java)
    except Exception as e:
        print("HEIC photos are not possible:", e)
    hub = Hub(os.path.join(data, "hub"))
    hub.device = Device(java, hub.store("thisphone_app"), Store(os.path.join(data, "wifi.json")))      # next to the hub's folder, so it is in no backup
    run["hub"] = hub
    hub.load_addons()
    serve()
    return port


def first_page():
    return sys.modules["homehub.addons.thisphone"].PAGES.get(run["hub"].device.get("start"), "/a/thisphone")


def camera_off():
    """Stop, on the sign that shows while somebody looks."""
    sys.modules["homehub.addons.thisphone"].camera(run["hub"].device, False)


def wants_boot(data):
    try:
        with open(os.path.join(data, "hub", "thisphone_app.json"), encoding="utf-8") as f:
            return json.load(f).get("boot", True)
    except (OSError, ValueError):
        return True
