"""A small remote control for Chrome, Edge or Chromium, so that the tests can use the pages the way people do.
Only the Python standard library: it speaks the browser's own DevTools protocol over a WebSocket."""
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request

# The screens a hub lives on: (width, height, touch)
SIZES = {
    "hub phone": (900, 405, True), "hub phone upright": (405, 900, True), "small phone": (360, 640, True), "tablet": (1280, 800, True),
    "photo frame": (1024, 600, False), "computer": (1366, 768, False), "TV": (1920, 1080, False)}


def find_browser():
    places = [os.path.join(os.environ.get(v, ""), p) for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
              for p in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")] if os.name == "nt" else []
    places += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"] if sys.platform == "darwin" else []
    return next((p for p in places if os.path.isfile(p)), None) or next(
        (p for p in map(shutil.which, ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")) if p), None)


class Socket:
    """Just enough of a WebSocket for the DevTools protocol."""

    def __init__(self, url):
        host, path = url.split("://", 1)[1].split("/", 1)
        name, port = host.rsplit(":", 1)
        self.s = socket.create_connection((name, int(port)), 45)       # a busy computer takes its time
        self.s.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.f = self.s.makefile("rb")
        if b"101" not in self.f.readline():
            raise RuntimeError("The browser refused the connection")
        while self.f.readline().strip():
            pass

    def send(self, text):
        data, mask = text.encode(), os.urandom(4)
        n = len(data)
        head = bytes([0x81]) + (bytes([0x80 | n]) if n < 126 else struct.pack("!BH", 0xFE, n) if n < 65536 else struct.pack("!BQ", 0xFF, n))
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def read(self):
        out = b""
        while True:
            a, b = self.f.read(2)
            n = b & 127
            if n > 125:
                n = struct.unpack("!H" if n == 126 else "!Q", self.f.read(2 if n == 126 else 8))[0]
            data = self.f.read(n)
            if a & 15 == 8:
                raise RuntimeError("The browser closed the connection")
            if a & 15 in (0, 1, 2):
                out += data
                if a & 128:
                    return out.decode()


class Browser:
    """The proxy that does not exist keeps the browser off the internet and the home network: only this computer answers."""

    @staticmethod
    def told(port):
        """The browser has written down its port. While it writes, Windows lets nobody else read."""
        try:
            with open(port) as f:
                return len(f.read().split()) == 2
        except (FileNotFoundError, PermissionError):
            return False

    def __init__(self):
        exe = find_browser()
        if not exe:
            raise FileNotFoundError("No Chrome, Edge or Chromium on this computer")
        self.dir = tempfile.mkdtemp(prefix="hub-browser-")
        self.process = subprocess.Popen([exe, "--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + self.dir, "--no-first-run", "--mute-audio",
                                         "--disable-extensions", "--disable-background-networking", "--proxy-server=127.0.0.1:9", "--lang=en-US", "about:blank"],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port, end = os.path.join(self.dir, "DevToolsActivePort"), time.time() + 20
        while not self.told(port):
            if time.time() > end or self.process.poll() is not None:
                self.close()
                raise RuntimeError("The browser did not start")
            time.sleep(.1)
        with urllib.request.urlopen(f"http://127.0.0.1:{open(port).read().split()[0]}/json/version", timeout=10) as r:
            self.ws = Socket(json.loads(r.read())["webSocketDebuggerUrl"])
        self.n, self.pages = 0, {}

    def call(self, method, session=None, **params):
        self.n += 1
        me = self.n
        self.ws.send(json.dumps({"id": me, "method": method, "params": params, **({"sessionId": session} if session else {})}))
        while True:
            m = json.loads(self.ws.read())
            if m.get("id") == me:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error'].get('message')}")
                return m["result"]
            page = self.pages.get(m.get("sessionId"))
            if page and "method" in m:
                page.heard(m["method"], m["params"])

    def page(self, size="computer", **options):
        return Page(self, *(SIZES[size] if isinstance(size, str) else size), **options)

    def close(self):
        self.process.kill()
        self.process.wait()
        for _ in range(20):                     # Windows lets go of the files a moment later
            shutil.rmtree(self.dir, ignore_errors=True)
            if not os.path.exists(self.dir):
                break
            time.sleep(.1)


class Page:
    """One tab with its own cookies. `errors` collects failed scripts and requests, so every test can end with `assert not page.errors`."""

    def __init__(self, browser, width, height, touch=False, zone=None, start=""):
        self.browser, self.errors, self.width, self.height = browser, [], width, height
        self.context = browser.call("Target.createBrowserContext")["browserContextId"]
        self.target = browser.call("Target.createTarget", url="about:blank", browserContextId=self.context)["targetId"]
        self.session = browser.call("Target.attachToTarget", targetId=self.target, flatten=True)["sessionId"]
        browser.pages[self.session] = self
        for d in ("Page", "Runtime", "Network"):
            self.call(d + ".enable")
        self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=touch)
        self.call("Emulation.setTouchEmulationEnabled", enabled=touch)
        self.call("Emulation.setFocusEmulationEnabled", enabled=True)
        if zone:
            self.call("Emulation.setTimezoneOverride", timezoneId=zone)
        if start:                               # a script that runs before those of the page, for example to change the time
            self.call("Page.addScriptToEvaluateOnNewDocument", source=start)

    def call(self, method, **params):
        return self.browser.call(method, self.session, **params)

    def heard(self, event, p):
        if event == "Runtime.exceptionThrown":
            d = p["exceptionDetails"]
            what = (d.get("exception") or {}).get("description", d["text"])[:300]
            if "Transition was" not in what:                # the browser left out the fade between two pages: nobody misses it
                self.errors.append(what)
        elif event == "Network.responseReceived" and p["response"]["status"] >= 400:
            self.errors.append(f"{p['response']['status']} {p['response']['url']}")

    def go(self, url):
        self.call("Page.navigate", url=url)
        self.until("document.readyState === 'complete' && location.href !== 'about:blank'", 15)
        return self

    def js(self, code):
        r = self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise AssertionError((r["exceptionDetails"].get("exception") or {}).get("description", "Script error") + "\nin: " + code[:200])
        return r["result"].get("value")

    def until(self, code, seconds=12):
        """Wait until something is true on the page. Much quicker and surer than sleeping."""
        end = time.time() + seconds
        while True:
            try:
                value = self.js(code)
            except (AssertionError, RuntimeError):      # the page is still being replaced
                value = None
            if value or value == {}:            # {} is an element of the page
                return value
            assert time.time() < end, "This did not happen in %s s: %s" % (seconds, code)
            time.sleep(.05)

    def click(self, what):
        """Click the visible element with this selector, or with this text or label, in the middle, as a finger would."""
        find = """(async w => { let e; try { e = [...document.querySelectorAll(w)] } catch { e = [] }
            if (!e.some(x => x.getClientRects().length)) e = [...document.querySelectorAll('button,a,label,[role=button],[role=tab]')].filter(x => x.textContent.trim() === w || x.getAttribute('aria-label') === w);
            e = e.find(x => x.getClientRects().length && !x.disabled); if (!e) return null; e.scrollIntoView({block: 'center', inline: 'nearest', behavior: 'instant'});
            const was = e.getBoundingClientRect(); await new Promise(n => setTimeout(n, 60)); const r = e.getBoundingClientRect();
            if (!e.isConnected || Math.abs(was.x - r.x) > 1 || Math.abs(was.y - r.y) > 1) return null;      // it still moves, so look again
            const x = r.x + r.width / 2, y = r.y + r.height / 2, top = document.elementFromPoint(x, y); if (!e.contains(top)) return null;      // something lies over it
            const stop = c => { c.stopImmediatePropagation(); c.preventDefault(); }; removeEventListener('click', window.stopped, true); window.pressed = null;
            addEventListener('pointerdown', d => { window.pressed = d.composedPath().includes(e); if (!window.pressed) addEventListener('click', window.stopped = stop, true); }, {capture: true, once: true});
            return [x, y] })(%s)""" % json.dumps(what)
        for _ in range(20):
            x, y = self.until(find)
            self.call("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
            missed = self.js("window.pressed") is False         # it moved away in the last moment: that click is stopped, and the next one tries again
            self.call("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
            if not missed:
                return
        raise AssertionError(f"{what} always moves away")

    def finger(self, dx, quick=False):
        """Like a finger that takes its time, so that the browser itself scrolls. `swipe` is too quick for that.
        `quick` says when the finger was there, so that a slow computer does not make a slow swipe of it. Only for pages that do not scroll."""
        x, y, began = self.width / 2 - dx / 2, self.height / 2, time.time()
        when = lambda i: {"timestamp": began + i * .02} if quick else {}
        self.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}], **when(0))
        for i in range(1, 13):
            time.sleep(.016)
            self.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": x + dx * i / 12, "y": y}], **when(i))
        self.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[], **when(13))

    def swipe(self, dx, dy=0):
        x, y = self.width / 2, self.height / 2
        self.call("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": x, "y": y}])
        for i in range(1, 6):
            self.call("Input.dispatchTouchEvent", type="touchMove", touchPoints=[{"x": x + dx * i / 5, "y": y + dy * i / 5}])
        self.call("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])

    def fill(self, selector, value):
        self.until(f"!!document.querySelector({json.dumps(selector)})")
        self.js("""((s, v) => { const e = document.querySelector(s); e.focus(); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})) })(%s, %s)"""
                % (json.dumps(selector), json.dumps(value)))

    def text(self, selector="body"):
        return self.js(f"document.querySelector({json.dumps(selector)})?.innerText ?? ''")

    def box(self, selector):
        """[left, top, right, bottom] of a visible element, or None."""
        return self.js("(e => { if (!e || !e.getClientRects().length) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom] })(document.querySelector(%s))" % json.dumps(selector))

    def fits(self, *selectors):
        """Everything is inside the screen, and nothing covers anything else. StandBy moves from side to side to protect
        the screen, so there it has to be true at both ends of that movement, and not only in the minute of this test."""
        if not self.js("typeof drift === 'function' && !!document.querySelector('#pages')"):
            return self.fits_now(*selectors)
        try:
            for x, y in ((-1, -1), (1, 1)):
                self.js("""(t => (document.querySelector('#step') || document.head.appendChild(Object.assign(document.createElement('style'), {id: 'step'}))).textContent = t)
                    ('#pages{--dx:%d!important;--dy:%d!important}#pages *{transition:none!important}')""" % (x, y))
                boxes = self.fits_now(*selectors)
        finally:
            self.js("document.querySelector('#step')?.remove()")
        return boxes

    def fits_now(self, *selectors):
        boxes = {s: b for s in selectors for b in [self.box(s)] if b}
        for s, b in boxes.items():
            assert b[0] >= -1 and b[1] >= -1 and b[2] <= self.width + 1 and b[3] <= self.height + 1, f"{s} sticks out of the {self.width}x{self.height} screen: {b}"
        names = list(boxes)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                p, q = boxes[a], boxes[b]
                assert p[2] <= q[0] + 1 or q[2] <= p[0] + 1 or p[3] <= q[1] + 1 or q[3] <= p[1] + 1, f"{a} covers {b} on the {self.width}x{self.height} screen"
        return boxes

    def no_sideways(self):
        wide = self.js("document.documentElement.scrollWidth - innerWidth")
        assert wide <= 0, f"The page is {wide} px wider than the {self.width} px screen: " + str(self.js(
            "[...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1).slice(0, 4).map(e => e.tagName + '#' + e.id + '.' + e.className)"))

    def shot(self, name):
        """A picture for the test page, when the tests run through run_tests.py."""
        folder = os.environ.get("HUB_SHOTS")
        if folder:
            data = self.call("Page.captureScreenshot", format="jpeg", quality=72)["data"]
            with open(os.path.join(folder, f"{name}.jpg"), "wb") as f:
                f.write(base64.b64decode(data))

    def close(self):
        self.browser.pages.pop(self.session, None)
        self.browser.call("Target.disposeBrowserContext", browserContextId=self.context)
