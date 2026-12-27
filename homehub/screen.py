"""This device as a screen of another hub. It calls that hub, shows one of its pages and does what it asks for. Nothing here listens.
The other side is homehub/addons/screens.py, and the signing is in homehub/link.py."""
import ipaddress
import json
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import link
from .addon import HubError

PATH = "/api/addons/screens/"
WAIT, PAUSE, TRIES, SEARCH = 25, 2, 3, 300         # seconds to wait for news; seconds until the next try; tries until it says that the hub does not answer; seconds between two searches


def near():
    """Every address in the network this device is in."""
    from .server import lan_address
    here = ipaddress.ip_network(lan_address() + "/24", strict=False)
    return [str(ip) for ip in here.hosts()] if here.is_private and not here.is_loopback and not here.is_link_local else []


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


class Screen:
    def __init__(self, store, state, do, changed=lambda: None, wait=WAIT, near=near):
        """store: a file of its own for the key. state(): how the device is. do(orders): carry them out. changed(): show something else."""
        self.store, self.state, self.do, self.changed, self.wait, self.near = store, state, do, changed, wait, near
        self.offer, self.wrong, self.run, self.ok, self.why = None, "", None, False, ""       # wrong: what is the matter with a code
        self.again, self.line, self.tries, self.looked = threading.Event(), None, 0, -1e9             # line: the keys of this connection, and the number of its last message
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
        self.store.set("hub", {"url": o["url"], "name": link.tidy(b.get("hub"), o["name"]), "screen": b["screen"], "me": link.tidy(name, "Screen"), "key": k})
        self.start()

    def leave(self):
        """Not a screen any more. Only the key is forgotten."""
        self.part()
        self.offer, self.wrong = None, ""
        self.store.set("hub", None)

    def part(self):
        """Tell the main hub, or it would offer this screen for a while longer. This never waits for it: it may be off."""
        line = self.line if self.run and self.ok else None
        self.stop()
        if line:
            threading.Thread(target=self.bye, args=(line,), daemon=True, name="bye").start()

    def bye(self, line):
        h, talk, up, down, n = line
        try:
            self.ask(h["url"], "bye", up, down, {"screen": h["screen"], "talk": talk, "n": n + 1})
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
        pause, self.tries = PAUSE, 0
        while self.run is run:
            try:
                for _ in self.talk(run):
                    pause, self.tries, self.looked = PAUSE, 0, -1e9
                    self.now(run, True)
            except Exception as e:                  # whatever it is, the screen must try again
                gone = isinstance(e, HubError) and e.code == link.UNKNOWN           # removed there, or another hub has this address now
                if not isinstance(e, HubError):
                    print("The main hub does not answer:", type(e).__name__)
                self.tries += 1
                self.now(run, False, "unknown" if gone else "silent" if self.tries >= TRIES else "waiting")
                pause = 30 if gone else pause
                if (gone or self.tries >= TRIES) and self.search(run):
                    continue
            if self.run is not run:
                return
            self.line = None
            self.again.clear()
            if self.again.wait(pause):
                pause = PAUSE
            else:
                pause = min(30, pause * 2)

    def search(self, run):
        """The router may have given the main hub another address. So ask every device at home, and believe only the hub itself: its answer
        is signed and names the address it was reached at. Somebody who only passes the messages on has another address."""
        try:
            u = urllib.parse.urlsplit(self.hub["url"])
            if u.scheme != "http" or ipaddress.ip_address(u.hostname).version != 4 or time.monotonic() - self.looked < SEARCH:
                return False                        # a name finds the hub by itself
        except (ValueError, TypeError):
            return False
        self.looked, port = time.monotonic(), u.port or 80

        def knock(ip):
            try:
                if self.run is run:
                    socket.create_connection((ip, port), .6).close()
                    if self.hello(f"http://{ip}:{port}", 4)[0].get("at") == f"{ip}:{port}":
                        return f"http://{ip}:{port}"
            except (HubError, OSError, KeyError, TypeError):
                pass
        with ThreadPoolExecutor(32) as pool:
            url = next(filter(None, pool.map(knock, self.near())), None)
        if not url or self.run is not run:
            return False
        self.store.set("hub", dict(self.hub, url=url))
        return True

    def hello(self, url, patience=8):
        """Both sides send a new random number, and make the keys for this connection from them."""
        h, mine = self.hub, link.number()
        k = bytes.fromhex(h["key"])
        b = self.ask(url, "hello", link.key(k, "up"), link.key(k, "down"), {"screen": h["screen"], "random": mine}, patience)
        if b.get("yours") != mine:
            raise link.Forged()                     # an old answer, sent again
        return b, link.key(k, "talk", mine, str(b["random"]))

    def talk(self, run):
        h = self.hub
        b, both = self.hello(h["url"])
        up, down, n, got = link.key(both, "up"), link.key(both, "down"), 0, None
        if self.run is not run:
            return                                  # there is a newer connection already
        while self.run is run:
            n += 1
            self.line = (h, b["talk"], up, down, n)
            b2 = self.ask(h["url"], "wait", up, down, {"screen": h["screen"], "talk": b["talk"], "n": n, "got": got, "state": self.state(), "wait": 0 if n == 1 or got else self.wait})
            if b2.get("n") != n:
                raise link.Forged()
            if self.run is not run:
                return
            got = b2.get("id")
            yield
            do = link.allowed(b2.get("do"))         # looked at here too, whatever the hub sends
            if do:
                self.do(do)

    def ask(self, url, what, up, down, body, patience=8):
        data = json.dumps(link.seal(up, "up", PATH + what, body)).encode()
        r = urllib.request.Request(url + PATH + what, data, {"X-Hub": "1", "Content-Type": "application/json"})
        try:
            with self.web.open(r, timeout=self.wait + 10 if what == "wait" else patience) as a:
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
