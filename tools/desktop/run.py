"""Starts the hub inside the downloads for Mac and Linux. They carry a Python of their own, so nothing has to be installed."""
import _thread
import os
import runpy
import signal
import ssl
import sys
import threading


def certificates():
    """This Python looks for the certificates of the system. Where they are somewhere else, the ones in the download are used."""
    p = ssl.get_default_verify_paths()
    if not (p.cafile or p.capath and any(os.scandir(p.capath))) and "SSL_CERT_FILE" not in os.environ:
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()


def follow():
    """The Mac app holds the other end of this line. When the app is gone, also after a crash, the hub stops too."""
    while os.read(0, 4096):             # not sys.stdin: Python cannot end while a thread waits in there
        pass
    _thread.interrupt_main()


if __name__ == "__main__":
    for s in (signal.SIGINT, signal.SIGTERM):       # both let the hub put everything away first, also when whoever started it ignores them
        signal.signal(s, signal.default_int_handler)
    certificates()
    if "--follow" in sys.argv:
        sys.argv.remove("--follow")
        threading.Thread(target=follow, daemon=True).start()
    runpy.run_module("homehub", run_name="__main__", alter_sys=True)
