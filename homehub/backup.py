"""Copies of all settings and lists, made every day and kept in data/backups. They never leave this computer."""
import glob
import json
import os
import re
import threading
import time
import zipfile

from .addon import HubError

KEEP, EVERY = 14, 86400
FOLDERS = ("calendar", "standby")        # add-ons that keep their settings in a folder of their own
NAME = re.compile(r"\d{4}-\d\d-\d\d_\d{6}\.zip")


class Backups:
    def __init__(self, hub):
        self.hub, self.lock, self.next = hub, threading.RLock(), 0

    def names(self):
        """The newest first."""
        folder = self.hub.path("backups")
        return sorted((n for n in os.listdir(folder) if NAME.fullmatch(n)), reverse=True)

    def list(self):
        return [{"name": n, "at": time.mktime(time.strptime(n[:-4], "%Y-%m-%d_%H%M%S"))} for n in self.names()]

    def read(self, name):
        with zipfile.ZipFile(os.path.join(self.hub.path("backups"), name)) as z:
            return {n: z.read(n) for n in z.namelist() if re.fullmatch(r"(?:(?:%s)/)?[a-z][a-z0-9_-]*\.json" % "|".join(FOLDERS), n)}

    def daily(self):
        if time.time() >= self.next:
            self.next = time.time() + 3600                  # look every hour, in case the computer slept
            newest = self.list()[:1]
            if not newest or time.time() - newest[0]["at"] >= EVERY:
                self.make()

    def make(self):
        """Returns False when nothing changed since the last one."""
        with self.lock:
            now = {}
            for path in glob.glob(os.path.join(glob.escape(self.hub.dir), "*.json")):
                with self.hub.store(os.path.basename(path)[:-5]).lock, open(path, "rb") as f:
                    now[os.path.basename(path)] = f.read()
            for folder in FOLDERS:
                for path in glob.glob(os.path.join(glob.escape(self.hub.dir), folder, "*.json")):
                    with open(path, "rb") as f:
                        now[folder + "/" + os.path.basename(path)] = f.read()
            names = self.names()
            try:
                if not now or names and self.read(names[0]) == now:
                    return False
            except (OSError, zipfile.BadZipFile):
                pass                                        # the last one is damaged, so make a new one
            folder, at = self.hub.path("backups"), time.time()
            while (name := time.strftime("%Y-%m-%d_%H%M%S.zip", time.localtime(at))) in names:
                at += 1
            tmp = os.path.join(folder, name + ".tmp")
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for n, data in now.items():
                    z.writestr(n, data)
            os.replace(tmp, os.path.join(folder, name))
            for old in self.names()[KEEP:]:
                os.remove(os.path.join(folder, old))
            return True

    def restore(self, name):
        """Put everything back as it was. What is there now is saved first, so this can be undone."""
        with self.lock:
            if name not in self.names():
                raise HubError("This backup is gone", 404)
            try:
                files = {n[:-5]: json.loads(data) for n, data in self.read(name).items()}
            except (OSError, ValueError, zipfile.BadZipFile):
                raise HubError("This backup is damaged. Nothing was changed.")
            if not files or not all(isinstance(v, dict) for v in files.values()):
                raise HubError("This backup is damaged. Nothing was changed.")
            timers = files.get("addon-timers", {}).get("timers")
            if isinstance(timers, list):            # a timer that ended long ago must not ring now
                files["addon-timers"]["timers"] = [t for t in timers if isinstance(t, dict) and isinstance(t.get("end"), (int, float)) and t["end"] > time.time()]
            self.make()
            self.hub.replace(files)
