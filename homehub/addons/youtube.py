"""Songs from YouTube Music and YouTube, by search or by link, played with YouTube's own player.

The player itself is left as YouTube made it, with its own buttons, and with adverts unless the browser that plays it
is signed in to an account without them. On the photo frame the setting "Video of YouTube on the photos" decides whether
it is in view. While that is off, the photos cover it until somebody taps the name of the song. YouTube's rules want it in view.

The search asks the address that the website of YouTube Music uses for its own search. It needs no key and no account,
but Google does not document it and may change it at any time. Then nothing is found, and pasted links still play.
"""
import re
import time
import urllib.parse

from homehub.addon import HubError, MusicSource, route
from homehub.tools import fetch_json

# The one place to switch this off, for example for an app store that does not allow it. Links then still play.
SEARCHES = True
SITE = "https://music.youtube.com/youtubei/v1/"
SONGS, PLAYLISTS = "EgWKAQIIAWoMEA4QChADEAQQCRAF", "Eg-KAQwIABAAGAAgACgBMABqChAEEAMQCRAFEAo%3D"        # only songs, or only playlists of people
# "Song (From "A film")", "Song (Official Video) [4K]" and so on: only the name of the song is of interest
EXTRA = re.compile(r"\s*[(\[][^()\[\]]*\b(from|official|lyrics?|lyrical|audio|video|visuali[sz]er|hd|hq|4k|full song|remaster(ed)?|feat|ft)\b[^()\[\]]*[)\]]", re.I)


def ask(what, **body):
    """One question to YouTube Music. The version it wants to hear is a date."""
    if not SEARCHES:
        raise HubError("This version plays links from YouTube Music, but cannot search in it")
    version = time.strftime("1.%Y%m%d.01.00", time.gmtime(time.time() - 86400))
    return fetch_json(SITE + what + "?prettyPrint=false", {"context": {"client": {"clientName": "WEB_REMIX", "clientVersion": version, "hl": "en"}}, **body})


def each(x, key):
    """Every value with this key, however deep it is."""
    for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
        if k == key:
            yield v
        else:
            yield from each(v, key)


def words(runs):
    return "".join(str(r.get("text", "")) for r in runs or [] if isinstance(r, dict))


def name(title):
    return EXTRA.sub("", title).strip() or title


def people(runs):
    """The artists of a line such as "Anna & Ben - The album - 2013"."""
    runs = [r for r in runs or [] if isinstance(r, dict)]
    return ", ".join(r.get("text", "") for r in runs if "MUSIC_PAGE_TYPE_ARTIST" in each(r, "pageType")) or words(runs[:1])


def picture(x):
    all = [str(t.get("url", "")) for ts in each(x, "thumbnails") for t in ts if isinstance(t, dict)]
    return re.sub(r"=w\d+-h\d+", "=w320-h320", all[-1]) if all and all[-1].startswith("https://") else ""


def length(text):
    return text if re.fullmatch(r"\d{1,2}(:\d\d){1,2}", text or "") else ""


def video_of(x):
    return next((v for v in each(x, "videoId") if re.fullmatch(r"[\w-]{11}", str(v))), None)


def columns(line):
    return [runs for c in line.get("flexColumns") or [] for runs in each(c, "runs")]


def found_song(line):
    """A line of the search as a track, or None."""
    video, c = video_of(line), columns(line)
    if not video or not c or not words(c[0]):
        return None
    about = c[1] if len(c) > 1 else []
    return {"id": video, "title": name(words(c[0])), "artist": people(about), "art": picture(line.get("thumbnail")), "length": length(words(about[-1:])), "play": track(video=video)}


def found_playlist(line):
    c, id = columns(line), next((v for v in each(line, "playlistId") if re.fullmatch(r"[\w-]{12,60}", str(v))), None)
    if id and c and words(c[0]):
        return {"id": id, "title": words(c[0]), "artist": people(c[1]) if len(c) > 1 else "", "art": picture(line.get("thumbnail")), "list": True}


def listed_song(line):
    """A song of a playlist, or one that fits after another, as a track."""
    video, title = line.get("videoId"), words((line.get("title") or {}).get("runs"))
    if not re.fullmatch(r"[\w-]{11}", str(video)) or not title or "unplayableText" in line:
        return None
    return {"id": video, "title": name(title), "artist": people((line.get("longBylineText") or {}).get("runs")), "art": picture(line.get("thumbnail")),
            "length": length(words((line.get("lengthText") or {}).get("runs"))), "play": track(video=video)}


def songs(**what):
    """What YouTube Music would play: a playlist, or a song and what fits after it."""
    return lines(ask("next", isAudioOnly=True, enablePersistentPlaylistPanel=True, **what), "playlistPanelVideoRenderer", listed_song)


def lines(answer, kind, read):
    """All lines of this kind that can be read. When Google changes the answer, that must not harm anything else."""
    try:
        return [t for t in map(read, each(answer, kind)) if t]
    except (AttributeError, IndexError, KeyError, TypeError):
        raise HubError("YouTube Music has changed its search. A pasted link still plays.", 502)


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
    enabled, finds = False, SEARCHES

    def search(self, text):
        if not text.strip():
            return []
        return lines(ask("search", query=text[:200], params=SONGS), "musicResponsiveListItemRenderer", found_song)[:20]

    def similar(self, track):
        return songs(videoId=track["id"], playlistId="RDAMVM" + track["id"])[1:]

    @route("GET", "playlists")
    def playlists(self, req):
        text = req.query.get("q", "").strip()[:200]
        return [dict(p, source=self.id) for p in lines(ask("search", query=text, params=PLAYLISTS), "musicResponsiveListItemRenderer", found_playlist)][:20] if text else []

    @route("GET", "playlist")
    def playlist(self, req):
        id = req.query.get("id", "")
        if not re.fullmatch(r"[\w-]{12,60}", id):
            raise HubError("This is not a playlist")
        found = self.songs_of(id)
        if not found:
            raise HubError("This playlist is empty or private")
        return [dict(t, source=self.id, source_name=self.name) for t in found]

    def songs_of(self, id):
        return songs(playlistId=id)[:100]

    def open_link(self, link):
        found = read_link(link)
        if not found:
            return None
        kind, id = found
        try:                        # YouTube Music knows the name of the song. YouTube only knows the title of the video.
            if kind == "list":
                several = songs(playlistId=id)[:100]
                if several:
                    return several
            else:
                one = next((t for t in songs(videoId=id, playlistId="RDAMVM" + id) if t["id"] == id), None)
                if one:
                    return one
        except HubError:
            pass
        page = "https://www.youtube.com/" + ("watch?v=" if kind == "video" else "playlist?list=") + id
        try:
            info = fetch_json("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(page, safe=""))
        except HubError:
            raise HubError("YouTube does not know this link, or does not allow playing it elsewhere")
        return {"id": id, "title": name(info.get("title", "YouTube")), "artist": info.get("author_name", ""), "art": info.get("thumbnail_url", ""),
                "play": track(**{kind: id})}
