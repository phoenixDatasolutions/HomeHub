"""The screens of this hub: other phones and tablets with the Home Hub app that show it and can be controlled from here.
How they join and how the messages are signed is in homehub/link.py. The other side is homehub/screen.py."""
import ipaddress
import os
import threading
import time

from homehub import link
from homehub.addon import Addon, HubError, route
from homehub.hub import Store
from homehub.server import Response, lan_address
from homehub.tools import day_times, qr_code, within

GOOD_FOR, WAIT, GONE, MOST = 600, 25, 45, 30        # seconds a code works, a screen waits, until it counts as gone; how many screens
LOOKS = 12                                          # seconds a camera goes on after the last page that watches it has said so
PATH = "/api/addons/screens/"
DO = {"light": lambda v: link.whole(v) is not None, "volume": lambda v: link.whole(v) is not None, "follow": lambda v: isinstance(v, bool),
      "on": lambda v: isinstance(v, bool), "page": lambda v: v in link.PAGES, "reload": lambda v: v is True, "find": lambda v: v is True, "setup": lambda v: v is True, "torch": lambda v: isinstance(v, bool)}
KEPT = ("light", "volume", "follow", "on", "page", "torch")


def own_device(req):
    ip = ipaddress.ip_address(req.client)
    return (getattr(ip, "ipv4_mapped", None) or ip).is_loopback


class Screens(Addon):
    id = "screens"
    name = "Screens"
    about = "Other phones and tablets with the Home Hub app show this hub, and you control them from here."
    page = "screens.html"

    def start(self):
        self.change, self.live = threading.Condition(), {}         # live: what is known about a screen while the hub runs
        self.code, self.joining, self.wrong = None, {}, []
        self.keep = Store(os.path.join(self.hub.path("screens"), "screens.keys"))       # not a .json file, so it is in no backup
        self.run = object()
        threading.Thread(target=self.watch_times, args=(self.run,), daemon=True, name="screen times").start()

    def stop(self):
        self.run = None
        with self.change:
            self.live.clear()
            self.change.notify_all()

    def known(self):
        return self.keep.get("screens", [])

    def one(self, id):
        return next((s for s in self.known() if s["id"] == id), None)

    def there(self, id):
        return time.monotonic() - self.live.get(id, {}).get("seen", -1e9) < GONE

    def public(self, s):
        return {"id": s["id"], "name": s["name"], "dark": s.get("dark"), "left": s.get("left", False), "there": self.there(s["id"]), "state": self.live.get(s["id"], {}).get("state") or {}}

    def card(self):
        all = [s for s in self.known() if not s.get("left")]
        if not all:
            return None
        n = sum(self.there(s["id"]) for s in all)
        return {"icon": "phone", "value": f"{n} of {len(all)} on" if n < len(all) else f"{n} screen{'s' * (n != 1)} on", "text": ", ".join(s["name"] for s in all if not self.there(s["id"])) + " not reachable" if n < len(all) else "All connected"}

    def trouble(self):
        low = [s["name"] for s in self.known() if self.there(s["id"]) for x in [self.live[s["id"]]["state"]] if (x.get("battery") or 100) <= 15 and not x.get("charging")]
        return f"{low[0]}: the battery is low" if low else ""

    def tell(self):
        self.hub.emit("devices", {})
        self.hub.emit("cards", {})

    # -- for the pages ---------------------------------------------------------
    @route("GET", "list")
    def list(self, req):
        return {"screens": [self.public(s) for s in self.known()], "here": own_device(req), "port": req.port}

    @route("POST", "code")
    def new_code(self, req):
        """Only on the hub's own device: anywhere else the secret would go over the network."""
        if not own_device(req):
            raise HubError("Open this page on the device the hub runs on, to add a screen", 403)
        if len(self.known()) >= MOST:
            raise HubError(f"A hub can have {MOST} screens")
        address = lan_address()
        if address.startswith("127."):
            raise HubError("This device is not in your Wi-Fi right now")
        if self.hub.listens == "127.0.0.1":
            raise HubError("Let your other devices use this hub first", 409)
        secret = link.new_secret()
        with self.change:
            self.code = {"id": link.name_of(secret), "secret": secret, "until": time.monotonic() + GOOD_FOR}
        return {"code": qr_code(link.write_code(f"http://{address}:{req.port}", self.hub.hub_settings()["home"], secret)), "address": f"{address}:{req.port}", "letters": " ".join(secret[i:i + 4] for i in range(0, 16, 4)), "seconds": GOOD_FOR}

    @route("POST", "no-code")
    def no_code(self, req):
        if own_device(req):
            self.code = None

    @route("POST", "name")
    def rename(self, req):
        b = req.json()
        self.edit(str(b.get("id")), name=link.tidy(b.get("name"), "Screen"))

    def edit(self, id, **new):
        with self.change:
            if not self.one(id):
                raise HubError("This screen was removed", 404)
            self.keep.set("screens", [dict(s, **new) if s["id"] == id else s for s in self.known()])
        self.tell()

    @route("POST", "remove")
    def remove(self, req):
        id = str(req.json().get("id"))
        with self.change:
            self.keep.set("screens", [s for s in self.known() if s["id"] != id])
            self.live.pop(id, None)
            self.change.notify_all()
        self.tell()

    @route("POST", "set")
    def set(self, req):
        """{"id": one screen, or "all", "light": 40}"""
        b = req.json()
        id, do = b.pop("id", None), b
        if not do or any(k not in DO or not DO[k](v) for k, v in do.items()):
            raise HubError("A screen cannot do that")
        if id == "all" and ("find" in do or "setup" in do):
            raise HubError("Only one at a time")
        with self.change:
            to = [s for s in self.known() if id == s["id"] or id == "all" and not s.get("left")]
            if not to:
                raise HubError("There is no such screen", 404)
            on = [s for s in to if self.there(s["id"])]
            if not on:
                raise HubError(f"{to[0]['name']} does not answer" if len(to) == 1 else "No screen answers", 409)
            for s in on:
                self.order(s["id"], do)
        self.tell()
        return {"done": [s["name"] for s in on], "gone": [s["name"] for s in to if s not in on]}

    def order(self, id, do):
        self.live[id]["do"].update(do)
        self.live[id]["state"].update({k: v for k, v in do.items() if k in KEPT})
        self.change.notify_all()

    # -- dark at set times -------------------------------------------------------
    @route("POST", "times")
    def set_times(self, req):
        """{"id": one screen, "dark": ["23:00", "07:00"]}, or null for a screen that has no times."""
        b = req.json()
        self.edit(str(b.get("id")), dark=day_times(b.get("dark")))
        self.times()

    def watch_times(self, run):
        while self.run is run:
            self.times()
            time.sleep(2)

    def times(self, now=None):
        """Only when a time begins or ends, so what somebody chooses by hand in between stays. A screen that was away then gets it when it is back."""
        loud = self.hub.loud()
        with self.change:
            for s in self.known():
                dark = within(s.get("dark"), now)
                if not self.there(s["id"]):
                    continue
                live = self.live[s["id"]]
                back = live.pop("back", False)          # its app may have started again, and then it is lit
                if (dark != s.get("is_dark", False) or dark and back) and not (dark and loud):        # first it rings to the end
                    self.order(s["id"], {"on": not dark})
                    self.edit(s["id"], is_dark=dark)
                if loud and loud != live.get("loud"):
                    live["loud"] = loud
                    self.order(s["id"], {"ring": True})     # a dark one goes on for a while, and dark again by itself

    # -- the camera of a screen. It must be switched on at that device. Pictures are only in memory, and only the newest one.
    @route("POST", "watch")
    def watch(self, req):
        """A page watches. It says so every few seconds ("more"), or the camera stops. Who comes later sees the side that is open."""
        b = req.json()
        id, side = str(b.get("id")), b.get("side")
        with self.change:
            live = self.live.get(id)
            if not self.one(id) or not live or not self.there(id):
                raise HubError("This screen does not answer", 409)
            if side is None:                            # enough
                live.pop("eye", None)
                self.change.notify_all()
                return
            if side not in link.EYES or side not in live["state"].get("eyes", []):
                raise HubError("This camera is off. It can only be switched on at the device itself.", 403)
            eye, now = live.get("eye"), time.monotonic()
            if b.get("more") and eye and eye["until"] >= now and eye["side"] in live["state"]["eyes"]:
                side = eye["side"]
            if not eye or eye["side"] != side or eye["until"] < now:
                live["eye"] = eye = {"side": side, "n": 0, "jpeg": b"", "turn": 0, "last": 0}
                live["state"].pop("stuck", None)        # that was the last time. The device tells it again
            eye["until"] = now + LOOKS
            if now - eye["last"] > 4:                   # it has not started yet, or a picture was lost on the way
                eye["last"], live["do"]["camera"] = now, side
                self.change.notify_all()
            return {"side": side, "stuck": live["state"].get("stuck", "")}

    @route("GET", "camera")
    def camera(self, req):
        """The next picture after number `after`. Waits for it a while. With the header, so that no other website can show it."""
        if req.headers.get("X-Hub") != "1":
            raise HubError("Missing the X-Hub header", 403)
        id, end = req.query.get("id"), time.monotonic() + 8
        after = int(req.query.get("after") or 0) if (req.query.get("after") or "0").isdigit() else 0
        with self.change:
            while True:
                eye = self.live.get(id, {}).get("eye")
                if not eye or time.monotonic() > end and eye["n"] <= after:
                    return Response(code=204)           # off, or not ready yet
                if eye["n"] > after:
                    return Response(eye["jpeg"], "image/jpeg", headers={"X-Number": str(eye["n"]), "X-Turn": str(eye["turn"])})
                self.change.wait(1)

    @route("POST", "picture")
    def picture(self, req):
        sealed, jpeg = link.split_picture(req.read(link.PICTURE + 4 * link.LIMIT))
        with self.change:
            id, live, talk, b = self.heard(sealed, "picture")
            if not link.right_picture(b, jpeg):
                raise link.Forged()
            eye = live.get("eye")
            more = bool(eye and eye["until"] > time.monotonic() and eye["side"] == b.get("side"))
            if more:
                eye.update(jpeg=jpeg, n=eye["n"] + 1, last=time.monotonic(), turn=b.get("turn") if b.get("turn") in (0, 90, 180, 270) else 0)
                self.change.notify_all()
            elif eye and eye["until"] <= time.monotonic():
                live.pop("eye")
        return link.seal(talk["down"], "down", PATH + "picture", {"n": b["n"], "more": more})

    # -- for the screens -------------------------------------------------------
    @route("POST", "join")
    def join(self, req):
        sealed = req.json(4 * link.LIMIT)
        b = link.look(sealed)
        with self.change:
            now, c = time.monotonic(), self.code
            self.wrong = [t for t in self.wrong if now - t < 60]
            if len(self.wrong) >= 10:
                raise HubError("Too many tries. Wait a minute.", 429)
            if not c or now > c["until"] or b.get("code") != c["id"]:
                self.wrong.append(now)
                raise HubError("This code is used or too old. Make a new one on the main hub.", link.UNKNOWN)
            try:
                b = link.unseal(link.key(c["secret"], "join", "up"), "up", PATH + "join", sealed)
            except link.Forged:
                self.wrong.append(now)
                raise
            self.code, mine, id = None, link.number(), link.number()[:12]
            self.joining = {id: {"id": id, "name": link.tidy(b.get("name"), "Screen"), "key": link.key(c["secret"], "for good", id, str(b.get("random")), mine).hex()}}
        return link.seal(link.key(c["secret"], "join", "down"), "down", PATH + "join", {"screen": id, "random": mine, "yours": b.get("random"), "hub": self.hub.hub_settings()["home"]})

    @route("POST", "hello")
    def hello(self, req):
        """Each time a screen connects, both sides send a new random number and make keys for this connection."""
        sealed = req.json(4 * link.LIMIT)
        id = str(link.look(sealed).get("screen"))
        with self.change:
            s = self.one(id) or self.joining.get(id)
            if not s:
                raise HubError("This hub does not know this screen any more", link.UNKNOWN)
            k = bytes.fromhex(s["key"])
            b, mine = link.unseal(link.key(k, "up"), "up", PATH + "hello", sealed), link.number()
            talk = link.key(k, "talk", str(b.get("random")), mine)
            live = self.live.setdefault(id, {"fresh": [], "talk": None, "state": {}, "do": {}, "sent": None, "seen": -1e9})
            # It counts when the first message with the new keys comes. A repeated old "hello" changes nothing.
            live["fresh"] = live["fresh"][-4:] + [{"id": link.number(), "up": link.key(talk, "up"), "down": link.key(talk, "down"), "n": 0}]
            return link.seal(link.key(k, "down"), "down", PATH + "hello", {"yours": b.get("random"), "random": mine, "talk": live["fresh"][-1]["id"]})

    @route("POST", "bye")
    def bye(self, req):
        """A screen is its own hub again, or belongs to another one. It has forgotten its key, so it can only come back with a new code."""
        with self.change:
            id, live, talk, b = self.heard(req.json(4 * link.LIMIT), "bye")
            self.joining.pop(id, None)
            self.live.pop(id, None)
            self.change.notify_all()
            if self.one(id):
                self.edit(id, left=True)
        return link.seal(talk["down"], "down", PATH + "bye", {"n": b["n"]})

    def heard(self, sealed, what):
        """Whose message is this, and is it true and new? The messages and the pictures of a screen are counted apart."""
        look = link.look(sealed)
        id, live = str(look.get("screen")), self.live.get(str(look.get("screen")))
        if not self.one(id) and id not in self.joining:
            raise HubError("This hub does not know this screen any more", link.UNKNOWN)
        talk = next((t for t in (live["fresh"] + [live["talk"]] if live else []) if t and t["id"] == look.get("talk")), None)
        if not talk:
            raise HubError("Say hello first", 409)
        b, count = link.unseal(talk["up"], "up", PATH + what, sealed), "n" if what == "wait" else "pictures"
        if type(b.get("n")) is not int or b["n"] <= talk.get(count, 0):
            raise link.Forged()                         # somebody sent an old message again
        talk[count] = b["n"]
        return id, live, talk, b

    @route("POST", "wait")
    def wait(self, req):
        sealed = req.json(4 * link.LIMIT)
        joined = False
        with self.change:
            id, live, talk, b = self.heard(sealed, "wait")
            n = b["n"]
            if id in self.joining:
                new = self.joining.pop(id)
                old = next((s for s in self.known() if s.get("left") and s["name"] == new["name"]), None)       # it is back
                if old and old.get("dark"):
                    new["dark"] = old["dark"]
                self.keep.set("screens", [s for s in self.known() if s is not old] + [new])
                joined = True
            was = (self.there(id), live["state"])
            live["talk"], live["fresh"] = talk, []
            if live["sent"] and b.get("got") == live["sent"][0]:
                live["sent"] = None
            elif live["sent"]:                          # the last answer was lost on the way
                live["do"], live["sent"] = {**live["sent"][1], **live["do"]}, None
            live["state"] = {**clean(b.get("state")), **{k: v for k, v in live["do"].items() if k in KEPT}}
            live["seen"] = time.monotonic()
            if not was[0]:
                live["back"] = True
            if live.get("eye") and live["eye"]["side"] not in live["state"]["eyes"]:
                live.pop("eye")                         # switched off at the device
                self.change.notify_all()
            eye = live.get("eye")
            if eye and eye["until"] > live["seen"] and was[1].get("stuck") and not live["state"].get("stuck"):
                eye["last"], live["do"]["camera"] = live["seen"], eye["side"]           # somebody still looks, and it can start again
            news = was != (True, live["state"])
        if joined:
            self.hub.emit("joined", {"id": id, "name": self.one(id)["name"]})
        if news:
            self.tell()
        end = time.monotonic() + min(WAIT, max(0, link.whole(b.get("wait"), 0, WAIT) or 0))
        while True:
            with self.change:
                if self.live.get(id) is not live or not self.one(id):
                    raise HubError("This hub does not know this screen any more", link.UNKNOWN)
                if live["talk"] is not talk or talk["n"] != n:
                    raise HubError("There is a newer connection", 409)
                left = end - time.monotonic()
                live["seen"] = time.monotonic()
                if live["do"] or left <= 0:
                    do, live["do"] = live["do"], {}
                    if do:
                        live["sent"] = (link.number(), do)
                    return link.seal(talk["down"], "down", PATH + "wait", {"n": n, "do": do, "id": live["sent"][0] if do else None})
                self.change.wait(min(left, 2))
            if req.left():
                raise ConnectionError


def clean(state):
    """What a screen says about itself. Only what is expected, and nothing that could surprise a page."""
    s = state if isinstance(state, dict) else {}
    out = {k: link.whole(s.get(k)) for k in ("battery", "light", "volume", "wifi", "storage")}
    out.update({k: s[k] if isinstance(s.get(k), bool) else None for k in ("charging", "follow", "on", "watched", "torch", "moves", "front")})
    for k in ("cameras", "eyes"):                       # which it has, and which the person there allows
        out[k] = [e for e in link.EYES if isinstance(s.get(k), list) and e in s[k]]
    out["cameras"] = out["cameras"] or out["eyes"]      # an older app only tells what is allowed
    out["stuck"] = s.get("stuck") if s.get("stuck") in link.STUCK else None
    out.update({"page": s.get("page") if s.get("page") in link.PAGES else None, "warm": link.whole(s.get("warm"), -40, 120), "model": link.tidy(s.get("model")), "version": link.tidy(s.get("version")), "android": link.tidy(s.get("android"))})
    return {k: v for k, v in out.items() if v not in (None, "")}
