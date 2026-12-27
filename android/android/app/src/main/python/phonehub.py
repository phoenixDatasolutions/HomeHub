"""Runs the Home Hub inside the Android app, which is FreeKiosk with this hub in it. HubService (Java) calls start(). Light, sound, screen and
camera are FreeKiosk's: Device.ask() talks to its REST API on this device, so the add-on for a kiosk phone works for this phone too."""
import io
import json
import os
import socket
import sys
import threading
import urllib.parse
import urllib.request

PORT = 8090
run = {"server": None, "hub": None}
serving = threading.Lock()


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
            if body["url"].startswith("/"):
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


PAGES = {"frame": "/frame", "standby": "/a/standby", "home": "/"}


class Role:
    """This device as a screen of another hub, once somebody chose that on it. Its own hub then rests: only the page of this device still opens,
    and only on the device itself. Nothing is deleted, and an update never changes the role."""

    def __init__(self, hub, store):
        from homehub.screen import Screen
        self.hub, self.device, self.store, self.wrong, self.lost = hub, hub.device, store, "", False
        self.screen = Screen(store, self.state, self.obey, self.changed)

    @property
    def main(self):
        return self.screen.hub

    @property
    def kiosk(self):
        return self.hub.addons["kiosk"]         # it rests too, but it knows how FreeKiosk is asked

    def tell(self, *what):
        """To the window of the app. When it is not open, it asks by itself later."""
        from homehub.addon import HubError
        try:
            self.device.ask(*what)
        except HubError:
            pass

    # -- joining and leaving ---------------------------------------------------
    def read(self, text):
        """A code was scanned or typed. Nothing happens until the person says yes."""
        from homehub.addon import HubError
        self.wrong = ""
        try:
            self.screen.read(text)
        except HubError as e:
            self.wrong = str(e)

    def rests(self):
        """What would not ring any more, in words. It must not stop without a word."""
        t = self.hub.addons.get("timers")
        on = [(len([a for a in t.alarms() if a["on"]]), "alarm"), (len(t.timers), "timer")] if t and t in self.hub.active() else []
        r = self.hub.addons.get("routines")
        on.append((sum(x["on"] for x in r.all().values()) if r and r in self.hub.active() else 0, "routine"))
        words = [f"{n} {what}{'s' * (n != 1)}" for n, what in on if n]
        return " and ".join(filter(None, [", ".join(words[:-1]), *words[-1:]]))

    def join(self):
        from homehub.addon import HubError
        try:
            model = self.device.ask("/api/status").get("device", {}).get("model")
        except HubError:
            model = ""
        self.screen.join(model or "Screen")
        self.store.set("page", "frame")
        try:                                    # it may be dimmed for the night, and nobody would light it again
            was = self.kiosk.data.get("before")
            if was:
                self.kiosk.follow(was["brightness"]) if was["follow"] else self.kiosk.light(was["brightness"] or 45, False)
                self.kiosk.data.set("before", None)
        except HubError:
            pass
        self.turn()

    def leave(self):
        self.screen.leave()
        self.wrong, self.lost = "", False
        self.turn()

    def turn(self):
        """The other role. The answer to this request goes out first."""
        self.hub.only_run({"thisphone"} if self.main else None)

        def soon():
            if self.device.get("shared"):       # other devices came in until now, or may again
                serve()
            self.tell("/app/role")
        threading.Timer(.4, soon).start()

    # -- what the window shows -------------------------------------------------
    def url(self, page=None):
        page, path = page or self.store.get("page", "frame"), ""
        if page == "frame":
            path = "?name=" + urllib.parse.quote(self.main["me"])
        return self.main["url"] + PAGES[page] + path

    def open(self, page):
        self.store.set("page", page)
        self.tell("/app/page")                  # what the app opens the next time, and after a while without a touch
        self.device.ask("/api/url", {"url": self.url()})

    def own_page(self, *_):
        self.device.ask("/api/url", {"url": "/a/thisphone"})

    def trouble(self):
        if not self.main or self.screen.ok or self.screen.why not in ("silent", "unknown"):
            return ""
        name = self.main["name"]
        return f"{name} has removed this device" if self.screen.why == "unknown" else f"{name} does not answer. This device keeps looking for it."

    def changed(self):
        if self.trouble():
            self.lost = True
        self.tell("/app/main", {"text": self.trouble()})
        if self.screen.ok and self.lost:        # it may have another address now, and the window may show that nothing came
            self.lost = False
            self.tell("/app/role")

    # -- for the main hub ------------------------------------------------------
    def state(self):
        from homehub import __version__
        from homehub.addon import HubError
        out = {"version": __version__}
        try:
            raw, s = self.device.ask("/api/status"), self.kiosk.status()
        except HubError:
            return out                          # the app is not open on the screen
        at, info = str((raw.get("webview") or {}).get("currentUrl") or ""), raw.get("device") or {}
        if self.main and at.startswith(self.main["url"] + "/"):
            out["page"] = next((k for k, path in PAGES.items() if urllib.parse.urlsplit(at).path == path), None)
        return dict(out, **{k: s[k] for k in ("battery", "charging", "volume", "follow", "on", "warm", "storage")}, light=s["brightness"], model=info.get("model"), android=info.get("androidVersion"))

    def obey(self, orders):
        """What the main hub asks for. homehub/link.py says what that can be."""
        from homehub.addon import HubError
        k, ask = self.kiosk, self.device.ask
        steps = {"on": k.screen, "follow": lambda v: k.follow() if v else ask("/api/autoBrightness/disable", {}), "light": lambda v: k.light(v, k.status()["follow"]),
                 "volume": lambda v: ask("/api/volume", {"value": v}), "page": self.open, "reload": lambda v: ask("/api/reload", {}), "find": lambda v: ask("/api/audio/beep", {}),
                 "say": lambda v: ask("/api/tts", {"text": v}), "setup": self.own_page}
        for what, step in steps.items():
            if what in orders:
                try:
                    step(orders[what])
                except HubError as e:
                    print("Could not do what the main hub asked for:", what, e)


def serve():
    """Answer the devices that may use the hub now. Two changes shortly after each other wait for each other: there is only one port."""
    from homehub.server import make_server
    with serving:
        old, hub = run["server"], run["hub"]
        if old:
            old.leave()
        shared = hub.device.get("shared") and not hub.device.role.main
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
    hub.device.role = Role(hub, Store(os.path.join(data, "screen.json")))       # the key of the main hub: next to the hub's folder too, so it is in no backup
    if hub.device.role.main:
        hub.only = {"thisphone"}
    run["hub"] = hub
    hub.load_addons()
    serve()
    hub.device.role.screen.start()
    return port


def first_page():
    role = run["hub"].device.role
    if role.main:
        return role.url()
    return sys.modules["homehub.addons.thisphone"].PAGES.get(run["hub"].device.get("start"), "/a/thisphone")


def main_hub():
    """The address of the main hub, when this device is a screen of it."""
    main = run["hub"].device.role.main
    return main["url"] if main else ""


def trouble():
    return run["hub"].device.role.trouble()


def scanned(text):
    run["hub"].device.role.read(text)


def own_page():
    """The page of this device, also while it shows another hub."""
    run["hub"].device.role.own_page()


def camera_off():
    """Stop, on the sign that shows while somebody looks."""
    sys.modules["homehub.addons.thisphone"].camera(run["hub"].device, False)


def wants_boot(data):
    try:
        with open(os.path.join(data, "hub", "thisphone_app.json"), encoding="utf-8") as f:
            return json.load(f).get("boot", True)
    except (OSError, ValueError):
        return True
