"""Only in the Android app: the phone that shows the hub also runs it. Start page, sharing with the other devices at home, and staying on."""
from homehub.addon import Addon, HubError, route
from homehub.server import lan_address

PAGES = {"frame": "/frame?name=This%20phone&light=phone", "standby": "/a/standby?screen=phone", "home": "/"}


class ThisPhone(Addon):
    id = "thisphone"
    name = "This phone is the hub"
    about = "Shows the address for your other devices, and keeps the hub running on this phone."
    page = "thisphone.html"

    def card(self):
        d = self.hub.device
        if not d:
            return None
        return {"icon": "phone", "value": "Running on this phone", "text": f"Other devices: {self.address()}" if d.get("shared") else "Only this phone can open it"}

    def address(self):
        return f"http://{lan_address()}:{self.hub.device.port}"

    @route("GET", "state")
    def state(self, req):
        d, url = self.hub.device, self.address()
        out = {"shared": d.get("shared"), "url": url, "online": "127.0.0.1" not in url, "start": d.get("start"), "boot": d.get("boot"), "saver": d.get("saver"), "home": d.get("home"), "photos": len(self.hub.photos()), "code": ""}
        if out["shared"] and out["online"]:
            try:
                import segno
                out["code"] = segno.make(url, micro=False).svg_inline(scale=6, border=2, dark="#0e2a2c", light="#ffffff")
            except ImportError:
                pass                        # the address is enough
        return out

    @route("POST", "set")
    def set(self, req):
        """Only the phone itself may do this, not the devices it lets in."""
        if req.client not in ("127.0.0.1", "::1"):
            raise HubError("This can only be changed on the phone the hub runs on", 403)
        b, d = req.json(), self.hub.device
        if b.get("start") in PAGES:
            d.set("start", b["start"])
        if isinstance(b.get("boot"), bool):
            d.set("boot", b["boot"])
        if isinstance(b.get("home"), bool):
            d.ask("/app/home", {"on": b["home"]})
        if b.get("saver") is True:
            d.ask("/app/battery", {})           # Android asks the person
        if isinstance(b.get("shared"), bool) and b["shared"] != d.get("shared"):
            d.share(b["shared"])

    @route("POST", "go")
    def go(self, req):
        page = req.json().get("page")
        if page not in PAGES:
            raise HubError("Unknown page")
        self.hub.device.ask("/api/url", {"url": PAGES[page]})
