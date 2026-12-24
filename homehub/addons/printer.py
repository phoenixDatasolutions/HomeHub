"""Print PDFs and pictures from any device, on a printer this computer can use."""
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid

from homehub.addon import Addon, HubError, Setting, route

KINDS = (".pdf", ".jpg", ".jpeg", ".png")
WINDOWS = sys.platform == "win32"
HIDDEN = {"creationflags": 0x08000000} if WINDOWS else {}


def find_sumatra():
    spots = [os.environ.get("HOMEHUB_SUMATRA"), shutil.which("SumatraPDF")] + [os.path.join(os.environ.get(v, ""), "SumatraPDF", "SumatraPDF.exe") for v in ("LOCALAPPDATA", "ProgramFiles")]
    return next((s for s in spots if s and os.path.isfile(s)), "")


def print_command(path, printer, copies, sumatra=""):
    """The command that prints one file, as a list so that names can hold any character."""
    if WINDOWS:
        to = ["-print-to", printer] if printer else ["-print-to-default"]
        return [sumatra, *to, "-silent", "-print-settings", f"{copies}x", path]
    return ["lp", *(["-d", printer] if printer else []), "-n", str(copies), "--", path]


class Printer(Addon):
    id = "printer"
    name = "Printer"
    about = "Send PDFs and pictures from any device to the printer of this computer. Windows needs the free SumatraPDF, Linux and Mac need nothing extra."
    page = "printer.html"
    enabled = False
    # Which program does the printing is on purpose not a setting: whoever can open the settings page could then start any program.
    settings = [Setting("printer", "Name of the printer", help="Leave empty for the usual printer of this computer.")]

    def start(self):
        self.jobs = []
        if WINDOWS and not find_sumatra():
            raise HubError("Install SumatraPDF from sumatrapdfreader.org, or set HOMEHUB_SUMATRA to where it is")
        if not WINDOWS and not shutil.which("lp"):
            raise HubError("The command 'lp' is missing. Install CUPS.")

    def card(self):
        busy = [j for j in self.jobs if j["state"] == "printing"]
        return {"icon": "print", "value": "Printing" if busy else "Printer", "text": busy[0]["name"] if busy else self.setting("printer") or "Send a PDF or picture"}

    @route("GET", "jobs")
    def list_jobs(self, req):
        return self.jobs[::-1]

    @route("POST", "print")
    def add(self, req):
        name = os.path.basename(urllib.parse.unquote(req.query.get("name", "")))[:120]
        ext = os.path.splitext(name)[1].lower()
        copies = req.query.get("copies", "1")
        if ext not in KINDS:
            raise HubError("Only PDF, JPEG and PNG can be printed")
        if not re.fullmatch(r"[1-9]\d?", copies):
            raise HubError("Pick between 1 and 99 copies")
        path = os.path.join(self.hub.path("cache", "print"), uuid.uuid4().hex + ext)
        req.save_to(path, 100 * 1024 ** 2)
        job = {"name": name, "copies": int(copies), "state": "printing", "error": "", "at": time.time()}
        self.jobs = self.jobs[-29:] + [job]
        threading.Thread(target=self.print, args=(job, path), daemon=True).start()

    def print(self, job, path):
        try:
            r = subprocess.run(print_command(path, self.setting("printer"), job["copies"], find_sumatra()), capture_output=True, text=True, timeout=300, **HIDDEN)
            job["state"], job["error"] = ("sent", "") if r.returncode == 0 else ("failed", (r.stderr or "The printer program gave an error").strip()[:200])
        except (OSError, subprocess.TimeoutExpired) as e:
            job["state"], job["error"] = "failed", "The printer program could not be started" if isinstance(e, OSError) else "The printer did not answer"
        finally:
            os.remove(path)
            self.hub.emit("cards", {})
