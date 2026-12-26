"""Runs the Home Hub inside the Android app. HubService (Java) calls start() and stop(). Everything Android can do is behind Device.ask(),
which speaks the same language as the FreeKiosk app, so the add-on for a kiosk phone works for this phone too."""
import io
import json
import os
import sys
import threading
import urllib.parse

PORT = 8090
SETUP = "/a/thisphone"                      # the page of this device itself, with its switches
WAITING = SETUP + "?wait"
THERE = {"frame": "/frame?name={name}", "standby": "/a/standby?screen={id}", "home": "/"}         # what this device shows as a screen of another hub
run = {"server": None, "hub": None}


class Device:
    port = PORT

    def __init__(self, java, store, wifi, keys):
        from homehub.screen import Screen
        self.java, self.store, self.wifi = java, store, wifi
        self.defaults = {"shared": False, "start": "welcome", "boot": True, "page": "frame"}
        self.refused, self.wants = False, "eyes"          # wants: what Android was asked for
        self.screen = Screen(keys, self.tell, self.obey, self.turned)

    def ask(self, path, body=None):
        from homehub.addon import HubError
        d = json.loads(self.java.ask(path, json.dumps(body or {})))
        if d.get("error"):
            raise HubError(d["error"], 502)
        return d

    def get(self, key):
        return self.ask("/app/state").get(key) if key in ("saver", "home", "notes") else self.store.get(key, self.defaults.get(key))

    def set(self, key, value):
        self.store.set(key, value)

    def share(self, on):
        """Answer the other devices too, or only this phone. The answer to this request goes out first."""
        self.set("shared", on)
        threading.Timer(.4, serve).start()

    # -- as a screen of another hub ----------------------------------------------
    def role(self):
        """After joining or leaving a main hub. The answer to this request goes out first."""
        run["hub"].only_run({"thisphone"} if self.screen.hub else None)
        self.ask("/app/eyes/close")
        self.window()
        threading.Timer(.4, serve).start()

    def window(self):
        """The window of the app may open the pages of this main hub and of no other."""
        self.ask("/app/role", {"hub": self.screen.hub["url"] if self.screen.hub else ""})

    # -- its camera: only for the main hub, and off until somebody switches it on at this device. This is kept next to the key, so it is in no backup.
    def eyes(self):
        e = self.ask("/app/eyes")
        return {"on": bool(self.screen.hub and self.screen.store.get("eyes") and e.get("allowed")), "sides": e.get("sides") or [], "watched": bool(e.get("side")), "torch": e.get("torch"), "stuck": e.get("stuck"), "refused": self.refused}

    def look(self, on):
        self.refused, self.wants = False, "eyes"
        if on and not self.screen.hub:
            from homehub.addon import HubError
            raise HubError("Only a screen of a main hub can show its camera", 409)
        if on and not self.ask("/app/eyes").get("allowed"):
            self.ask("/app/eyes/ask")       # Android asks the person, and the answer comes to allowed()
            return
        self.screen.store.set("eyes", on)
        if not on:
            self.ask("/app/eyes/close")
        self.screen.news()

    def moves(self):
        """Does the dark screen go on when somebody walks by? This works with and without a main hub, and no picture leaves the device."""
        e = self.ask("/app/eyes")
        return {"on": bool(self.screen.store.get("motion") and e.get("allowed")), "there": bool(e.get("sides")), "refused": self.refused}

    def guard(self, on):
        self.refused, self.wants = False, "motion"
        if on and not self.ask("/app/eyes").get("allowed"):
            self.ask("/app/eyes/ask")
            return
        self.screen.store.set("motion", on)
        self.ask("/app/motion", {"on": on})
        self.screen.news()

    def tell(self):
        """How this device is, for the main hub."""
        from homehub.addon import HubError
        try:
            s, more, eyes = self.ask("/api/status"), self.ask("/app/about"), self.eyes()
        except HubError:
            return {}
        part = lambda k: s.get(k) or {}
        page = {"/frame": "frame", "/a/standby": "standby", "/": "home"}.get(more.get("page"))
        return {"battery": part("battery").get("level"), "charging": part("battery").get("charging"), "warm": part("battery").get("temperature"), "light": part("screen").get("brightness"),
                "on": part("screen").get("on"), "volume": part("audio").get("volume"), "follow": part("autoBrightness").get("enabled"), "storage": part("storage").get("usedPercent"),
                "page": page, "cameras": eyes["sides"], "eyes": eyes["sides"] if eyes["on"] else [], "moves": self.moves()["on"], "watched": eyes["watched"], "stuck": eyes["stuck"], "torch": eyes["torch"], **{k: more.get(k) for k in ("wifi", "model", "android", "version", "front")}}

    def obey(self, orders):
        from homehub.addon import HubError
        ways = {"light": lambda v: self.ask("/api/brightness", {"value": v}), "volume": lambda v: self.ask("/api/volume", {"value": v}),
                "follow": lambda v: self.ask("/api/autoBrightness/" + ("enable" if v else "disable")), "on": lambda v: self.ask("/api/screen/" + ("on" if v else "off")),
                "page": self.show, "setup": lambda v: self.ask("/api/url", {"url": SETUP}), "reload": lambda v: self.ask("/app/reload"), "find": lambda v: self.ask("/app/find"),
                "ring": lambda v: self.ask("/app/ring"), "torch": lambda v: self.ask("/app/torch", {"on": v}), "camera": lambda v: self.eyes()["on"] and self.ask("/app/eyes/open", {"side": v, "hub": self.screen.hub["name"]})}
        for k, v in orders.items():
            try:
                if k in ways:
                    ways[k](v)
            except HubError as e:           # the window may be closed. The others can still be done.
                print("Not possible:", k, e)

    def there(self):
        h = self.screen.hub
        return h["url"] + THERE.get(self.get("page"), "/").format(name=urllib.parse.quote(h["me"]), id=h["screen"])

    def show(self, page=None):
        """Open the main hub on this device."""
        if page in THERE:
            self.set("page", page)
        self.ask("/api/url", {"hub": self.screen.hub["url"], "url": self.there()[len(self.screen.hub["url"]):]})

    def turned(self):
        """The main hub answers, or it does not any more. When it is back, the page that waits opens it."""
        def missing():
            from homehub.addon import HubError
            if self.screen.hub and not self.screen.ok:
                try:
                    self.ask("/api/url", {"url": WAITING})
                except HubError:
                    pass                    # nobody looks at it
        if not self.screen.ok:
            threading.Timer(1 if self.screen.why == "unknown" else 45, missing).start()


def serve():
    from homehub.server import make_server
    old, hub = run["server"], run["hub"]
    if old:
        old.leave()
    shared = hub.device.get("shared") and not hub.device.screen.hub          # a screen of another hub answers nobody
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


def start(java, code, data, port=None):
    """code: the folder with the homehub package. data: where the settings and photos are."""
    global PORT
    PORT = Device.port = port or PORT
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
    hub.device = Device(java, hub.store("thisphone_app"), Store(os.path.join(data, "wifi.json")), Store(os.path.join(data, "screen.json")))      # these two are next to the hub's folder, so they are in no backup
    run["hub"] = hub
    hub.only = {"thisphone"} if hub.device.screen.hub else None
    hub.device.window()
    hub.device.ask("/app/motion", {"on": bool(hub.device.screen.store.get("motion"))})
    hub.load_addons()
    serve()
    hub.device.screen.start()
    return PORT


def offer(text):
    """The camera of this device read the code of a main hub. Only a question comes up."""
    from homehub.addon import HubError
    from homehub.server import lan_address
    s = run["hub"].device.screen
    try:
        if s.read(text)["url"] in (f"http://{lan_address()}:{PORT}", f"http://127.0.0.1:{PORT}"):
            s.offer = None
            raise HubError("This is the code of this device itself. Scan it with the device that should become a screen.")
    except HubError as e:
        s.wrong = str(e)
    return "/a/thisphone"


def allowed(yes):
    """The person has answered Android's question about the camera."""
    d = run["hub"].device
    (d.guard if d.wants == "motion" else d.look)(bool(yes))
    d.refused = not yes


def stop_eyes():
    """Somebody pressed Stop on the sign over the picture."""
    run["hub"].device.look(False)


def picture(jpeg, side, turn):
    """One picture of the camera. Tells whether to go on."""
    d = run["hub"].device
    try:
        return bool(d.screen.hub and d.screen.store.get("eyes")) and d.screen.picture(bytes(jpeg), side, turn)
    except Exception as e:                  # the main hub asks again when somebody still watches
        print("A picture did not arrive:", type(e).__name__)
        return False


def stuck():
    """The camera could not start, or this app came to the front or went behind another one. The main hub says so to whoever looks."""
    run["hub"].device.screen.news()


def network():
    """The Wi-Fi came back, or it is another one."""
    if run["hub"]:
        run["hub"].device.screen.retry()


def first_page():
    d = run["hub"].device
    if d.screen.hub:
        return d.there() if d.screen.ok else WAITING
    return sys.modules["homehub.addons.thisphone"].PAGES.get(run["hub"].device.get("start"), "/a/thisphone")


def wants_boot(data):
    try:
        with open(os.path.join(data, "hub", "thisphone_app.json"), encoding="utf-8") as f:
            return json.load(f).get("boot", True)
    except (OSError, ValueError):
        return True
