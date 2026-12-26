"""This device as a screen of another hub. It calls that hub, shows one of its pages and does what it asks for. Nothing here listens.
The other side is homehub/addons/screens.py, and the signing is in homehub/link.py."""
import json
import threading
import urllib.error
import urllib.request

from . import link
from .addon import HubError

PATH = "/api/addons/screens/"
WAIT = 25


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


class Screen:
    def __init__(self, store, state, do, changed=lambda: None, wait=WAIT):
        """store: a file of its own for the key. state(): how the device is. do(orders): carry them out. changed(): show something else."""
        self.store, self.state, self.do, self.changed, self.wait = store, state, do, changed, wait
        self.offer, self.wrong, self.run, self.ok, self.why = None, "", None, False, ""       # wrong: what is the matter with a code
        self.again, self.line, self.shots = threading.Event(), None, 0             # line: the keys of this connection
        self.web = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    @property
    def hub(self):
        return self.store.get("hub")

    # -- joining ---------------------------------------------------------------
    def read(self, text):
        """The code was scanned. Nothing happens until the person says yes."""
        self.offer, self.wrong = None, ""
        self.offer = link.read_code(text)
        return {"url": self.offer["url"], "name": self.offer["name"]}

    def join(self, name):
        """The person said yes."""
        o = self.offer
        if not o:
            raise HubError("Scan the code of the main hub first")
        mine, s = link.number(), o["secret"]
        b = self.ask(o["url"], "join", link.key(s, "join", "up"), link.key(s, "join", "down"), {"code": link.name_of(s), "random": mine, "name": name})
        if b.get("yours") != mine:
            raise link.Forged()
        self.part()
        self.offer = None
        k = link.key(s, "for good", str(b["screen"]), mine, str(b["random"])).hex()
        self.store.set("eyes", False)           # its camera has to be allowed for each main hub
        self.store.set("hub", {"url": o["url"], "name": link.tidy(b.get("hub"), o["name"]), "screen": b["screen"], "me": link.tidy(name, "Screen"), "key": k})
        self.start()

    def leave(self):
        """Not a screen any more. Only the key is forgotten."""
        self.part()
        self.offer, self.wrong = None, ""
        self.store.set("eyes", False)
        self.store.set("hub", None)

    def part(self):
        """Tell the main hub, or it would offer this screen for a while longer. This never waits for it: it may be off."""
        line = self.line if self.run and self.ok else None
        self.stop()
        if line:
            self.shots += 1
            threading.Thread(target=self.bye, args=(line, self.shots), daemon=True, name="bye").start()

    def bye(self, line, n):
        h, talk, up, down = line
        try:
            self.ask(h["url"], "bye", up, down, {"screen": h["screen"], "talk": talk, "n": n})
        except HubError as e:
            print("The main hub will notice by itself:", e)

    # -- staying connected -----------------------------------------------------
    def start(self):
        if self.hub and not self.run:
            self.run, self.ok, self.why = object(), False, ""
            self.thread = threading.Thread(target=self.follow, args=(self.run,), daemon=True, name="screen")
            self.thread.start()

    def stop(self):
        self.run, self.ok = None, False
        self.again.set()

    def retry(self):
        """The network has changed, or somebody pressed Try again."""
        self.again.set()

    def news(self):
        """Something was changed here by hand. A new connection tells it at once, and the old one ends by itself."""
        if self.run and self.ok:
            self.run = object()
            self.thread = threading.Thread(target=self.follow, args=(self.run,), daemon=True, name="screen")
            self.thread.start()

    def now(self, run, ok, why=""):
        if self.run is run and (self.ok, self.why) != (ok, why):
            self.ok, self.why = ok, why
            self.changed()

    def follow(self, run):
        pause = 2
        while self.run is run:
            try:
                for _ in self.talk(run):
                    pause = 2
                    self.now(run, True)
            except HubError as e:
                self.now(run, False, "unknown" if e.code == link.UNKNOWN else "silent")
                pause = 30 if e.code == link.UNKNOWN else pause
            except Exception as e:                  # whatever it is, the screen must try again
                print("The main hub does not answer:", type(e).__name__)
                self.now(run, False, "silent")
            if self.run is not run:
                return
            self.line = None
            self.again.clear()
            if self.again.wait(pause):
                pause = 2
            else:
                pause = min(30, pause * 2)

    def talk(self, run):
        h, mine = self.hub, link.number()
        k = bytes.fromhex(h["key"])
        b = self.ask(h["url"], "hello", link.key(k, "up"), link.key(k, "down"), {"screen": h["screen"], "random": mine})
        if b.get("yours") != mine:
            raise link.Forged()                     # an old answer, sent again
        both = link.key(k, "talk", mine, str(b["random"]))
        up, down, n, got = link.key(both, "up"), link.key(both, "down"), 0, None
        if self.run is not run:
            return                                  # there is a newer connection already, and the pictures belong to that one
        self.line = (h, b["talk"], up, down)
        while self.run is run:
            n += 1
            b2 = self.ask(h["url"], "wait", up, down, {"screen": h["screen"], "talk": b["talk"], "n": n, "got": got, "state": self.state(), "wait": 0 if n == 1 or got else self.wait})
            if b2.get("n") != n:
                raise link.Forged()
            if self.run is not run:
                return
            got = b2.get("id")
            yield
            if isinstance(b2.get("do"), dict) and b2["do"]:
                self.do(b2["do"])

    def picture(self, jpeg, side, turn):
        """One picture of the camera for the main hub. Tells whether somebody still watches."""
        line = self.line
        if not self.ok or not line or len(jpeg) > link.PICTURE:
            return False
        try:
            return self.show(line, jpeg, side, turn)
        except HubError as e:
            newer = self.line
            if e.code != 409 or not newer or newer is line:
                raise
            return self.show(newer, jpeg, side, turn)       # just now a new connection took over, and this picture still had the keys of the old one

    def show(self, line, jpeg, side, turn):
        h, talk, up, down = line
        self.shots += 1
        n = self.shots
        b = self.ask(h["url"], "picture", up, down, {"screen": h["screen"], "talk": talk, "n": n, "side": side, "turn": turn}, jpeg)
        return b.get("n") == n and b.get("more") is True

    def ask(self, url, what, up, down, body, jpeg=None):
        data = json.dumps(link.seal(up, "up", PATH + what, body)).encode() if jpeg is None else link.seal_picture(up, PATH + what, body, jpeg)
        r = urllib.request.Request(url + PATH + what, data, {"X-Hub": "1", "Content-Type": "application/json"})
        try:
            with self.web.open(r, timeout=self.wait + 10 if what == "wait" else 8) as a:
                text = a.read(4 * link.LIMIT + 1)
        except urllib.error.HTTPError as e:
            with e:
                try:
                    why = str(json.loads(e.read(4000))["error"])[:200]
                except (ValueError, KeyError, TypeError):
                    why = "The main hub does not answer"
            raise HubError(why, e.code)
        except OSError:
            raise HubError("The main hub does not answer. Is it on, and in the same Wi-Fi?", 502)
        try:
            return link.unseal(down, "down", PATH + what, json.loads(text))
        except ValueError:
            raise HubError("The main hub does not answer", 502)
