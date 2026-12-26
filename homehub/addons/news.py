"""Headlines from the newspapers and sites you pick, read from their RSS feeds."""
import html
import re
import threading
import time
import uuid
import xml.etree.ElementTree as ET

from homehub.addon import Addon, HubError, route
from homehub.tools import fetch

KNOWN = [("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"), ("The Guardian", "https://www.theguardian.com/world/rss"), ("Deutsche Welle", "https://rss.dw.com/rdf/rss-en-all"),
         ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"), ("Times of India", "https://timesofindia.indiatimes.com/rssfeedstopstories.cms"), ("NPR", "https://feeds.npr.org/1001/rss.xml")]
EVERY, EACH = 1800, 10


def headlines(data):
    """[{"title", "link"}] from RSS or Atom."""
    if re.search(rb"<!ENTITY", data[:20000], re.I):             # no news site needs these, and they can fill the memory
        raise HubError("This address does not give news")
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        raise HubError("This address does not give news. Look for an RSS link.")
    out, plain = [], lambda tag: tag.rpartition("}")[2]
    for item in root.iter():
        if plain(item.tag) not in ("item", "entry"):
            continue
        title = link = ""
        for e in item:
            if plain(e.tag) == "title":
                title = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", "".join(e.itertext()))).split())[:200]
            elif plain(e.tag) == "link" and not link:
                link = (e.get("href") or e.text or "").strip()
        if title:
            out.append({"title": title, "link": link if re.match(r"https?://", link) else ""})
        if len(out) == EACH:
            break
    if not out:
        raise HubError("There are no headlines at this address")
    return out


class News(Addon):
    id = "news"
    name = "News"
    about = "Headlines from the newspapers you pick, on the home page and in the overview of the day."
    enabled = False
    page = "news.html"

    def start(self):
        self.found, self.wrong, self.run = getattr(self, "found", {}), {}, object()
        threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None

    def feeds(self):
        return self.data.get("feeds", [{"id": "first", "name": KNOWN[0][0], "url": KNOWN[0][1]}])

    def watch(self, run):
        while self.run is run:
            self.load()
            for _ in range(EVERY if not self.wrong else 300):
                time.sleep(1)
                if self.run is not run:
                    return

    def load(self):
        for f in self.feeds():
            try:
                self.found[f["id"]] = headlines(fetch(f["url"], limit=4 * 1024 ** 2))
                self.wrong.pop(f["id"], None)
            except HubError as e:
                self.wrong[f["id"]] = str(e)
        self.tell()

    def tell(self):
        self.hub.emit("news", {})
        self.hub.emit("cards", {})

    def items(self):
        """The first of each paper, then the second of each, and so on."""
        lists = [[dict(x, of=f["name"]) for x in self.found.get(f["id"], [])] for f in self.feeds()]
        return [some[i] for i in range(EACH) for some in lists if i < len(some)]

    def card(self):
        items = self.items()
        return {"icon": "globe", "value": "News", "text": "" if items else "Nothing here yet", "rows": [{"text": x["title"], "note": x["of"]} for x in items[:4]]}

    @route("GET", "all")
    def all(self, req):
        feeds = self.feeds()
        return {"items": self.items(), "feeds": [dict(f, wrong=self.wrong.get(f["id"], "")) for f in feeds],
                "more": [{"name": n, "url": u} for n, u in KNOWN if u not in [f["url"] for f in feeds]]}

    @route("POST", "add")
    def add(self, req):
        b, feeds = req.json(), self.feeds()
        url = str(b.get("url") or "").strip()
        if url and "://" not in url:
            url = "https://" + url
        if not re.match(r"https?://[^/\s]+\S*$", url) or len(url) > 500:
            raise HubError("Paste the address of an RSS feed")
        if any(f["url"] == url for f in feeds):
            raise HubError("This one is already there")
        if len(feeds) >= 12:
            raise HubError("There are already 12 of them")
        found, id = headlines(fetch(url, limit=4 * 1024 ** 2)), uuid.uuid4().hex[:8]
        self.found[id] = found
        self.data.set("feeds", feeds + [{"id": id, "name": " ".join(str(b.get("name") or "").split())[:40] or re.sub(r"^(www|feeds|rss)\.", "", url.split("/")[2]), "url": url}])
        self.tell()

    @route("POST", "remove")
    def remove(self, req):
        id = req.json().get("id")
        self.data.set("feeds", [f for f in self.feeds() if f["id"] != id])
        self.found.pop(id, None)
        self.wrong.pop(id, None)
        self.tell()
