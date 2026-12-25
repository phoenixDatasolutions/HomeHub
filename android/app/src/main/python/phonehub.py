"""Runs the Home Hub inside the Android app. HubService (Java) calls start() and stop(). Everything Android can do is behind Device.ask(),
which speaks the same language as the FreeKiosk app, so the add-on for a kiosk phone works for this phone too."""
import io
import json
import os
import sys
import threading

PORT = 8090
run = {"server": None, "hub": None}


class Device:
    port = PORT

    def __init__(self, java, store, wifi):
        self.java, self.store, self.wifi = java, store, wifi
        self.defaults = {"shared": False, "start": "welcome", "boot": True}

    def ask(self, path, body=None):
        from homehub.addon import HubError
        d = json.loads(self.java.ask(path, json.dumps(body or {})))
        if d.get("error"):
            raise HubError(d["error"], 502)
        return d

    def get(self, key):
        return self.ask("/app/state").get(key) if key in ("saver", "home") else self.store.get(key, self.defaults.get(key))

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
        old.shutdown()
        old.server_close()
    shared = hub.device.get("shared")
    run["server"] = make_server(hub, "0.0.0.0" if shared else "127.0.0.1", PORT, locked=True)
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


def start(java, code, data):
    """code: the folder with the homehub package. data: where the settings and photos are."""
    if run["server"]:
        return PORT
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
    return PORT


def first_page():
    return sys.modules["homehub.addons.thisphone"].PAGES.get(run["hub"].device.get("start"), "/a/thisphone")


def wants_boot(data):
    try:
        with open(os.path.join(data, "hub", "thisphone_app.json"), encoding="utf-8") as f:
            return json.load(f).get("boot", True)
    except (OSError, ValueError):
        return True
