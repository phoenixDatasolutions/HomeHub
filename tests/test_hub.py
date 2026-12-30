import http.client
import datetime
import io
import json
import os
import shutil
import socket
import sys
import threading
import time
import urllib.parse
import wave

import pytest
from PIL import Image

from homehub import clips, tools
from homehub.addon import HubError
from homehub.hub import Hub
from homehub.server import known_host, make_server


def until(ready, seconds=10):
    """Wait until something is true. Much quicker and surer than sleeping."""
    end = time.time() + seconds
    while not ready():
        assert time.time() < end, "it did not happen in time"
        time.sleep(.02)


def picture(w, h, taken=None):
    im, exif, out = Image.new("RGB", (w, h), (90, 140, 120)), Image.Exif(), io.BytesIO()
    if taken:
        exif[306] = taken
    im.save(out, "JPEG", exif=exif)
    return out.getvalue()


@pytest.fixture
def hub(tmp_path):
    h = Hub(tmp_path / "data")
    h.load_addons()
    yield h
    for a in h.active():
        a.stop()


@pytest.fixture
def web(hub):
    server = make_server(hub, "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
        body = body if isinstance(body, (bytes, type(None))) else json.dumps(body)
        c.request(method, path, body, headers if headers is not None else {"X-Hub": "1"})
        r = c.getresponse()
        data = r.read()
        c.close()
        r.data = json.loads(data) if r.getheader("Content-Type") == "application/json" else data
        return r
    ask.address = server.server_address
    yield ask
    server.shutdown()


def test_all_built_in_addons_load(hub):
    assert not [k for k in hub.problems if k not in hub.addons]
    assert {"photos", "immich", "music_folder", "radio", "youtube", "spotify", "weather", "lists", "timers", "printer", "kiosk"} <= set(hub.addons)


def test_pages(web, hub):
    for path in ["/", "/frame", "/music", "/settings", "/web/hub.js", "/web/hub.css"] + ["/a/" + a.id for a in hub.active() if a.page]:
        assert web("GET", path).status == 200, path


def test_only_files_of_the_web_folder(web):
    for path in ["/web/../server.py", "/web/%2e%2e/hub.py", "/web/..%5chub.py", "/addon-files/photos/photos.py", "/addon-files/photos/..", "/a/nothing", "/nothing"]:
        assert web("GET", path).status == 404, path


def test_other_web_sites_are_kept_out(web):
    assert web("POST", "/api/settings", {"home": "x"}, {}).status == 403
    assert web("GET", "/api/home", None, {"Host": "evil.example.com"}).status == 403
    for good in ["192.168.1.5:8090", "localhost", "[fd00::1]:8090", "hub.local", "pc.tail1234.ts.net"]:
        assert known_host(good), good
    for bad in ["example.com", "192.168.1.5.example.com", "", None]:
        assert not known_host(bad), bad


def test_settings_are_checked_and_secrets_stay_inside(web, hub):
    assert web("POST", "/api/settings", {"look": "film", "seconds": "20"}).status == 200
    assert hub.hub_settings()["look"] == "film" and hub.hub_settings()["seconds"] == 20
    assert web("POST", "/api/settings", {"look": "nonsense"}).status == 400
    assert web("POST", "/api/settings", {"seconds": "nan"}).status == 400
    web("POST", "/api/addon", {"id": "immich", "settings": {"address": "http://127.0.0.1:9", "key": "very-secret"}})
    r = web("GET", "/api/settings")
    assert "very-secret" not in json.dumps(r.data)
    web("POST", "/api/addon", {"id": "immich", "settings": {"key": ""}})        # leaving it empty keeps it
    assert hub.addons["immich"].setting("key") == "very-secret"


def test_a_key_does_not_move_to_another_server(hub):
    hub.save_addon("immich", settings={"address": "http://127.0.0.1:9", "key": "secret"})
    hub.save_addon("immich", settings={"address": "http://127.0.0.1:9", "key": "", "which": "all"})
    assert hub.addons["immich"].setting("key") == "secret"
    hub.save_addon("immich", settings={"address": "http://127.0.0.1:8", "key": ""})
    assert hub.addons["immich"].setting("key") == ""


def test_no_program_or_network_folder_through_the_settings(hub):
    assert [s.key for s in hub.addons["printer"].settings] == ["printer"]
    for folder in ("\\\\evil\\share", "//evil/share"):
        with pytest.raises(HubError):
            hub.save_addon("photos", settings={"folder": folder})
    with pytest.raises(HubError):
        hub.save_addon("kiosk", settings={"address": "file:///etc/passwd"})


def test_keys_do_not_follow_a_redirect():
    import http.server

    from homehub.tools import fetch
    seen = []

    class Away(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/stolen")
            self.end_headers()

        def log_message(self, *a):
            pass
    s = http.server.HTTPServer(("127.0.0.1", 0), Away)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    with pytest.raises(HubError):
        fetch(f"http://127.0.0.1:{s.server_address[1]}/a", headers={"x-api-key": "k"})
    s.shutdown()
    assert seen == ["/a"]


def test_a_header_cannot_bring_another_one():
    from homehub.server import Handler

    class Fake(Handler):
        def __init__(self):
            self.request_version, self._headers_buffer = "HTTP/1.1", []
    fake = Fake()
    fake.send_header("Content-Type", "text/plain\r\nSet-Cookie: a=b")
    assert b"".join(fake._headers_buffer).count(b"\r\n") == 1


def test_icons(web):
    r = web("GET", "/web/icon-180.png")
    assert r.status == 200 and r.getheader("Content-Type") == "image/png"


def test_address_for_other_devices(web):
    assert web("GET", "/api/settings", None, {"Host": "192.168.1.7:8090"}).data["address"] == "http://192.168.1.7:8090"
    assert web("GET", "/api/settings", None, {"Host": "hub.local"}).data["address"] == "http://hub.local"
    assert "localhost" not in web("GET", "/api/settings", None, {"Host": "localhost:8090"}).data["address"]


def test_settings_survive_a_restart(hub):
    hub.save_hub_settings({"home": "Casa"})
    assert Hub(hub.dir).hub_settings()["home"] == "Casa"


def test_damaged_file_is_kept_aside(tmp_path):
    (tmp_path / "hub.json").write_text("{oops")
    assert Hub(tmp_path).hub_settings()["home"] == "Home"
    assert (tmp_path / "hub.json.broken").exists()


def test_add_show_and_remove_a_photo(web, hub):
    assert web("POST", "/api/addons/photos/add", picture(900, 1200, "2024:05:01 10:00:00")).status == 200
    p = web("GET", "/api/frame").data["photos"][0]
    assert p["ar"] == .75 and time.localtime(p["taken"]).tm_year == 2024
    r = web("GET", f"/photo/{p['id']}?w=400")
    assert r.status == 200 and Image.open(io.BytesIO(r.data)).size == (400, 533)
    id = p["id"].split("/")[1]
    assert web("POST", "/api/addons/photos/remove", {"id": id}).status == 200
    left = web("GET", "/api/frame").data["photos"]
    assert left and all(p["id"].startswith("included/") for p in left), "the included photos come back"


def test_uploaded_photos_lose_their_place(web, hub):
    im, exif, out = Image.new("RGB", (60, 40)), Image.Exif(), io.BytesIO()
    exif.get_ifd(0x8825)[2] = (52.0, 5.0, 1.0)
    im.save(out, "JPEG", exif=exif)
    web("POST", "/api/addons/photos/add", out.getvalue())
    with Image.open(next(iter(hub.addons["photos"].found.values()))["path"]) as im:
        assert not im.getexif().get_ifd(0x8825)


def test_look_for_an_update(web, hub, monkeypatch):
    from homehub import __version__, update
    assert update.number("v1.10.0") > update.number("1.9.2") > update.number("nonsense") == (0, 0, 0)
    asked = []
    monkeypatch.setattr(update, "fetch_json", lambda url: asked.append(url) or {"tag_name": tag, "assets": []})
    s = web("GET", "/api/update").data
    assert s["version"] == __version__ and s["found"] is None and not asked, "GitHub hears nothing before the tap"
    for tag, newer in (("v99.0.0", True), ("v" + __version__, False), ("v0.7.2", False)):
        s = web("POST", "/api/update", {}).data
        assert s["found"] == {"version": tag[1:], "newer": newer} and not s["app"] and not s["files"]
    assert web("POST", "/api/update", {"install": ""}).status == 400, "a computer does not install it by itself"


def test_turn_an_added_photo(web, hub):
    im = Image.new("RGB", (300, 200), "blue")
    im.paste("red", (0, 0, 60, 200))                # red on the left, so a quarter to the right brings it to the top
    out, note = io.BytesIO(), Image.Exif()
    note[306] = "2024:05:01 10:00:00"
    im.save(out, "JPEG", exif=note)
    web("POST", "/api/addons/photos/add", out.getvalue())
    photos = hub.addons["photos"]
    p = photos.mine(None)[0]
    r = web("POST", "/api/addons/photos/turn", {"id": p["id"]})
    assert r.status == 200 and r.data["id"] == photos.mine(None)[0]["id"] and len(photos.found) == 1
    kept = photos.found[r.data["id"]]
    with Image.open(kept["path"]) as im:
        assert im.size == (200, 300) and im.getpixel((100, 5))[0] > 200 and im.getpixel((100, 290))[2] > 200
    assert kept["ar"] == .667 and time.localtime(kept["taken"]).tm_year == 2024
    assert web("POST", "/api/addons/photos/turn", {"id": "nobody"}).status == 404


def test_a_removed_photo_comes_back(web, hub):
    web("POST", "/api/addons/photos/add", picture(300, 200))
    photos = hub.addons["photos"]
    before = open(next(iter(photos.found.values()))["path"], "rb").read()
    web("POST", "/api/addons/photos/remove", {"id": next(iter(photos.found))})
    gone = web("GET", "/api/addons/photos/removed").data
    assert not photos.found and len(gone) == 1 and gone[0]["days"] == 30
    assert web("GET", f"/photo/photos/{gone[0]['id']}?w=400").status == 200, "the page shows what it was"
    assert web("POST", "/api/addons/photos/back", {"id": gone[0]["id"]}).status == 200
    assert open(next(iter(photos.found.values()))["path"], "rb").read() == before and web("GET", "/api/addons/photos/removed").data == []
    assert web("POST", "/api/addons/photos/back", {"id": gone[0]["id"]}).status == 404

    web("POST", "/api/addons/photos/remove", {"id": next(iter(photos.found))})
    photos.tidy()
    name, = os.listdir(photos.bin)
    old = f"{int(time.time()) - 31 * 86400} {name.split(' ', 1)[1]}"
    os.rename(os.path.join(photos.bin, name), os.path.join(photos.bin, old))
    photos.tidy()
    assert os.listdir(photos.bin) == [], "after a month it is deleted"


def test_hide_a_photo_and_favourites(web, hub):
    for n in range(3):
        web("POST", "/api/addons/photos/add", picture(300 + n, 200))
    mark = lambda id, do: web("POST", "/api/photos/mark", {"id": id, "do": do}).status
    shown = lambda: {p["id"]: p for p in web("GET", "/api/frame").data["photos"]}
    a, b, c = shown()
    assert all(p["fresh"] for p in shown().values()), "they came today"
    assert mark(a, "hide") == 200 and mark(b, "like") == 200
    assert set(shown()) == {b, c} and shown()[b]["liked"] and "liked" not in shown()[c]
    assert [p["id"] for p in web("GET", "/api/photos/hidden").data] == [a]
    assert a in Hub(hub.dir).marks.get("hidden"), "also after a restart"
    turned = web("POST", "/api/addons/photos/turn", {"id": b.split("/")[1]}).data["id"]
    assert shown()["photos/" + turned]["liked"], "a favourite stays one when it is turned"
    assert mark(a, "show") == 200 and len(shown()) == 3 and web("GET", "/api/photos/hidden").data == []
    assert mark("photos/" + turned, "unlike") == 200 and not any(p.get("liked") for p in shown().values())
    for id, do in (("photos/none", "hide"), (5, "hide"), (None, "like"), (["x"], "show")):
        assert mark(id, do) in (400, 404)
    assert mark(a, "delete") == 400
    for id in shown():
        mark(id, "hide")
    assert shown() and all(id.startswith("included/") for id in shown()), "the frame is never empty"
    old = os.path.join(hub.path("photos"), "20200101-120000-abcdef.jpg")
    with open(old, "wb") as f:
        f.write(picture(500, 400))
    hub.addons["photos"].scan()
    (p,) = shown().values()
    assert "fresh" not in p


def test_only_photos_worth_the_wall(web, hub, tmp_path):
    """From the extra folder. What somebody added by hand is always shown."""
    from PIL import ImageFilter
    own, camera = tmp_path / "own", Image.Exif()
    own.mkdir()
    camera[271], camera[306] = "Apple", "2024:05:01 10:00:00"

    def view(seed):
        import random
        r, small = random.Random(seed), Image.new("RGB", (12, 9))
        small.frombytes(bytes(r.randrange(40, 230) for _ in range(324)))
        return small.resize((1200, 900), Image.NEAREST)
    paper = Image.new("RGB", (900, 1200), "white")
    for y in range(60, 1150, 40):
        paper.paste("black", (80, y, 800, y + 6))
    for name, im, note in (("good.jpg", view(1), camera), ("again.jpg", view(1).filter(ImageFilter.GaussianBlur(4)), camera), ("other.jpg", view(2), camera),
                           ("blurry.jpg", view(3).filter(ImageFilter.GaussianBlur(160)), camera), ("dark.jpg", view(4).point(lambda v: v // 12), camera), ("paper.jpg", paper, None)):
        im.save(own / name, **({"exif": note} if note else {}))
    photos = hub.addons["photos"]
    names = lambda: sorted(os.path.basename(v["path"]) for v in photos.found.values())
    hub.save_addon("photos", settings={"folder": str(own)})
    photos = hub.addons["photos"]
    photos.scan()
    photos.judge(photos.run)
    photos.scan()
    assert names() == ["good.jpg", "other.jpg"] and photos.poor == 4 and "4 poor or double photos left out" in photos.card()["text"]
    assert len(os.listdir(own)) == 6, "nothing is deleted"
    assert not photos.judge(photos.run), "each photo is looked at only once"
    web("POST", "/api/addons/photos/add", open(own / "blurry.jpg", "rb").read())
    assert len(names()) == 3
    hub.save_addon("photos", settings={"pick": False})
    photos = hub.addons["photos"]
    photos.scan()
    assert len(names()) == 7


def test_not_a_picture(web, hub):
    assert web("POST", "/api/addons/photos/add", b"hello").status == 400
    assert os.listdir(hub.path("photos")) == []


HERE = os.path.dirname(os.path.abspath(__file__))


def test_video_files_are_read(tmp_path):
    seen = clips.look_at(os.path.join(HERE, "clip.mp4"))
    assert seen == {"ar": 1.778, "taken": 1683700200, "secs": 3.0}
    assert clips.look_at(os.path.join(HERE, "live.mov"))["ar"] == .562          # held upright
    raw = open(os.path.join(HERE, "clip.mp4"), "rb").read()
    for bad in (b"", b"hello", raw[:40], raw[:-300], bytes(1000), raw.replace(b"moov", b"free"), raw.replace(b"tkhd", b"free"), b"\0\0\0\1mdat" + b"\xff" * 8):
        (tmp_path / "bad.mp4").write_bytes(bad)
        with pytest.raises(ValueError):
            clips.look_at(tmp_path / "bad.mp4")


@pytest.fixture
def camera(hub, tmp_path):
    """A folder like the ones an iPhone makes: a Live Photo, a photo and a video."""
    own = tmp_path / "camera"
    own.mkdir()
    (own / "IMG_1.jpg").write_bytes(picture(400, 300, "2023:05:10 12:00:00"))
    shutil.copy(os.path.join(HERE, "live.mov"), own / "IMG_1.MOV")
    (own / "IMG_2.jpg").write_bytes(picture(300, 400))
    shutil.copy(os.path.join(HERE, "clip.mp4"), own / "IMG_3.MP4")
    (own / "broken.mov").write_bytes(b"no video")
    hub.save_addon("photos", settings={"pick": False, "folder": str(own)})
    hub.addons["photos"].scan()
    return own


def test_photo_folder_with_videos_and_live_photos(web, hub, camera):
    got = web("GET", "/api/frame").data["photos"]
    live, film = [p for p in got if p.get("live")], [p for p in got if p.get("video")]
    assert len(got) == 3 and len(live) == len(film) == 1 and film[0]["video"] == 3.0
    assert len(hub.photos()) == 2                                               # StandBy and others only get photos
    r = web("GET", f"/photo/{live[0]['id']}?video=1", None, {"Range": "bytes=4-7"})
    assert r.status == 206 and r.data == b"ftyp" and r.getheader("Content-Type") == "video/mp4"
    assert web("GET", f"/photo/{film[0]['id']}?video=1").status == 200
    assert web("GET", f"/photo/{film[0]['id']}?w=400").status == 404
    still = next(p for p in got if not p.get("live") and not p.get("video"))
    assert web("GET", f"/photo/{still['id']}?video=1").status == 404
    assert hub.addons["photos"].card()["value"] == "2 photos, 1 video"
    hub.save_addon("photos", settings={"videos": False, "live": False})
    hub.addons["photos"].scan()
    assert len(web("GET", "/api/frame").data["photos"]) == 2 and not any(p.get("live") for p in hub.photos())


@pytest.mark.parametrize("held", [1, 3, 6, 8])
def test_an_added_photo_is_the_right_way_up(web, hub, held):
    """A phone saves every photo the way its camera sits, and only notes how it was held. Portraits lay on their side."""
    turn = Image.Transpose
    im = Image.new("RGB", (600, 800), "blue")
    im.paste("red", (0, 0, 600, 200))               # red is the sky
    raw = im if held == 1 else im.transpose({3: turn.ROTATE_180, 6: turn.ROTATE_90, 8: turn.ROTATE_270}[held])
    note, out = Image.Exif(), io.BytesIO()
    note[274], note[306] = held, "2024:05:10 12:00:00"
    note[0x8825] = {1: "N", 2: (52.0, 5.0, 0.0)}
    raw.save(out, "JPEG", exif=note)
    assert web("POST", "/api/addons/photos/add", out.getvalue()).status == 200
    photos = hub.addons["photos"]
    p = photos.mine(None)[0]
    kept = photos.found[p["id"]]
    with Image.open(kept["path"]) as saved:
        assert saved.size == (600, 800) and saved.getexif().get(274) == 1 and not saved.getexif().get_ifd(0x8825)
    assert p["ar"] == .75 and time.localtime(kept["taken"])[:3] == (2024, 5, 10)
    shown = Image.open(io.BytesIO(web("GET", f"/photo/photos/{p['id']}?w=400").data)).convert("RGB")
    sky, ground = shown.getpixel((shown.width // 2, 5)), shown.getpixel((shown.width // 2, shown.height - 5))
    assert shown.height > shown.width and sky[0] > 200 > 60 > sky[2] and ground[2] > 200 > 60 > ground[0]


def test_iphone_photos_in_heic_format(web, hub, camera, monkeypatch):
    shutil.copy(os.path.join(HERE, "iphone.heic"), camera / "IMG_4.HEIC")
    photos = hub.addons["photos"]
    if tools.HEIC:
        photos.scan()
        p = next(p for p in hub.photos() if photos.found[p["id"].split("/")[1]]["path"].endswith("HEIC"))
        assert p["ar"] == 1.333 and p["taken"] == time.mktime((2023, 5, 10, 12, 0, 0, 0, 0, -1))
        r = web("GET", f"/photo/{p['id']}?w=400")
        assert r.status == 200 and Image.open(io.BytesIO(r.data)).size == (400, 300)
        assert web("POST", "/api/addons/photos/add", open(os.path.join(HERE, "iphone.heic"), "rb").read()).status == 200
        assert photos.trouble() == ""
    monkeypatch.setattr(tools, "HEIC", False)
    photos.scan()
    assert "1 iPhone photo cannot be shown yet" in photos.trouble()


def at_noon(day):
    return time.mktime((day.year, day.month, day.day, 12, 0, 0, 0, 0, -1))


def test_photos_of_this_day_in_earlier_years():
    day = datetime.date(2026, 12, 30)
    photos = [{"id": n, "taken": at_noon(datetime.date(*d))} for n, d in enumerate([(2025, 12, 30), (2023, 12, 30), (2026, 12, 30), (2023, 12, 29), (2020, 6, 1)])] + [{"id": 9, "taken": 0}]
    assert {p["id"]: p["ago"] for p in tools.on_this_day([dict(p) for p in photos], day) if "ago" in p} == {0: 1, 1: 3}
    near = tools.on_this_day([dict(p) for p in photos[2:]], day)
    assert [(p["id"], p["ago"], p["near"]) for p in near if "ago" in p] == [(3, 3, True)]
    new_year = tools.on_this_day([{"id": 1, "taken": at_noon(datetime.date(2024, 1, 1))}], day)
    assert new_year[0]["ago"] == 3 and new_year[0]["near"]                      # the turn of the year 2023
    leap = tools.years_back(datetime.date(2028, 2, 29))
    assert leap[datetime.date(2024, 2, 29)] == 4 and leap[datetime.date(2027, 2, 28)] == 1
    assert tools.on_this_day([], day) == []


def test_photo_folder_without_screenshots(web, hub, tmp_path):
    own = tmp_path / "pictures"
    own.mkdir()
    camera = Image.Exif()
    camera[271] = "Apple"
    for name, size, exif in (("Screenshot_2024.jpg", (400, 300), None), ("IMG_1.PNG", (390, 844), None), ("IMG_2.jpg", (300, 640), None),
                             ("IMG_3.jpg", (300, 640), camera), ("IMG_4.jpg", (300, 400), None), ("drawing.png", (400, 300), None)):
        Image.new("RGB", size).save(own / name, **({"exif": exif} if exif else {}))
    note = Image.Exif()
    note.get_ifd(0x8769)[37510] = b"ASCII\0\0\0Screenshot"
    Image.new("RGB", (300, 400)).save(own / "IMG_5.jpg", exif=note)
    photos = hub.addons["photos"]
    hub.save_addon("photos", settings={"pick": False, "folder": str(own)})
    photos.scan()
    assert {os.path.basename(p["path"]) for p in photos.found.values()} == {"IMG_3.jpg", "IMG_4.jpg", "drawing.png"}
    assert photos.shots == 4 and photos.card()["text"] == "4 screenshots left out"
    web("POST", "/api/addons/photos/add", picture(300, 700))                    # sent on purpose, so it is shown
    assert len(photos.found) == 4
    hub.save_addon("photos", settings={"skip_shots": False})
    photos.scan()
    assert len(photos.found) == 8 and photos.shots == 0
    assert len(os.listdir(own)) == 7                                            # nothing is deleted


def test_very_many_photos(hub, monkeypatch):
    photos, today = hub.addons["photos"], datetime.date.today()
    monkeypatch.setattr(sys.modules[type(photos).__module__], "SHOWN", 50)
    old = at_noon(next(d for d, y in tools.years_back(today).items() if y == 5))
    end = time.time() + 10
    while not photos.looked:                    # the first look at the empty folder must not come in between
        assert time.time() < end
        time.sleep(.01)
    photos.found = {str(n): {"ar": 1, "taken": old if n == 777 else 0, "path": ""} for n in range(1000)}
    got = photos.photos()
    assert 50 <= len(got) <= 51 and got == photos.photos() and "777" in [p["id"] for p in got]


def test_photos_in_the_persons_own_folder_cannot_be_removed(web, hub, tmp_path):
    own = tmp_path / "own"
    own.mkdir()
    (own / "a.jpg").write_bytes(picture(100, 100))
    hub.save_addon("photos", settings={"pick": False, "folder": str(own)})         # a plain blue picture is not a good photo
    hub.addons["photos"].scan()
    id = next(iter(hub.addons["photos"].found))
    assert web("POST", "/api/addons/photos/remove", {"id": id}).status == 404
    assert (own / "a.jpg").exists()


@pytest.fixture
def songs(hub):
    for name in ("01 - Ann - One.wav", "Bob - Two.wav", "Three.wav"):
        with wave.open(os.path.join(hub.path("music", "Album"), name), "wb") as w:
            w.setparams((1, 2, 8000, 0, "NONE", ""))
            w.writeframes(bytes(16000))
    hub.addons["music_folder"].scan()
    return hub.search_music("")


def test_find_and_stream_music(web, songs):
    found = web("GET", "/api/music/search?q=ann").data
    assert [(t["title"], t["artist"]) for t in found] == [("One", "Ann")]
    r = web("GET", found[0]["play"]["url"], None, {"Range": "bytes=10-19"})
    assert r.status == 206 and len(r.data) == 10 and r.getheader("Content-Range") == "bytes 10-19/16044"
    assert web("GET", found[0]["play"]["url"], None, {"Range": "bytes=99999-"}).status == 416


def test_music_starts_on_the_frame_that_opens_later(hub, songs):
    """The hub says "Open it on a screen" when no photo frame is open. The frame that was opened then stayed silent."""
    m = hub.music
    m.command("play", {"tracks": songs, "index": 0})
    assert m.playing and m.speaker is None
    hub.connect("phone", "Phone", "remote")
    assert m.speaker is None, "a remote control makes no sound by itself"
    tv = hub.connect("tv", "TV", "frame")
    assert m.speaker == "tv" and tv.get_nowait()[1]["speaker"] == "tv"
    hub.connect("kitchen", "Kitchen", "frame")
    assert m.speaker == "tv", "it stays where it plays"
    m.command("clear", {})
    m.speaker = None
    hub.connect("hall", "Hall", "frame")
    assert m.speaker is None and not m.playing, "without a Play nothing starts"


def test_music_follows_to_the_frame_that_is_opened_instead(hub, songs):
    """On a phone the music page played. Then the photo frame was opened: it said "playing" and stayed silent."""
    m = hub.music
    hub.connect("kitchen", "Kitchen", "frame")
    page = hub.connect("page", "Music page", "remote")
    m.command("play", {"tracks": songs, "index": 0})
    m.command("speaker", {"id": "page"})
    m.report({"turn": m.turn, "speaker": "page", "position": 33, "duration": 200})
    hub.disconnect(page)
    hub.connect("kitchen", "Kitchen", "frame")
    assert m.speaker == "page", "a frame that was open all the time does not start to play by itself"
    hub.connect("remote", "Home", "page")
    assert m.speaker == "page"
    hub.connect("new", "Photo frame", "frame")
    assert m.playing and m.speaker == "new" and m.position == 33 and m.turn == 1


def test_music_pauses_when_the_page_that_played_stays_closed(hub, songs, monkeypatch):
    m, now = hub.music, [1000.0]
    monkeypatch.setattr("homehub.hub.time.time", lambda: now[0])
    tv = hub.connect("tv", "TV", "frame")
    m.command("play", {"tracks": songs, "index": 0})
    m.report({"turn": m.turn, "speaker": "tv", "position": 33, "duration": 200})
    hub.disconnect(tv)
    m.lost()
    now[0] += 20
    m.lost()
    assert m.playing, "the Wi-Fi may be gone for a moment"
    tv = hub.connect("tv", "TV", "frame")
    m.lost()
    assert m.playing and m.speaker == "tv" and not m.away
    hub.disconnect(tv)
    m.lost()
    now[0] += 31
    m.lost()
    assert not m.playing and m.speaker is None and m.position == 33
    hub.connect("tv", "TV", "frame")
    assert not m.playing, "nothing starts by itself"
    m.command("resume", {})
    assert m.playing and m.speaker == "tv" and m.position == 33


def test_queue(hub, songs):
    q = hub.connect("tv", "TV", "frame")
    m = hub.music
    m.command("play", {"tracks": songs, "index": 0})
    assert m.playing and m.speaker == "tv" and m.turn == 1
    m.report({"turn": 1, "speaker": "tv", "position": 4, "duration": 60})
    m.report({"turn": 1, "speaker": "tv", "playing": False})
    assert not m.playing and m.position == 4
    m.command("resume", {})
    m.report({"turn": 1, "speaker": "tv", "ended": True})
    assert m.index == 1
    m.report({"turn": 1, "speaker": "tv", "ended": True})           # late, about the song before
    assert m.index == 1
    m.command("next", {})
    m.command("next", {})
    assert m.index == 2 and not m.playing
    hub.disconnect(q)


def test_queue_stops_when_nothing_works(hub, songs):
    hub.connect("tv", "TV", "frame")
    m = hub.music
    m.command("play", {"tracks": songs * 5, "index": 0})
    for _ in range(20):
        m.report({"turn": m.turn, "speaker": "tv", "error": "No", "skip": True})
    assert not m.playing and m.index == 3 and m.error == "No"


def test_only_real_tracks(hub, songs):
    for play in [{"type": "audio", "url": "javascript:alert(1)"}, {"type": "audio", "url": "//evil.example"}, {"type": "script", "src": "https://evil.example/x.js"},
                 {"type": "script", "src": "/addon-files/youtube/youtube-player.js"}, None]:
        with pytest.raises(HubError):
            hub.music.command("play", {"tracks": [dict(songs[0], play=play)]})


def test_search_in_youtube_music(hub, monkeypatch):
    """The answer has much more in it. What counts: the song, the people, the picture, and that odd lines do no harm."""
    from homehub.addons import youtube
    def runs(*parts):
        return {"musicResponsiveListItemFlexColumnRenderer": {"text": {"runs": [{"text": t, **({"navigationEndpoint": {"browseEndpoint": {"config": {"pageType": "MUSIC_PAGE_TYPE_" + kind}}}} if kind else {})} for t, kind in parts]}}}
    def line(video, *columns):
        return {"musicResponsiveListItemRenderer": {"flexColumns": list(columns), "overlay": {"watchEndpoint": {"videoId": video}},
                "thumbnail": {"musicThumbnailRenderer": {"thumbnail": {"thumbnails": [{"url": "https://pictures.example/a=w60-h60-l90"}, {"url": "https://pictures.example/a=w120-h120-l90"}]}}}}}
    asked, lines = [], [line("abcdefghijk", runs(("Song one", "")), runs(("Anna", "ARTIST"), (" & ", ""), ("Ben", "ARTIST"), (" - ", ""), ("The album", "ALBUM"), (" - ", ""), ("4:29", ""))),
                        line("not a video", runs(("Broken", ""))), line("bcdefghijkl"), {"musicResponsiveListItemRenderer": {}}, line("cdefghijklm", runs(("Song two", "")), runs(("Carla", "")))]
    monkeypatch.setattr(youtube, "fetch_json", lambda url, body: asked.append((url, body)) or {"contents": [{"deep": {"down": lines}}]})
    assert hub.search_music("song") == [] and not asked, "never while it is switched off"
    hub.save_addon("youtube", on=True)
    one, two = [t for t in hub.search_music("song") if t["source"] == "youtube"]
    assert (one["title"], one["artist"], one["art"]) == ("Song one", "Anna, Ben", "https://pictures.example/a=w320-h320-l90") and (two["title"], two["artist"]) == ("Song two", "Carla")
    assert one["play"] == {"type": "script", "src": "/addon-files/youtube/youtube-player.js", "video": "abcdefghijk"} and hub.check_track(one)
    assert len(asked) == 1 and asked[0][0].startswith("https://music.youtube.com/") and asked[0][1]["query"] == "song"
    assert hub.search_music("", "youtube") == [] and len(asked) == 1, "nothing to search for, nothing sent"
    for odd in ({}, [], {"contents": None}, {"error": {"code": 400}}):          # Google changed something
        monkeypatch.setattr(youtube, "fetch_json", lambda url, body, odd=odd: odd)
        assert hub.search_music("song", "youtube") == []


def youtube_answers(monkeypatch, answers):
    """A stand-in for YouTube Music. answers: what comes back for "search" and "next". Gives the questions."""
    from homehub.addons import youtube
    asked = []

    def fetch(url, body=None):
        asked.append((url, body))
        if "oembed" in url:
            return {"title": "Somebody - Song (Official Video) [4K]", "author_name": "A channel"}
        found = answers["search" if "/search?" in url else "next"]
        if isinstance(found, Exception):
            raise found
        return {"deep": {"down": found}}
    monkeypatch.setattr(youtube, "fetch_json", fetch)
    return asked


def panel(letter, title, *people, **more):
    runs = [{"text": p, "navigationEndpoint": {"browseEndpoint": {"config": {"pageType": "MUSIC_PAGE_TYPE_ARTIST"}}}} for p in people]
    return {"playlistPanelVideoRenderer": {"videoId": letter * 11, "title": {"runs": [{"text": title}]}, "longBylineText": {"runs": [*runs, {"text": " - "}, {"text": "The album"}]},
                                           "lengthText": {"runs": [{"text": "3:21"}]}, **more}}


def test_names_and_playlists_of_youtube_music(hub, monkeypatch):
    from homehub.addons import youtube
    for title, clean in (('Kesariya (From "Brahmastra")', "Kesariya"), ("Let It Be (Official Music Video) [Remastered 2015]", "Let It Be"), ("(I Can't Get No) Satisfaction",) * 2, ("Video Games",) * 2, ("(Official Video)",) * 2):
        assert youtube.name(title) == clean
    hub.save_addon("youtube", on=True)
    y, answers = hub.addons["youtube"], {"next": [panel("a", 'Song one (From "A film")', "Anna", "Ben"), panel("b", "Gone", "Carla", unplayableText={}), {"playlistPanelVideoRenderer": {}}, panel("c", "Song two", "Carla")]}
    asked = youtube_answers(monkeypatch, answers)
    one = y.open_link("https://www.youtube.com/watch?v=aaaaaaaaaaa")
    assert (one["title"], one["artist"], one["length"]) == ("Song one", "Anna, Ben", "3:21"), "the name of the song, not the title of the video"
    assert [t["title"] for t in y.open_link("https://music.youtube.com/playlist?list=PLabcdefghijklmn")] == ["Song one", "Song two"]
    assert [t["title"] for t in y.similar(one)] == ["Song two"], "the song itself comes first and is left out"
    assert asked[-1][1]["playlistId"] == "RDAMVMaaaaaaaaaaa"
    answers["next"] = HubError("No answer")
    assert y.open_link("https://youtu.be/aaaaaaaaaaa")["title"] == "Somebody - Song", "a link plays without the search too"
    monkeypatch.setattr(youtube, "SEARCHES", False)
    before = len(asked)
    assert y.open_link("https://youtu.be/aaaaaaaaaaa") and all("oembed" in url for url, _ in asked[before:]), "switched off means nothing is asked"


def test_a_search_that_fails_harms_nothing_else(web, hub, monkeypatch):
    hub.save_addon("youtube", on=True)
    answers = {"search": HubError("No answer", 502), "next": HubError("No answer", 502)}
    youtube_answers(monkeypatch, answers)
    assert web("GET", "/api/music/search?q=song").status == 200
    assert hub.problems["youtube"] and web("GET", "/api/home").status == 200
    track = {"id": "a" * 11, "title": "Song", "source": "youtube", "play": {"type": "script", "src": "/addon-files/youtube/youtube-player.js", "video": "a" * 11}}
    hub.music.command("now", {"track": track})
    until(lambda: hub.music.playing and [t["title"] for t in hub.music.queue] == ["Song"])
    answers["search"] = [{"musicResponsiveListItemRenderer": {"flexColumns": [{"runs": ["not", "as", "before"]}], "x": {"videoId": "a" * 11}}}]
    assert web("GET", "/api/music/search?q=song").status == 200


def some(letter, **more):
    return {"id": letter * 11, "title": f"Song {letter}", "artist": "Somebody", "source": "youtube", "play": {"type": "script", "src": "/addon-files/youtube/youtube-player.js", "video": letter * 11}, **more}


def test_similar_songs_follow_the_last_one(hub, monkeypatch):
    music, y, names = hub.music, hub.addons["youtube"], lambda: "".join(t["title"][-1] for t in hub.music.queue)
    hub.save_addon("youtube", on=True)
    monkeypatch.setattr(type(y), "similar", lambda self, t: [some(x) for x in "axyz"])
    music.command("now", {"track": some("a")})
    until(lambda: names() == "axyz")
    assert [bool(t.get("auto")) for t in music.queue] == [False, True, True, True]
    music.command("add", {"track": some("b")})
    assert names() == "abxyz", "what you add comes before what came by itself"
    music.command("now", {"track": some("c")})
    assert names() == "acb" and music.index == 1, "at once, what was chosen stays, and what came by itself goes"
    music.command("jump", {"index": 2})
    until(lambda: names() == "acbxyz")
    music.command("similar", {"on": False})
    assert names() == "acb" and not music.state()["similar"]
    music.command("jump", {"index": 2})
    time.sleep(.2)
    assert names() == "acb", "switched off, nothing comes"
    music.command("remove", {"index": 0})
    assert names() == "cb" and music.index == 1 and music.playing, "the song that plays plays on"
    music.command("remove", {"index": 1})
    assert names() == "c" and music.index == 0
    music.command("remove", {"index": 0})
    assert not music.queue and not music.playing


def test_favourites_and_played_lately_stay(hub, monkeypatch):
    monkeypatch.setattr(hub, "screens", lambda: [{"id": "s1", "name": "Frame", "kind": "frame"}])
    hub.save_addon("youtube", on=True)
    music = hub.music
    playlist = {"id": "PLabcdefghijklmn", "title": "A list", "source": "youtube", "list": True, "art": "javascript:1", "odd": 1}
    music.command("like", {"track": some("a")}), music.command("like", {"track": some("b")}), music.command("like", {"track": playlist})
    assert [t["title"] for t in music.lists()["liked"]] == ["A list", "Song b", "Song a"] and "odd" not in music.lists()["liked"][0] and not music.lists()["liked"][0]["art"]
    music.command("like", {"track": some("b")})
    assert music.state()["liked"] == [["youtube", "PLabcdefghijklmn"], ["youtube", "a" * 11]]
    for bad in ({"list": True, "source": "youtube", "id": "../x"}, {"list": True, "source": "weather", "id": "abc"}, {"title": "nothing"}):
        with pytest.raises(HubError):
            music.command("like", {"track": bad})
    hub.config.set("similar", False)
    music.command("play", {"tracks": [some("a"), some("b")]})
    music.report({"turn": music.turn, "speaker": "s1", "position": 3, "duration": 200})
    assert not music.lists()["lately"], "a song that was only passed by does not count"
    for letter in "aba":
        music.report({"turn": music.turn, "speaker": "s1", "position": 9, "duration": 200})
        music.command("jump", {"index": 1 - music.index})
    assert [t["title"] for t in music.lists()["lately"]] == ["Song a", "Song b"], "each song once, the newest first"
    again = Hub(hub.dir)
    assert [t["title"] for t in again.music.queue] == ["Song a", "Song b"] and again.music.index == 1 and not again.music.playing, "after a restart it waits for a tap"
    assert len(again.music.lists()["liked"]) == 2 and len(again.music.lists()["lately"]) == 2


def test_music_waits_for_a_chime_and_an_alarm_starts_favourites(hub):
    hub.save_addon("youtube", on=True), hub.config.set("similar", False)
    music, timers = hub.music, hub.addons["timers"]
    music.command("play", {"tracks": [some("a")]})
    timers.ring("Tea", time.time())
    assert not music.playing
    timers.quiet(None)
    assert music.playing, "it goes on after the timer"
    timers.ring("Tea", time.time())
    music.command("pause", {}), timers.quiet(None)
    assert not music.playing, "somebody pressed pause in the meantime"
    music.command("like", {"track": some("b")})
    timers.ring("Wake up", time.time(), "songs")
    timers.snooze(None)
    time.sleep(.1)
    assert not music.playing and timers.timers[-1]["play"] == "songs", "ten more minutes, then the music"
    timers.ring("Wake up", time.time(), "youtube " + "b" * 11), timers.quiet(None)
    until(lambda: music.playing and music.queue[0]["title"] == "Song b")
    timers.ring("Wake up", time.time(), "youtube gone"), timers.quiet(None)
    time.sleep(.1)
    assert music.queue[0]["title"] == "Song b", "a favourite that is gone changes nothing"


def test_a_song_that_does_not_move_is_skipped(hub, monkeypatch):
    hub.save_addon("youtube", on=True), hub.config.set("similar", False)
    music = hub.music
    monkeypatch.setattr(hub, "screens", lambda: [{"id": "s1", "name": "Frame", "kind": "frame"}])
    music.command("play", {"tracks": [some(x) for x in "abcdef"]})
    music.stuck()
    assert music.index == 0, "an advert may take a while"
    for _ in range(8):
        music.moved = time.time() - 91
        music.stuck()
    assert music.index == 3 and not music.playing and music.error == "This song does not start", "not through the whole list"


def test_the_last_look_at_the_phone_needs_no_phone(hub, web, monkeypatch):
    hub.save_addon("kiosk", on=True, settings={"address": "http://127.0.0.1:9"})
    k, last = hub.addons["kiosk"], "/api/addons/kiosk/status?last=1"
    k.stop()                                # or its own look at the phone ends in the middle of this test
    monkeypatch.setattr(k, "ask", lambda *a: pytest.fail("the phone was asked"))
    k.seen = None
    assert web("GET", last).data == {}
    k.seen = {"battery": 80, "name": "Phone"}
    assert web("GET", last).data["battery"] == 80
    k.seen = "No answer"
    assert web("GET", last).status == 400


def test_lists_bring_things_back(hub, web):
    api, names = "/api/addons/lists/", lambda: [(i["text"], i["done"]) for i in hub.addons["lists"].items("shopping")]
    for text in ("Milk", "Bread"):
        web("POST", api + "add", {"list": "shopping", "text": text})
    web("POST", api + "toggle", {"list": "shopping", "id": hub.addons["lists"].items("shopping")[0]["id"]})
    assert names() == [("Milk", True), ("Bread", False)]
    web("POST", api + "add", {"list": "shopping", "text": " milk "})
    assert names() == [("Milk", False), ("Bread", False)], "what was bought before comes back and does not stand there twice"
    web("POST", api + "add", {"list": "todo", "text": "Call Anna"})
    card = hub.addons["lists"].card()
    assert [r.get("head") or r["text"] for r in card["rows"]] == ["Shopping", "Milk", "Bread", "To do", "Call Anna"] and card["value"] == "3 open"


def test_timers_with_a_name_are_remembered(hub, web):
    t, api = hub.addons["timers"], "/api/addons/timers/"
    for label, seconds in (("Cook eggs", 240), ("", 60), ("Tea", 180), ("cook EGGS", 300)):
        web("POST", api + "timer", {"label": label, "seconds": seconds})
    assert t.known() == [{"label": "cook EGGS", "seconds": 300}, {"label": "Tea", "seconds": 180}], "each name once, the newest first"
    for i in range(20):
        web("POST", api + "timer", {"label": f"Timer {i}", "seconds": 60})
    assert len(t.known()) == 12
    web("POST", api + "forget", {"label": "Timer 19"})
    assert web("GET", api + "state").data["known"][0]["label"] == "Timer 18"


def test_own_songs_by_folder_and_artist(hub, web, tmp_path):
    for name in ("Rock/Blue Lanterns/01 Morning.mp3", "Rock/Blue Lanterns/02 Evening.mp3", "Mix/Anna - Rain.mp3", "Alone.mp3"):
        path = tmp_path / "songs" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"ID3" + name.encode())
    hub.save_addon("music_folder", settings={"folder": str(tmp_path / "songs")})
    hub.addons["music_folder"].scan()
    get = lambda path: web("GET", "/api/addons/music_folder/" + path).data
    assert [(g["name"], g["songs"]) for g in get("groups?by=folder")] == [("Mix", 1), ("Rock / Blue Lanterns", 2), ("", 1)]
    assert [(g["name"], g["songs"]) for g in get("groups?by=by")] == [("Anna", 1), ("Rock", 2), ("", 1)]
    album = get("songs?by=folder&name=Rock%20/%20Blue%20Lanterns")
    assert [t["title"] for t in album] == ["Morning", "Evening"] and all(hub.check_track(t) for t in album), "in the order of the album"
    assert [t["title"] for t in get("songs?by=folder")] == ["Alone"]
    assert sorted(t["title"] for t in get("songs?mix=1")) == ["Alone", "Evening", "Morning", "Rain"]
    assert web("GET", "/api/addons/music_folder/groups?by=path").status == 400


def test_the_page_with_the_youtube_player():
    """The website has the same page as the hub, for screens that open the hub by its number."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    here, there = (open(os.path.join(root, *p), encoding="utf-8").read() for p in (("homehub", "addons", "youtube-frame.html"), ("docs", "player.html")))
    assert here == there and "/api/" not in here


def test_music_links():
    from homehub.addons.spotify import read_link as spotify
    from homehub.addons.youtube import read_link as youtube
    assert youtube("https://music.youtube.com/watch?v=abcdefghijk&si=x") == ("video", "abcdefghijk")
    assert youtube("https://youtu.be/abcdefghijk?t=3") == ("video", "abcdefghijk")
    assert youtube("https://www.youtube.com/playlist?list=PLabcdefghijklmn") == ("list", "PLabcdefghijklmn")
    assert youtube("https://youtube.com.evil.example/watch?v=abcdefghijk") is None
    assert spotify("https://open.spotify.com/intl-de/track/0123456789abcdefghijAB?si=1") == "spotify:track:0123456789abcdefghijAB"
    assert spotify("https://example.com/track/0123456789abcdefghijAB") is None


def test_timer_rings_and_stops(web, hub):
    t = hub.addons["timers"]
    assert web("POST", "/api/addons/timers/timer", {"seconds": 60, "label": "Tea"}).status == 200
    t.check(time.time())
    assert hub.notice is None
    t.check(time.time() + 61)
    assert hub.notice["title"] == "Tea" and hub.notice["sound"] and t.timers == []
    web("POST", "/api/addons/timers/quiet", {})
    assert hub.notice is None
    assert web("POST", "/api/addons/timers/timer", {"seconds": 0}).status == 400


def test_snooze_rings_again_after_ten_minutes(web, hub):
    t = hub.addons["timers"]
    t.stop()
    t.ring("Up", time.time())
    assert hub.notice["more"]["label"] == "10 more minutes"
    assert web("POST", "/api/addons/timers/snooze", {}).status == 200
    assert hub.notice is None and 590 < t.timers[0]["end"] - time.time() <= 600
    t.check(time.time() + 601)
    assert t.ringing["label"] == "Up" and t.timers == []
    t.ring(None)


def test_alarm_days(hub):
    t = hub.addons["timers"]
    t.stop()
    monday = time.mktime((2024, 1, 1, 7, 0, 5, 0, 0, -1))
    t.data.set("alarms", [{"id": "a", "time": "07:00", "days": [0], "on": True, "label": "Up"}, {"id": "b", "time": "07:00", "days": [], "on": True, "label": "Once"}])
    t.last = None
    t.check(monday)
    assert t.ringing["label"] == "Up" and [a["on"] for a in t.alarms()] == [True, False]
    t.ring(None)
    t.check(monday + 20)
    assert t.ringing is None                        # once a minute is enough
    t.check(monday + 86400)
    assert t.ringing is None                        # Tuesday


def test_lists(web):
    web("POST", "/api/addons/lists/add", {"list": "shopping", "text": " Milk "})
    item = web("GET", "/api/addons/lists/all").data["shopping"][0]
    web("POST", "/api/addons/lists/toggle", {"list": "shopping", "id": item["id"]})
    assert web("GET", "/api/addons/lists/all").data["shopping"][0]["done"]
    web("POST", "/api/addons/lists/clear", {"list": "shopping"})
    assert web("GET", "/api/addons/lists/all").data["shopping"] == []
    assert web("POST", "/api/addons/lists/add", {"list": "other", "text": "x"}).status == 400


def test_print_commands(monkeypatch):
    from homehub.addons import printer
    monkeypatch.setattr(printer, "WINDOWS", False)
    assert printer.print_command("/x/a.pdf", "My printer", 2) == ["lp", "-d", "My printer", "-n", "2", "--", "/x/a.pdf"]
    monkeypatch.setattr(printer, "WINDOWS", True)
    assert printer.print_command("a.pdf", "", 1, "S.exe") == ["S.exe", "-print-to-default", "-silent", "-print-settings", "1x", "a.pdf"]


def test_own_addons_and_broken_ones(tmp_path):
    folder = tmp_path / "addons"
    folder.mkdir()
    (folder / "door.py").write_text("from homehub.addon import Addon, route\nclass Door(Addon):\n id='door'\n name='Door'\n def card(self): return {'value': 'Closed'}\n"
                                    " @route('POST', 'ring')\n def ring(self, req): self.hub.show_notice(self, 'Doorbell')\n")
    (folder / "bad.py").write_text("import nothing_like_this")
    (folder / "crash.py").write_text("from homehub.addon import Addon\nclass C(Addon):\n id='crash'\n def card(self): return 1/0\n")
    h = Hub(tmp_path)
    h.load_addons()
    assert "bad" in h.problems
    assert "Closed" in [c["value"] for c in h.cards()]
    assert "ZeroDivisionError" in h.problems["crash"]
    h.addons["door"].ring(None)
    assert h.notice["title"] == "Doorbell"
    h.save_addon("door", on=False)
    assert "door" not in [c["id"] for c in h.cards()]


def test_example_addon(tmp_path):
    folder = tmp_path / "addons"
    folder.mkdir()
    example = os.path.join(os.path.dirname(__file__), "..", "examples", "countdown.py")
    with open(example, encoding="utf-8") as f:
        (folder / "countdown.py").write_text(f.read(), encoding="utf-8")
    h = Hub(tmp_path)
    h.load_addons()
    h.save_addon("countdown", settings={"day": time.strftime("%Y-%m-%d", time.localtime(time.time() + 10 * 86400)), "what": "Trip"})
    assert next(c for c in h.cards() if c["id"] == "countdown")["value"] == "10 days"


def test_a_closed_screen_is_noticed_at_once(hub, web):
    """Without this the hub thought for up to half a minute that the photo frame is open, and could send the music there."""
    with socket.create_connection(web.address, timeout=10) as s:
        s.sendall(b"GET /api/events?id=a&name=A&kind=frame HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
        until(lambda: [x["kind"] for x in hub.screens()] == ["frame"])
        time.sleep(3)
        assert hub.screens(), "a quiet screen stays"
    until(lambda: not hub.screens(), 5)


def test_the_player_of_the_app_keeps_the_music(hub):
    """In the app the music has a page of its own. It plays, whatever the page in front shows."""
    hub.save_addon("youtube", on=True)
    frame = hub.connect("f1", "This phone", "frame", own=True)
    hub.music.command("play", {"tracks": [some("a"), some("b")]})
    assert hub.music.speaker == "f1", "there is no player yet"
    player = hub.connect("this-phone", "This phone", "player", own=True)
    assert hub.music.speaker == "this-phone"
    hub.disconnect(frame)
    assert hub.music.state()["speaker"] == "this-phone" and hub.music.playing, "the photo frame was left, and the song goes on"
    kitchen = hub.connect("k", "Kitchen", "frame")
    assert hub.music.speaker == "this-phone"
    hub.music.command("speaker", {"id": "k"})
    hub.connect("f2", "This phone", "frame", own=True)
    assert hub.music.speaker == "k", "what somebody chose stays"
    hub.disconnect(kitchen), hub.disconnect(player)


def wait_for(q, kind, seconds=5):
    """The next event of this kind. Add-ons work in the background and send events of their own at any time, so skip those."""
    end = time.time() + seconds
    while True:
        event, data = q.get(timeout=max(.01, end - time.time()))
        if event == kind:
            return data


def test_live_events(hub, web):
    q = hub.connect("a", "A", "frame")
    hub.emit("photos", {})              # as when the first look through the photo folder ends just now
    web("POST", "/api/frame/step", {"by": 1})
    assert wait_for(q, "step") == {"by": 1}


def test_where_the_data_is(hub, web, monkeypatch):
    """Only somebody who sits at the computer gets to see and open the folder."""
    opened = []
    monkeypatch.setattr(os, "startfile", opened.append, raising=False)
    assert web("GET", "/api/settings").data["folder"] == hub.dir
    assert web("POST", "/api/folder", {}).status == (200 if os.name == "nt" else 403) and opened == [hub.dir] * (os.name == "nt")
    hub.device = object()               # in the Android app nobody can open it
    assert web("GET", "/api/settings").data["folder"] == ""


def test_sources(hub, web):
    hub.save_addon("immich", on=True, settings={"address": "http://127.0.0.1:9", "key": "very-secret"})
    r = web("GET", "/api/sources?kind=photos")
    assert {s["id"] for s in r.data} == {"photos", "immich", "included"} and "very-secret" not in json.dumps(r.data)
    music = {s["id"]: s for s in web("GET", "/api/sources?kind=music").data}
    assert set(music) == {"music_folder", "radio", "spotify", "youtube"} and not music["youtube"]["on"]
    assert set(music["youtube"]["hosts"]) == {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"} and set(music["spotify"]["hosts"]) == {"open.spotify.com"}
    web("POST", "/api/addons/radio/add", {"name": "Jazz", "url": "http://127.0.0.1:9/a"})
    assert next(s["text"] for s in web("GET", "/api/sources?kind=music").data if s["id"] == "radio") == "1 station"
    assert [t["source"] for t in web("GET", "/api/music/search?q=&source=radio").data] == ["radio"] and web("GET", "/api/music/search?q=&source=music_folder").data == []
    assert web("GET", "/api/sources?kind=nonsense").status == 404 and web("GET", "/api/sources").status == 404


def test_numbers_have_limits_and_plain_messages(web, hub):
    for bad, said in (({"seconds": ""}, "type a number"), ({"seconds": -5}, "use 4 to 3600"), ({"night_from": 99}, "use 0 to 23.75")):
        r = web("POST", "/api/settings", bad)
        assert r.status == 400 and said in r.data["error"], bad
    for path, body in (("volume", {"volume": "x"}), ("jump", {"index": "x"}), ("report", {"position": "x"})):
        if path == "report":
            body = dict(body, turn=hub.music.turn, speaker=hub.music.speaker)
        assert web("POST", "/api/music/" + path, body).status == 400, path


def test_kiosk_phone_that_does_not_know_its_battery(hub):
    k = hub.addons["kiosk"]
    k.seen, k.seen_at = {"battery": None, "charging": False}, time.time()
    assert "None" not in json.dumps(k.card())


def at(hour, minute=0, day=10):
    return time.mktime((2024, 1, day, hour, minute, 0, 0, 0, -1))


def test_next_alarm_for_standby(hub):
    import time
    t = hub.addons["timers"]
    assert t.coming() is None
    now = time.localtime()
    past = time.strftime("%H:%M", time.localtime(time.time() - 120))
    t.data.set("alarms", [{"id": "a", "on": True, "time": past, "days": [], "label": "Tomorrow"}, {"id": "b", "on": False, "time": past, "days": [], "label": "Off"},
                          {"id": "c", "on": True, "time": past, "days": [now.tm_wday], "label": "Next week"}])
    assert t.coming()["label"] == "Tomorrow" and 0 < t.coming()["at"] - time.time() < 90000


def test_night_by_the_clock(hub):
    n = hub.lights.night
    assert [n(at(h)) for h in (21, 22, 23, 0, 5, 6, 12)] == [False, True, True, True, True, False, False]
    hub.save_hub_settings({"night_from": 1.5, "night_to": 8})
    assert [n(at(*t)) for t in ((1, 0), (1, 30), (7, 59), (8, 0), (23, 0))] == [False, True, True, False, False]
    hub.save_hub_settings({"night": False})
    assert not n(at(3))


def test_night_by_hand_ends_by_itself(hub, monkeypatch):
    clock = [at(20)]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    s = hub.lights
    s.command({"night": True})
    assert s.night() and s.state()["until"] == at(6, day=11)
    clock[0] = at(6, 1, 11)
    assert not s.night() and not s.state()["by_hand"]       # the morning came: bright again
    clock[0] = at(4, 43, 11)
    s.command({"night": True})
    assert s.state()["until"] == 0                          # it was night already, so nothing to remember
    s.command({"night": False})
    assert not s.night() and s.state()["until"] == at(22, day=11)
    clock[0] = at(22, 1, 11)
    assert s.night()


def test_screen_controls(web, hub):
    q = hub.connect("a", "A", "frame")
    while not q.empty():
        q.get()
    hub.emit("status", {})              # as when an add-on that looks after the devices reports just now
    assert web("POST", "/api/screens", {"brightness": 40, "paused": True}).status == 200
    data = wait_for(q, "screens")
    assert data["brightness"] == 40 and data["paused"]
    assert web("GET", "/api/frame").data["screens"]["brightness"] == 40
    assert Hub(hub.dir).lights.brightness == 40                             # survives a restart
    web("POST", "/api/screens", {"brightness": 0})
    assert hub.lights.brightness == 10                                      # never so dark that nobody finds it again
    assert web("POST", "/api/screens", {"brightness": "x"}).status == 400


def test_mute_brings_the_volume_back(web, hub):
    web("POST", "/api/music/volume", {"volume": 35})
    web("POST", "/api/music/mute", {})
    assert hub.music.volume == 0
    web("POST", "/api/music/mute", {})
    assert hub.music.volume == 35


@pytest.fixture
def phone(hub):
    """A stand-in for FreeKiosk."""
    import http.server
    s = {"battery": {"level": 64, "charging": True}, "screen": {"on": True, "brightness": 70}, "audio": {"volume": 40},
         "sensors": {"light": 2}, "autoBrightness": {"enabled": False}}
    asked = []

    class Phone(http.server.BaseHTTPRequestHandler):
        def answer(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if self.path != "/api/status":
                asked.append((self.path, body))
            if self.path == "/api/brightness":
                s["screen"]["brightness"] = body["value"]
            if self.path.startswith("/api/autoBrightness/"):
                s["autoBrightness"]["enabled"] = self.path.endswith("enable")
            out = json.dumps({"success": True, "data": s}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        do_GET = do_POST = answer

        def log_message(self, *a):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Phone)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    k = hub.addons["kiosk"]
    k.watch = lambda run: None                  # the tests look when they want to
    hub.save_hub_settings({"night": False})
    hub.save_addon("kiosk", on=True, settings={"address": f"http://127.0.0.1:{server.server_address[1]}"})
    yield k, s, asked
    server.shutdown()


def test_phone_light_goes_down_at_night_and_comes_back(hub, phone):
    k, s, asked = phone
    k.look()
    assert not asked                            # off until somebody switches it on in the settings
    hub.save_addon("kiosk", settings={"own_light": True})
    hub.save_hub_settings({"night_level": "dark"})
    s["autoBrightness"]["enabled"] = True
    hub.lights.command({"night": True})
    k.look()
    assert s["screen"]["brightness"] == 5 and not s["autoBrightness"]["enabled"]
    k.look()
    assert len(asked) == 2                      # once is enough
    hub.lights.command({"night": False})
    k.look()
    assert s["autoBrightness"]["enabled"] and s["screen"]["brightness"] == 70       # not still at the 5 of the night
    # A brightness somebody picked during the night is left alone.
    s["autoBrightness"]["enabled"] = False
    hub.lights.command({"night": True})
    k.look()
    s["screen"]["brightness"] = 50
    hub.lights.command({"night": False})
    k.look()
    assert s["screen"]["brightness"] == 50


def test_phone_light_rises_before_an_alarm(hub, phone, monkeypatch):
    k, s, asked = phone
    hub.save_addon("kiosk", settings={"own_light": True})
    hub.save_hub_settings({"night_level": "dark"})
    hub.lights.command({"night": True})
    k.look()
    assert s["screen"]["brightness"] == 5
    rise = [.4]
    monkeypatch.setattr(hub.addons["standby"], "dawn", lambda screen: rise[0])
    k.look()
    assert s["screen"]["brightness"] == 40
    rise[0] = 1.0
    k.look()
    assert s["screen"]["brightness"] == 100
    rise[0] = None
    k.look()
    assert s["screen"]["brightness"] == 5                       # the night is not over yet
    hub.lights.command({"night": False})
    k.look()
    assert s["screen"]["brightness"] == 70 and not k.data.get("before")


def test_light_sensor(hub, phone):
    k, s, _ = phone
    for lux, bright in ((2, False), (2, False), (200, False), (200, True), (3, True), (200, True), (3, False), (30, False)):
        s["sensors"]["light"] = lux
        k.look()
        assert hub.lights.room["bright"] is bright, lux
    s["sensors"] = {}
    k.look()
    assert not hub.lights.room["bright"]


def test_screen_off_and_on_brings_the_light_back(web, hub, phone):
    k, s, asked = phone
    for follow, light in ((True, 70), (False, 30)):
        s["autoBrightness"]["enabled"], s["screen"]["brightness"] = follow, light
        web("POST", "/api/addons/kiosk/set", {"on": False})
        s["screen"]["brightness"] = 0           # FreeKiosk does no more than this
        web("POST", "/api/addons/kiosk/set", {"on": False})
        k.look()
        assert k.status()["on"] is False
        asked.clear()
        web("POST", "/api/addons/kiosk/set", {"on": True})
        assert asked[:2] == [("/api/screen/on", {}), ("/api/brightness", {"value": light})] and (len(asked) == 3) is follow
        assert k.status()["on"] is True
    web("POST", "/api/addons/kiosk/set", {"on": False})
    web("POST", "/api/addons/kiosk/frame", {})
    assert k.status()["on"] is True             # a page lights the screen too


def test_phone_buttons(web, hub, phone):
    k, s, asked = phone
    s["autoBrightness"]["enabled"] = True
    assert web("POST", "/api/addons/kiosk/set", {"brightness": 30}).status == 200
    assert asked == [("/api/autoBrightness/disable", {}), ("/api/brightness", {"value": 30})]
    for bad in (101, -1, "5", True, None):
        assert web("POST", "/api/addons/kiosk/set", {"brightness": bad}).status == 400
    web("POST", "/api/addons/kiosk/set", {"on": False})
    web("POST", "/api/addons/kiosk/say", {"text": " Hello "})
    assert asked[-2:] == [("/api/screen/off", {}), ("/api/tts", {"text": "Hello"})]
    assert k.status()["on"] is False
    s["battery"] = {"level": 12, "charging": False}
    k.look()
    assert "charger" in k.card()["text"]


def test_status_watches_devices(web, hub):
    import socket

    from homehub.addons.status import read_address
    assert read_address("nas.local:5000") == ("nas.local", 5000) and read_address("https://x.lan/a") == ("x.lan", 443) and read_address("192.168.1.1") == ("192.168.1.1", 0)
    for bad in ("", "a b", "x:99999", "http://"):
        with pytest.raises(HubError):
            read_address(bad)
    s, api = hub.addons["status"], "/api/addons/status/"
    listener = socket.create_server(("127.0.0.1", 0))
    assert web("POST", api + "add", {"name": "Door", "address": "127.0.0.1:%d" % listener.getsockname()[1]}).status == 200
    assert web("GET", api + "all").data["devices"][0]["up"] is True and s.troubles() == []
    listener.close()
    s.check()
    assert s.troubles() == []                   # one missed answer is not news
    s.check()
    assert s.troubles() == ["Door does not answer"] and "attention" in s.card()["value"]
    assert [e["up"] for e in web("GET", api + "all").data["events"]] == [False]
    web("POST", api + "remove", {"id": s.devices()[0]["id"]})
    assert s.troubles() == []


def test_status_collects_trouble(hub, phone):
    k, s, _ = phone
    s["battery"] = {"level": 12, "charging": False}
    k.look()
    assert hub.addons["status"].troubles() == ["Kiosk phone: battery at 12%, not charging"]
    s["battery"], s["storage"] = {"level": 90, "charging": True}, {"usedPercent": 93}
    k.look()
    assert hub.addons["status"].troubles() == ["Kiosk phone: storage is 93% full"]


def test_messages(web, hub):
    api = "/api/addons/messages/"
    assert web("POST", api + "send", {"text": "Hello"}).status == 400           # nobody would see it
    hub.connect("tv", "TV", "frame")
    web("POST", api + "send", {"text": " Dinner  is\nready "})
    assert hub.notice["title"] == "Dinner is ready" and hub.addons["messages"].card()["actions"][0]["post"] == "seen"
    web("POST", api + "phrases", {"phrases": ["A", "A", " ", "B"]})
    assert web("GET", api + "state").data["phrases"] == ["A", "B"]
    web("POST", api + "seen", {})
    assert hub.notice is None


def test_a_message_does_not_silence_an_alarm(hub):
    timers, messages = hub.addons["timers"], hub.addons["messages"]
    timers.ring("Up")
    hub.show_notice(messages, "Hello")
    assert hub.notice["title"] == "Hello"
    messages.seen(None)
    assert hub.notice["title"] == "Up"


def test_links(web, hub):
    api = "/api/addons/links/"
    web("POST", api + "add", {"name": "Camera", "url": "192.168.1.9:8080/live"})
    web("POST", api + "add", {"name": "", "url": "https://example.com/a?b=c"})
    assert hub.addons["links"].card()["actions"] == [{"label": "Camera", "href": "http://192.168.1.9:8080/live"}, {"label": "example.com", "href": "https://example.com/a?b=c"}]
    for bad in ("", "javascript://x/%0aalert(1)", "file:///etc/passwd", "http://", "a b"):
        assert web("POST", api + "add", {"name": "x", "url": bad}).status == 400, bad
    web("POST", api + "up", {"id": web("GET", api + "list").data[1]["id"]})
    assert [x["name"] for x in web("GET", api + "list").data] == ["example.com", "Camera"]
    web("POST", api + "remove", {"id": web("GET", api + "list").data[0]["id"]})
    assert len(web("GET", api + "list").data) == 1


def test_sleep_timer(hub, songs):
    hub.connect("tv", "TV", "frame")
    m, heard = hub.music, []
    m.fade, tell = 0, m.tell
    m.tell = lambda: (heard.append(m.volume), tell())
    m.command("volume", {"volume": 50})
    m.command("play", {"tracks": songs})
    m.command("sleep", {"minutes": 30})
    m.doze()
    assert m.playing and m.state()["sleep_at"] > time.time() + 1700
    m.sleep_at = time.time() - 1
    del heard[:]
    m.doze()
    assert not m.playing and m.volume == 50 and heard[:-1] == [43, 37, 31, 25, 18, 12, 6] and m.sleep_at == 0
    # Whoever turns it up again while it fades wants to go on listening.
    m.command("resume", {})
    m.sleep_at = time.time() - 1
    m.tell = lambda: (tell(), setattr(m, "volume", 80) if m.volume == 31 else None)
    m.doze()
    assert m.playing and m.volume == 80


def test_backup_and_restore(web, hub):
    web("POST", "/api/settings", {"home": "Old name"})
    web("POST", "/api/music/volume", {"volume": 33})
    web("POST", "/api/addons/links/add", {"name": "Camera", "url": "10.0.0.2"})
    assert web("POST", "/api/backup", {}).data["made"] and not web("POST", "/api/backup", {}).data["made"]
    old = web("GET", "/api/settings").data["backups"][0]["name"]
    web("POST", "/api/settings", {"home": "New name"})
    web("POST", "/api/screens", {"brightness": 20})
    web("POST", "/api/addon", {"id": "links", "on": False})
    web("POST", "/api/addons/messages/phrases", {"phrases": ["Added later"]})
    assert web("POST", "/api/backup", {"restore": old}).status == 200
    assert hub.hub_settings()["home"] == "Old name" and hub.music.volume == 33 and hub.lights.brightness == 100
    assert hub.is_on(hub.addons["links"]) and hub.addons["links"].links()[0]["name"] == "Camera"
    assert hub.addons["messages"].phrases() == ["Added later"]              # not in the backup, so it stays
    assert Hub(hub.dir).hub_settings()["home"] == "Old name"
    names = [b["name"] for b in web("GET", "/api/settings").data["backups"]]
    assert len(names) == 2                                                  # the settings of just before were kept
    web("POST", "/api/backup", {"restore": names[0]})
    assert hub.hub_settings()["home"] == "New name" and hub.lights.brightness == 20
    for bad in ("../hub.json", "x.zip", "", 5):
        assert web("POST", "/api/backup", {"restore": bad}).status == 404


def test_backup_has_the_calendar_and_standby(web, hub):
    agenda = hub.addons["calendar"].agenda
    agenda.do("add", {"title": "Dentist", "date": "2030-05-01"})
    bed = hub.addons["standby"].bed
    bed.change("main", {"color": "rose"})
    now = time.time()
    hub.addons["timers"].data.set("timers", [{"id": "old", "label": "Tea", "end": now - 60, "of": 60}, {"id": "new", "label": "Cake", "end": now + 900, "of": 900}])
    web("POST", "/api/backup", {})
    old = web("GET", "/api/settings").data["backups"][0]["name"]
    agenda.do("remove", {"id": agenda.data["own"][0]["id"]})
    bed.change("main", {"color": "leaf"})
    assert web("POST", "/api/backup", {"restore": old}).status == 200
    assert [e["title"] for e in hub.addons["calendar"].agenda.data["own"]] == ["Dentist"]
    assert hub.addons["standby"].bed.look("main")["color"] == "rose"
    assert [t["id"] for t in hub.addons["timers"].timers] == ["new"], "a timer that ended before does not ring again"
    assert not hub.addons["timers"].ringing


def test_backups_are_daily_and_limited(tmp_path, monkeypatch):
    hub = Hub(tmp_path / "data")                # without its background thread, so the clock here is the only one
    clock, b = [at(12)], hub.backups
    monkeypatch.setattr(time, "time", lambda: clock[0])
    hub.config.set("n", -1)
    b.daily()
    first = b.names()
    assert first
    hub.config.set("n", 0)
    clock[0] += 7200
    b.daily()
    assert b.names() == first                   # less than a day ago
    for i in range(1, 20):
        clock[0] += 90000
        hub.config.set("n", i)
        b.daily()
    assert len(b.names()) == 14 and b.names()[0] > first[0]
    folder = hub.path("backups")
    with open(os.path.join(folder, b.names()[0]), "wb") as f:
        f.write(b"broken")
    with pytest.raises(HubError):
        b.restore(b.names()[0])
    assert hub.config.get("n") == 19 and b.make()


def test_world_clock(web, hub):
    names = lambda: [c["name"] for c in web("GET", "/api/frame").data["clocks"]]
    save = lambda **s: web("POST", "/api/addon", {"id": "clocks", "settings": s})
    assert names() == ["Ahmedabad", "New York", "Los Angeles", "London"]
    cities = web("GET", "/api/frame").data["clocks"]
    assert save(cities=[cities[3], cities[0], {"name": " Tokyo ", "zone": "Asia/Tokyo", "extra": 1}]).status == 200
    assert names() == ["London", "Ahmedabad", "Tokyo"]
    assert [r["zone"] for r in hub.addons["clocks"].card()["rows"]] == ["Europe/London", "Asia/Kolkata", "Asia/Tokyo"]
    for bad in ("x", [1], [{"name": "A"}], [{"name": "", "zone": "Asia/Tokyo"}], [{"name": "A", "zone": "../x"}], [cities[0]] * 9):
        assert save(cities=bad).status == 400, bad
    assert names() == ["London", "Ahmedabad", "Tokyo"]
    save(frame=False)
    assert names() == [] and len(hub.addons["clocks"].card()["rows"]) == 3
    save(frame=True, cities=[])
    assert names() == [] and hub.addons["clocks"].card()["text"]
    save(cities=None)
    assert names()[0] == "Ahmedabad"
    web("POST", "/api/addon", {"id": "clocks", "on": False})
    assert names() == []


def test_find_a_city(web, monkeypatch):
    import homehub.tools
    asked = []
    monkeypatch.setattr(homehub.tools, "fetch_json", lambda url: asked.append(url) or {"results": [
        {"name": "Surat", "timezone": "Asia/Kolkata", "country": "India", "admin1": "Gujarat"}, {"name": "Nowhere"}]})
    assert web("GET", "/api/cities?q=S%C3%BBrat%26count%3D99").data == [{"name": "Surat", "region": "India", "zone": "Asia/Kolkata", "where": "Gujarat, India"}]
    assert asked[0].endswith("name=S%C3%BBrat%26count%3D99")
    assert web("GET", "/api/cities?q=").status == 400


def test_versions_page_is_complete():
    """The website offers every version. After a change of the changelog: python tools/versions_page.py"""
    import importlib.util
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("versions_page", os.path.join(root, "tools", "versions_page.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    from homehub import __version__
    assert m.versions()[0][0] == __version__ and len(m.versions()) >= 10
    with open(os.path.join(root, "docs", "versions.html"), encoding="utf-8") as f:
        assert f.read() == m.page()


def test_included_photos_show_until_there_are_own_photos(web, hub):
    def shown():
        return [p["id"] for p in web("GET", "/api/frame").data["photos"]]

    until(lambda: hub.addons["photos"].looked)
    ids = shown()
    assert len(ids) >= 20 and all(i.startswith("included/") for i in ids)
    r = web("GET", f"/photo/{ids[0]}?w=400")
    assert r.status == 200 and Image.open(io.BytesIO(r.data)).size[0] <= 400
    who = web("GET", "/api/addons/included/credits").data
    assert len(who) == len(ids) and all(c["licence"] == "CC0 1.0" and c["author"] and c["source"].startswith("https://commons.wikimedia.org/") for c in who)
    folder = os.path.join(os.path.dirname(clips.__file__), "included")
    assert {c["file"] for c in who} | {"credits.json"} == set(os.listdir(folder)), "every picture needs its credit"
    assert web("POST", "/api/addons/photos/add", picture(40, 30)).status == 200
    assert len(shown()) == 1 and shown()[0].startswith("photos/")
    hub.save_addon("included", settings={"mix": True})
    assert len(shown()) == len(ids) + 1
    hub.save_addon("included", on=False)
    assert len(shown()) == 1
    mine = web("GET", "/api/addons/photos/mine").data
    assert len(mine) == 1, "the included photos are not among my photos"


def test_included_photos_never_take_the_place_of_photos_on_their_way(hub):
    until(lambda: hub.addons["photos"].looked)
    assert hub.photos()
    hub.addons["photos"].looked = False
    assert hub.photos() == []
    hub.addons["photos"].looked = True
    hub.save_addon("immich", on=True, settings={"address": "http://127.0.0.1:9", "key": "x"})
    assert hub.photos() == []


def test_add_and_remove_my_own_music(web, hub):
    song = b"ID3\x04" + bytes(2000)
    add = "/api/addons/music_folder/add?name="
    assert web("POST", add + "Tina%20-%20My%20song.mp3", song).status == 200
    assert web("POST", add + "..%2F..%2Fout%3Aside.MP3", song + b"1").status == 200
    assert web("POST", add + "document%3A17", b"fLaC" + bytes(50)).status == 200         # Android does not always give the name
    assert sorted(os.listdir(hub.path("music"))) == ["Tina - My song.mp3", "document 17.flac", "out side.mp3"]
    assert "already" in web("POST", add + "Tina%20-%20My%20song.mp3", song).data["error"]
    assert "not a music file" in web("POST", add + "virus.mp3", b"MZ" + bytes(90)).data["error"]
    assert len(os.listdir(hub.path("music"))) == 3
    mine = web("GET", "/api/addons/music_folder/mine").data
    t = next(t for t in mine["tracks"] if t["title"] == "My song")
    assert t["artist"] == "Tina" and mine["problem"] == ""
    assert web("GET", t["play"]["url"]).data == song
    assert web("POST", "/api/addons/music_folder/remove", {"id": t["id"]}).status == 200
    assert "Tina - My song.mp3" not in os.listdir(hub.path("music"))


def test_own_music_next_to_a_music_folder(web, hub, songs, tmp_path):
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    (folder / "Theirs.mp3").write_bytes(b"ID3" + bytes(99))
    hub.save_addon("music_folder", settings={"folder": str(folder)})
    m = hub.addons["music_folder"]
    m.scan()
    assert "Theirs" in {f["title"] for f in m.files.values()} and len(m.files) > 1
    theirs = next(i for i, f in m.files.items() if f["title"] == "Theirs")
    assert web("POST", "/api/addons/music_folder/remove", {"id": theirs}).status == 404 and (folder / "Theirs.mp3").exists()
    hub.save_addon("music_folder", settings={"folder": str(tmp_path / "gone")})
    assert "cannot be found" in web("GET", "/api/addons/music_folder/mine").data["problem"]
    hub.device = object()               # in the Android app, where the folder only looks empty
    try:
        assert "Choose music" in m.trouble()
    finally:
        hub.device = None


def test_the_hub_answers_at_once_without_looking_for_a_name(tmp_path, monkeypatch):
    """Python's web server asks the network for the name of this computer. On a Mac that can take longer than a page waits."""
    import socket
    from homehub.server import make_server
    monkeypatch.setattr(socket, "getfqdn", lambda *a: pytest.fail("it looks for a name"))
    make_server(Hub(tmp_path), "0.0.0.0", 0).server_close()


def test_routines(web, hub):
    r, api = hub.addons["routines"], "/api/addons/routines/"
    r.run = None                                    # the test looks at the clock itself
    assert not any(x["on"] for x in r.all().values()), "nothing starts by itself until somebody switches it on"
    at = lambda h, m, day=5: time.mktime((2026, 1, day, h, m, 0, 0, 0, -1))      # 5 January 2026 is a Monday
    went = []
    r.go = lambda id: went.append(id)
    r.check(at(7, 0))
    assert not went
    r.data.set("routines", {"morning": {"on": True}, "night": {"on": True}})
    r.check(at(6, 59))
    assert not went
    r.check(at(7, 0)), r.check(at(7, 0) + 5), r.check(at(7, 9))
    assert went == ["morning"], "once"
    r.check(at(7, 5, 6)), r.check(at(7, 5, 10)), r.check(at(7, 30, 7))
    assert went == ["morning"] * 2, "not on a Saturday, and not half an hour late"
    del r.go

    hub.music.volume = 50
    assert web("POST", api + "set", {"id": "night", "volume": 20, "light": 30}).data["routines"]["night"]["volume"] == 20
    assert web("POST", api + "start", {"id": "night"}).status == 200
    s = hub.lights.state()
    assert s["night"] and s["brightness"] == 30 and hub.music.volume == 20 and not hub.notice
    web("POST", "/api/addons/lists/add", {"list": "todo", "text": "Water the plants"})
    assert web("POST", api + "start", {"id": "morning"}).status == 200
    assert not hub.lights.night() and "It is " in hub.notice["text"] and "To do: Water the plants." in hub.notice["text"]
    assert web("POST", api + "seen", {}).status == 200 and not hub.notice

    for wrong in ({"time": "25:00"}, {"days": "all"}, {"light": "bright"}, {"volume": 101}, {"night": "yes"}, {"light": True}):
        assert web("POST", api + "set", {"id": "morning", **wrong}).status == 400, wrong
    assert web("POST", api + "set", {"id": "noon"}).status == 404 and web("POST", api + "start", {"id": "noon"}).status == 404
    web("POST", api + "set", {"id": "evening", "time": "00:00", "on": True})
    went.clear()
    r.go = lambda id: went.append(id)
    r.check(time.time())
    assert "evening" not in went, "a time that is just over begins the next day"


def test_the_overview_is_read_out_only_when_asked(hub):
    r, said = hub.addons["routines"], []
    hub.save_addon("kiosk", on=True, settings={"address": "http://127.0.0.1:9"})
    hub.addons["kiosk"].ask = lambda path, body=None: said.append((path, body)) or {}
    r.brief()
    time.sleep(.2)
    assert not [x for x in said if x[0] == "/api/tts"]
    r.data.set("aloud", True)
    r.brief()
    end = time.time() + 3
    while not [x for x in said if x[0] == "/api/tts"]:
        assert time.time() < end
        time.sleep(.02)
    assert "It is " in [x for x in said if x[0] == "/api/tts"][0][1]["text"]


def test_captions_and_birthdays(web, hub):
    for n in range(3):
        web("POST", "/api/addons/photos/add", picture(300 + n, 200))
    shown = lambda: {p["id"]: p for p in web("GET", "/api/frame").data["photos"]}
    say = lambda id, text: web("POST", "/api/photos/mark", {"id": id, "do": "caption", "text": text}).status
    a, b, c = shown()
    assert say(a, "  Maya  at the lake ") == 200 and say(b, "Mayans in Mexico") == 200 and say("photos/none", "x") == 404 and say(None, "x") == 404
    assert shown()[a]["caption"] == "Maya at the lake" and "caption" not in shown()[c] and len(shown()) == 3
    assert not any(p.get("party") for p in shown().values())
    today = time.strftime("%Y-%m-%d")
    web("POST", "/api/addons/calendar/do", {"op": "add", "value": {"title": "Maya", "date": today, "repeat": "birthday"}})
    assert [i for i, p in shown().items() if p.get("party")] == [a], "whole words only"
    assert "Happy birthday, Maya" in web("GET", "/api/frame").data["today"]
    words = " ".join(hub.addons["routines"].words())
    assert words.count("Maya") == 1, words
    turned = "photos/" + web("POST", "/api/addons/photos/turn", {"id": a.split("/")[1]}).data["id"]
    assert shown()[turned]["caption"] == "Maya at the lake", "the caption stays when a photo is turned"
    assert say(turned, "") == 200 and "caption" not in shown()[turned]
    hub.addons["photos"].photos = lambda: [{"id": "x", "ar": 1.5, "taken": 0, "place": "", "people": ["maya"]}]
    (p,) = shown().values()
    assert p["party"] and "people" not in p, "names of people stay on the hub"


def test_immich_people_and_descriptions(hub):
    immich, asked, one = hub.addons["immich"], [], "0" * 8 + "-0000-0000-0000-" + "0" * 11
    asset = lambda n, **more: {"id": one + str(n), "originalFileName": "a.jpg", "exifInfo": {"exifImageWidth": 4, "exifImageHeight": 3, "make": "x", **more.pop("exif", {})}, **more}

    def ask(path, body=None):
        asked.append((path, body))
        if path.startswith("/api/search/person"):
            return [{"id": "p1", "name": "Maya"}, {"id": "p2", "name": "Mayank"}]
        if path == "/api/search/random":
            return [asset(2)] if body.get("personIds") else [asset(1, exif={"description": "At the\n lake"}, people=[{"name": "Maya"}, {"name": ""}])]
        raise HubError("no")
    immich.ask = ask
    immich.load()
    assert set(immich.items) == {one + "1"} and immich.items[one + "1"]["caption"] == "At the lake" and immich.items[one + "1"]["people"] == ["Maya"]
    assert not any("person" in p for p, _ in asked), "people are only looked up on a birthday"
    hub.celebrated = lambda: ["Maya"]
    immich.load()
    assert set(immich.items) == {one + "1", one + "2"} and [b["personIds"] for p, b in asked if b and b.get("personIds")] == [["p1"]]


RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Paper</title><link>https://example.com</link>
<item><title>First &amp;amp; best</title><link>https://example.com/1</link></item><item><title><![CDATA[Second <b>one</b>]]></title><link>javascript:alert(1)</link></item><item><link>https://example.com/3</link></item></channel></rss>"""
ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title><entry><title>Hello</title><link href="https://example.com/a"/></entry></feed>"""


def test_news(web, hub, monkeypatch):
    from homehub.addons import news
    assert not hub.is_on(hub.addons["news"]), "it asks other web sites, so it waits until somebody wants it"
    assert news.headlines(RSS.encode()) == [{"title": "First & best", "link": "https://example.com/1"}, {"title": "Second one", "link": ""}]
    assert news.headlines(ATOM.encode()) == [{"title": "Hello", "link": "https://example.com/a"}]
    for bad in (b"<html><p>", b"{}", b"<rss/>", b'<!DOCTYPE x [<!ENTITY a "aaaa">]><rss><item><title>&a;</title></item></rss>'):
        with pytest.raises(HubError):
            news.headlines(bad)

    def fetch(url, **kw):
        if "gone" in url:
            raise HubError("No answer")
        return (ATOM if "atom" in url else RSS).encode()
    monkeypatch.setattr(sys.modules[type(hub.addons["news"]).__module__], "fetch", fetch)
    hub.save_addon("news", on=True)
    api = "/api/addons/news/"
    assert web("POST", api + "add", {"url": "example.com/atom", "name": "Blog"}).status == 200
    for bad in ("example.com/atom", "file:///c:/x", "", "https://example.com/gone"):
        assert web("POST", api + "add", {"url": bad}).status in (400, 502), bad
    hub.addons["news"].load()
    d = web("GET", api + "all").data
    assert [(x["title"], x["of"]) for x in d["items"]] == [("First & best", "BBC World"), ("Hello", "Blog"), ("Second one", "BBC World")]
    assert "In the news: First & best. Hello. Second one." in hub.addons["routines"].words()
    assert web("POST", api + "remove", {"id": "first"}).status == 200 and [f["name"] for f in web("GET", api + "all").data["feeds"]] == ["Blog"]


def test_file_box(web, hub):
    api, name = "/api/addons/files/", "Déjà vu #1.html"
    assert web("POST", api + "add?name=" + urllib.parse.quote("../../" + name), b"<script>alert(1)</script>").status == 200
    assert web("POST", api + "text", {"text": " https://example.com/x "}).status == 200 and web("POST", api + "text", {"text": " "}).status == 400
    text, file = web("GET", api + "all").data
    assert text["text"] == "https://example.com/x" and file["name"].endswith(name) and "/" not in file["name"] and file["size"] == 25
    r = web("GET", api + "get?id=" + file["id"])
    assert r.data == b"<script>alert(1)</script>" and r.getheader("Content-Type") == "application/octet-stream" and r.getheader("Content-Disposition").startswith("attachment;")
    for id in (text["id"], "..", "../hub.json", ""):
        assert web("GET", api + "get?id=" + urllib.parse.quote(id)).status == 404
    assert web("POST", api + "add?name=x", b"").status == 413
    assert web("POST", api + "add?name=x", b"x", {}).status == 403, "other web sites cannot put anything in"
    assert os.listdir(hub.path("files")) == [file["id"]]
    for x in (text, file):
        assert web("POST", api + "remove", {"id": x["id"]}).status == 200
    assert web("GET", api + "all").data == [] == os.listdir(hub.path("files")) and web("POST", api + "remove", {"id": file["id"]}).status == 404


def test_file_box_leaves_room_on_the_disk(web, hub, monkeypatch):
    import collections
    monkeypatch.setattr(shutil, "disk_usage", lambda p: collections.namedtuple("u", "total used free")(10 ** 12, 10 ** 12 - 10 ** 9, 10 ** 9))
    assert web("POST", "/api/addons/files/add?name=x", b"x").status == 400 and os.listdir(hub.path("files")) == []


def test_devices_on_the_network(web, hub, monkeypatch):
    from homehub.addons import network
    windows = "Interface: 10.0.0.2 --- 0x5\n  Internet Address      Physical Address      Type\n  10.0.0.1              a4-bb-cc-dd-ee-01     dynamic\n  10.0.0.255            ff-ff-ff-ff-ff-ff     static\n  224.0.0.22   01-00-5e-00-00-16   static"
    mac = "? (10.0.0.1) at a4:bb:cc:d:ee:1 on en0 ifscope [ethernet]\n? (10.0.0.9) at (incomplete) on en0 ifscope [ethernet]"
    linux = "IP address  HW type  Flags  HW address  Mask  Device\n10.0.0.1  0x1  0x2  a4:bb:cc:dd:ee:01  *  eth0\n10.0.0.7  0x1  0x0  00:00:00:00:00:00  *  eth0"
    assert network.read_table(windows) == network.read_table(linux) == {"a4:bb:cc:dd:ee:01": "10.0.0.1"} and network.read_table(mac) == {"a4:bb:cc:0d:ee:01": "10.0.0.1"}
    for away in ("8.8.8.8", "127.0.0.1", "169.254.1.1"):
        with pytest.raises(HubError):
            network.neighbours(away)

    n = hub.addons["network"]
    assert not hub.is_on(n), "it only looks around when somebody wants that"
    real = sys.modules[type(n).__module__]
    monkeypatch.setattr(real, "neighbours", lambda own: (_ for _ in ()).throw(HubError("not in a test")))
    monkeypatch.setattr(real, "called", lambda ip: "printer" if ip.endswith(".1") else "")
    hub.save_addon("network", on=True)
    router, phone, now = "a4:bb:cc:dd:ee:01", "a6:bb:cc:dd:ee:02", time.time()
    n.look({router: "10.0.0.1"}, now - 7200)
    assert not n.card()["urgent"], "what is there at the first look is not new"
    n.look({phone: "10.0.0.12"}, now)
    api = "/api/addons/network/"
    d = web("GET", api + "all").data["devices"]
    assert [(x["label"], x["new"], x["here"]) for x in d] == [("Phone or tablet 12", True, True), ("printer", False, False)] and n.card()["urgent"]
    assert web("POST", api + "name", {"id": phone, "name": " My  phone "}).status == 200 and not n.card()["urgent"]
    n.look({phone: "10.0.0.13"}, now)
    assert [(x["label"], x["ip"]) for x in web("GET", api + "all").data["devices"]][0] == ("My phone", "10.0.0.13")
    assert web("POST", api + "forget", {"id": router}).status == 200 and web("POST", api + "forget", {"id": router}).status == 404


def test_internet_speed(web, hub, monkeypatch):
    status = hub.addons["status"]
    monkeypatch.setattr(sys.modules[type(status).__module__], "measure", lambda: {"at": 1, "wait": 9, "down": 93.4, "up": 41.0})
    assert web("GET", "/api/addons/status/all").data["speeds"] == []
    assert web("POST", "/api/addons/status/speed", {}).data["down"] == 93.4
    assert [s["up"] for s in web("GET", "/api/addons/status/all").data["speeds"]] == [41.0]
    with status.measuring:
        assert web("POST", "/api/addons/status/speed", {}).status == 400


def test_every_photo_belongs_to_an_album(web, hub, tmp_path):
    own = tmp_path / "Pictures"
    for path in ("beach.jpg", "Italy 2024/a.jpg", "Italy 2024/Rome/b.jpg", "Cats/c.jpg"):
        (own / path).parent.mkdir(parents=True, exist_ok=True)
        (own / path).write_bytes(picture(400 + len(path), 300))
    web("POST", "/api/addons/photos/add", picture(300, 200))
    hub.save_addon("photos", settings={"pick": False, "folder": str(own)})
    hub.addons["photos"].scan()
    shown = [p["album"] for p in web("GET", "/api/frame").data["photos"]]
    assert sorted(shown) == ["Added photos", "Cats", "Italy 2024", "Italy 2024", "Pictures"]
    hub.addons["photos"].photos = lambda: [{"id": "x", "ar": 1.5, "taken": 0, "place": ""}]
    assert [p["album"] for p in web("GET", "/api/frame").data["photos"]] == [hub.addons["photos"].name]


def test_an_old_look_at_an_empty_folder_changes_nothing(hub, tmp_path):
    """The folder was changed while the hub still looked at the old one, which is empty. Its result comes last and must not count."""
    photos = hub.addons["photos"]
    old, photos.run = photos.run, object()
    photos.found, photos.known = {"new": {"path": "x", "ar": 1}}, {"x|1": {"ar": 1}}
    photos.look_around(old or object())
    assert list(photos.found) == ["new"] and photos.known == {"x|1": {"ar": 1}}


def test_two_at_once_save_the_list_of_photos(hub):
    photos, wrong = hub.addons["photos"], []
    photos.run = object()                   # the look around from the start of the hub must not bring its own list now

    def save():
        try:
            for _ in range(40):
                photos.remember()
        except OSError as e:
            wrong.append(e)
    photos.known = {str(n): {"ar": 1} for n in range(3000)}
    some = [threading.Thread(target=save) for _ in range(4)]
    [t.start() for t in some], [t.join() for t in some]
    assert not wrong and len(json.load(open(photos.index, encoding="utf-8"))) == 3000
