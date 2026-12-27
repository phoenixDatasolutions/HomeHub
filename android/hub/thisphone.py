"""Only in the Android app: the phone that shows the hub also runs it. Start page, sharing with the other devices at home, and staying on."""
from homehub import link
from homehub.addon import Addon, HubError, route
from homehub.server import lan_address
from homehub.tools import qr_code

GROUPS = ("display", "security", "assistant", "general", "dashboard", "advanced")         # as in homehub/web/device.js and SettingsScreenNew.tsx
PAGES = {"frame": "/frame?name=This%20phone&light=phone", "standby": "/a/standby?screen=phone", "home": "/"}


def wifi_text(name, password, hidden):
    """What phones understand as "join this Wi-Fi"."""
    safe = lambda t: "".join("\\" + c if c in '\\;,:"' else c for c in t)
    return "WIFI:T:%s;S:%s;%s%s;" % ("WPA" if password else "nopass", safe(name), "P:%s;" % safe(password) if password else "", "H:true;" if hidden else "")


def only_here(req):
    """For the phone itself, not for the devices it lets in."""
    if req.client not in ("127.0.0.1", "::1"):
        raise HubError("This can only be changed on the phone the hub runs on", 403)


def camera(device, on):
    device.set("camera", on)
    device.ask("/app/camera", {"on": on})           # FreeKiosk asks Android for the camera, or lets go of it


class ThisPhone(Addon):
    id = "thisphone"
    name = "This phone is the hub"
    about = "Shows the address for your other devices, and keeps the hub running on this phone."
    page = "thisphone.html"

    def card(self):
        d = self.hub.device
        if not d:
            return None
        if d.role.main:
            return {"icon": "phone", "value": "Screen of " + d.role.main["name"], "text": d.role.trouble() or "Connected"}
        return {"icon": "phone", "value": "Running on this phone", "text": f"Other devices: {self.address()}" if d.get("shared") else "Only this phone can open it"}

    def address(self):
        return f"http://{lan_address()}:{self.hub.device.port}"

    @route("GET", "state")
    def state(self, req):
        d, url, photos = self.hub.device, self.address(), self.hub.photos()
        out = {"shared": d.get("shared"), "ready": bool(d.get("shared") and not d.role.main) == (self.hub.listens == "0.0.0.0"), "url": url, "online": "127.0.0.1" not in url, "start": d.get("start"), "boot": d.get("boot"), "saver": d.get("saver"), "home": d.get("home"), "camera": d.get("camera"), "sees": d.get("sees"), "photos": len(photos), "own": any(not p["id"].startswith("included/") for p in photos), "code": "", "here": req.client in ("127.0.0.1", "::1")}
        if out["shared"] and out["online"]:
            out["code"] = qr_code(url)
        if out["here"]:
            r = d.role
            out.update(main=r.main and {"name": r.main["name"], "url": r.main["url"], "me": r.main["me"], "ok": r.screen.ok, "trouble": r.trouble()},
                       offer=r.screen.offer and {"name": r.screen.offer["name"], "url": r.screen.offer["url"], "rests": r.rests()}, wrong=r.wrong)
        return out

    @route("POST", "link")
    def link(self, req):
        """This device becomes a screen of another hub, or its own hub again. Only somebody at the device can do that."""
        only_here(req)
        b, r = req.json(), self.hub.device.role
        if b.get("scan") is True:
            r.wrong = ""
            self.hub.device.ask("/app/scan", {})
        elif isinstance(b.get("letters"), str) and isinstance(b.get("address"), str):
            address = b["address"].strip()
            r.read(link.write_code(address if "://" in address else "http://" + address, address.split("://")[-1].strip("/"), "".join(b["letters"].split()).upper()))
        elif b.get("join") is True:
            r.join()
        elif b.get("join") is False:
            r.screen.offer = None
        elif b.get("leave") is True:
            r.leave()
        else:
            raise HubError("Could not read the request")

    # The Wi-Fi password stays on this phone: it is in no backup, and other devices get neither the password nor the code.
    @route("GET", "wifi")
    def wifi(self, req):
        only_here(req)
        w = self.hub.device.wifi
        name = w.get("name", "")
        return {"name": name, "hidden": w.get("hidden", False), "open": not w.get("password"), "code": qr_code(wifi_text(name, w.get("password", ""), w.get("hidden", False))) if name and "show" in req.query else ""}

    @route("POST", "wifi")
    def keep_wifi(self, req):
        only_here(req)
        b, w = req.json(), self.hub.device.wifi
        name, password, hidden = b.get("name"), b.get("password"), b.get("hidden") is True
        if not isinstance(name, str) or not isinstance(password, str):
            raise HubError("Could not read the request")
        if not name:                        # forget it
            with w.lock:
                w.values.clear()
                w.save()
            return
        if len(name.encode()) > 32 or any(ord(c) < 32 for c in name + password):
            raise HubError("This is not a Wi-Fi name")
        if password and not 8 <= len(password.encode()) <= 64:
            raise HubError("A Wi-Fi password has at least 8 characters. Leave it empty for a Wi-Fi without a password.")
        with w.lock:
            w.values.update(name=name, password=password, hidden=hidden)
            w.save()

    @route("POST", "set")
    def set(self, req):
        only_here(req)
        b, d = req.json(), self.hub.device
        if b.get("start") == "welcome" or b.get("start") in PAGES:
            d.set("start", b["start"])
        if isinstance(b.get("boot"), bool):
            d.set("boot", b["boot"])
        if isinstance(b.get("home"), bool):
            d.ask("/app/home", {"on": b["home"]})
        if isinstance(b.get("camera"), bool):
            camera(d, b["camera"])
        if b.get("all") in GROUPS:              # everything FreeKiosk can do, behind its PIN
            d.ask("/app/settings", {"group": b["all"]})
            d.ask("/api/open-settings")
        if b.get("saver") is True:
            d.ask("/app/battery", {})           # Android asks the person
        if isinstance(b.get("shared"), bool) and b["shared"] != d.get("shared"):
            d.share(b["shared"])

    @route("POST", "go")
    def go(self, req):
        page = req.json().get("page")
        if page not in PAGES:
            raise HubError("Unknown page")
        d = self.hub.device
        d.role.open(page) if d.role.main else d.ask("/api/url", {"url": PAGES[page]})
