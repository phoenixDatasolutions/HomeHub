"""The test page: which tests pass, what the screens look like, and a simulator for screens of any size."""
import json
import os
import re
import subprocess
import sys
import time

from homehub.addon import Addon, HubError, route
from homehub.server import Response

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Tests(Addon):
    id = "tests"
    name = "Tests"
    about = "For people who change the hub: run all tests, see what fails, and try the pages on screens of other sizes."
    page = "tests.html"
    enabled = False
    runner = os.path.join(ROOT, "tools", "run_tests.py")

    def start(self):
        self.process = None

    @property
    def out(self):
        return os.path.join(self.hub.dir, "tests")

    def read(self, name):
        try:
            with open(os.path.join(self.out, name), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def running(self):
        r = self.read("running.json")
        if self.process and self.process.poll() is None:
            return (r or {}).get("started") or time.time()
        return r["started"] if r and time.time() - r["started"] < 600 else None

    @route("GET", "results")
    def results(self, req):
        pages = [["/frame", "Photo frame"], ["/", "Home"], ["/music", "Music"], ["/settings", "Settings"]]
        pages += [["/a/" + a.id, a.name] for a in self.hub.active() if a.page and a.id != self.id]
        return {"results": self.read("results.json"), "running": self.running(), "can_run": os.path.isfile(self.runner), "pages": pages}

    @route("GET", "shot")
    def shot(self, req):
        name = req.query.get("name", "")
        if not re.fullmatch(r"[\w \-]{1,80}", name):
            raise HubError("Not found", 404)
        return Response(file=os.path.join(self.out, name + ".jpg"), type="image/jpeg")

    @route("POST", "run")
    def run(self, req):
        if not os.path.isfile(self.runner):
            raise HubError("The tests come with the source code from GitHub, not with this download")
        if self.running():
            raise HubError("The tests are running already")
        os.makedirs(self.out, exist_ok=True)
        with open(os.path.join(self.out, "log.txt"), "w") as log:
            self.process = subprocess.Popen([sys.executable, self.runner, "--out", self.out], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
