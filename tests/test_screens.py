"""The pages in a real browser, on screens of every size, with a pretend phone. Skipped when this computer has no Chrome, Edge or Chromium."""
import calendar
import io
import json
import os
import pathlib
import shutil
import sys
import threading
import time
import urllib.request

import pytest
from PIL import Image

from browser import SIZES, Browser, find_browser
from fake_phone import FakePhone
from homehub.hub import Hub
from homehub.server import make_server

pytestmark = pytest.mark.skipif(not find_browser(), reason="No Chrome, Edge or Chromium on this computer")
PAGES = {"home": "/", "music": "/music", "settings": "/settings", "timers": "/a/timers", "calendar": "/a/calendar", "standby": "/a/standby?screen=test", "lists": "/a/lists", "messages": "/a/messages", "links": "/a/links",
         "status": "/a/status", "phone": "/a/kiosk", "photos": "/a/photos", "included": "/a/included", "music_folder": "/a/music_folder", "radio": "/a/radio", "tests": "/a/tests", "printer": "/a/printer", "screens": "/a/screens"}


def scene(w, h, n):
    """A made-up landscape, so that the pictures on the test page look like photos."""
    sky, land = Image.linear_gradient("L").resize((w, h)), Image.radial_gradient("L").resize((w * 2, h)).crop((w // 2 * (n % 3), 0, w // 2 * (n % 3) + w, h))
    out = io.BytesIO()
    Image.merge("RGB", (sky.point(lambda v: 90 + v // 2), land.point(lambda v: 210 - v // 2), sky.point(lambda v: 230 - v // 2 - n * 9))).save(out, "JPEG", exif=dated(2020 + n))
    return out.getvalue()


def dated(year):
    exif = Image.Exif()
    exif[306] = f"{year}:05:10 12:00:00"
    return exif


@pytest.fixture(scope="module")
def browser():
    b = Browser()
    yield b
    b.close()


@pytest.fixture(scope="module")
def place(tmp_path_factory):
    """A hub with photos and a pretend phone. Nothing of it is real."""
    phone, hub = FakePhone(), Hub(tmp_path_factory.mktemp("hub"))
    hub.load_addons()
    server = make_server(hub, "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    hub.url, hub.phone = f"http://127.0.0.1:{server.server_address[1]}", phone
    hub.save_hub_settings({"night": False})
    hub.save_addon("kiosk", on=True, settings={"address": phone.address})
    hub.save_addon("tests", on=True)
    printer = hub.addons["printer"]
    printer.start = lambda: setattr(printer, "jobs", [{"name": "Tickets.pdf", "copies": 2, "state": "sent", "error": ""}])       # its page needs no real printer
    hub.save_addon("printer", on=True)
    for i, size in enumerate([(1600, 1000), (900, 1400), (1500, 1100), (1000, 1500), (1700, 1000), (900, 1300)]):
        path = f"{hub.dir}/photo.jpg"
        with open(path, "wb") as f:
            f.write(scene(*size, i))
        send(hub, "/api/addons/photos/add", open(path, "rb").read())
    yield hub
    for a in hub.active():
        a.stop()
    server.shutdown()
    phone.close()


def send(hub, path, body=None):
    import urllib.request
    data = body if isinstance(body, bytes) else json.dumps(body or {}).encode()
    with urllib.request.urlopen(urllib.request.Request(hub.url + path, data, {"X-Hub": "1"}), timeout=10) as r:
        return r.read()


@pytest.fixture
def look(browser, place):
    """look('/', 'hub phone') opens a page. At the end no script and no request may have failed."""
    pages = []
    place.phone.reset()

    def look(path, size="hub phone", **options):
        p = browser.page(size, **options).go(place.url + path)
        pages.append(p)
        return p
    yield look
    for t in list(place.addons["timers"].timers):       # a test that failed half way must not make the next ones fail, too
        place.addons["timers"].drop(t["id"])
    for p in pages:
        errors = list(p.errors)
        p.close()
        assert not errors


def at(hour, minute):
    """The page thinks it is 25 December 2026, at this time in London."""
    return "{ const D = Date, off = D.UTC(2026, 11, 25, %d, %d) - D.now(); window.Date = class extends D { constructor(...a) { super(...(a.length ? a : [D.now() + off])) } static now() { return D.now() + off } } }" % (hour, minute)


@pytest.mark.parametrize("size", ["hub phone", "small phone", "computer"])
@pytest.mark.parametrize("name", PAGES)
def test_page_fits(look, name, size):
    p = look(PAGES[name], size)
    p.until("document.body.innerText.trim().length > 20")
    p.js("new Promise(r => setTimeout(r, 400))")
    p.no_sideways()
    if size == "hub phone":
        p.shot(f"{name} on the {size}")


# What is hard to read or hard to hit: text against what is behind it, and the size of everything that can be pressed.
HARD = r"""(() => {
const L = c => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
const cv = document.createElement('canvas').getContext('2d', {willReadFrequently: true}); cv.canvas.width = cv.canvas.height = 1;
const rgba = s => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = s; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
const out = [], seen = new Set();
for (const e of document.querySelectorAll('body *')) {
  const r = e.getBoundingClientRect(), st = getComputedStyle(e); if (!r.width || !r.height || st.visibility === 'hidden' || e.closest('.window,[aria-hidden=true],#toast')) continue;
  const name = e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : '') + ' "' + (e.textContent || e.placeholder || e.getAttribute('aria-label') || '').trim().slice(0, 24) + '"';
  if (e.matches('button,a.button,select,input:not([type=checkbox]),nav a') && (r.height < 38 || r.width < 38) && !e.matches('[type=range]')) out.push('small: ' + name + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
  if (parseFloat(st.fontSize) < 1 || ![...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) || e.disabled || e.closest(':disabled')) continue;
  let chain = [], op = 1; for (let q = e; q; q = q.parentElement) { chain.push(q); op *= +getComputedStyle(q).opacity; }
  let bg = [255, 255, 255, 1]; for (const q of chain.reverse()) bg = over(rgba(getComputedStyle(q).backgroundColor), bg);
  const fg = rgba(st.color); fg[3] *= op; const c = over(fg, bg), a = L(c), b = L(bg), k = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), big = parseFloat(st.fontSize) >= 24;
  const key = name + k.toFixed(1); if (k < (big ? 3 : 4.5) && !seen.has(key)) { seen.add(key); out.push('contrast ' + k.toFixed(2) + ': ' + name); }
}
return out.slice(0, 12); })()"""


@pytest.mark.parametrize("name", [n for n in PAGES if n != "standby"])
def test_easy_to_read_in_light_and_dark(look, name):
    p = look(PAGES[name], "hub phone upright")
    p.until("document.body.innerText.trim().length > 20")
    p.js("document.head.append(Object.assign(document.createElement('style'), {textContent: '*{transition:none!important;animation:none!important}'})); new Promise(r => setTimeout(r, 400))")
    grounds = []
    for theme in ("light", "dark"):
        p.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": theme}])
        p.js("new Promise(r => setTimeout(r, 60))")
        assert p.js(HARD) == [], theme
        grounds.append(p.js("getComputedStyle(document.body).backgroundColor"))
    assert grounds[0] != grounds[1]


def test_the_checker_finds_what_is_hard_to_read(browser):
    p = browser.page("hub phone").go("data:text/html,<meta name=viewport content=width=device-width><body style='background:white'><p style='color:rgb(150,150,150)'>grey</p><p style='color:black'>fine</p><button style='width:20px;height:20px'>x</button>")
    assert [x.split(":")[0].split()[0] for x in p.js(HARD)] == ["contrast", "small"]
    p.close()


def test_colors_can_be_chosen(look, place):
    ground = "getComputedStyle(document.body).backgroundColor"
    p = look("/settings", "hub phone upright")
    p.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "light"}])
    p.until("document.querySelector('[name=theme]')")
    light = p.js(ground)
    try:
        p.js("(() => { const s = document.querySelector('[name=theme]'); s.value = 'dark'; s.dispatchEvent(new Event('change', {bubbles: true})); })()")       # saves itself
        p.until("document.documentElement.dataset.theme === 'dark'")
        assert place.hub_settings()["theme"] == "dark" and p.js(ground) != light
        assert look("/a/calendar").js(ground) == p.js(ground)          # the calendar brings its own colours, and they are the same
    finally:
        place.save_hub_settings({"theme": "auto"})
    assert p.go(place.url + "/settings").js("document.documentElement.dataset.theme || ''") == ""


def test_every_source_of_music_is_on_the_music_page(look, place):
    """On, off, set up and played right there, without a way through the settings."""
    p = look("/music", "hub phone upright")
    p.until("document.querySelectorAll('.source').length === 4")
    assert p.js("[...document.querySelectorAll('.source')].map(e => e.id)") == ["music_folder", "radio", "spotify", "youtube"]
    assert p.js("[...document.querySelectorAll('.source [role=switch]')].map(e => e.checked)") == [True, True, False, False]
    try:
        p.js("document.querySelector('#spotify [role=switch]').click()")
        p.until("document.querySelector('#spotify .room form')")                 # it opens by itself, and shows what to do next
        assert place.is_on(place.addons["spotify"])
        assert p.js("document.querySelector('#spotify .room a').href") == "https://open.spotify.com/"
        p.js("(i => { i.value = 'half a link'; i.focus(); })(document.querySelector('#spotify .room input'))")
        place.emit("cards", {})
        p.js("new Promise(r => setTimeout(r, 500))")
        assert p.js("document.querySelector('#spotify .room input').value") == "half a link", "news from the hub must not wipe what somebody types"
        p.no_sideways()
        p.js("document.querySelector('#spotify [role=switch]').click()")
        p.until("document.querySelector('#spotify .room').hidden && document.querySelector('#spotify').classList.contains('off')")
        assert not place.is_on(place.addons["spotify"])
    finally:
        place.save_addon("spotify", on=False)


@pytest.mark.parametrize("size", [(915, 411, True), (780, 360, True), "computer"], ids=["phone on its side", "small phone on its side", "computer"])
def test_music_and_its_sources_fit_on_one_screen(look, size):
    """A hub phone often lies on its side. The player alone filled that screen, and every source was out of sight.
    Phones have different fonts, so it must also fit with a wide one."""
    p = look("/music", size)
    p.until("document.querySelectorAll('.source').length === 4")
    for font in ("", "*{font-family:Verdana,'DejaVu Sans',sans-serif!important}"):
        p.js(f"document.head.append(Object.assign(document.createElement('style'), {{textContent: {json.dumps(font)}}}))")
        low = p.js("Object.fromEntries([...document.querySelectorAll('.source, #deck, #where, #sleep')].map((e, i) => [e.id || 'source ' + i, Math.round(e.getBoundingClientRect().bottom - innerHeight)]))")
        assert max(low.values()) <= 0, (font, low)
        p.no_sideways()


@pytest.mark.parametrize("left, right", [(41, 0), (0, 41)])
def test_the_menu_stays_clear_beside_a_camera_cutout(look, place, left, right):
    """A phone on its side has its camera at one edge, and Android asks to keep away from it."""
    p = look("/music", (915, 411, True))
    p.call("Emulation.setSafeAreaInsetsOverride", insets={"left": left, "right": right})
    p.go(place.url + "/music").until("document.querySelectorAll('.source').length === 4")
    menu, first, last = p.js("(b => [[b.left, b.right], document.querySelector('#player').getBoundingClientRect().left, document.querySelector('#from').getBoundingClientRect().right])(document.querySelector('.bar').getBoundingClientRect())")
    assert menu[0] >= left + 8 and first - menu[1] >= 12, (menu, first)
    assert last <= 915 - right - 8, last


def test_the_words_of_the_menu_stay_inside_it_with_a_wide_font(look):
    p = look("/music", (780, 360, True))
    p.js("document.head.append(Object.assign(document.createElement('style'), {textContent: `*{font-family:Verdana,'DejaVu Sans',sans-serif!important}`}))")
    out = p.js("""(bar => [...bar.querySelectorAll('a')].map(a => { const r = document.createRange(); r.selectNodeContents(a); const w = r.getBoundingClientRect(), b = bar.getBoundingClientRect();
        return [a.innerText.trim(), Math.round(Math.min(w.left - b.left, b.right - w.right))]; }))(document.querySelector('.bar'))""")
    assert len(out) == 4 and all(room >= 2 for _, room in out), out
    low = p.js("(r => [r.top, innerHeight - r.bottom])(document.querySelector('.bar').getBoundingClientRect())")
    assert min(low) >= 0, low


def test_radio_stations_live_on_the_music_page(look, place):
    p = look("/music", "hub phone upright")
    p.until("document.querySelectorAll('.source').length === 4")
    p.js("document.querySelector('#radio .name').click()")
    p.until("document.querySelector('#radio .room form')")
    p.fill("#radio input[name=name]", "Jazz at Night")
    p.fill("#radio input[name=url]", "http://127.0.0.1:9/jazz")
    p.click("Add station")
    p.until("document.querySelector('#radio .room .rows').innerText.includes('Jazz at Night') && document.querySelector('#radio .name').innerText.includes('1 station')")
    p.js("document.querySelector('#radio [aria-label=\"Remove Jazz at Night\"]').click()")
    p.until("document.querySelector('#radio .name').innerText.includes('No stations yet')")
    assert place.addons["radio"].stations() == []


def test_a_link_can_switch_its_source_on(look, place, monkeypatch):
    monkeypatch.setitem(type(place.addons["youtube"]).open_link.__globals__, "fetch_json", lambda url, body=None: {"title": "A song from a link", "author_name": "Somebody"})
    p = look("/music", "hub phone upright")
    p.until("document.querySelectorAll('.source').length === 4")
    try:
        p.fill("#q", "https://music.youtube.com/watch?v=abcdefghijk")
        p.click("Search")
        p.until("document.querySelector('#found').innerText.includes('YouTube Music, and that is switched off')")
        assert not place.is_on(place.addons["youtube"]), "never without a tap"
        p.click("Switch on and play")
        p.until("document.querySelector('#queue').innerText.includes('A song from a link') && document.querySelector('#results').hidden")
        assert place.is_on(place.addons["youtube"])
        p.until("!document.querySelector('#here').hidden")                       # no photo frame is open, so this device is offered
    finally:
        place.music.command("clear", {})
        place.save_addon("youtube", on=False)


def test_search_finds_songs_on_youtube_music(look, place, monkeypatch):
    """The search offers to switch YouTube Music on, shows what is found under its name, and a tap plays it."""
    youtube = place.addons["youtube"]
    found = [{"id": i * 11, "title": f"Song {i}", "artist": "Somebody", "art": "", "play": {"type": "script", "src": "/addon-files/youtube/youtube-player.js", "video": i * 11}} for i in "ab"]
    monkeypatch.setattr(youtube, "search", lambda text: found if text == "good song" else [])
    p = look("/music", "hub phone upright")
    p.until("document.querySelectorAll('.source').length === 4")
    try:
        p.fill("#q", "good song")
        p.click("Search")
        p.until("document.querySelector('#found').innerText.includes('YouTube Music is switched off')")
        assert not place.is_on(youtube), "never without a tap"
        p.click("Switch on and search")
        p.until("document.querySelectorAll('#found .pick').length === 2")
        assert p.js("[...document.querySelectorAll('#found h3')].map(e => e.textContent)") == ["YouTube Music"] and "switched off" not in p.js("document.querySelector('#found').innerText")
        p.no_sideways()
        p.click("Add Song b to the list")
        place_wait(lambda: [t["title"] for t in place.music.queue] == ["Song b"])
        p.js("document.querySelector('#found .pick').click()")
        place_wait(lambda: [t["title"] for t in place.music.queue] == ["Song b", "Song a"] and place.music.index == 1)      # at once, and what was chosen before stays
        p.click("Back to your music")
        p.click("#youtube .name")                                                # the same search, in the line of YouTube Music
        p.fill("#youtube input[type=search]", "nothing like it")
        p.click("#youtube form button")
        p.until("document.querySelector('#found').innerText.includes('Nothing found')")
    finally:
        place.music.command("clear", {})
        place.save_addon("youtube", on=False)


def test_playlists_and_favourites(look, place, monkeypatch):
    youtube, kind = place.addons["youtube"], "type"
    song = lambda x: {"id": x * 11, "title": f"Song {x}", "artist": "Somebody", "art": "", "length": "3:21", "play": {kind: "script", "src": "/addon-files/youtube/youtube-player.js", "video": x * 11}}
    row = {"musicResponsiveListItemRenderer": {"flexColumns": [{"text": {"runs": [{"text": "Evening songs"}]}}, {"text": {"runs": [{"text": "Anna"}]}}], "go": {"playlistId": "PLabcdefghijklmn"}}}
    monkeypatch.setattr(sys.modules[type(youtube).__module__], "fetch_json", lambda url, body=None: {"found": [row]})
    monkeypatch.setattr(type(youtube), "search", lambda self, text: [song("a")])
    monkeypatch.setattr(type(youtube), "songs_of", lambda self, id: [song(x) for x in "abc"])
    monkeypatch.setattr(type(youtube), "similar", lambda self, t: [song("x"), song("y")])
    place.save_addon("youtube", on=True)
    p = look("/music", "hub phone upright")
    p.until("document.querySelectorAll('.source').length === 4")
    names, text = lambda: [t["title"][-1] for t in place.music.queue], "document.querySelector('%s').innerText"
    try:
        p.fill("#q", "evening"), p.click("Search")
        p.until(text % "#found" + ".includes('Somebody \u00b7 3:21')")
        p.click("Favourite: Song a")
        p.until("!document.querySelector('#likes').hidden && document.querySelector('#found .like').getAttribute('aria-pressed') === 'true'")
        p.click("Playlists")
        p.until(text % "#found" + ".includes('Evening songs')")
        p.js("document.querySelector('#found .pick').click()")
        p.until("document.querySelectorAll('#found .pick').length === 3")
        p.no_sideways()
        p.click("Play all")
        place_wait(lambda: names() == ["a", "b", "c"])
        p.click("Back to playlists")
        p.until(text % "#found" + ".includes('Evening songs') && document.querySelectorAll('#found .pick').length === 1")
        p.until("document.querySelectorAll('#queue li').length === 3")
        p.click("Remove Song b")
        place_wait(lambda: names() == ["a", "c"])
        p.js("document.querySelectorAll('#queue .pick')[1].click()")
        place_wait(lambda: names() == ["a", "c", "x", "y"])
        p.until("document.querySelector('#queue .from')?.textContent === 'Similar songs'")
        p.js("document.querySelector('#similar').click()")
        place_wait(lambda: names() == ["a", "c"])
        p.click("Play favourite songs")
        place_wait(lambda: names() == ["a"])
    finally:
        place.music.command("clear", {}), place.config.set("similar", True), place.store("music").set("liked", [])
        place.save_addon("youtube", on=False)


def test_ticked_things_wait_below(look, place):
    lists = place.addons["lists"]
    before = lists.items("shopping")
    lists.keep("shopping", [{"id": "a", "text": "Milk", "done": True}, {"id": "b", "text": "Bread", "done": False}])
    try:
        p, seen = look("/a/lists", "hub phone upright"), "[...document.querySelectorAll('#shopping li')].map(e => e.innerText.trim())"
        p.until(seen + ".length === 1")
        assert p.js(seen) == ["Bread"]
        p.click("Show ticked (1)")
        p.until(seen + ".length === 2")
        assert p.js(seen) == ["Bread", "Milk"], "what is open comes first"
        p.no_sideways()
        p.js("document.querySelectorAll('#shopping input')[1].click()")
        place_wait(lambda: not any(i["done"] for i in lists.items("shopping")))
        p.until("document.querySelector('#shopping-more').hidden")
    finally:
        lists.keep("shopping", before)


def test_a_known_timer_and_its_sound(look, place):
    timers = place.addons["timers"]
    p = look("/a/timers", "hub phone upright")
    try:
        timers.add({"label": "Cook eggs", "seconds": 240})
        p.until("document.querySelector('#known')?.innerText.includes('4 min')")
        timers.drop(timers.timers[-1]["id"])
        p.js("window.notes = 0; const start = OscillatorNode.prototype.start; OscillatorNode.prototype.start = function (...a) { window.notes++; return start.apply(this, a); }")
        p.click("Start Cook eggs")
        place_wait(lambda: [t["label"] for t in timers.timers] == ["Cook eggs"])
        p.no_sideways()
        timers.ring("Cook eggs", time.time())
        p.until("window.notes >= 3")
        timers.ring(None)
        time.sleep(.4)
        notes = p.js("window.notes")
        time.sleep(2.8)
        assert p.js("window.notes") == notes, "quiet after Stop"
        p.click("Forget Cook eggs")
        p.until("document.querySelector('#again').hidden")
    finally:
        timers.ring(None)
        for t in list(timers.timers):
            timers.drop(t["id"])
        timers.data.set("known", [])


def test_photos_by_date(look, place):
    """From the oldest to the newest, and after a restart it goes on where it was."""
    order = [x["id"] for x in sorted(place.photos(), key=lambda x: (x["taken"] or 9e12))]
    place.save_hub_settings({"order": "date", "look": "wall", "seconds": 3600})
    seen = "[...document.querySelectorAll('.scene:last-child .tile')].map(e => e.dataset.id)"
    try:
        p = look("/frame", "hub phone")
        p.until(seen + ".length > 0")
        shown = p.js(seen)
        for _ in range(3):
            last = shown[-1]
            p.js("document.querySelector('#on').click()")
            p.until(seen + f".length > 0 && !{seen}.includes('{last}')")
            shown += p.js(seen)
        assert shown[0] == order[0] and shown == (order * 3)[:len(shown)], "one after the other, none left out"
        p.js("location.reload()")
        time.sleep(.5)
        p.until(seen + ".length > 0")
        assert p.js(seen)[0] == (order * 3)[len(shown)], "after a restart it goes on"
    finally:
        place.save_hub_settings({"order": "mix", "look": "mix", "seconds": 14})


def test_the_code_for_another_device(look, place, monkeypatch):
    """On the home page, and on the photo frame after a tap. Not while only this device can open the hub."""
    import homehub.server as server
    monkeypatch.setattr(server, "lan_address", lambda: "192.168.1.10")
    was, address = place.listens, "http://192.168.1.10:" + place.url.rsplit(":", 1)[1]
    try:
        place.listens = "127.0.0.1"
        p = look("/", "hub phone upright")
        p.until("document.querySelector('#parts').children.length > 0")
        assert not p.js("document.querySelector('#remote')")
        place.listens = "0.0.0.0"
        for device in ("hub phone upright", "small phone", "tablet", "hub phone"):
            p = look("/", device)
            p.until("document.querySelector('#remote svg path')")
            assert p.js("document.querySelector('#remote b').textContent") == address
            assert p.js("(() => { const r = document.querySelector('#remote svg').getBoundingClientRect(); return r.width >= 120 && Math.abs(r.width - r.height) < 1 })()")
            p.no_sideways()
        for device in ("hub phone", "hub phone upright"):
            p = look("/frame", device)
            p.until("document.querySelector('#remote svg path')")
            shown = "getComputedStyle(document.querySelector('#remote')).visibility"
            assert p.js(shown) == "hidden", "nothing over the photos without a tap"
            p.js("document.querySelector('#shade').click()")
            p.until(shown + " === 'visible' && getComputedStyle(document.querySelector('#remote')).opacity === '1'")
            a, b = p.js("['#remote', '#menu'].map(q => { const r = document.querySelector(q).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })")
            wide, high = p.js("[innerWidth, innerHeight]")
            assert a[0] >= 0 and a[1] >= 0 and a[2] <= wide and a[3] <= high and a[3] <= b[1], "all of it on the screen, above the buttons"
            assert p.js("document.querySelector('#remote').innerText").endswith(address)
        for device in ("hub phone", "hub phone upright", "small phone"):
            p = look("/a/standby?screen=code", device)
            p.until("typeof first !== 'undefined' && !first")
            p.js("load()")
            assert not p.js("document.querySelector('#remote').hasChildNodes()"), "it never comes by itself"
            p.js("document.querySelector('#pages .page').click()")
            p.until("document.querySelector('#remote svg path') && getComputedStyle(document.querySelector('#remote')).opacity === '1'")
            p.until("Math.abs(new DOMMatrix(getComputedStyle(document.querySelector('#menu')).transform).f) < 1")
            a, b = p.js("['#remote', '#menu'].map(q => { const r = document.querySelector(q).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })")
            wide, high = p.js("[innerWidth, innerHeight]")
            assert a[0] >= 0 and a[1] >= 0 and a[2] <= wide and a[3] <= high and a[3] <= b[1], "all of it on the screen, above the buttons"
            assert p.js("[...document.querySelectorAll('#menu button, #menu a')].filter(e => { const r = e.getBoundingClientRect(); return r.left < 0 || r.right > innerWidth || r.width < 40; }).length") == 0, "every button of the menu"
            assert p.js("document.querySelector('#remote').innerText").endswith(address)
            p.js("document.querySelector('#pages .page').click()")
            p.until("getComputedStyle(document.querySelector('#remote')).visibility === 'hidden'")
            p.js("document.body.classList.add('asleep'); document.querySelector('#black').click()")
            assert p.js("getComputedStyle(document.querySelector('#remote')).visibility") == "hidden", "the tap that wakes the screen only wakes it"
        place.listens = "127.0.0.1"
        p.js("document.querySelector('#pages .page').click()")
        p.until("document.body.classList.contains('awake') && !document.querySelector('#remote').hasChildNodes()")
    finally:
        place.listens = was


def test_the_song_on_the_photo_frame(look, place):
    """Only its name and the buttons, across from the clock. A tap on the name opens the large player."""
    track = {"title": "A song", "artist": "Somebody", "art": "", "source": "music_folder", "play": {"type": "audio", "url": "/nothing.mp3"}}
    for device in ("hub phone", "hub phone upright"):
        p = look("/frame", device)
        try:
            place.music.queue, place.music.index, place.music.playing, place.music.duration = [track, dict(track, title="The next one")], 0, False, 200
            place.music.tell()
            p.until("document.querySelector('#song b')?.textContent === 'A song' && !document.querySelector('#song').hidden")
            seen = p.js("[...document.querySelectorAll('#song .k-art, #song .k-text span')].filter(e => e.offsetParent).length")
            assert seen == 0, "nothing but the name and the buttons"
            apart = p.js("(() => { const a = document.querySelector('#song').getBoundingClientRect(), b = document.querySelector('#here').getBoundingClientRect(); return a.left >= b.right || b.left >= a.right || a.bottom <= b.top || b.bottom <= a.top })()")
            assert apart, "it never covers the clock"
            assert p.js("[...document.querySelectorAll('#song button')].every(b => { const r = b.getBoundingClientRect(); return r.width >= 44 && r.height >= 44 && r.right <= innerWidth && r.bottom <= innerHeight })")
            assert not p.js("document.querySelector('#big').offsetParent"), "closed at first"
            p.js("document.querySelector('#song .k-now').click()")
            p.until("getComputedStyle(document.querySelector('#big')).display === 'grid'")
            assert p.js("document.querySelector('#then').textContent") == "Next: The next one \u00b7 Somebody"
            p.no_sideways()
            p.click("Back to photos")
            p.until("getComputedStyle(document.querySelector('#big')).display === 'none'")
        finally:
            place.music.command("clear", {})
        p.until("document.querySelector('#song').hidden")


def test_the_youtube_player_has_an_address_with_a_name(look, place):
    """YouTube refuses most well-known songs on a page whose address is only a number."""
    place.save_addon("youtube", on=True)
    p = look("/music", "hub phone upright")
    try:
        assert p.js("""import('/addon-files/youtube/youtube-player.js').then(m => ['http://127.0.0.1:8090', 'http://192.168.1.10:8090', 'http://homehub.local:8090', 'http://localhost'].map(a => m.places(new URL(a))[0]))""") == [
            "http://localhost:8090/addon-files/youtube/youtube-frame.html", "https://phoenixdatasolutions.github.io/HomeHub/player.html",
            "http://homehub.local:8090/addon-files/youtube/youtube-frame.html", "http://localhost/addon-files/youtube/youtube-frame.html"]
        # The tests have no internet, so YouTube does not answer. That this comes back shows that the page with the player opened and talks to this one.
        said = p.js("""import('/addon-files/youtube/youtube-player.js').then(m => { const box = document.createElement('div'); document.body.append(box);
            return m.create(box, {video: 'abcdefghijk'}, () => {}).then(() => 'started', e => e.message + ', frames left: ' + box.querySelectorAll('iframe').length) })""")
        assert said == "YouTube cannot be reached, frames left: 0"
        with urllib.request.urlopen(place.url + "/addon-files/youtube/youtube-frame.html") as r:
            assert "frame-ancestors 'self' http://127.0.0.1:*" in r.headers["Content-Security-Policy"]
        with urllib.request.urlopen(place.url + "/music") as r:
            assert r.headers["X-Frame-Options"] == "SAMEORIGIN" and not r.headers["Content-Security-Policy"], "no other page can be put into a frame"
    finally:
        place.save_addon("youtube", on=False)


def test_photos_have_their_sources_on_their_page(look, place):
    p = look("/a/photos", "hub phone upright")
    p.until("document.querySelectorAll('.source').length === 3")
    assert p.js("[...document.querySelectorAll('.source')].map(e => [e.id, !!e.querySelector('[role=switch]')])") == [["photos", False], ["immich", True], ["included", True]], "the page cannot switch itself off"
    p.js("document.querySelector('#immich .name').click()")
    p.click("Switch on")
    try:
        p.until("document.querySelector('#immich .room [name=address]') && document.querySelector('#immich .room details').open")       # it needs an address first, so that is open
        p.until("document.querySelector('#immich .name .bad')")
        p.no_sideways()
    finally:
        place.save_addon("immich", on=False)


@pytest.mark.parametrize("size", ["computer", "hub phone upright"])
def test_the_photo_on_the_home_page_is_not_cut_off(look, size):
    """A little at the edges is fine, half a plane is not."""
    p = look("/", size)
    p.until("document.querySelector('.pane.on img:last-child')?.naturalWidth")
    seen = p.js("""(() => { const pane = document.querySelector('.pane.on'), i = pane.lastElementChild, r = i.getBoundingClientRect(), part = r.width / r.height / (i.naturalWidth / i.naturalHeight);
        return pane.classList.contains('whole') ? getComputedStyle(i).objectFit === 'contain' && pane.firstElementChild.src === i.src ? 1 : 0 : Math.min(part, 1 / part); })()""")
    assert seen >= .8, seen


def test_settings_save_themselves(look, place):
    p = look("/settings", "hub phone upright")
    p.until("document.querySelector('[name=night]')")
    assert p.js("document.querySelector('[name=night_from]').closest('label').hidden") is True
    try:
        p.js("document.querySelector('[name=clock]').click()")
        end = time.time() + 5
        while place.hub_settings()["clock"] and time.time() < end:
            time.sleep(.05)
        assert place.hub_settings()["clock"] is False
        p.js("document.querySelector('[name=night]').click()")
        p.until("!document.querySelector('[name=night_from]').closest('label').hidden")
        p.js("(() => { const s = document.querySelector('[name=seconds]'); s.value = 2; s.dispatchEvent(new Event('change', {bubbles: true})); })()")      # too short, so it is not saved
        p.js("new Promise(r => setTimeout(r, 300))")
        assert place.hub_settings()["seconds"] == 14
    finally:
        place.save_hub_settings({"clock": True, "night": False})


@pytest.mark.parametrize("size", SIZES)
def test_frame_fits(look, size):
    p = look("/frame", size, zone="Asia/Kolkata", start=at(7, 28))     # 12:58, the widest time there is
    p.until("[...document.querySelectorAll('#stage img')].some(i => i.complete && i.naturalWidth > 100)")
    p.until("document.querySelector('#world').children.length === 4")
    p.fits("#time", "#date", "#world")
    p.no_sideways()
    left, below = p.js("(() => { const r = document.querySelector('#foot').getBoundingClientRect(); return [r.left, innerHeight - r.bottom]; })()")
    assert 14 <= left <= 42 and 14 <= below <= 42       # the clock stands at the lower edge, with a margin
    small = p.js("Math.min(...[...document.querySelectorAll('#world *')].filter(e => !e.children.length && e.textContent.trim()).map(e => parseFloat(getComputedStyle(e).fontSize)))")
    assert small >= 12
    p.shot(f"photo frame on the {size}")


def test_world_clock_shows_the_right_times(look):
    p = look("/frame", zone="Asia/Kolkata", start=at(7, 30))
    text = p.until("document.querySelector('#world').children.length === 4 && document.querySelector('#world').innerText").replace("\u202f", " ")
    for time_there in ("1:00 PM", "2:30 AM", "11:30 PM", "7:30 AM"):
        assert time_there in text
    assert "yesterday" in text


def place_wait(what, seconds=8):
    end = time.time() + seconds
    while not what():
        assert time.time() < end, "This did not happen"
        time.sleep(.05)


def looks(p, kind):
    """How the keys of a kind look: their order, names, shapes and colours."""
    return p.until(f"""(r => r && !r.hidden && [...r.querySelectorAll('.k-keys button')].map(b => [b.ariaLabel, b.querySelector('path').getAttribute('d'), getComputedStyle(b).backgroundColor, getComputedStyle(b).borderRadius]))
        (document.querySelector('[data-control={kind}]'))""")


@pytest.mark.parametrize("size", ["small phone", "computer"])
def test_controls_are_the_same_on_the_tile_and_inside(look, place, size):
    """Every control looks and works the same on the home page and behind its tile, and a change in one place shows in the other."""
    music = place.music
    music.queue, music.index, music.playing, music.position, music.duration, music.volume = [{"title": "Song one", "artist": "Somebody", "art": ""}, {"title": "Song two", "artist": "Somebody else", "art": ""}], 0, True, 30, 200, 50
    place.addons["kiosk"].look()
    home, inside = look("/", size), look("/music", size)
    home.until("document.querySelector('[data-control=music]').innerText.includes('Song one')")
    assert looks(home, "music") == looks(inside, "music") and [k[0] for k in looks(home, "music")] == ["Previous song", "Pause", "Next song"]
    home.click("[data-control=music] [data-do=toggle]")
    inside.until("document.querySelector('[data-control=music] [data-do=toggle]').ariaLabel === 'Play'")
    place_wait(lambda: not music.playing)
    inside.click("[data-control=music] [data-do=next]")
    home.until("document.querySelector('[data-control=music]').innerText.includes('Song two')")
    inside.fill("[data-control=music] [data-do=volume]", "25")
    home.until("document.querySelector('[data-control=music] [data-do=volume]').value === '25'")
    home.click("[data-control=music] [data-do=mute]")
    inside.until("document.querySelector('[data-control=music] [data-do=volume]').value === '0' && document.querySelector('[data-control=music] [data-do=mute]').ariaLabel === 'Sound on'")
    inside.click("[data-control=music] [data-do=mute]")
    home.until("document.querySelector('[data-control=music] [data-do=volume]').value === '25'")
    home.shot(f"the controls on the home page on the {size}")

    def done(p, name):
        assert p.js("document.documentElement.scrollWidth <= innerWidth")
        p.shot(f"the {name} page on the {size}")
        p.call("Page.navigate", url="about:blank")     # a browser keeps only six connections to one hub

    done(inside, "music")
    photos = look("/a/photos", size)
    assert looks(home, "photos") == looks(photos, "photos")
    photos.click("[data-control=photos] [data-do=toggle]")
    home.until("document.querySelector('[data-control=photos] [data-do=toggle]').ariaLabel === 'Resume photos'")
    home.click("[data-control=photos] [data-do=toggle]")
    photos.until("document.querySelector('[data-control=photos] [data-do=toggle]').ariaLabel === 'Pause photos'")
    done(photos, "photos")
    phone = look("/a/kiosk", size)
    phone.until("document.querySelector('[data-control=phone] [data-do=light]')?.value")
    home.fill("[data-control=phone] [data-do=light]", "44")
    phone.until("document.querySelector('[data-control=phone] [data-do=light]').value === '44'")
    place_wait(lambda: place.phone.state["screen"]["brightness"] == 44)
    phone.fill("[data-control=phone] [data-do=light]", "70")
    home.until("document.querySelector('[data-control=phone] [data-do=light]').value === '70'")
    done(phone, "phone")
    timers = look("/a/timers", size)
    home.click("[data-control=timers] [data-do=start]")
    timers.until("document.querySelector('[data-control=timers] li b').innerText.startsWith('4:5')")
    timers.click("[data-control=timers] [data-do=cancel]")
    home.until("!document.querySelector('[data-control=timers] li')")
    done(timers, "timers")
    home.js("document.querySelector('[data-control=music] .k-now').click()")
    home.until("location.pathname === '/music'")                    # a tile opens its page
    music.queue, music.index, music.playing, music.position, music.duration = [], 0, False, 0, 0


def held(path, ms):
    """For `start`: answers from this address arrive later, as on a slow device."""
    return """{ const real = window.fetch; window.fetch = async (u, o) => { const r = await real(u, o); if (!String(u).includes(%s)) return r;
        const t = await r.text(); await new Promise(n => setTimeout(n, %d)); return new Response(t, {status: r.status, headers: r.headers}); }; }""" % (json.dumps(path), ms)


def test_an_old_answer_does_not_undo_newer_news(look, place):
    """The page asks for the timers. While the answer is on its way, somebody starts one, or cancels one."""
    timers, shown = place.addons["timers"], "document.querySelector('[data-control=timers] li b')?.innerText.startsWith('4:5')"
    asked = "performance.getEntriesByType('resource').some(e => e.name.includes('timers/state'))"
    p = look("/a/timers", "computer", start=held("timers/state", 700))
    p.until(asked)
    timers.add({"seconds": 300})
    time.sleep(1)
    assert p.js(shown)
    p = look("/a/timers", "computer", start=held("timers/state", 700))
    p.until(asked)
    timers.drop(timers.timers[0]["id"])
    time.sleep(1)
    assert not p.js(shown)


def test_a_song_goes_on_where_it_was_on_the_frame_opened_instead(look, place):
    """The music page of a phone played, and then the photo frame was opened: silence, or the song from its beginning."""
    m = place.music
    player = "data:text/javascript,export const size = {width: 320, height: 200}; export async function create() { window.did = []; const say = n => v => did.push(v === undefined ? n : n + ' ' + v); return {play: say('play'), pause: say('pause'), seek: say('seek'), volume: say('volume'), destroy() {}} }"
    m.queue = [{"id": "1", "title": "Song", "artist": "Somebody", "art": "", "play": {"type": "script", "src": player}}]
    m.go(0)
    page = place.connect("the music page", "Music page", "remote")
    m.command("speaker", {"id": "the music page"})
    m.report({"turn": m.turn, "speaker": "the music page", "position": 41, "duration": 200})
    place.disconnect(page)
    try:
        frame = look("/frame")
        frame.until("window.did?.includes('play')")
        assert m.playing and m.speaker != "the music page" and "seek 41" in frame.js("did")
    finally:
        m.command("clear", {})


@pytest.fixture
def tablets(place, tmp_path, monkeypatch):
    """Two pretend tablets that have joined this hub."""
    from test_link import Tablet, joined
    s, was = place.addons["screens"], place.listens
    monkeypatch.setattr(sys.modules[type(s).__module__], "lan_address", lambda: "192.168.1.10")
    place.listens = "0.0.0.0"
    two = [Tablet(tmp_path, "Kitchen tablet"), Tablet(tmp_path, "Phone next to the bed")]
    two[1].now.update(battery=34, charging=False, page="standby", light=10)
    for t in two:
        t.id = joined(place, t)
    yield two
    for t in two:
        t.screen.stop()
    for x in list(s.known()):
        send(place, "/api/addons/screens/remove", json.dumps({"id": x["id"]}).encode())
    place.listens = was


@pytest.mark.parametrize("size", ["small phone", "computer"])
def test_the_page_with_all_screens(look, place, tablets, size):
    p, first = look("/a/screens", size), "[data-screen='" + tablets[0].id + "'] "
    p.until("document.querySelectorAll('#list .card').length === 2 && document.querySelector(\"" + first + "[data-do=light]\")?.value === '50'")
    p.no_sideways()
    p.shot(f"screens {size}")
    assert "Battery 80%, charging" in p.text(first) and "Battery 34%" in p.text(f"[data-screen='{tablets[1].id}']")
    p.click(first + "[data-page=home]")
    place_wait(lambda: {"page": "home"} in tablets[0].done)
    p.until("document.querySelector(\"" + first + "[data-page=home]\").getAttribute('aria-pressed') === 'true'")
    p.js("(i => { i.value = 85; i.dispatchEvent(new Event('change')); })(document.querySelector(\"" + first + "[data-do=volume]\"))")
    place_wait(lambda: tablets[0].now["volume"] == 85)
    assert tablets[1].now["volume"] == 30, "only this one"
    p.click("#alloff")
    place_wait(lambda: not tablets[0].now["on"] and not tablets[1].now["on"])
    tablets[1].screen.stop()
    tablets[1].screen.thread.join(10)       # its last question still waited for an answer
    place.addons["screens"].live[tablets[1].id]["seen"] -= 60
    p.click("#allon")
    p.until("[...document.querySelectorAll('body *')].some(e => !e.children.length && e.textContent.includes('Phone next to the bed does not answer'))")
    p.until("document.querySelector(\"[data-screen='" + tablets[1].id + "'] .who\").innerText.includes('Not connected')")
    p.js("window.confirm = () => true")
    p.js("document.querySelector(\"[data-screen='" + tablets[1].id + "'] details\").open = true")
    p.click("[data-screen='" + tablets[1].id + "'] details button:nth-of-type(2)")
    p.until("document.querySelectorAll('#list .card').length === 1")


@pytest.mark.parametrize("size", ["small phone", "computer"])
def test_a_camera_that_is_off_says_how_to_switch_it_on(look, place, tablets, size):
    """Somebody looked for the camera and did not find it: the button was only there after it had been allowed at the device."""
    t, first = tablets[0], "[data-screen='" + tablets[0].id + "'] "
    p = look("/a/screens", size)
    p.until("document.querySelectorAll('#list .card').length === 2")
    button = "[...document.querySelectorAll(\"" + first + "button\")].find(b => b.innerText === 'Camera')"
    off = "document.querySelector(\"" + first + ".eye:not(:has(canvas))\")"
    assert p.js(f"{button}.hidden && document.querySelector(\"{first}.moves\").hidden"), "a device without a camera"
    t.now.update(cameras=["front", "back"], eyes=[], moves=False, version="1.2.0-test", torch=False)
    t.screen.news()
    p.until(f"!{button}.hidden && !document.querySelector(\"{first}.moves\").hidden")
    assert p.js(off + ".hidden") and "Off. Only somebody at the device" in p.text(first + ".moves")
    p.js(button + ".click()")
    p.until(f"!{off}.hidden")
    said = p.js(off + ".innerText")
    assert "Kitchen tablet" in said and "tap \u201cThis device\u201d at the top" in said
    time.sleep(.2)
    assert not any("camera" in d for d in t.done), "it asks the device for nothing"
    p.no_sideways()
    p.shot(f"camera is off {size}")
    p.js(f"[...{off}.querySelectorAll('button')].find(b => b.innerText === 'Show the switch there').click()")
    place_wait(lambda: {"setup": True} in t.done)
    t.now["moves"] = True
    t.screen.news()
    p.until("document.querySelector(\"" + first + ".moves\").innerText.includes('On.')")
    assert not p.js(off + ".hidden") and not any("camera" in d for d in t.done)
    t.now["eyes"] = ["front", "back"]           # now it is allowed there
    t.screen.news()
    place_wait(lambda: {"camera": "back"} in t.done)
    p.until(f"{off}.hidden && !document.querySelector(\"{first}canvas\").closest('.eye').hidden")
    p.js("[...document.querySelectorAll(\"" + first + "button\")].find(b => b.innerText === 'Close the camera').click()")


@pytest.mark.parametrize("size", ["small phone", "computer"])
def test_the_times_of_a_screen_on_the_page(look, place, tablets, size):
    p, s, first = look("/a/screens", size), place.addons["screens"], "[data-screen='" + tablets[0].id + "'] "
    p.until("document.querySelectorAll('#list .card').length === 2")
    hours, tick = "document.querySelector(\"" + first + ".hours\")", first + "label.tick:has(+ .hours)"
    assert p.js(hours + ".hidden")
    p.click(tick)
    p.until("!" + hours + ".hidden")
    assert s.one(tablets[0].id)["dark"] == ["23:00", "07:00"] and not s.one(tablets[1].id).get("dark")
    p.js(f"(i => {{ i.focus(); i.value = '22:15'; i.dispatchEvent(new Event('input')); }})({hours}.querySelector('[name=from]'))")
    place_wait(lambda: s.one(tablets[0].id)["dark"] == ["22:15", "07:00"])
    p.no_sideways()
    p.shot(f"times of a screen {size}")
    p.js("document.activeElement.blur()")
    p.click(tick)
    p.until(hours + ".hidden")
    assert s.one(tablets[0].id)["dark"] is None


@pytest.mark.parametrize("size", ["small phone", "computer"])
def test_the_camera_on_the_page_of_the_screens(look, place, tablets, size):
    """A picture that lies on its side is turned right, it is live, and closing or hiding the page ends it."""
    import io
    from PIL import Image
    t, s, first = tablets[0], place.addons["screens"], "[data-screen='" + tablets[0].id + "'] "
    out = io.BytesIO()
    room = Image.new("RGB", (640, 480), "#3060c0")
    room.paste("#f0c040", (0, 0, 120, 480))         # the left edge, which is at the top when it is turned 90 degrees to the right
    room.save(out, "JPEG")
    p = look("/a/screens", size)
    p.until("document.querySelectorAll('#list .card').length === 2")
    button = "[...document.querySelectorAll(\"" + first + "button\")].find(b => b.innerText === 'Camera')"
    assert p.js(button + ".hidden") is True, "not switched on at the device"
    t.now.update(eyes=["front", "back"], torch=False)
    t.screen.news()
    p.until("!" + button + ".hidden")
    p.js(button + ".click()")
    place_wait(lambda: {"camera": "back"} in t.done)
    assert t.screen.picture(out.getvalue(), "back", 90) is True
    p.until("document.querySelector(\"" + first + "canvas\").width === 480 && document.querySelector(\"" + first + "canvas\").height === 640")
    top, middle = p.js("(c => [[240, 40], [240, 400]].map(([x, y]) => [...c.getContext('2d').getImageData(x, y, 1, 1).data].slice(0, 3)))(document.querySelector(\"" + first + "canvas\"))")
    assert top[0] > 200 and top[2] < 110 and middle[2] > 150 and middle[0] < 90, (top, middle)
    p.no_sideways()
    p.shot(f"camera {size}")
    n = s.live[t.id]["eye"]["n"]
    assert t.screen.picture(out.getvalue(), "back", 0) is True and s.live[t.id]["eye"]["n"] == n + 1
    p.until("document.querySelector(\"" + first + "canvas\").width === 640")
    p.click(first + "[data-side=front]")
    place_wait(lambda: {"camera": "front"} in t.done)
    p.click(first + "[data-do=torch]")
    place_wait(lambda: {"torch": True} in t.done)
    p.js("[...document.querySelectorAll(\"" + first + "button\")].find(b => b.innerText === 'Close the camera').click()")
    place_wait(lambda: "eye" not in s.live[t.id])
    assert t.screen.picture(out.getvalue(), "front", 0) is False
    p.js(button + ".click()")
    place_wait(lambda: "eye" in s.live[t.id])
    t.now["eyes"] = []
    t.screen.news()
    p.until("document.querySelector(\"" + first + ".eye\").hidden")


@pytest.mark.parametrize("size", ["small phone", "computer"])
def test_the_page_says_that_another_app_is_in_front(look, place, tablets, size):
    """The slider moved and the phone did not change: another app was in front, and nothing said so."""
    t, first = tablets[0], "[data-screen='" + tablets[0].id + "'] "
    p = look("/a/screens", size)
    p.until("document.querySelectorAll('#list .card').length === 2")
    note = "[...document.querySelectorAll(\"" + first + "p\")].find(e => e.textContent.includes('shows another app'))"
    assert p.js(note + ".hidden"), "an older app says nothing about it"
    t.now.update(front=False, version="1.2.0-test")
    t.screen.news()
    p.until(f"!{note}.hidden")
    assert "Kitchen tablet" in p.js(note + ".innerText") and "Open Home Hub Test there" in p.js(note + ".innerText")
    p.no_sideways()
    p.shot(f"another app is in front {size}")
    t.now.update(front=True)
    t.screen.news()
    p.until(note + ".hidden")


@pytest.mark.parametrize("size", ["small phone", "computer"])
def test_the_page_says_why_there_is_no_picture(look, place, tablets, size):
    """It stayed at "Starting the camera" for ever, and nobody knew why."""
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 48), "#3060c0").save(out, "JPEG")
    t, first = tablets[0], "[data-screen='" + tablets[0].id + "'] "
    t.now.update(cameras=["front", "back"], eyes=["front", "back"], torch=False)
    t.screen.news()
    p = look("/a/screens", size)
    button = "[...document.querySelectorAll(\"" + first + "button\")].find(b => b.innerText === 'Camera')"
    p.until(f"{button} && !{button}.hidden")
    says = "document.querySelector(\"" + first + ".eye [role=status]\").textContent"
    shown = "document.querySelector(\"" + first + "canvas\").classList.contains('shown')"
    p.js(button + ".click()")
    p.until(says + ".startsWith('Starting')")
    p.until(says + ".includes('No picture comes from \u201cKitchen tablet\u201d')")        # an older app cannot say more
    for word, text in (("closed", "Home Hub is not on the screen of"), ("busy", "Another app uses the camera"), ("failed", "does not start")):
        t.now["stuck"] = word
        t.screen.news()
        p.until(f"{says}.includes('{text}')")
        assert not p.js(shown)
    p.no_sideways()
    p.shot(f"camera is stuck {size}")
    t.now["stuck"] = ""
    t.screen.news()
    place_wait(lambda: t.screen.ok and t.screen.line)
    place_wait(lambda: t.screen.picture(out.getvalue(), "back", 0) is True)
    p.until(f"{says}.startsWith('Live') && {shown}")
    p.until(f"!{says}.startsWith('Live') && !{shown}")          # an old picture must not look live
    t.screen.leave()
    p.until("document.querySelector(\"" + first + ".who\").innerText.includes('is its own hub again')")
    assert p.js("document.querySelector(\"" + first + ".eye\").closest('div[style]').hidden") and "Add a screen" in p.text(first + ".who")
    p.shot(f"a screen left {size}")


@pytest.mark.parametrize("size", ["small phone", "computer"])
def test_add_a_screen_with_the_code_on_the_page(look, place, tablets, size, tmp_path):
    from homehub import link
    from test_link import Tablet
    p, s = look("/a/screens", size), place.addons["screens"]
    p.click("#new")
    p.until("document.querySelector('#code svg path')")
    assert p.js("(r => r.width >= 180 && Math.abs(r.width - r.height) < 1)(document.querySelector('#code svg').getBoundingClientRect())")
    p.no_sideways()
    p.shot(f"add a screen {size}")
    third = Tablet(tmp_path, "New one")
    third.screen.read(link.write_code(place.url, "Home", s.code["secret"]))
    third.screen.join("New one")
    try:
        p.until("document.querySelectorAll('#list .card').length === 3 && !document.querySelector('#code svg')")
        p.until("[...document.querySelectorAll('body *')].some(e => !e.children.length && e.textContent === 'New one has joined')")
        p.click("#new")
        p.until("document.querySelector('#code svg path')")
        p.click("#stop")
        place_wait(lambda: s.code is None)
    finally:
        third.screen.stop()


# Like the player of YouTube: it takes a while, and says nothing any more once its place on the page is gone.
SLOW_PLAYER = """data:text/javascript,export const size = {width: 320, height: 200}; window.did = []; export function create(box, play) { return new Promise(ok => setTimeout(() => { if (!box.isConnected) return;
    const say = n => v => { if (n !== 'volume') did.push(play.name + ' ' + n); }; ok({play: say('play'), pause: say('pause'), seek: say('seek'), volume: say('volume'), destroy: say('gone')}); }, 700)); }"""


def slow_songs(m):
    m.queue = [{"id": n, "title": n, "artist": "Somebody", "art": "", "play": {"type": "script", "src": SLOW_PLAYER, "name": n}} for n in ("One", "Two", "Three")]


@pytest.mark.parametrize("path", ["/frame", "/music"])
def test_next_while_a_song_still_loads(look, place, path):
    """After that no song started any more on this page, whatever anybody pressed."""
    m, p = place.music, look(path)
    p.until("document.readyState === 'complete'")
    slow_songs(m)
    m.go(0)
    try:
        m.command("speaker", {"id": place.screens()[-1]["id"]})
        p.until("!!window.did")
        time.sleep(.2)
        m.command("next", {})
        p.until("did.includes('Two play')", 4)
        assert "One play" not in p.js("did")
        m.command("next", {})
        time.sleep(.2)
        m.command("pause", {})
        p.until("did.at(-1) === 'Three pause'", 4)
        assert not p.js("did.includes('Three play')"), "a pause while it loads"
        m.command("resume", {})
        p.until("did.at(-1) === 'Three play'", 4)
    finally:
        m.command("clear", {})


def test_a_song_that_does_not_start_is_not_hidden(look, place):
    """The video is behind the photos, so nobody could see that YouTube waits for a tap or shows an advert."""
    m, p, front = place.music, look("/frame"), "getComputedStyle(document.querySelector('#box')).zIndex === '3' && !document.querySelector('#tap').hidden"
    p.until("document.readyState === 'complete'")
    p.js("import('/web/player.js').then(x => { x.Speaker.patience = 400; })")
    slow_songs(m)
    m.go(0)
    try:
        m.command("speaker", {"id": place.screens()[-1]["id"]})
        p.until(front)
        assert p.js("document.querySelector('#tap').textContent") == "Tap to start this song"
        assert m.error == "Photo frame has not started this song yet" and m.playing and m.index == 0
        p.js("did.length = 0")
        p.click("#tap")
        p.until("did.includes('One play')")
        p.js("import('/web/player.js').then(x => { x.Speaker.patience = 60000; })")
        m.command("next", {})                   # the next song gets its own time
        p.until(f"!({front})")
        assert m.error == ""
    finally:
        m.command("clear", {})


def test_a_pause_holds_when_youtube_begins_late(look, place):
    """The page with the player, with a pretend YouTube in it. The video only begins after the pause."""
    place.save_addon("youtube", on=True)
    p = look("/music", "hub phone upright")
    try:
        got = p.js("""new Promise(done => {
            const f = document.createElement('iframe'), said = [], did = [], send = m => f.contentWindow.postMessage({homehub: m}, '*'); let on;
            addEventListener('message', e => { if (e.source !== f.contentWindow) return; const m = e.data.homehub; if (m.tell && 'playing' in m.tell) said.push(m.tell.playing); if (m.up) begin(); });
            const wait = ms => new Promise(r => setTimeout(r, ms));
            async function begin() {
              const w = f.contentWindow; w.YT = {PlayerState: {ENDED: 0, PLAYING: 1, PAUSED: 2}, Player: class { constructor(spot, o) { on = o.events; } playVideo() { did.push('play'); } pauseVideo() { did.push('pause'); } }};
              send({load: {video: 'abcdefghijk'}}); await wait(100); w.onYouTubeIframeAPIReady();
              send({do: 'pause'}); await wait(50); on.onStateChange({data: 1}); on.onStateChange({data: 2}); await wait(50);
              const first = [[...did], [...said]]; did.length = said.length = 0;
              on.onStateChange({data: 1}); await wait(50); send({do: 'play'}); await wait(50); on.onStateChange({data: 1}); await wait(50); done([first, [did, said]]); }
            f.src = '/addon-files/youtube/youtube-frame.html'; document.body.append(f); })""")
        assert got[0] == [["pause", "pause"], [False]], "it began after the pause: paused again, and nobody is told that it plays"
        assert got[1] == [["play"], [True, True]], "somebody starts it in the video itself, or with Play"
    finally:
        place.save_addon("youtube", on=False)


def test_youtube_says_nothing(look, place):
    """Without a limit the page would wait for this one song for ever."""
    place.save_addon("youtube", on=True)
    p = look("/music", "hub phone upright")
    try:
        # A pretend page with the player: it opens, and then no word comes from YouTube.
        said = p.js("""import('/addon-files/youtube/youtube-player.js').then(m => {
            m.patience.answer = 300; const box = document.createElement('div'), real = document.createElement.bind(document); document.body.append(box);
            document.createElement = t => { const e = real(t); if (t === 'iframe') Object.defineProperty(e, 'src', {get: () => location.origin,
              set: () => setTimeout(() => dispatchEvent(new MessageEvent('message', {source: e.contentWindow, origin: location.origin, data: {homehub: {up: true}}})), 50)}); return e; };
            return m.create(box, {video: 'abcdefghijk'}, () => {}).then(() => 'started', e => e.message + ', frames left: ' + box.querySelectorAll('iframe').length).finally(() => { document.createElement = real; }) })""")
        assert said == "YouTube does not answer, frames left: 0"
    finally:
        place.save_addon("youtube", on=False)


def test_a_missing_player_page_costs_no_time(look, place):
    """The page on the website cannot always be reached. Each song waited six seconds for it."""
    place.save_addon("youtube", on=True)
    p = look("/music", "hub phone upright")
    try:
        said, took = p.js("""import('/addon-files/youtube/youtube-player.js').then(m => {
            m.patience.answer = 300; let n = 0, second; const from = performance.now(), box = document.createElement('div'), real = document.createElement.bind(document); document.body.append(box);
            document.createElement = t => { const e = real(t); if (t === 'iframe') Object.defineProperty(e, 'src', {get: () => location.origin,
              set: () => { if (!n++) e.srcdoc = 'There is nothing here'; else { second = performance.now() - from; setTimeout(() => dispatchEvent(new MessageEvent('message', {source: e.contentWindow, origin: location.origin, data: {homehub: {up: true}}})), 20); } }}); return e; };
            return m.create(box, {video: 'abcdefghijk'}, () => {}).then(() => 'started', e => e.message).finally(() => { document.createElement = real; }).then(x => [x, second]) })""")
        assert said == "YouTube does not answer" and 600 < took < 3000, (said, took)
    finally:
        place.save_addon("youtube", on=False)


def test_the_strip_of_photos_goes_back(look, place):
    """On a wide screen the photos run by. "Previous photo" did nothing there."""
    was, move, first = place.hub_settings()["look"], "document.querySelector('.scene.film .track').getAnimations()[0]", "document.querySelector('.scene.film .track').firstElementChild"
    back = lambda: send(place, "/api/frame/step", b'{"by": -1}')
    send(place, "/api/settings", json.dumps({"look": "film"}).encode())
    try:
        p = look("/frame", "computer")
        p.until("document.querySelector('.scene.film .track')?.getAnimations()[0]?.playState === 'running'")
        for name in "ab":                       # two photos run out of the picture
            p.js(f"{first}.mark = '{name}'; {move}.finish()")
            p.until(f"!{first}.mark && {move}.playState === 'running'")
        p.js(f"{first}.mark = 'c'")
        for name in "baa":                      # both come back, and before the first one there is nothing
            back()
            p.until(f"{first}.mark === '{name}' && {move}.playState === 'running' && {move}.effect.getTiming().duration !== 700", 5)
        assert p.js("[...document.querySelector('.scene.film .track').children].slice(0, 3).map(e => e.mark)") == ["a", "b", "c"], "in the same order as before"
        send(place, "/api/screens", b'{"paused": true}')
        p.until(f"{move}.playState === 'paused'")
        p.js(f"{move}.currentTime = 2000")
        back()
        p.until(f"{move}.playState === 'paused' && {move}.currentTime < 100", 5)
    finally:
        send(place, "/api/screens", b'{"paused": false}')
        send(place, "/api/settings", json.dumps({"look": was}).encode())


@pytest.mark.parametrize("path, part, shown", [("/frame", "controls.js", "#time"), ("/frame", "hub.js", "#time"), ("/a/standby", "controls.js", "#pages")])
def test_a_screen_on_the_wall_whose_page_came_only_half(browser, place, path, part, shown):
    """The Wi-Fi was away for a moment while the page loaded. Without a person it stayed broken."""
    p = browser.page("hub phone")
    try:
        p.call("Network.enable")
        p.call("Network.setBlockedURLs", urls=["*/web/" + part])
        p.go(place.url + path)
        p.js("window.half = true")
        p.call("Network.setBlockedURLs", urls=[])
        p.until("!window.half && window.Controls && document.querySelector('" + shown + "')?.innerText.trim()", 8)
    finally:
        p.close()


@pytest.mark.parametrize("size", [(412, 915, True), (915, 412, True), (800, 1280, True), (360, 640, True)])
@pytest.mark.parametrize("path", ["/frame?name=Phone&light=phone", "/a/standby?screen=phone", "/"])
def test_the_button_of_the_app_covers_nothing(look, path, size):
    """After a touch the Android app shows "This device" at the top on the right, 8 and 16 from the edges and 44 high. Nothing to press may be under it."""
    p = look(path, size)
    p.until("document.readyState === 'complete' && document.body.innerText.trim()")
    p.js("(e => { for (const t of ['pointerdown', 'pointerup', 'click']) e.dispatchEvent(new PointerEvent(t, {bubbles: true, clientX: innerWidth / 2, clientY: innerHeight / 2})); })(document.elementFromPoint(innerWidth / 2, innerHeight / 2))")
    time.sleep(.6)
    under = p.js("(() => { const s = new Set(); for (let x = innerWidth - 150; x <= innerWidth - 16; x += 8) for (let y = 8; y <= 52; y += 6) { const e = document.elementFromPoint(x, y)?.closest('button, a, input, select, [role=button]'); if (e) s.add(e.outerHTML.slice(0, 90)); } return [...s]; })()")
    assert not under, under


def test_an_alarm_rings_on_while_the_frame_still_loads(look, place):
    """The answer with the photos was made before the alarm began, and says that nothing rings."""
    timers = place.addons["timers"]
    p = look("/frame", start=held("/api/frame", 900))
    p.until("performance.getEntriesByType('resource').some(e => e.name.endsWith('/api/frame'))")
    timers.ring("Wake up", time.time())
    try:
        p.until("!document.querySelector('#notice').hidden")
        p.until("document.querySelector('#addr').textContent")           # now the late answer is there
        time.sleep(.3)
        assert p.js("!document.querySelector('#notice').hidden && document.querySelector('#nt').textContent") == "Wake up"
    finally:
        timers.ring(None)
    p.until("document.querySelector('#notice').hidden")


@pytest.mark.parametrize("size", ["computer", "small phone"])
@pytest.mark.parametrize("path, late", [("/", "the news"), ("/", "api/music"), ("/", "kiosk/status"), ("/", "timers/state"), ("/a/photos", "photos/mine"), ("/a/timers", "music/lists")])
def test_no_button_moves_away_while_the_page_loads(look, place, monkeypatch, path, late, size):
    """A finger would miss it, or hit something else."""
    place.addons["kiosk"].look()
    if late == "the news":                  # the line is open, and its first event, the music, takes a while
        real = place.connect

        def connect(*a):
            q = real(*a)
            get, wait = q.get, [.5]
            q.get = lambda **k: time.sleep(wait.pop() if wait else 0) or get(**k)
            return q
        monkeypatch.setattr(place, "connect", connect)
    p = look(path, size, start=held(late, 400))
    seen = """Object.fromEntries([...document.querySelectorAll('[data-do]')].filter(e => e.getClientRects().length)
        .map(e => [e.closest('[data-control]').dataset.control + ' ' + e.dataset.do + ' ' + e.textContent, Math.round(e.getBoundingClientRect().top + scrollY)]))"""
    first, end = {}, time.time() + 1.4
    while time.time() < end:
        for name, y in p.js(seen).items():
            first.setdefault(name, y)
        time.sleep(.02)
    last = p.js(seen)
    assert last and {name: last[name] - y for name, y in first.items() if name in last and abs(last[name] - y) > 1} == {}


def test_a_click_of_the_tests_hits_what_it_means(look):
    """Something lies over the button at first. The click waits for the button and never lands on the other thing."""
    p = look("/a/links", "computer")
    p.js("""window.hits = []; const cover = document.createElement('div'); cover.style.cssText = 'position:fixed;inset:0;z-index:99'; cover.onclick = () => hits.push('cover'); document.body.append(cover);
        const b = document.createElement('button'); b.textContent = 'Below'; b.onclick = () => hits.push('button'); document.querySelector('main').append(b); setTimeout(() => cover.remove(), 500)""")
    p.click("Below")
    p.until("hits.length")
    assert p.js("hits") == ["button"]


def test_home_controls_reach_the_phone_and_the_frames(look, place):
    home, frame = look("/", "small phone"), look("/frame")
    home.click("[data-control=photos] [aria-label='Pause photos']")
    home.until("document.querySelector('[data-control=photos] [data-do=toggle]').ariaLabel === 'Resume photos'")
    place_wait(lambda: place.lights.state()["paused"])
    home.click("[data-control=photos] [aria-label='Resume photos']")
    place_wait(lambda: not place.lights.state()["paused"])
    home.fill("[data-control=photos] [data-do=light]", "35")
    home.until("fetch('/api/home').then(r => r.json()).then(d => d.screens.brightness === 35)")
    home.fill("[data-control=photos] [data-do=light]", "100")
    home.until("fetch('/api/home').then(r => r.json()).then(d => d.screens.brightness === 100)")
    frame.until("document.querySelector('#time').innerText")


def test_a_tile_leads_to_one_page_wherever_it_is_tapped(look):
    """The word "Photos" opened the photo frame, and the rest of the tile the page where photos are added."""
    home = look("/", "small phone")
    home.until("document.querySelector('[data-control=photos] .k-head')?.getAttribute('href') === '/a/photos'")
    home.js("document.querySelector('[data-control=photos] .k-head').click()")
    home.until("location.pathname === '/a/photos'")
    home = look("/", "small phone")
    home.until("document.querySelector('[data-control=photos] .k-text b').innerText")
    home.js("document.querySelector('[data-control=photos] .k-text').click()")
    home.until("location.pathname === '/a/photos'")


SLOW = """(() => { const real = window.real ||= window.fetch; let first = true; window.sent = [];
  window.fetch = async (path, o) => {
    if (!o || o.method !== 'POST') return real(path, o);
    if (first) { first = false; await new Promise(r => setTimeout(r, WAIT)); }
    sent.push(path.split('?')[0].split('/').pop() + (typeof o.body === 'string' ? o.body : '')); return real(path, o); }; })()"""


def test_quick_taps_keep_their_order(look, place):
    """The first command is slow here. The second one must not overtake it, or the music is off while the button says that it plays."""
    music = place.music
    music.queue, music.index, music.playing, music.position, music.duration, music.volume = [{"title": "Song one", "artist": "Somebody", "art": ""}], 0, True, 30, 180, 20
    page = look("/music")
    page.until("document.querySelector('[data-control=music] [data-do=toggle]').ariaLabel === 'Pause'")
    page.js(SLOW.replace("WAIT", "600"))
    page.js("(() => { const b = document.querySelector('[data-control=music] [data-do=toggle]'); b.click(); b.click(); })()")
    page.until("sent.length === 2")
    assert page.js("sent") == ["pause{}", "resume{}"]
    place_wait(lambda: music.playing)
    page.until("document.querySelector('[data-control=music] [data-do=toggle]').ariaLabel === 'Pause'")
    page = look("/music")                       # a new page: while the answer to "resume" is on its way, only the last place of a slider goes out
    page.until("document.querySelector('[data-control=music] [data-do=toggle]').ariaLabel === 'Pause'")
    page.js(SLOW.replace("WAIT", "600"))        # of a slider the first and the last place go out, not all between them
    page.js("(() => { const i = document.querySelector('[data-control=music] [data-do=volume]'); for (const v of [30, 40, 50, 60]) { i.value = v; i.dispatchEvent(new Event('change')); } })()")
    page.until("sent.length === 2")
    assert page.js("sent") == ['volume{"volume":30}', 'volume{"volume":60}']
    place_wait(lambda: music.volume == 60)
    page.js(SLOW.replace("WAIT", "60000"))      # no answer at all: the next command still goes out
    page.js("(() => { const b = document.querySelector('[data-control=music] [data-do=toggle]'); b.click(); b.click(); })()")
    page.until("sent.length === 1", 8)
    assert page.js("sent") == ["resume{}"]
    place_wait(lambda: music.playing)
    music.queue, music.playing = [], False      # the next tests find a quiet hub


@pytest.mark.parametrize("path, name, kind", [("/a/photos", "a.jpg", "image/jpeg"), ("/a/music_folder", "a.mp3", "audio/mpeg")])
def test_a_page_says_that_it_still_sends_files(look, path, name, kind):
    """The Android app goes back to the photo frame after five minutes, but not while files are on their way."""
    page = look(path)
    page.until("!!document.querySelector('#files').onchange")       # the page listens
    page.js(SLOW.replace("WAIT", "500").replace("return real(path, o); };", "return new Response('{}', {headers: {'Content-Type': 'application/json'}}); };"))
    page.js(f"(() => {{ const d = new DataTransfer(), i = document.querySelector('#files'); d.items.add(new File(['x'], '{name}', {{type: '{kind}'}})); i.files = d.files; i.dispatchEvent(new Event('change')); }})()")
    assert page.js("window.busy") is True
    page.until("window.busy === false")


def test_photo_frame_plays_videos_and_live_photos(look, place, tmp_path):
    here = os.path.dirname(os.path.abspath(__file__))
    for name, source in (("a.mp4", "clip.mp4"), ("b.jpg", None), ("b.mov", "live.mov")):
        if source:
            shutil.copy(os.path.join(here, source), tmp_path / name)
        else:
            (tmp_path / name).write_bytes(scene(900, 1600, 1))
    photos, before = place.addons["photos"], place.hub_settings()["look"]
    place.save_addon("photos", settings={"folder": str(tmp_path)})
    place.save_hub_settings({"look": "wall"})
    try:
        photos.scan()
        live = next(p["id"] for p in place.photos() if p.get("live"))
        frame = look("/frame", "photo frame")
        for name, sort in (("a video on the photo frame", ".clip video"), ("a Live Photo that moves on the photo frame", ".wall .tile video.on")):
            frame.js("""(async () => { for (let i = 0; i < 40; i++) {
                const now = document.querySelector('#stage').lastElementChild;
                if (now && (%s)) return;
                document.querySelector('#on').click(); await new Promise(r => setTimeout(r, 700)); } })()""" % ("now.matches('.clip')" if "clip" in sort else "now.matches('.wall') && !!now.querySelector('[data-id=\"" + live + "\"]')"))
            frame.until(f"document.querySelector('{sort}') && document.querySelector('{sort}').currentTime > .2")
            assert frame.js(f"document.querySelector('{sort}').muted")
            frame.shot(name)
    finally:
        place.save_hub_settings({"look": before})
        place.save_addon("photos", settings={"folder": ""})
        photos.scan()


def test_photo_frame_shows_this_day_in_earlier_years(look, place, tmp_path):
    exif, today = Image.Exif(), time.localtime()
    year = today.tm_year - 3 if (today.tm_mon, today.tm_mday) != (2, 29) else today.tm_year - 4
    exif[306] = f"{year}:{today.tm_mon:02}:{today.tm_mday:02} 12:00:00"
    Image.open(io.BytesIO(scene(1500, 1000, 2))).save(tmp_path / "old.jpg", exif=exif)
    photos = place.addons["photos"]
    place.save_addon("photos", settings={"folder": str(tmp_path)})
    place.save_hub_settings({"look": "wall"})
    try:
        photos.scan()
        frame = look("/frame", "photo frame")
        frame.until("document.querySelector('.scene.on')")
        frame.js("""(async () => { for (let i = 0; i < 40 && !document.querySelector('#stage').lastElementChild.innerText.includes('ago today'); i++) {
            document.querySelector('#on').click(); await new Promise(r => setTimeout(r, 400)); } })()""")
        frame.until("document.querySelector('#stage').lastElementChild.innerText.includes('%s years ago today')" % (today.tm_year - year))
        frame.js("new Promise(r => setTimeout(r, 2000))")
        frame.shot("this day in an earlier year on the photo frame")
    finally:
        place.save_hub_settings({"look": "mix"})
        place.save_addon("photos", settings={"folder": ""})
        photos.scan()


SEEN = """(() => { document.getAnimations().forEach(a => { try { a.finish(); } catch {} });
  return [...[...document.querySelectorAll('.scene.on')].pop().querySelectorAll('.tile')].map(t => {
    const m = [...t.querySelectorAll('img')].pop(), r = m.getBoundingClientRect(), T = t.getBoundingClientRect(), ar = m.naturalWidth / m.naturalHeight;
    const w = Math.max(r.width, r.height * ar), h = w / ar;       // the picture covers its box
    return (Math.min(r.right, T.right, innerWidth) - Math.max(r.left, T.left, 0)) * (Math.min(r.bottom, T.bottom, innerHeight) - Math.max(r.top, T.top, 0)) / (w * h); }); })()"""


@pytest.mark.parametrize("size", ["hub phone", "hub phone upright", "tablet"])
@pytest.mark.parametrize("style", ["wall", "cinema", "gallery"])
def test_photos_are_not_cut_off(look, place, style, size):
    frame = look("/frame?look=" + style, size)
    for _ in range(4):
        frame.until("document.querySelector('.scene.on .tile img')")
        seen = frame.js(SEEN)
        assert seen and min(seen) > .94, "a part of a photo is missing"
        frame.js("window.old = [...document.querySelectorAll('.scene.on')].pop(); 1")
        send(place, "/api/frame/step", {"by": 1})
        frame.until("[...document.querySelectorAll('.scene.on')].pop() !== old")
    if style == "wall" and size == "hub phone upright":
        place.save_hub_settings({"whole": False})
        try:
            frame.until("!document.querySelector('.scene.on:last-child .back, .scene.on:last-child.whole') && document.querySelector('.scene.on:last-child .tile img')")      # who likes a full screen better still gets it
            assert frame.js("[...document.querySelectorAll('.scene.on:last-child .tile')].reduce((s, t) => s + t.offsetWidth * t.offsetHeight, 0) / innerWidth / innerHeight") > .98
        finally:
            place.save_hub_settings({"whole": True})


def test_night_button_dims_the_frame(look, place):
    home, frame = look("/", "small phone"), look("/frame")
    frame.until("document.querySelector('#time').innerText")
    night = "[data-control=photos] [data-do=night]"
    home.until(f"document.querySelector('{night}').getAttribute('aria-pressed') === 'false'")
    home.click(night)
    home.until(f"document.querySelector('{night}').getAttribute('aria-pressed') === 'true'")
    place_wait(lambda: place.lights.state()["night"])
    frame.until("+getComputedStyle(document.querySelector('#night')).opacity > .3", 8)
    home.click(night)
    home.until(f"document.querySelector('{night}').getAttribute('aria-pressed') === 'false'")
    frame.until("+getComputedStyle(document.querySelector('#night')).opacity < .05", 8)


def test_calendar_page_and_frame(look, place):
    from datetime import date
    from homehub import agenda
    a = place.addons["calendar"].agenda
    p = look("/a/calendar", "small phone")
    p.fill("#add input[name=title]", "Dinner with family")
    p.click("Add")
    p.until("document.querySelector('#list').innerText.includes('Dinner with family')")
    a.data["country"] = "indian"
    a.feeds["holidays-indian"] = agenda.read(f"BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;VALUE=DATE:{date.today():%Y%m%d}\nSUMMARY:Diwali\nDESCRIPTION:Public holiday\nEND:VEVENT\nEND:VCALENDAR")
    frame, wide = look("/frame"), look("/a/calendar", "computer")
    frame.until("document.querySelector('#special').innerText === 'Diwali'")
    frame.fits("#time", "#date", "#special", "#world")
    wide.until("document.querySelector('#list').innerText.includes('Diwali')")
    wide.shot("calendar on the computer")
    frame.shot("a festival on the hub phone")
    p.click("Remove Dinner with family")
    p.until("!document.querySelector('#list').innerText.includes('Dinner')")
    a.do("country", "")


HOURS = [f"2026-12-{25 + i // 24}T{i % 24:02}:00" for i in range(48)]
FORECAST = {"current": {"temperature_2m": 27.4, "apparent_temperature": 28.1, "weather_code": 2, "is_day": 1},
            "daily": {"time": [f"2026-12-{25 + i}" for i in range(5)], "weather_code": [2, 0, 61, 3, 1], "temperature_2m_max": [29, 30, 26, 27, 28], "temperature_2m_min": [14, 15, 17, 16, 14],
                      "precipitation_probability_max": [5, 0, 80, 20, 0], "sunrise": ["2026-12-25T07:16"] * 5, "sunset": ["2026-12-25T18:00"] * 5},
            "hourly": {"time": HOURS, "temperature_2m": [14 + 13 * max(0, 1 - abs(i % 24 - 14) / 9) for i in range(48)], "weather_code": [2] * 19 + [61] * 29, "precipitation_probability": [5] * 19 + [70] * 29}}


class Then:
    """StandBy goes by the clock of the hub, not by that of the page. So this one says 7:28 in London on 25 December 2026 too."""
    late = calendar.timegm((2026, 12, 25, 7, 28, 0)) - time.time()

    def time(self):
        return time.time() + self.late


@pytest.fixture
def then(monkeypatch):
    from homehub.addons import standby
    monkeypatch.setattr(standby, "time", Then())


@pytest.fixture
def bedside_place(place, then, monkeypatch):
    """Made-up weather and two things to do."""
    from homehub.addons import weather
    monkeypatch.setattr(weather, "fetch_json", lambda url: {"current": {"us_aqi": 142}} if "air-quality" in url else FORECAST)
    w, lists = place.addons["weather"], place.addons["lists"]
    w.load({"name": "Ahmedabad", "latitude": 23, "longitude": 72})
    lists.keep("todo", [{"id": "t1", "text": "Call the plumber", "done": False}, {"id": "t2", "text": "Buy a birthday present for the whole family before Sunday evening", "done": False}])
    yield place
    w.facts = None
    lists.keep("todo", [])


WIDGETS = [("clock", "weather"), ("calendar", "hours"), ("world", "todo"), ("air", "calendar")]


@pytest.mark.parametrize("size", ["hub phone", "hub phone upright", "photo frame", "TV"])
def test_standby_widgets_fit(look, bedside_place, size):
    p = look("/a/standby?screen=test", size, zone="Asia/Kolkata", start=at(7, 28))
    p.until("first === false && S.weather && S.weather.aqi === 142")
    for left, right in WIDGETS:
        p.js(f"look({{page: 'widgets', left: '{left}', right: '{right}'}}); show()")
        p.until(f"at(document.querySelector('#left')) === Object.keys(WIDGETS).indexOf('{left}') && at(document.querySelector('#right')) === Object.keys(WIDGETS).indexOf('{right}')")
        p.js("new Promise(r => setTimeout(r, 250))")
        for side, name in (("left", left), ("right", right)):
            box = f"#{side} [data-w={name}] > div"
            assert p.js(f"(b => b.scrollHeight <= b.clientHeight + 2 && b.scrollWidth <= b.clientWidth + 2)(document.querySelector('{box}'))"), f"{name} is too large for its half of the {size}"
            p.fits(box)
        if size.startswith("hub phone"):
            p.shot(f"StandBy {left} and {right} on the {size}")


def test_standby_widgets_are_kept_and_work(look, bedside_place):
    bed = bedside_place.addons["standby"].bed
    bed.change("widgets", {"page": "widgets", "left": "todo", "right": "hours"})
    p = look("/a/standby?screen=widgets", zone="Asia/Kolkata", start=at(7, 28))
    p.until("first === false && document.querySelector('#right [data-w=hours]').innerText.includes('Rain likely at 7')")
    assert p.js("at(document.querySelector('#pages'), true)") == 1         # it opens where it was, and keeps the choice
    p.js("new Promise(r => setTimeout(r, 600))")
    assert bed.look("widgets")["left"] == "todo" and bed.look("widgets")["page"] == "widgets"
    p.click("Call the plumber")
    p.until("!document.querySelector('#left').innerText.includes('plumber')")
    assert [i["done"] for i in bedside_place.addons["lists"].items("todo")] == [True, False]
    p.js("goTo(document.querySelector('#right'), 0)")
    p.until("L.right === 'clock'")


@pytest.mark.parametrize("size", ["hub phone", "hub phone upright", "TV"])
def test_standby_photos(look, place, size):
    p = look("/a/standby?screen=photos", size)
    p.until("first === false")
    p.js("look({page: 'photos'}); show()")
    p.until("[...document.querySelectorAll('.shot.on img')].length && [...document.querySelectorAll('.shot.on img')].every(i => i.naturalWidth > 100)")
    p.fits("#over .time", "#over p")
    whole = "[...document.querySelectorAll('.shot.on img')].map(i => { const r = i.getBoundingClientRect(), a = i.naturalWidth / i.naturalHeight; return [getComputedStyle(i).objectFit, Math.min(r.width, r.height * a) * Math.min(r.height, r.width / a) / innerWidth / innerHeight]; })"
    seen = p.js(whole)
    assert {fit for fit, _ in seen} == {"contain"} and sum(part for _, part in seen) > (.3 if size == "hub phone" else .4), seen        # nothing is cut off, and the screen is still well used
    p.js("new Promise(r => setTimeout(r, 1700))")
    p.shot(f"StandBy photos on the {size}")


def test_standby_timer_stopwatch_and_alarms(look, place):
    p = look("/a/standby?screen=tools")
    p.until("first === false")
    p.js("look({page: 'timers'}); show()")
    p.click("[data-tool=timer] [aria-label='10 min']")
    p.until("document.querySelector('[data-tool=timer] .num')")
    p.click("1 more minute")
    p.until("S.timers[0].len === 660")
    p.fits("[data-tool=timer] .num", "[data-tool=timer] .line", "[data-tool=timer] .tabs")
    p.shot("StandBy timer on the hub phone")
    p.js("goTo(document.querySelector('#pages'), 0, true)")
    p.until("document.querySelector('.digital .info [data-until]').innerText.startsWith('10:')")       # also on the clock
    p.js("goTo(document.querySelector('#pages'), 3, true)")
    p.click("Cancel")
    p.until("S.timers.length === 0")
    p.js("goTo(document.querySelector('#tools'), 1, false)")
    p.click("Start")
    p.until("S.watch.from && watched() > 1")
    p.click("Lap")
    p.until("S.watch.laps.length === 1")
    p.click("[data-tool=watch] .go")            # Pause, and not the one of the music
    p.until("!S.watch.from && S.watch.sum > 1")
    p.fits("[data-tool=watch] .num", "[data-tool=watch] .line")
    p.shot("StandBy stopwatch on the hub phone")
    p.click("Reset")
    p.until("S.watch.sum === 0")
    p.js("goTo(document.querySelector('#tools'), 2, false)")
    p.click("Mon")
    p.click("Tue")
    p.click("Add alarm")
    p.until("S.alarms.length === 1 && document.querySelector('.alarm').innerText.includes('Mon, Tue')")
    p.fits("[data-tool=alarms] .mid", "[data-tool=alarms] .line")
    p.shot("StandBy alarms on the hub phone")
    p.until("S.alarm && document.querySelector('.digital .info').innerText.includes(clock(new Date(S.alarm.at * 1000)))")
    p.click("Alarm at 07:00")
    p.until("S.alarms[0].on === false && S.alarm === null")
    p.click("Remove the alarm at 07:00")
    p.until("S.alarms.length === 0")


@pytest.mark.parametrize("size", ["hub phone", "hub phone upright", "TV"])
def test_standby_alarm_covers_the_screen(look, place, size):
    timers = place.addons["timers"]
    p = look("/a/standby?screen=ring", size)
    p.until("S && !S.call")
    p.js("document.body.classList.add('asleep')")
    timers.ring("Good morning", 1e12)
    p.until("!document.querySelector('#call').hidden && !asleep()")
    p.fits("#call .num", "#call h1", "#call .line")
    p.shot(f"an alarm in StandBy on the {size}")
    p.click("10 more minutes")
    p.until("document.querySelector('#call').hidden && S.timers.length === 1 && S.timers[0].label === 'Good morning'")
    timers.drop(timers.timers[0]["id"])
    timers.ring("Good morning", 1e12)
    p.until("!document.querySelector('#call').hidden")
    p.click("Stop")
    p.until("document.querySelector('#call').hidden && !S.timers.length")


@pytest.mark.parametrize("size", ["hub phone", "small phone"])
def test_standby_sunrise(look, place, size):
    timers, bed = place.addons["timers"], place.addons["standby"].bed
    p = look("/a/standby?screen=sun", size)
    p.until("S && S.dawn === null && !rising()")                # off until somebody chooses it
    bed.change("sun", {"sunrise": 10, "red": "always"})
    real = timers.coming
    try:
        for left, name in ((420, "begins"), (15, "is nearly there")):
            timers.coming = lambda: {"at": time.time() + left, "label": "Wake up"}
            p.until(f"S.dawn > {1 - left / 600 - .02} && document.body.classList.contains('dawn') && !document.body.classList.contains('dark')")
            p.js("new Promise(done => setTimeout(done, 3200))")         # the red of the night fades away
            p.shot(f"the sunrise before an alarm {name} on the {size}")
        assert p.js("document.body.classList.contains('day')")
        timers.coming = lambda: None
        p.until("!rising() && document.body.classList.contains('dark')")        # the alarm was switched off
    finally:
        timers.coming = real


def test_standby_shows_messages(look, place):
    p = look("/a/standby?screen=message")
    p.until("S && !S.call")
    send(place, "/api/addons/messages/send", {"text": "Dinner is ready"})
    p.until("document.querySelector('#call').innerText.includes('Dinner is ready')")
    p.click("OK")
    p.until("document.querySelector('#call').hidden")
    assert place.addons["messages"].shown is None


def test_standby_music_and_battery(look, place):
    place.addons["kiosk"].look()
    place.addons["standby"].bed.change("music", {"page": "widgets", "left": "music", "right": "phone"})
    music = place.music
    music.queue, music.index, music.playing = [{"title": "Song one", "artist": "Somebody", "art": ""}, {"title": "Song two", "artist": "Somebody else", "art": ""}], 0, True
    p = look("/a/standby?screen=music")
    p.until("first === false && document.querySelector('#left').innerText.includes('Song one') && document.querySelector('#right').innerText.includes('64%')")
    p.fits("#left [data-w=music] > div", "#right [data-w=phone] > div")
    p.shot("StandBy music and battery on the hub phone")
    p.click("#left [aria-label=Pause]")
    p.until("S.music.playing === false")
    assert not music.playing
    p.click("#left [aria-label='Next song']")
    p.until("document.querySelector('#left').innerText.includes('Song two')")
    music.command("clear", {})
    p.until("document.querySelector('#left').innerText.includes('Nothing is playing')")


def test_standby_shows_the_charge_when_plugged_in(look, place):
    phone, kiosk = place.phone.state, place.addons["kiosk"]
    phone["battery"]["charging"] = False
    kiosk.look()
    p = look("/a/standby?screen=phone")
    p.until("S && S.phone && S.phone.charging === false")
    phone["battery"]["charging"] = True
    kiosk.look()
    p.until("document.querySelector('#plug') && document.querySelector('#plug').innerText.includes('Charging')")
    p.until("!document.querySelector('#plug')")


@pytest.mark.parametrize("size", ["hub phone", "hub phone upright"])
def test_standby_makes_room_for_a_video(look, size):
    p = look("/a/standby?screen=test", size)
    p.until("first === false")
    for face in FACES:
        p.js(f"look({{page: 'clock', face: '{face}'}}); document.body.classList.add('corner'); tick(true); show()")
        p.js("new Promise(r => setTimeout(r, 300))")
        wide, high = SIZES[size][:2]
        box = p.box(f".{face} .dial" if face == "analog" else f".{face} .time, .{face} .top, .{face} .say")
        assert (box[2] <= wide * .66 if wide > high else box[3] <= high - wide * .34), face


FACES = ["digital", "float", "flip", "analog", "solar", "words"]


@pytest.mark.parametrize("size", ["hub phone", "hub phone upright", "photo frame", "TV"])
def test_standby_faces_fit(look, place, then, size):
    p = look("/a/standby?screen=test", size, zone="Asia/Kolkata", start=at(7, 28))
    p.until("first === false")
    for face, color in zip(FACES, ("lamp", "rose", "white", "sky", "coral", "leaf")):
        p.js(f"look({{page: 'clock', face: '{face}', color: '{color}'}}); show()")
        p.until(f"at(document.querySelector('#faces')) === {FACES.index(face)}")
        p.js("new Promise(r => setTimeout(r, 300))")
        p.no_sideways()
        assert p.js("innerWidth") == SIZES[size][0]
        p.fits(f".{face} .dial" if face == "analog" else f".{face} .info", f".{face} .side" if face == "analog" else f".{face} .time, .{face} .top, .{face} .say")
        if size.startswith("hub phone"):
            p.shot(f"StandBy {face} on the {size}")


@pytest.mark.parametrize("face", ["digital", "float"])
def test_standby_digits_stay_in_the_middle_upright(look, place, face):
    p = look("/a/standby?screen=test", "hub phone upright", zone="Asia/Kolkata")
    p.until("first === false")
    p.js(f"look({{page: 'clock', face: '{face}', color: 'lamp'}}); show()")
    for h, m in (("7", "19"), ("10", "21"), ("21", "41"), ("11", "11"), ("16", "09"), ("1", "10")):
        rows, text = p.js(f"""(() => {{ const e = document.querySelector('.{face}'), rows = {{}};
            FACES.{face}.draw(e, {{h: '{h}', m: '{m}', d: new Date()}});
            const all = [...e.querySelectorAll('.n')];
            for (const n of all) {{ const b = n.getBoundingClientRect(); (rows[b.top + b.height / 2 < innerHeight * .47 ? 0 : 1] ||= []).push(b); }}
            return [Object.values(rows).map(r => [r.length, Math.round((Math.min(...r.map(b => b.left)) + Math.max(...r.map(b => b.right))) / 2 - innerWidth / 2)]), all.filter(n => n.classList.contains('n1')).length]; }})()""")
        assert [r[0] for r in rows] == [len(h), 2] and text == (h + m).count("1"), (h, m, rows)
        assert all(abs(r[1]) <= 6 for r in rows), (h, m, rows)
        if (h, m) == ("7", "19"):
            p.shot(f"StandBy {face} upright with a 1 and a 9")


def test_standby_swipe_keeps_the_face(look, place):
    bed = place.addons["standby"].bed
    bed.change("swipe", {"face": "digital", "color": "sky"})
    p = look("/a/standby?screen=swipe")
    p.until("first === false && document.body.dataset.color === 'sky'")
    p.js("goTo(document.querySelector('#faces'), 2)")
    p.until("L.face === 'flip'")
    for _ in range(40):
        if bed.look("swipe")["face"] == "flip":
            break
        p.js("new Promise(r => setTimeout(r, 50))")
    assert bed.look("swipe") == {**bed.look("other"), "face": "flip", "color": "sky"}
    p.js("settings()")
    p.click("Analog")
    p.click("violet")
    p.click("24")
    p.click("Done")
    p.until("at(document.querySelector('#faces')) === 3 && document.body.dataset.color === 'violet'")
    assert bed.look("swipe")["hour24"] is True


def test_standby_is_red_in_the_dark(look, place):
    place.phone.state["sensors"] = {"light": 120, "proximity": 5, "accelerometer": {"x": 6.1, "y": -.5, "z": 7.3}}
    kiosk = place.addons["kiosk"]
    kiosk.look()
    p = look("/a/standby?screen=phone")
    p.until("S && S.lux === 120")
    assert not p.js("document.body.classList.contains('dark')")
    place.phone.state["sensors"]["light"] = 1
    kiosk.look()
    p.until("document.body.classList.contains('dark')")
    p.js("new Promise(r => setTimeout(r, 3100))")
    p.shot("StandBy in the dark on the hub phone")


def test_standby_goes_black_and_wakes(look, place):
    place.phone.state["sensors"] = {"light": 1, "proximity": 5, "accelerometer": {"x": 6.1, "y": -.5, "z": 7.3}}
    place.addons["kiosk"].look()
    place.addons["standby"].bed.change("phone", {"sleep": 1, "sleep_when": "always"})
    p = look("/a/standby?screen=phone")
    p.until("S && L.sleep === 1")
    felt = place.phone.felt
    p.until("asleep() || (touched -= 61000, false)")          # the page may still settle, and that counts as a touch
    end = time.time() + 20
    while place.phone.felt < felt + 2 and time.time() < end:           # the hub knows how the phone lies
        time.sleep(.1)
    assert p.js("asleep()")
    place.phone.state["sensors"]["proximity"] = 0       # a hand over the phone
    p.until("!asleep()")


def test_kiosk_opens_standby(look, place):
    p = look("/a/kiosk")
    p.click("#standby")
    p.until("document.body.innerText.includes('StandBy is opening')")
    assert place.phone.state["webview"]["currentUrl"].endswith("/a/standby?screen=phone")


def test_message_shows_on_the_frame_and_goes_away(look, place):
    frame = look("/frame", "photo frame")
    frame.until("document.querySelector('#time').innerText")
    send(place, "/api/addons/messages/send", {"text": "Dinner is ready"})
    frame.until("document.body.innerText.includes('Dinner is ready')")
    frame.shot("a message on the photo frame")
    frame.click("OK")
    frame.until("!document.body.innerText.includes('Dinner is ready')")


def test_timer_rings_on_the_frame(look, place):
    frame = look("/frame")
    frame.until("document.querySelector('#time').innerText")
    send(place, "/api/addons/timers/timer", {"seconds": 2, "label": "Tea"})
    frame.until("document.body.innerText.includes('Tea')", 8)
    frame.shot("a timer on the hub phone")
    send(place, "/api/addons/timers/quiet")


def test_test_page_shows_results(look, place):
    import os
    folder = os.path.join(place.dir, "tests")
    os.makedirs(folder, exist_ok=True)
    one = {"id": "a", "name": "Night ends", "ok": False, "skipped": False, "time": .1, "why": "it did not"}
    with open(os.path.join(folder, "results.json"), "w") as f:
        json.dump({"finished": 1, "took": 5, "version": "", "good": False, "total": 1, "failed": 1, "skipped": 0, "lost": 0, "missing": ["Alarms"], "trouble": [], "shots": [],
                   "features": [{"name": "Night mode", "tests": [one]}, {"name": "Alarms", "tests": []}]}, f)
    p = look("/a/tests", "computer")
    p.until("document.querySelector('#title').innerText === '1 test of 1 failed'")
    assert "it did not" in p.text("#features") and "No test yet" in p.text("#features")
    p.click("Tablet")
    p.until("document.querySelector('iframe').width === '1280'")
    p.no_sideways()
    p.shot("the test page")
    os.remove(os.path.join(folder, "results.json"))


@pytest.mark.parametrize("page", ["index", "how-to-use", "versions"])
@pytest.mark.parametrize("width", [320, 390])
def test_the_website_menu_fits_on_a_phone(browser, page, width):
    """One more link in the menu made it wrap and run into the clock of the front page."""
    p = browser.page((width, 700, True)).go(pathlib.Path(__file__).resolve().parent.parent.joinpath("docs", page + ".html").as_uri())
    try:
        for font in ("", "Verdana,'DejaVu Sans',sans-serif"):        # phones have different fonts, so also with a wide one
            p.js(f"document.querySelectorAll('nav[aria-label=Main] a').forEach(a => {{ a.style.fontFamily = {json.dumps(font)}; }})")
            name, *links = p.js("[...document.querySelectorAll('nav[aria-label=Main] a')].map(a => (r => [r.top, r.right, r.bottom])(a.getBoundingClientRect()))")
            assert len(links) >= 3 and len({round(t) for t, _, _ in links}) == 1 and links[0][0] >= name[2] - 1, ("the name, and below it all links in one line", font, links)
            assert max(right for _, right, _ in links) <= width, (font, links)
            clock = p.js("document.querySelector('#clock')?.getBoundingClientRect().top")
            assert clock is None or clock >= links[0][2], "the clock starts below the links"
            p.no_sideways()
    finally:
        p.close()
