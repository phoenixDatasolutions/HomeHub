"""Songs from YouTube Music and YouTube, by search or by link, played with YouTube's own player.

The player is left as YouTube made it: visible, with its own buttons, and with adverts unless
the browser that plays it is signed in to an account without them.

The search asks the address that the website of YouTube Music uses for its own search. It needs no key and no account,
but Google does not document it and may change it at any time. Then nothing is found, and pasted links still play.
"""
import re
import time
import urllib.parse

from homehub.addon import HubError, MusicSource
from homehub.tools import fetch_json

SEARCH = "https://music.youtube.com/youtubei/v1/search?prettyPrint=false"
SONGS = "EgWKAQIIAWoMEA4QChADEAQQCRAF"         # only songs, no videos, albums or people


def each(x, key):
    """Every value with this key, however deep it is."""
    for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
        if k == key:
            yield v
        else:
            yield from each(v, key)


def read_song(line):
    """A line of the answer as a track, or None."""
    columns = [[r for r in runs if isinstance(r, dict)] for c in line.get("flexColumns") or [] for runs in each(c, "runs")]
    video = next((v for v in each(line, "videoId") if re.fullmatch(r"[\w-]{11}", str(v))), None)
    title = "".join(r.get("text", "") for r in columns[0]) if columns else ""
    if not video or not title:
        return None
    about = columns[1] if len(columns) > 1 else []
    people = [r["text"] for r in about if "MUSIC_PAGE_TYPE_ARTIST" in each(r, "pageType")] or [r.get("text", "") for r in about[:1]]
    pictures = [t["url"] for ts in each(line.get("thumbnail"), "thumbnails") for t in ts if str(t.get("url", "")).startswith("https://")]
    return {"id": video, "title": title, "artist": ", ".join(people), "art": re.sub(r"=w\d+-h\d+", "=w320-h320", pictures[-1]) if pictures else "", "play": track(video=video)}


def track(**what):
    return {"type": "script", "src": "/addon-files/youtube/youtube-player.js", **what}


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
    about = "Search YouTube Music, or paste a link to a song, video or playlist from YouTube Music or YouTube. It plays with YouTube's own player. It shows adverts, unless the browser that plays it is signed in to an account without them."
    icon, short = "play", "Songs, videos and playlists"
    sites, hosts = (("YouTube Music", "https://music.youtube.com"), ("YouTube", "https://www.youtube.com")), HOSTS
    enabled = False

    def search(self, text):
        if not text.strip():
            return []
        version = time.strftime("1.%Y%m%d.01.00", time.gmtime(time.time() - 86400))
        answer = fetch_json(SEARCH, {"context": {"client": {"clientName": "WEB_REMIX", "clientVersion": version, "hl": "en"}}, "query": text[:200], "params": SONGS})
        return [t for t in map(read_song, each(answer, "musicResponsiveListItemRenderer")) if t][:20]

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
                "play": track(**{kind: id})}
