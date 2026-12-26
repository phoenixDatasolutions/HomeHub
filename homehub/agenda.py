"""Calendar of the hub: own events, public holidays, and calendars from Google, Apple, Outlook or anything else that gives an iCalendar link.

The same file runs in Home Hub and in private hubs built on it, so it only uses the standard library and gets told where to keep things.
"""
from __future__ import annotations

import calendar
import json
import os
import re
import threading
import time
import uuid
from datetime import date, datetime, timedelta, timezone

COUNTRIES = {"indian": "India", "usa": "United States", "uk": "United Kingdom", "canadian": "Canada", "australian": "Australia", "new_zealand": "New Zealand", "irish": "Ireland",
             "german": "Germany", "austrian": "Austria", "french": "France", "italian": "Italy", "spain": "Spain", "portuguese": "Portugal", "dutch": "Netherlands", "swedish": "Sweden",
             "brazilian": "Brazil", "mexican": "Mexico", "japanese": "Japan", "singapore": "Singapore", "malaysia": "Malaysia", "philippines": "Philippines", "sa": "South Africa"}
HOLIDAYS = "https://calendar.google.com/calendar/ical/en.%s%%23holiday%%40group.v.calendar.google.com/public/basic.ics"
REPEATS = {"": None, "weekly": "WEEKLY", "monthly": "MONTHLY", "yearly": "YEARLY", "birthday": "YEARLY", "anniversary": "YEARLY"}
PARTIES = ("birthday", "anniversary")            # own events that carry the name of a person
DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
EVERY = 3 * 3600


class CalendarError(ValueError):
    """A problem the person can fix. The text is shown to them."""


# ---- iCalendar ---------------------------------------------------------------
def lines(text):
    """The unfolded lines as (name, parameters, value)."""
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        m = re.match(r'([\w-]+)((?:;[\w-]+=(?:"[^"]*"|[^":;]*))*):(.*)', line)
        if m:
            yield m[1].upper(), {k.upper(): v.strip('"') for k, v in re.findall(r';([\w-]+)=("[^"]*"|[^":;]*)', m[2])}, m[3]


def plain(value):
    return re.sub(r"\\(.)", lambda m: " " if m[1] in "nN" else m[1], value).strip()


def moment(value):
    """20261225, 20261225T190000 or 20261225T190000Z -> (date or datetime, is it UTC?)"""
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?", value.strip())
    if not m:
        raise ValueError(value)
    y, mo, d = int(m[1]), int(m[2]), int(m[3])
    return (date(y, mo, d), False) if m[4] is None else (datetime(y, mo, d, int(m[4]), int(m[5]), min(59, int(m[6]))), bool(m[7]))


def in_month(year, month, rule, start):
    """The days of one month that a monthly or yearly rule asks for."""
    last = calendar.monthrange(year, month)[1]
    out = set()
    if rule.get("BYMONTHDAY"):
        for d in map(int, rule["BYMONTHDAY"].split(",")):
            d = d if d > 0 else last + 1 + d
            if 1 <= d <= last:
                out.add(d)
        if rule.get("BYDAY"):
            out = {d for d in out if DAYS[date(year, month, d).weekday()] in rule["BYDAY"]}
    elif rule.get("BYDAY"):
        for n, name in re.findall(r"([+-]?\d*)(\w\w)", rule["BYDAY"]):
            all_of = [d for d in range(1, last + 1) if DAYS[date(year, month, d).weekday()] == name]
            if not n:
                out.update(all_of)
            elif abs(int(n)) <= len(all_of):
                out.add(all_of[int(n) - 1 if int(n) > 0 else int(n)])
    elif start.day <= last:
        out.add(start.day)
    elif start.month == 2 and start.day == 29:      # a birthday on 29 February
        out.add(28)
    return sorted(out)


def occurrences(start, rule, end):
    """All starts of a repeating event up to `end` (a date). The common part of RFC 5545."""
    freq, step = rule.get("FREQ"), max(1, int(rule.get("INTERVAL", 1)))
    left = int(rule["COUNT"]) if rule.get("COUNT") else None
    until = rule.get("until")
    day0 = start.date() if isinstance(start, datetime) else start
    months = sorted(map(int, rule["BYMONTH"].split(","))) if rule.get("BYMONTH") else None
    put = (lambda d: datetime.combine(d, start.time())) if isinstance(start, datetime) else (lambda d: d)
    i = 0
    while i < 40000:
        if freq == "DAILY":
            first = day0 + timedelta(i * step)
            days = [first] if not rule.get("BYDAY") or DAYS[first.weekday()] in rule["BYDAY"] else []
        elif freq == "WEEKLY":
            first = day0 - timedelta(day0.weekday()) + timedelta(weeks=i * step)
            names = rule["BYDAY"].split(",") if rule.get("BYDAY") else [DAYS[day0.weekday()]]
            days = [first + timedelta(DAYS.index(n)) for n in sorted((n[-2:] for n in names), key=DAYS.index)]
        elif freq == "MONTHLY":
            n = day0.month - 1 + i * step
            first = date(day0.year + n // 12, n % 12 + 1, 1)
            days = [first.replace(day=d) for d in in_month(first.year, first.month, rule, day0)]
        elif freq == "YEARLY":
            first = date(day0.year + i * step, 1, 1)
            days = [date(first.year, m, d) for m in months or [day0.month] for d in in_month(first.year, m, rule, day0)]
        else:
            return
        if first > end:
            return
        if months and freq != "YEARLY":
            days = [d for d in days if d.month in months]
        if rule.get("BYSETPOS"):
            days = [days[p - 1 if p > 0 else p] for p in map(int, rule["BYSETPOS"].split(",")) if abs(p) <= len(days)]
        for d in days:
            if d < day0:
                continue
            at = put(d)
            if d > end or (until and (at > until if type(at) is type(until) else d > (until.date() if isinstance(until, datetime) else until))):
                return
            yield at
            if left is not None:
                left -= 1
                if left <= 0:
                    return
        i += 1


class Zone:
    """A time zone as the calendar file describes it, because Windows has no list of them."""

    def __init__(self):
        self.parts, self.known = [], {}

    def offset(self, at):
        """Seconds ahead of UTC at this local time."""
        if at.year not in self.known:
            starts = []
            for start, rule, seconds in self.parts:
                last = None
                for last in (occurrences(start, rule, date(at.year, 12, 31)) if rule else [start]):
                    if last.year >= at.year - 1:
                        starts.append((last, seconds))
                if last and last.year < at.year - 1:
                    starts.append((last, seconds))
            self.known[at.year] = sorted(starts)
        found = [s for s in self.known[at.year] if s[0] <= at]
        return found[-1][1] if found else self.parts[0][2] if self.parts else 0


def read(text):
    """The events of an iCalendar file, not repeated yet."""
    if "BEGIN:VCALENDAR" not in text[:2000]:
        raise CalendarError("This link does not give a calendar. Look for an iCal or ICS link.")
    zones, events, stack, item = {}, [], [], None
    for name, extra, value in lines(text):
        if name == "BEGIN":
            stack.append(value)
            if value == "VTIMEZONE":
                zone, zone_id = Zone(), ""
            elif value in ("STANDARD", "DAYLIGHT", "VEVENT"):
                item = {"skip": []}
        elif name == "END":
            if value in ("STANDARD", "DAYLIGHT") and {"start", "offset"} <= item.keys():
                zone.parts.append((item["start"][0], item.get("rule"), item["offset"]))
            elif value == "VTIMEZONE":
                zones[zone_id] = zone
            elif value == "VEVENT" and "start" in item and item.get("status") != "CANCELLED":
                events.append(item)
            if stack:
                stack.pop()
        elif stack and stack[-1] == "VTIMEZONE" and name == "TZID":
            zone_id = value
        elif stack and stack[-1] in ("STANDARD", "DAYLIGHT", "VEVENT") and item is not None:
            try:
                if name in ("DTSTART", "DTEND", "RECURRENCE-ID"):
                    at, utc = moment(value)
                    item[{"DTSTART": "start", "DTEND": "end"}.get(name, "instead")] = (at, "UTC" if utc else extra.get("TZID"))
                elif name == "EXDATE":
                    item["skip"] += [moment(v)[0] for v in value.split(",")]
                elif name == "RRULE":
                    item["rule"] = dict(p.split("=", 1) for p in value.upper().split(";") if "=" in p)
                    if item["rule"].get("UNTIL"):
                        item["rule"]["until"], item["until_utc"] = moment(item["rule"]["UNTIL"])
                elif name == "DURATION":
                    m = re.fullmatch(r"P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value)
                    if m:
                        item["length"] = timedelta(weeks=int(m[1] or 0), days=int(m[2] or 0), hours=int(m[3] or 0), minutes=int(m[4] or 0), seconds=int(m[5] or 0))
                elif name == "TZOFFSETTO":
                    m = re.fullmatch(r"([+-])(\d\d)(\d\d)(\d\d)?", value)
                    item["offset"] = (-1 if m[1] == "-" else 1) * (int(m[2]) * 3600 + int(m[3]) * 60)
                elif name in ("SUMMARY", "DESCRIPTION", "UID", "STATUS"):
                    item[name.lower()] = plain(value)
            except (ValueError, TypeError, KeyError):
                pass                                    # one odd line does not cost the whole calendar
    moved = {}
    for e in events:
        if "instead" in e:
            moved.setdefault(e.get("uid"), set()).add(e["instead"][0])
    for e in events:
        if "instead" not in e:
            e["skip"] += moved.get(e.get("uid"), ())
        e["zone"] = zones.get(e["start"][1]) or e["start"][1]
        if e.get("until_utc") and isinstance(e["start"][0], datetime) and isinstance(e["zone"], Zone):
            u = e["rule"]["until"]
            e["rule"]["until"] = u + timedelta(seconds=e["zone"].offset(u))
    return events


def here(at, zone):
    """A time in the zone of the event -> the time on this computer."""
    if isinstance(zone, Zone):
        at, zone = at - timedelta(seconds=zone.offset(at)), "UTC"
    elif zone and zone != "UTC":
        try:
            from zoneinfo import ZoneInfo
            at, zone = at.replace(tzinfo=ZoneInfo(zone)).astimezone(timezone.utc).replace(tzinfo=None), "UTC"
        except Exception:                               # an unknown zone: take the time as it is written
            return at
    if zone != "UTC" or at.year < 1971:
        return at
    return datetime.fromtimestamp(calendar.timegm(at.timetuple()))


def spread(events, first, last):
    """Every event on every day it covers between two dates: (day, "HH:MM" or "", "HH:MM" or "", event)."""
    for e in events:
        at = e["start"][0]
        whole = not isinstance(at, datetime)
        length = e.get("length") or (e["end"][0] - at if "end" in e and type(e["end"][0]) is type(at) else timedelta(1 if whole else 0))
        length = max(length, timedelta(1) if whole else timedelta(0))
        reach = last + timedelta(1)
        try:
            starts = occurrences(at, e["rule"], reach) if e.get("rule") else [at]
            for s in starts:
                if s in e["skip"] or (not whole and s.date() in e["skip"]):
                    continue
                if (s if whole else s.date()) + length < first - timedelta(1):
                    continue
                if whole:
                    a, b, t1, t2 = s, s + length - timedelta(1), "", ""
                else:
                    x, y = here(s, e["zone"]), here(s + length, e["zone"])
                    a, b, t1, t2 = x.date(), y.date(), x.strftime("%H:%M"), y.strftime("%H:%M")
                    if b > a and y.time() == datetime.min.time():
                        b, t2 = b - timedelta(1), ""
                d = max(a, first)
                while d <= min(b, last):
                    yield d, t1 if d == a else "", t2 if d == b and t2 != t1 else "", e
                    d += timedelta(1)
        except (ValueError, TypeError, OverflowError, KeyError, IndexError):
            continue


# ---- the calendar of the hub ------------------------------------------------------
class Agenda:
    """`folder` is where it keeps its files, `fetch(address)` reads a web address as bytes, `changed()` is called when there is something new,
    `more()` gives extra yearly days as [{"title", "md": "MM-DD", "kind"}]."""

    def __init__(self, folder, fetch, changed=lambda: None, more=lambda: [], country=""):
        self.folder, self.fetch, self.changed, self.more = str(folder), fetch, changed, more
        self.file, self.lock = os.path.join(self.folder, "calendar.json"), threading.RLock()
        self.feeds, self.wrong, self.run = {}, {}, None
        os.makedirs(self.folder, exist_ok=True)
        self.data = {"own": [], "feeds": [], "country": country}
        try:
            with open(self.file, encoding="utf-8") as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass
        for id in self.wanted():                        # what was read last time, so that it also works without internet
            try:
                with open(self.kept(id), encoding="utf-8") as f:
                    self.feeds[id] = read(f.read())
            except (OSError, ValueError):
                pass

    def kept(self, id):
        return os.path.join(self.folder, f"calendar-{id}.ics")

    def save(self):
        with open(self.file + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=1)
        os.replace(self.file + ".tmp", self.file)

    def wanted(self):
        out = {f["id"]: f["url"] for f in self.data["feeds"]}
        if self.data["country"] in COUNTRIES:
            out["holidays-" + self.data["country"]] = HOLIDAYS % self.data["country"]
        return out

    # -- reading the links ----------------------------------------------------
    def start(self):
        self.run = run = object()

        def watch():
            while self.run is run:
                self.refresh()
                for _ in range(EVERY if not self.wrong else 300):
                    time.sleep(1)
                    if self.run is not run:
                        return
        threading.Thread(target=watch, daemon=True).start()

    def stop(self):
        self.run = None

    def refresh(self, only=None):
        for id, url in self.wanted().items():
            if only in (None, id):
                try:
                    text = self.fetch(url).decode("utf-8", "replace")
                    events = read(text)
                    with open(self.kept(id), "w", encoding="utf-8", newline="") as f:
                        f.write(text)
                    self.feeds[id] = events
                    self.wrong.pop(id, None)
                except Exception as e:
                    self.wrong[id] = str(e) if isinstance(e, CalendarError) else "This calendar did not answer"
        self.changed()

    # -- questions -------------------------------------------------------------
    def between(self, first, days):
        last, out = first + timedelta(days - 1), []
        with self.lock:
            own = [{"start": (date.fromisoformat(o["date"]) if not o["time"] else datetime.fromisoformat(o["date"] + "T" + o["time"]), None), "zone": None, "skip": [],
                    "summary": f"{o['title']}'s {o['repeat']}" if o["repeat"] in PARTIES else o["title"], "id": o["id"], **({"rule": {"FREQ": REPEATS[o["repeat"]]}} if o["repeat"] else {})} for o in self.data["own"]]
            parties = [e for e, o in zip(own, self.data["own"]) if o["repeat"] in PARTIES]
            own = [e for e in own if e not in parties]
            yearly = [{"start": (date(2000, *map(int, m["md"].split("-"))), None), "zone": None, "skip": [], "summary": m["title"], "rule": {"FREQ": "YEARLY"}, "kind": m["kind"]} for m in self.more()]
            sources = [("own", "", own), ("birthday", "", yearly + parties)] + [("calendar", f["name"], self.feeds.get(f["id"], [])) for f in self.data["feeds"]]
            sources.append(("holiday", "", self.feeds.get("holidays-" + self.data["country"], [])))
        for kind, of, events in sources:
            for d, a, b, e in spread(events, first, last):
                k = "observance" if kind == "holiday" and not e.get("description", "").startswith("Public") else kind
                out.append({"day": d.isoformat(), "time": a, "end": b, "title": e.get("summary") or "Busy", "kind": k, "of": of, "id": e.get("id", "")})
        order = {"holiday": 0, "birthday": 1, "own": 2, "calendar": 3, "observance": 4}
        return sorted(out, key=lambda x: (x["day"], x["time"], order[x["kind"]], x["title"]))

    def today(self, now=None):
        """What is special about today, in a few words: holidays, festivals and birthdays."""
        titles = [e["title"] for e in self.between(now or date.today(), 1) if e["kind"] in ("holiday", "birthday", "observance")]
        return list(dict.fromkeys(titles))[:3]

    def parties(self, now=None):
        """Whose birthday or anniversary is today: (name, "birthday" or "anniversary")."""
        ids = {e["id"] for e in self.between(now or date.today(), 1) if e["kind"] == "birthday" and e["id"]}
        with self.lock:
            return [(o["title"], o["repeat"]) for o in self.data["own"] if o["id"] in ids]

    def next(self, count=5, days=45, now=None):
        """What comes next. An event of today that is over does not count."""
        now = now or datetime.now()
        return [e for e in self.between(now.date(), days) if not (e["day"] == now.date().isoformat() and e["time"] and (e["end"] or e["time"]) < now.strftime("%H:%M"))][:count]

    def about(self):
        """For the page. The links of private calendars work like passwords, so they stay here."""
        c = self.data["country"]
        return {"country": c, "countries": COUNTRIES, "holidays_wrong": self.wrong.get("holidays-" + c, ""),
                "feeds": [{"id": f["id"], "name": f["name"], "wrong": self.wrong.get(f["id"], "")} for f in self.data["feeds"]]}

    # -- changes ------------------------------------------------------------------
    def do(self, op, v):
        v = v if isinstance(v, dict) else {"id": v}
        with self.lock:
            if op == "add":
                title = " ".join(str(v.get("title") or "").split())[:100]
                if not title:
                    raise CalendarError("Type what it is")
                try:
                    day = date.fromisoformat(str(v.get("date"))).isoformat()
                except ValueError:
                    raise CalendarError("Pick a date")
                at = "" if v.get("repeat") in PARTIES else str(v.get("time") or "")
                if at and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
                    raise CalendarError("Pick a time, or leave it empty")
                if len(self.data["own"]) >= 1000:
                    raise CalendarError("There are already 1000 events")
                self.data["own"].append({"id": uuid.uuid4().hex[:8], "title": title, "date": day, "time": at, "repeat": v.get("repeat") if v.get("repeat") in REPEATS else ""})
            elif op == "remove":
                self.data["own"] = [o for o in self.data["own"] if o["id"] != v.get("id")]
            elif op == "country":
                if v.get("id") and v["id"] not in COUNTRIES:
                    raise CalendarError("Pick a country from the list")
                self.data["country"] = v.get("id") or ""
            elif op == "feed":
                url = re.sub(r"^webcals?://", "https://", str(v.get("url") or "").strip())
                if not re.match(r"https?://[^/\s]+\S*$", url) or len(url) > 1000:
                    raise CalendarError("Paste the iCal link of the calendar. It starts with https:// or webcal://")
                if len(self.data["feeds"]) >= 12:
                    raise CalendarError("There are already 12 calendars")
                id = uuid.uuid4().hex[:8]
                try:
                    text = self.fetch(url).decode("utf-8", "replace")
                    self.feeds[id] = read(text)
                except CalendarError:
                    raise
                except Exception:
                    raise CalendarError("This link does not answer. Copy it once more.")
                with open(self.kept(id), "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                name = " ".join(str(v.get("name") or "").split())[:40] or next((plain(x) for n, _, x in lines(text[:5000]) if n == "X-WR-CALNAME"), "") or "Calendar"
                self.data["feeds"].append({"id": id, "name": name[:40], "url": url})
            elif op == "feed_remove":
                gone = [f for f in self.data["feeds"] if f["id"] == v.get("id")]
                self.data["feeds"] = [f for f in self.data["feeds"] if f not in gone]
                for f in gone:
                    self.feeds.pop(f["id"], None)
                    if os.path.exists(self.kept(f["id"])):
                        os.remove(self.kept(f["id"]))
            else:
                raise CalendarError("Unknown request")
            self.save()
        if op == "country" and self.data["country"]:
            threading.Thread(target=self.refresh, args=("holidays-" + self.data["country"],), daemon=True).start()
        self.changed()
