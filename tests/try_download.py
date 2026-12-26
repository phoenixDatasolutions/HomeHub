"""Uses a finished download the way people do: starts it, fills it, stops it, starts it again and compares.

    python tests/try_download.py linux dist/HomeHub-linux-x64.tar.gz
    python tests/try_download.py mac dist/HomeHub-mac-apple.dmg
    python tests/try_download.py windows dist/HomeHub-windows.zip --before HomeHub-windows-1.0.0.zip
    python tests/try_download.py docker the-image

Everything is in a temporary folder. Data of a hub on this computer is not touched.
"""
import argparse
import io
import json
import os
import pathlib
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
T = time.time()


def step(text):
    print(f"{time.time() - T:6.1f} s  {text}", flush=True)


def answers(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


class Running:
    def __init__(self, kind, program, top, end="nicely"):
        self.kind, self.end, self.name = kind, end, f"hub-{os.getpid()}"
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "HOMEHUB"))}
        port, more = ["--port", str(self.port), "--only-this-computer"], {}
        if kind == "windows":
            env.update(LOCALAPPDATA=str(top / "Local"), BROWSER="cmd.exe /c rem %s")
            command, more = [str(program / "Start Home Hub.bat"), *port], {"creationflags": subprocess.CREATE_NO_WINDOW}
        elif kind == "linux":
            env.update(HOME=str(top / "home folder"), BROWSER="true")
            env.pop("XDG_DATA_HOME", None)
            command = [str(program / "start-home-hub"), *port]
        elif kind == "mac":
            env.update(HOMEHUB_DATA=str(top / "home folder" / "HomeHub"), HOMEHUB_PORT=str(self.port), HOMEHUB_QUIET="1")
            command = [str(program / "Contents" / "MacOS" / "HomeHub")]
        else:
            command = ["docker", "run", "--rm", "--name", self.name, "-p", f"127.0.0.1:{self.port}:8090", "-v", f"{self.name}:/data", program]
        self.out = tempfile.TemporaryFile()
        self.p = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=self.out, stderr=subprocess.STDOUT, env=env, cwd=top, **more)

    def said(self):
        self.out.seek(0)
        return self.out.read().decode(errors="replace")

    def __enter__(self):
        try:
            self.wait(lambda: self.call("/api/home"), "the hub answers", 90)
        except BaseException:
            self.p.kill()
            raise
        return self

    def __exit__(self, wrong, *_):
        if self.kind == "windows":
            subprocess.run(["taskkill", "/pid", str(self.p.pid), "/t", "/f"], capture_output=True)
        elif self.kind == "docker":
            subprocess.run(["docker", "kill", "--signal", "INT", self.name], capture_output=True)
        else:
            self.p.send_signal(signal.SIGTERM if self.end == "nicely" else signal.SIGKILL)
        try:
            code = self.p.wait(20)
        except subprocess.TimeoutExpired:
            self.p.kill()
            raise AssertionError("It does not stop\n" + self.said())
        if not wrong:
            assert self.kind == "windows" or self.end != "nicely" or code == 0, f"It stopped with {code}\n{self.said()}"
            assert "Traceback" not in self.said(), self.said()
            self.wait(lambda: not answers(self.port), "nothing is left running", 15)

    def wait(self, what, text, seconds=30):
        end = time.time() + seconds
        while True:
            try:
                if v := what():
                    return v
            except OSError:
                pass
            assert time.time() < end, f"Not in {seconds} seconds: {text}\n{self.said()}"
            time.sleep(.3)

    def get(self, path, body=None):
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data, {"X-Hub": "1"}), timeout=30) as r:
            return r.read()

    def call(self, path, body=None):
        out = self.get(path, body)
        return json.loads(out) if out[:1] in b"[{" and out else None

    def known(self):
        d = self.call("/api/settings")
        return {"home": [s["value"] for s in d["hub"] if s["key"] in ("home", "look", "seconds")], "lists": self.call("/api/addons/lists/all"), "stations": self.call("/api/addons/radio/list"),
                "photos": len(self.call("/api/addons/photos/mine")), "songs": sorted(t["title"] for t in self.call("/api/music/search?q=Lanterns&source=music_folder"))}


def photo(i):
    out = io.BytesIO()
    Image.linear_gradient("L").rotate(i * 37).resize((640 + i, 480)).save(out, "JPEG")
    return out.getvalue()


def fill(hub):
    for i in range(5):
        hub.call("/api/addons/photos/add", photo(i))
    hub.call("/api/settings", {"home": "Our house", "look": "film", "seconds": 23})
    for which, text in (("todo", "Water the plants"), ("shopping", "Größere Töpfe")):
        hub.call("/api/addons/lists/add", {"list": which, "text": text})
    hub.call("/api/addons/radio/add", {"name": "Jazz at Night", "url": "http://127.0.0.1:9/jazz"})


def whole(hub, kind):
    """Every page file is there, and nothing that only a phone has."""
    for page in ("/", "/frame", "/settings", "/music", "/a/standby", *("/web/" + f.name for f in sorted((ROOT / "homehub" / "web").iterdir()) if f.is_file())):
        try:
            assert hub.get(page) or page == "/", page
        except urllib.error.HTTPError as e:
            raise AssertionError(f"{page} answers {e.code}")
    addons = {a["id"] for a in hub.call("/api/settings")["addons"]}
    assert "thisphone" not in addons and {"photos", "lists", "music_folder", "standby"} <= addons, addons


def parts(kind, program):
    """The parts that differ from system to system: photos of an iPhone, codes, and safe connections to the internet."""
    code = ("import urllib.request, pi_heif, segno; from PIL import Image, features; pi_heif.register_heif_opener(); assert features.check('jpg') and features.check('webp'); "
            "segno.make('x'); print(urllib.request.urlopen('https://www.python.org/', timeout=30).status)")
    if kind == "docker":
        command, env = ["docker", "run", "--rm", program, "python", "-c", code], None
    else:
        app = program / "app" if kind == "linux" else program / "Contents" / "Resources"
        command = [str(app / "python" / "bin" / "python3"), "-B", "-s", "-c", "import run; run.certificates(); " + code]
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")} | {"PYTHONPATH": os.pathsep.join([str(app / "lib"), str(app)])}
    r = subprocess.run(command, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout.strip() == "200", r.stdout + r.stderr


def extract(kind, file, to):
    to.mkdir(parents=True)
    if kind == "windows":
        with zipfile.ZipFile(file) as z:
            z.extractall(to)
        return to / "HomeHub"
    if kind == "linux":
        subprocess.run(["tar", "-xzf", str(file), "-C", str(to)], check=True)
        return to / "HomeHub"
    if kind == "mac":
        subprocess.run(["hdiutil", "attach", str(file), "-nobrowse", "-readonly", "-mountpoint", str(to / "disk")], check=True, capture_output=True)
        try:
            assert (to / "disk" / "Read me.txt").is_file() and (to / "disk" / "Applications").is_symlink()
            subprocess.run(["ditto", str(to / "disk" / "Home Hub.app"), str(to / "Home Hub.app")], check=True)
        finally:
            subprocess.run(["hdiutil", "detach", str(to / "disk"), "-force"], check=True, capture_output=True)
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(to / "Home Hub.app")], check=True)
        return to / "Home Hub.app"
    return file


def main():
    p = argparse.ArgumentParser()
    p.add_argument("kind", choices=["windows", "mac", "linux", "docker"])
    p.add_argument("file")
    p.add_argument("--before", help="a version published before, that is filled first")
    a = p.parse_args()
    top = pathlib.Path(tempfile.mkdtemp(prefix="homehub try "))
    try:
        (top / "home folder").mkdir()
        new = extract(a.kind, a.file, top / "new version")
        if a.kind != "windows":
            parts(a.kind, new)
            step("photos of an iPhone, codes and safe connections to the internet work")
        with Running(a.kind, extract(a.kind, a.before, top / "old version") if a.before else new, top) as hub:
            fill(hub)
            data = {"windows": top / "Local" / "HomeHub", "linux": top / "home folder" / ".local" / "share" / "HomeHub", "mac": top / "home folder" / "HomeHub"}.get(a.kind)
            if data:
                assert (data / "photos").is_dir(), f"The data is not in {data}\n{hub.said()}"
                (data / "music" / "Blue Lanterns").mkdir(parents=True, exist_ok=True)
                (data / "music" / "Blue Lanterns" / "Grüße – नमस्ते.mp3").write_bytes(os.urandom(100_000))
            before = hub.known()
        assert before["photos"] == 5 and "Our house" in before["home"] and before["lists"]["todo"] and before["stations"], before
        step("filled: " + json.dumps(before)[:300])
        for end in ("nicely", "crash") if a.kind == "mac" else ("nicely",):
            with Running(a.kind, new, top, end) as hub:
                if data:
                    hub.wait(lambda: hub.known()["songs"], "it finds the song")
                after = hub.known()
                assert after | {"songs": 0} == before | {"songs": 0}, f"before: {before}\nafter:  {after}"
                whole(hub, a.kind)
        step("after a restart everything is there, every page opens, and nothing is left running")
        if a.kind == "linux":
            env = os.environ | {"HOME": str(top / "home folder")}
            env.pop("XDG_DATA_HOME", None)
            subprocess.run([str(new / "add-to-menu")], env=env, check=True)
            assert str(new / "start-home-hub") in (top / "home folder/.local/share/applications/homehub.desktop").read_text()
        if a.kind == "mac":
            subprocess.run(["codesign", "--verify", "--deep", "--strict", str(new)], check=True)
        print("Everything works", flush=True)
    finally:
        if a.kind == "docker":
            subprocess.run(["docker", "volume", "rm", "-f", f"hub-{os.getpid()}"], capture_output=True)
        shutil.rmtree(top, ignore_errors=True)


if __name__ == "__main__":
    main()
