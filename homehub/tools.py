"""Small helpers that several add-ons share."""
import datetime
import functools
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image, ImageOps

from .addon import HubError


try:                                # photos from an iPhone need a small free package
    import pi_heif
    pi_heif.register_heif_opener()
    HEIC = True
except Exception:
    HEIC = False


SHOT = re.compile(r"screen[ _-]?(shot|cap|rec)|bildschirmfoto|schermafbeelding|capture d.{1,2}.cran|captura de (pantalla|tela)|schermata|^scr[_-]", re.I)


def day_times(v):
    """["23:00", "07:00"] from a page, or None for never."""
    if v is not None and not (isinstance(v, list) and len(v) == 2 and v[0] != v[1] and all(isinstance(t, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in v)):
        raise HubError("Choose two different times")
    return v


def within(times, now=None):
    """Is it between these two times of the day? The second one can be in the next morning."""
    if not times:
        return False
    (a, b), at = times, time.strftime("%H:%M", time.localtime(now))
    return a <= at < b if a < b else at >= a or at < b


@functools.lru_cache(maxsize=16)
def qr_code(text):
    """A drawing (SVG) that a camera reads as this text. Empty without the package segno: typing the address works too."""
    try:
        import segno
    except ImportError:
        return ""
    return segno.make(text, micro=False).svg_inline(border=3, omitsize=True, dark="#13203a", light="#ffffff")


def is_screenshot(name, make, ar, note=""):
    """A picture of a phone's screen instead of a photo. When in doubt it is a photo."""
    if SHOT.search(name) or "screenshot" in str(note).lower():
        return True
    return not make and (ar <= .49 or ar <= .6 and name.lower().endswith(".png"))       # no camera, and as narrow as a phone


def years_back(day, reach=0):
    """The same day in earlier years, and up to `reach` days around it: {date: years ago}."""
    out = {}
    for years in range(60, 0, -1):
        try:
            then = day.replace(year=day.year - years)
        except ValueError:                                  # 29 February
            then = day.replace(year=day.year - years, day=28)
        out.update({then + datetime.timedelta(n): years for n in range(-reach, reach + 1)})
    return out


def on_this_day(photos, day=None):
    """Mark photos of this day in earlier years with "ago": the number of years. If there are none, take those of the same week and add "near"."""
    dates = [(p, datetime.date.fromtimestamp(p["taken"])) for p in photos if p.get("taken")]
    for reach in (0, 3):
        then = years_back(day or datetime.date.today(), reach)
        found = [(p, then[d]) for p, d in dates if d in then]
        for p, years in found:
            p.update({"ago": years, "near": True} if reach else {"ago": years})
        if found:
            break
    return photos


def shrink(source, width):
    """JPEG bytes of a picture, turned the right way up and at most `width` wide."""
    with Image.open(source) as im:
        im.draft("RGB", (width * 2, width * 2))         # much faster for large JPEG files
        im = ImageOps.exif_transpose(im).convert("RGB")
        if im.width > width:
            im = im.resize((width, max(1, round(im.height * width / im.width))), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, "JPEG", quality=86)
        return out.getvalue()


def thumbnail(folder, id, source, width, keep=600):
    """Like shrink(), but remembers the result. The oldest files go when there are more than `keep`."""
    width = next((w for w in (400, 800, 1600, 2400) if w >= width), 3000)
    path = os.path.join(folder, f"{id}-{width}.jpg")
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        pass
    try:
        data = shrink(source() if callable(source) else source, width)
    except (OSError, ValueError):
        return None
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    files = [e for e in os.scandir(folder) if e.name.endswith(".jpg")]
    if len(files) > keep:
        for e in sorted(files, key=lambda e: e.stat().st_mtime)[:len(files) - keep + 50]:
            try:
                os.remove(e.path)
            except OSError:
                pass
    return data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def fetch(url, body=None, headers=None, timeout=10, limit=40 * 1024 ** 2):
    """Read an address. Raises HubError with a plain message when that fails."""
    if not url.startswith(("http://", "https://")):
        raise HubError("The address must start with http:// or https://")
    # A redirect would hand our headers, and any key in them, to wherever it points.
    opener = urllib.request.build_opener(NoRedirect) if headers else urllib.request.build_opener()
    headers = {"User-Agent": "HomeHub", **(headers or {})}
    if body is not None:
        body, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    try:
        with opener.open(urllib.request.Request(url, body, headers), timeout=timeout) as r:
            return r.read(limit)
    except urllib.error.HTTPError as e:
        raise HubError({401: "The key was not accepted", 403: "The key does not allow this", 404: "Not found"}.get(
            e.code, f"The other side answered with error {e.code}"), 502)
    except (OSError, ValueError):
        raise HubError("No answer. Check the address, and that it is switched on.", 502)


def fetch_json(url, body=None, headers=None, timeout=10):
    try:
        return json.loads(fetch(url, body, headers, timeout))
    except ValueError:
        raise HubError("The answer could not be read. Is the address right?", 502)


def find_cities(text):
    """Cities by name, the largest first: [{"name", "region", "zone", "where"}]."""
    found = fetch_json("https://geocoding-api.open-meteo.com/v1/search?count=6&name=" + urllib.parse.quote(text)).get("results") or []
    return [{"name": c["name"], "region": c.get("country", ""), "zone": c["timezone"],
             "where": ", ".join(x for x in (c.get("admin1"), c.get("country")) if x)} for c in found if c.get("timezone")]


def closed(hub, folder, found):
    """In the Android app: is this a folder that Android keeps closed? It then looks empty, without any error."""
    return bool(folder and not found and getattr(hub, "device", None))
