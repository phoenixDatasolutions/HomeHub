"""A pretend hub phone. It answers like FreeKiosk's REST API and remembers what it was asked, so no real phone is touched."""
import base64
import copy
import http.server
import json
import threading
import time

NEW = {"battery": {"level": 64, "charging": True, "temperature": 31}, "screen": {"on": True, "brightness": 70}, "audio": {"volume": 40},
       "sensors": {"light": 120}, "autoBrightness": {"enabled": False}, "webview": {"currentUrl": "http://hub/frame?screen=phone"},
       "storage": {"usedPercent": 40, "availableMB": 60000}, "device": {"manufacturer": "Test", "model": "phone", "androidVersion": "15"}}

PICTURE = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M/wHwAEBgIApD5fRAAAAABJRU5ErkJggg==")


class FakePhone:
    def __init__(self):
        self.asked, self.down, self.felt, self.slow = [], False, 0, 0
        self.state = copy.deepcopy(NEW)
        me = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if me.down:
                    self.close_connection = True
                    return self.connection.close()
                if "screenshot" in self.path or "camera" in self.path:
                    return self.send(PICTURE, "image/png")
                out = json.dumps({"success": True, "data": me.do(self.path.split("?")[0], body)}).encode()
                self.send(out, "application/json")
            do_GET = do_POST = answer

            def send(self, out, kind):
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.address = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def reset(self):
        self.state.clear()
        self.state.update(copy.deepcopy(NEW))
        self.asked.clear()
        self.down = False

    def do(self, path, body):
        time.sleep(self.slow)
        s = self.state
        if path in ("/api/status", "/api/health"):
            return s
        if path == "/api/sensors":
            self.felt += 1
            return s["sensors"]
        self.asked.append((path, body))
        if path == "/api/brightness":
            s["screen"]["brightness"] = body["value"]
        elif path == "/api/volume":
            s["audio"]["volume"] = body["value"]
        elif path in ("/api/screen/on", "/api/screen/off"):
            if path == "/api/screen/off":       # as FreeKiosk does it without extra rights: the light goes to 0, "on" stays, and nothing brings the light back
                s["screen"]["brightness"] = 0
        elif path.startswith("/api/screensaver/") or path == "/api/wake":
            s["screen"]["screensaverActive"] = path.endswith("/on")
        elif path.startswith("/api/autoBrightness/"):
            s["autoBrightness"]["enabled"] = path.endswith("enable")
        elif path == "/api/url":
            s["webview"]["currentUrl"] = body["url"]
        return {}

    def close(self):
        self.server.shutdown()
