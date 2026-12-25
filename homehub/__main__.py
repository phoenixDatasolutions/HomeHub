import argparse
import os
import socket
import sys
import threading
import webbrowser

from . import __version__, keep
from .hub import Hub
from .server import lan_address, make_server


def answers(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    p = argparse.ArgumentParser(prog="homehub", description="Photo frame, music and more for a spare screen at home.")
    p.add_argument("--port", type=int, default=int(os.environ.get("HOMEHUB_PORT", 8090)))
    p.add_argument("--data", default=os.environ.get("HOMEHUB_DATA"), help="folder for settings, photos, music and your own add-ons (data)")
    p.add_argument("--data-beside", help=argparse.SUPPRESS)        # the Windows download, see keep.py
    p.add_argument("--only-this-computer", action="store_true", help="do not answer other devices on the network")
    p.add_argument("--lock-settings", action="store_true", help="only let this computer change the settings")
    p.add_argument("--open", action="store_true", help="open the hub in the browser of this computer")
    p.add_argument("--host-name", action="append", default=[], help="an extra name the hub may be opened by")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args()

    for out in (sys.stdout, sys.stderr):
        if out:
            out.reconfigure(errors="replace")       # a folder may have letters that this window cannot show
    if a.data or not a.data_beside:
        data = a.data or "data"
    else:
        if answers(a.port):             # before anything is copied: a hub that runs may still be writing
            p.exit(1, f"Something already uses port {a.port}, probably Home Hub in another window. Close that window first, then start again.\n")
        if not keep.hold():
            p.exit(1, "Home Hub already runs in another window. For a second hub, start it with --data and a folder of its own.\n")
        data = keep.pick(a.data_beside)
    hub = Hub(data)
    try:
        server = make_server(hub, "127.0.0.1" if a.only_this_computer else "0.0.0.0", a.port, a.host_name, a.lock_settings)
    except OSError as e:
        p.exit(1, f"Port {a.port} cannot be used ({e.strerror}). Try another one with --port.\n")
    hub.load_addons()
    where = "127.0.0.1" if a.only_this_computer else lan_address()
    print(f"Home Hub {__version__} is running. Open http://{where}:{a.port}", flush=True)
    if a.data_beside:
        print(f"Your photos, music and settings are in {hub.dir}", flush=True)
    if a.open:
        threading.Timer(1, webbrowser.open, [f"http://localhost:{a.port}"]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for addon in hub.active():
            hub._guard(addon, addon.stop)


if __name__ == "__main__":
    main()
