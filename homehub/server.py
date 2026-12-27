"""The web server. Only the Python standard library."""
from __future__ import annotations

import http.server
import ipaddress
import json
import mimetypes
import os
import queue
import re
import socket
import socketserver
import sys
import time
import traceback
import urllib.parse

from .addon import HubError, PhotoSource
from .tools import find_cities, qr_code

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PAGES = {"/": "home.html", "/frame": "frame.html", "/music": "music.html", "/settings": "settings.html"}
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json", ".webmanifest": "application/manifest+json"}


class Response:
    """Use this in an add-on for anything but JSON or text."""

    def __init__(self, body=b"", type="application/octet-stream", code=200, headers=None, file=None):
        self.body = body.encode() if isinstance(body, str) else body
        self.type, self.code, self.headers, self.file = type, code, headers or {}, file


class Request:
    def __init__(self, handler, path, query):
        self._handler, self.path, self.query = handler, path, query
        self.method, self.headers, self.client = handler.command, handler.headers, handler.client_address[0]
        self.port, self.left, self.here = handler.server.server_address[1], handler.left, "%s:%s" % handler.connection.getsockname()[:2]       # here: the address it came in at

    @property
    def length(self):
        try:
            return max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            return 0

    def stream(self, *a):
        self._handler.stream(*a)

    def json(self, limit=1_000_000):
        if self.length > limit:
            raise HubError("Too much data", 413)
        try:
            body = json.loads(self._handler.rfile.read(self.length) or b"{}")
        except ValueError:
            raise HubError("Could not read the request")
        if not isinstance(body, dict):
            raise HubError("Could not read the request")
        return body

    def save_to(self, path, limit):
        """Write an uploaded file to disk. Nothing is left behind when it is cut off."""
        if not 0 < self.length <= limit:
            raise HubError(f"The file is empty or larger than {limit // 1024 ** 2} MB", 413)
        left = self.length
        try:
            with open(path, "wb") as f:
                while left:
                    chunk = self._handler.rfile.read(min(65536, left))
                    if not chunk:
                        raise HubError("The upload was cut off. Try again.")
                    f.write(chunk)
                    left -= len(chunk)
        except BaseException:
            if os.path.exists(path):
                os.remove(path)
            raise


def lan_address():
    """This computer's address on the home network. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def known_host(host, extra=()):
    """Is the hub being asked for by an address that belongs to a home network?

    A web site elsewhere can point its own name at this computer and so reach the hub through a visitor's
    browser (DNS rebinding). Such a request carries that site's name, so unknown names are refused.
    """
    name = re.sub(r":\d+$", "", host or "").strip("[]").lower().rstrip(".")
    if name in extra or name == "localhost" or name == socket.gethostname().lower():
        return True
    if name.endswith((".local", ".lan", ".home", ".internal", ".home.arpa", ".ts.net", ".localhost")):
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


class Handler(http.server.BaseHTTPRequestHandler):
    hub = None
    hosts = ()
    locked = False
    timeout = 60                # a connection that goes quiet does not hold a thread for ever
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "HomeHub", ""

    def log_message(self, *a):
        pass

    # -- answers ---------------------------------------------------------------
    def send_header(self, keyword, value):
        # A line break in a value would let it add headers of its own.
        super().send_header(keyword, str(value).replace("\r", "").replace("\n", ""))

    def answer(self, r):
        if r is None:
            r = {"ok": True}
        if isinstance(r, (dict, list)):
            r = Response(json.dumps(r, ensure_ascii=False), "application/json")
        elif isinstance(r, str):
            r = Response(r, "text/plain; charset=utf-8")
        if r.file:
            return self.answer_file(r)
        self.send_response(r.code)
        self.send_header("Content-Type", r.type)
        self.send_header("Content-Length", str(len(r.body)))
        self.common(r.headers)
        if self.command != "HEAD":
            self.wfile.write(r.body)

    def common(self, headers):
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "SAMEORIGIN", **headers}
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()

    def answer_file(self, r):
        """A file from disk, with byte ranges so that music can be wound forward."""
        try:
            f = open(r.file, "rb")
        except OSError:
            raise HubError("Not found", 404)
        with f:
            size = os.fstat(f.fileno()).st_size
            first, last, code = 0, size - 1, r.code
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            if m and (m[1] or m[2]) and size:
                if m[1]:
                    first, last = int(m[1]), min(last, int(m[2])) if m[2] else last
                else:
                    first = max(0, size - int(m[2]))
                if first > last:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    return self.common({})
                code = 206
            self.send_response(code)
            self.send_header("Content-Type", r.type)
            self.send_header("Content-Length", str(last - first + 1))
            self.send_header("Accept-Ranges", "bytes")
            if code == 206:
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            self.common(r.headers)
            if self.command == "HEAD":
                return
            f.seek(first)
            left = last - first + 1
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def web_file(self, folder, name):
        """A file that ships with the hub or an add-on. Never anything outside that folder."""
        path = os.path.realpath(os.path.join(folder, name))
        ext = os.path.splitext(path)[1].lower()
        if not path.startswith(os.path.realpath(folder) + os.sep) or ext == ".py" or not os.path.isfile(path):
            raise HubError("Not found", 404)
        return Response(file=path, type=TYPES.get(ext) or mimetypes.guess_type(path)[0] or "application/octet-stream",
                        headers={"Cache-Control": "no-cache"})

    # -- requests ----------------------------------------------------------------
    def handle_any(self):
        self.close_connection = self.command == "POST"      # an upload that is refused may still be on its way
        try:
            if not known_host(self.headers.get("Host"), self.hosts):
                raise HubError("Open the hub by its IP address, or start it with --host-name for this name", 403)
            url = urllib.parse.urlsplit(self.path)
            query = {k: v[-1] for k, v in urllib.parse.parse_qs(url.query).items()}
            self.answer(self.find(Request(self, urllib.parse.unquote(url.path), query)))
        except HubError as e:
            self.answer(Response(json.dumps({"error": str(e)}), "application/json", e.code))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self.answer(Response('{"error": "Something went wrong. The details are in the window the hub runs in."}',
                                 "application/json", 500))
        if self.command == "POST":
            self.linger()

    def linger(self):
        """Take in what is still on its way. Otherwise Windows cuts the connection, sometimes before the answer has arrived."""
        try:
            self.connection.shutdown(socket.SHUT_WR)
            self.connection.settimeout(.5)
            for _ in range(64):
                if not self.connection.recv(65536):
                    break
        except OSError:
            pass

    do_GET = do_HEAD = do_POST = handle_any

    def find(self, req):
        hub, p = self.hub, req.path
        if hub.only is not None and not re.match(r"/web/|/(a|api/addons)/(%s)(/|$)" % "|".join(hub.only), p):
            if p in PAGES:
                return Response(b"", "text/html", 302, headers={"Location": "/a/" + min(hub.only)})
            raise HubError("This device is a screen of another hub", 409)
        if req.method == "POST":
            # Other web sites cannot send this header, so they cannot press buttons in the hub.
            if self.headers.get("X-Hub") != "1":
                raise HubError("Missing the X-Hub header", 403)
            if self.locked and p in ("/api/settings", "/api/addon", "/api/backup") and not ipaddress.ip_address(self.client_address[0]).is_loopback:
                raise HubError("The settings can only be changed on the computer the hub runs on", 403)
        elif p in PAGES:
            return self.web_file(WEB, PAGES[p])
        elif p == "/api/events":
            return self.events(req)
        elif p.startswith("/web/"):
            return self.web_file(WEB, p[5:])

        m = re.fullmatch(r"/a/(\w+)", p)
        if m and req.method != "POST":
            addon = hub.addon(m[1])
            if addon.page:
                return self.web_file(addon.folder, addon.page)
        m = re.fullmatch(r"/addon-files/(\w+)/([\w.\-]+)", p)
        if m and req.method != "POST":
            r = self.web_file(hub.addon(m[1]).folder, m[2])
            if p == "/addon-files/youtube/youtube-frame.html":      # the same device shows it by another name for itself, and it can only play a video
                r.headers["Content-Security-Policy"] = "frame-ancestors 'self' http://127.0.0.1:* http://[::1]:* http://localhost:*"
            return r
        m = re.fullmatch(r"/api/addons/(\w+)/([\w/.\-]+)", p)
        if m:
            method = "GET" if req.method == "HEAD" else req.method
            for (verb, path), fn in hub.addon(m[1]).routes():
                if verb == method and path == m[2]:
                    return fn(req)
        m = re.fullmatch(r"/photo/(\w+)/(.+)", p)
        if m and req.method != "POST":
            source = hub.addon(m[1])
            if "video" in req.query:
                path = source.video(m[2]) if isinstance(source, PhotoSource) else None
                if not path:
                    raise HubError("This video is gone", 404)
                return Response(file=path, type="video/mp4", headers={"Cache-Control": "private, max-age=86400"})      # browsers refuse the official name of MOV files
            try:
                width = max(200, min(3000, int(req.query.get("w", 1600))))
            except ValueError:
                width = 1600
            jpeg = source.photo(m[2], width) if isinstance(source, PhotoSource) else None
            if not jpeg:
                raise HubError("This photo is gone", 404)
            return Response(jpeg, "image/jpeg", headers={"Cache-Control": "private, max-age=86400"})
        fn = getattr(self, req.method.lower() + "_" + p.strip("/").replace("/", "_"), None) if p.startswith("/api/") else None
        if fn:
            return fn(req)
        m = re.fullmatch(r"/api/music/(\w+)", p)
        if m and req.method == "POST":
            return self.numbers(hub.music.command, m[1], req.json())
        raise HubError("Not found", 404)

    @staticmethod
    def numbers(fn, *a):
        """Run fn, and answer politely when the browser sent text where a number belongs."""
        try:
            return fn(*a)
        except (TypeError, ValueError, OverflowError):
            raise HubError("Could not read the request")

    @staticmethod
    def hub_address(req):
        """How other devices reach the hub: as this visitor does, unless they sit at the computer itself."""
        name, _, port = (req.headers.get("Host") or "").rpartition(":")
        if not name or not port.isdigit():
            name, port = req.headers.get("Host") or "", "80"
        if name in ("localhost", "127.0.0.1", "[::1]", ""):
            name = lan_address()
        return f"http://{name}" + ("" if port == "80" else ":" + port)

    def remote(self, req):
        """The address for the other devices, also as a code to scan. Empty while only this device can open the hub."""
        name = re.sub(r":\d+$", "", req.headers.get("Host") or "")
        if name in ("localhost", "127.0.0.1", "[::1]", "") and (self.hub.listens in ("127.0.0.1", "::1") or lan_address().startswith("127.")):
            return {"url": "", "code": ""}
        url = self.hub_address(req)
        return {"url": url, "code": qr_code(url)}

    def get_api_remote(self, req):
        return self.remote(req)

    def get_api_home(self, req):
        weather = next((a for a in self.hub.active() if a.id == "weather"), None)
        return {"remote": self.remote(req), "sky": getattr(weather, "facts", None), "settings": self.hub.hub_settings(), "cards": self.hub.cards(), "screens": self.hub.lights.state(), "now": time.time()}

    def get_api_settings(self, req):
        here = re.sub(r":\d+$", "", req.headers.get("Host") or "") in ("localhost", "127.0.0.1", "[::1]", "")
        shared = not here or self.hub.listens not in ("127.0.0.1", "::1")      # by another name it did get here, so that works
        return dict(self.hub.describe(), address=self.hub_address(req) if shared else "", backups=self.hub.backups.list(),
                    folder=self.hub.dir if ipaddress.ip_address(req.client).is_loopback and not self.hub.device else "")       # nobody else needs to know it

    def post_api_folder(self, req):
        """Open the folder with the data, on the computer the hub runs on and only for somebody who sits there."""
        if os.name != "nt" or not ipaddress.ip_address(req.client).is_loopback:
            raise HubError("Only on the computer the hub runs on", 403)
        os.startfile(self.hub.dir)

    def post_api_settings(self, req):
        self.hub.save_hub_settings(req.json())

    def post_api_backup(self, req):
        """Without a name: make a backup now. With a name: put that one back."""
        name = req.json().get("restore")
        return {"made": self.hub.backups.make()} if name is None else self.hub.backups.restore(str(name))

    def get_api_update(self, req):
        return self.hub.update.state(ipaddress.ip_address(req.client).is_loopback)

    def post_api_update(self, req):
        """Look for a newer version. Installing one starts only on the device the hub runs on."""
        b = req.json()
        if "install" not in b:
            self.hub.update.look()
        elif not ipaddress.ip_address(req.client).is_loopback:
            raise HubError("Open Settings on the device the hub runs on, and install it there", 403)
        else:
            self.hub.update.install(str(b["install"] or "") or None)
        return self.get_api_update(req)

    def post_api_addon(self, req):
        b = req.json()
        self.hub.save_addon(str(b.get("id")), b.get("on"), b.get("settings"))

    def get_api_cities(self, req):
        text = req.query.get("q", "").strip()[:80]
        if len(text) < 2:
            raise HubError("Type the name of a city")
        return find_cities(text)

    def get_api_frame(self, req):
        return {"remote": self.remote(req), "settings": self.hub.hub_settings(), "photos": self.hub.photos(videos=True), "clocks": self.hub.clocks(), "today": self.hub.today(), "screens": self.hub.lights.state(), "notice": self.hub.notice, "standby": any(a.id == "standby" for a in self.hub.active())}

    def post_api_screens(self, req):
        self.numbers(self.hub.lights.command, req.json())

    def post_api_photos_mark(self, req):
        b = req.json()
        if b.get("do") == "caption":
            return self.hub.caption_photo(b.get("id"), b.get("text"))
        self.hub.mark_photo(b.get("id"), b.get("do"))

    def get_api_photos_hidden(self, req):
        return self.hub.hidden_photos()

    def post_api_frame_step(self, req):
        self.hub.emit("step", {"by": -1 if req.json().get("by") == -1 else 1})

    def get_api_music(self, req):
        return self.hub.music.state()

    def get_api_music_lists(self, req):
        return self.hub.music.lists()

    def get_api_music_search(self, req):
        return self.hub.search_music(req.query.get("q", "").strip()[:500], req.query.get("source", ""))

    def get_api_sources(self, req):
        return self.hub.sources(req.query.get("kind"))

    def post_api_music_report(self, req):
        self.numbers(self.hub.music.report, req.json())

    def events(self, req):
        """Server-sent events: how open pages hear about changes at once."""
        kind = req.query.get("kind", "")
        q = self.hub.connect(req.query.get("id", "")[:40], req.query.get("name", "Screen")[:40], kind[:20], "own" in req.query)
        self.close_connection = True
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.common({})
            quiet = 0
            while True:
                try:
                    event, data = q.get(timeout=2)
                    text = f"event: {event}\ndata: {json.dumps(data)}\n\n"
                except queue.Empty:
                    if self.left():
                        return
                    quiet += 1
                    if quiet < 8:
                        continue
                    text = ": still here\n\n"
                quiet = 0
                self.wfile.write(text.encode())
                self.wfile.flush()
        finally:
            self.hub.disconnect(q)

    def stream(self, kind, source, still):
        """Hand on a live picture as it comes in, until one side has enough."""
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Connection", "close")
        self.common({})
        while still():
            data = source.read1(65536)
            if not data:
                break
            self.wfile.write(data)
        raise ConnectionAbortedError

    def left(self):
        """Has the page been closed? Without a look, the hub would notice only when it writes, and music could go to a frame that is gone."""
        try:
            self.connection.setblocking(False)
            return self.connection.recv(1, socket.MSG_PEEK) == b""
        except (BlockingIOError, InterruptedError):
            return False                        # still open, it just has nothing to say
        except OSError:
            return True
        finally:
            self.connection.settimeout(self.timeout)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128        # a page asks for many things at once; with the usual 5, some were refused
    # On Windows this option would let two hubs share one port without a word.
    allow_reuse_address = os.name != "nt"

    def __init__(self, *args):
        self.open = {}                  # every connection, and who is at the other end
        super().__init__(*args)

    def server_bind(self):
        """Python asks the network for this computer's name here. Nobody needs it, and on a Mac the hub does not answer until that is over."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, client_address):
        self.open[request] = client_address[0]
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        self.open.pop(request, None)
        super().shutdown_request(request)

    def leave(self):
        """Stop, and end the open connections of other devices too. Without this, a device that is connected could go on using the hub.
        Pages on this computer keep their connection, so the music plays on."""
        self.shutdown()
        self.server_close()
        for connection, who in list(self.open.items()):
            if not ipaddress.ip_address(who).is_loopback:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass                # it has just ended by itself

    def handle_error(self, request, client_address):
        # A browser that closes a page half way is not a problem worth a page of text.
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def make_server(hub, address, port, hosts=(), locked=False):
    handler = type("HubHandler", (Handler,), {"hub": hub, "hosts": tuple(h.lower() for h in hosts), "locked": locked})
    server = Server((address, port), handler)
    hub.listens = server.server_address[0]          # not asked of the server: an older connection may still belong to the one before
    return server
