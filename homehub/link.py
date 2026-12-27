"""How a main hub and its screens know each other. Both sides use this file.

The hub shows a code with a secret that works once and for a few minutes. The screen reads it with its camera, so the secret does not
go over the network. Both make a key from it. From then on every message is signed, in both directions. A screen only calls the hub: it
opens no port. What this does not do: hide anything. The pages of the hub go over the home network as they always did."""
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import urllib.parse

from .addon import HubError

VERSION = "1"
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # without 0, O, 1 and I
LIMIT = 16_000                                      # characters in one message
PAGES = ("frame", "standby", "home")
UNKNOWN = 410                                       # the hub does not know this screen (any more)


class Forged(HubError):
    """The signature is wrong: another device, or somebody changed the message."""

    def __init__(self):
        super().__init__("This message is not from the right device", 403)


def new_secret():
    return "".join(secrets.choice(LETTERS) for _ in range(16))


def number():
    """A random number for one use."""
    return secrets.token_hex(16)


def key(base, *parts):
    base = base.encode() if isinstance(base, str) else base
    return hmac.new(base, "\n".join(("homehub", VERSION) + parts).encode(), hashlib.sha256).digest()


def name_of(secret):
    """What a code is called on the network, without giving it away."""
    return key(secret, "name").hex()[:12]


def sign(k, way, path, text):
    return hmac.new(k, "\n".join(("homehub", VERSION, way, path, text)).encode(), hashlib.sha256).hexdigest()


def seal(k, way, path, body):
    """way: "up" from the screen to the hub, "down" back to it."""
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return {"body": text, "sign": sign(k, way, path, text)}


def look(sealed):
    """What a message says, before it is known whether it is true. Only for finding the right key."""
    text = sealed.get("body") if isinstance(sealed, dict) else None
    if not isinstance(text, str) or len(text) > LIMIT:
        raise HubError("Could not read the message")
    try:
        body = json.loads(text)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise HubError("Could not read the message")
    return body


def unseal(k, way, path, sealed):
    body, given = look(sealed), sealed.get("sign")
    if not isinstance(given, str) or not hmac.compare_digest(sign(k, way, path, sealed["body"]).encode(), given.encode("utf-8", "replace")):
        raise Forged()
    return body


def at_home(url):
    """The address of a hub at home, tidied, or an error. A code can also come from a message or a web page."""
    try:
        u = urllib.parse.urlsplit(str(url).strip())
        name, port = (u.hostname or "").rstrip("."), u.port
    except ValueError:
        name, u = "", None
    if not name or u.scheme not in ("http", "https") or u.username or u.password or u.path not in ("", "/") or u.query:
        raise HubError("This is not the address of a hub")
    try:
        ip = ipaddress.ip_address(name)
        good = ip.is_loopback or not ip.is_unspecified and any(ip in ipaddress.ip_network(n) for n in (
            ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10") if ip.version == 4 else ("fc00::/7", "fe80::/10")))
    except ValueError:
        good = bool(re.fullmatch(r"[a-z0-9-]+(\.local|\.lan|\.home|\.internal|\.home\.arpa|(\.[a-z0-9-]+)*\.ts\.net)?", name))
    if not good:
        raise HubError("This address is not at home. A screen only joins a hub in your own network.")
    return f"{u.scheme}://{f'[{name}]' if ':' in name else name}{f':{port}' if port else ''}"


def write_code(url, hub, secret):
    """The text inside the code. The phone's camera app opens it with Home Hub."""
    return "homehub://join?" + urllib.parse.urlencode({"v": VERSION, "hub": url, "name": hub}) + "#" + secret


def read_code(text):
    u = urllib.parse.urlsplit(str(text).strip())
    q = {k: v[-1] for k, v in urllib.parse.parse_qs(u.query).items()}
    if u.scheme != "homehub" or u.netloc != "join":
        raise HubError("This is not the code of a hub")
    if q.get("v") != VERSION:
        raise HubError("This code is from another version. Update Home Hub on both devices.")
    if not re.fullmatch(f"[{LETTERS}]{{16}}", u.fragment):
        raise HubError("This code is not complete. Scan it again.")
    return {"url": at_home(q.get("hub", "")), "name": tidy(q.get("name"), "Home Hub"), "secret": u.fragment}


def tidy(text, otherwise=""):
    """A name from another device, made safe to show."""
    return " ".join("".join(c for c in str(text or "") if c.isprintable()).split())[:40] or otherwise


def whole(v, low=0, high=100):
    """A whole number from another device, or None."""
    return round(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high else None


def words(v):
    return isinstance(v, str) and 0 < len(v.strip()) <= 300


# Everything a main hub may ask of a screen. Both sides look here, so a hub that somebody took over cannot do more either:
# no other pages, no scripts, no apps, no settings, no restart, no camera.
ORDERS = {"light": lambda v: whole(v) is not None, "volume": lambda v: whole(v) is not None, "follow": lambda v: isinstance(v, bool), "on": lambda v: isinstance(v, bool),
          "page": lambda v: v in PAGES, "say": words, "reload": lambda v: v is True, "find": lambda v: v is True, "setup": lambda v: v is True}


def allowed(orders):
    return {k: v for k, v in orders.items() if k in ORDERS and ORDERS[k](v)} if isinstance(orders, dict) else {}
