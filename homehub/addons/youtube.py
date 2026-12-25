"""YouTube and YouTube Music links, played with YouTube's own player.

The player is left as YouTube made it: visible, with its own buttons, and with adverts unless
the browser that plays it is signed in to an account without them.
"""
import re
import urllib.parse

from homehub.addon import HubError, MusicSource
from homehub.tools import fetch_json

HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be")


def read_link(link):
    """("video" or "list", id) for a YouTube link, else None."""
    u = urllib.parse.urlsplit(link)
    if u.hostname not in HOSTS:
        return None
    q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
    first = u.path.strip("/").split("/")
    video = first[0] if u.hostname == "youtu.be" else q.get("v") or (first[1] if first[0] in ("shorts", "live", "embed") and len(first) > 1 else "")
    if re.fullmatch(r"[\w-]{11}", video or ""):
        return "video", video
    if re.fullmatch(r"[\w-]{12,60}", q.get("list", "")):
        return "list", q["list"]
    return None


class YouTube(MusicSource):
    id = "youtube"
    name = "YouTube Music"
    about = "Songs, videos and playlists from YouTube Music and YouTube, with YouTube's own player. It shows adverts, unless the browser that plays it is signed in to an account without them."
    icon, short = "play", "Songs, videos and playlists"
    sites, hosts = (("YouTube Music", "https://music.youtube.com"), ("YouTube", "https://www.youtube.com")), HOSTS
    enabled = False

    def open_link(self, link):
        found = read_link(link)
        if not found:
            return None
        kind, id = found
        page = "https://www.youtube.com/" + ("watch?v=" if kind == "video" else "playlist?list=") + id
        try:
            info = fetch_json("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(page, safe=""))
        except HubError:
            raise HubError("YouTube does not know this link, or does not allow playing it elsewhere")
        return {"id": id, "title": info.get("title", "YouTube"), "artist": info.get("author_name", ""), "art": info.get("thumbnail_url", ""),
                "play": {"type": "script", "src": "/addon-files/youtube/youtube-player.js", kind: id}}
