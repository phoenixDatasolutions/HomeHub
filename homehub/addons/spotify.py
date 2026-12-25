"""Spotify links, played with Spotify's own player."""
import re
import urllib.parse

from homehub.addon import HubError, MusicSource
from homehub.tools import fetch_json


def read_link(link):
    """"spotify:track:..." for a Spotify link, else None."""
    u = urllib.parse.urlsplit(link)
    m = re.search(r"/(track|album|playlist|artist|episode|show)/([A-Za-z0-9]{22})", u.path) if u.hostname == "open.spotify.com" else None
    return f"spotify:{m[1]}:{m[2]}" if m else None


class Spotify(MusicSource):
    id = "spotify"
    name = "Spotify"
    about = "Songs, albums and playlists from Spotify, with Spotify's own player. Whole songs need a browser that is signed in to Spotify. Without that, a part of each song plays."
    icon, short = "disc", "Songs, albums and playlists"
    sites, hosts = (("Spotify", "https://open.spotify.com"),), ("open.spotify.com",)
    enabled = False

    def open_link(self, link):
        uri = read_link(link)
        if not uri:
            return None
        _, kind, id = uri.split(":")
        try:
            info = fetch_json("https://open.spotify.com/oembed?url=" + urllib.parse.quote(f"https://open.spotify.com/{kind}/{id}", safe=""))
        except HubError:
            raise HubError("Spotify does not know this link")
        return {"id": uri, "title": info.get("title", "Spotify"), "artist": "Spotify " + kind, "art": info.get("thumbnail_url", ""),
                "play": {"type": "script", "src": "/addon-files/spotify/spotify-player.js", "uri": uri}}
