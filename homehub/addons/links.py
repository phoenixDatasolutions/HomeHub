"""Buttons on the home page for the pages you use most."""
import re
import urllib.parse
import uuid

from homehub.addon import Addon, HubError, route


class Links(Addon):
    id = "links"
    name = "Links"
    about = "Puts your own buttons on the home page: the camera, the router, your photo server."
    page = "links.html"

    def links(self):
        return self.data.get("links", [])

    def card(self):
        return {"icon": "link", "value": "Links", "text": "" if self.links() else "Add the pages you use most",
                "actions": [{"label": x["name"], "href": x["url"]} for x in self.links()]}

    @route("GET", "list")
    def list(self, req):
        return self.links()

    def keep(self, links):
        self.data.set("links", links)
        self.hub.emit("cards", {})

    @route("POST", "add")
    def add(self, req):
        b = req.json()
        url = str(b.get("url", "")).strip()[:500]
        if url and not re.match(r"[a-z][a-z0-9+.\-]*://", url, re.I):
            url = "http://" + url
        try:
            u = urllib.parse.urlsplit(url)
            ok = u.scheme.lower() in ("http", "https") and u.hostname and not re.search(r"\s", url)
        except ValueError:
            ok = False
        if not ok:
            raise HubError("Use an address such as 192.168.1.10:8080 or https://example.com")
        if len(self.links()) >= 24:
            raise HubError("There are already 24 links")
        self.keep(self.links() + [{"id": uuid.uuid4().hex[:8], "name": str(b.get("name", "")).strip()[:40] or u.hostname, "url": url}])

    @route("POST", "remove")
    def remove(self, req):
        id = req.json().get("id")
        self.keep([x for x in self.links() if x["id"] != id])

    @route("POST", "up")
    def up(self, req):
        links, id = self.links()[:], req.json().get("id")
        i = next((i for i, x in enumerate(links) if x["id"] == id), 0)
        if i:
            links[i - 1], links[i] = links[i], links[i - 1]
            self.keep(links)
