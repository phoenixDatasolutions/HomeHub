"""The calendar core. This file is the same in every hub that uses agenda.py."""
from calendar import timegm
from datetime import date, datetime

import pytest

try:
    from homehub import agenda
except ImportError:
    import agenda

ZONE = """BEGIN:VTIMEZONE
TZID:America/New_York
BEGIN:DAYLIGHT
TZOFFSETFROM:-0500
TZOFFSETTO:-0400
DTSTART:19700308T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:-0400
TZOFFSETTO:-0500
DTSTART:19701101T020000
RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU
END:STANDARD
END:VTIMEZONE
"""


def ics(*events):
    return "BEGIN:VCALENDAR\nVERSION:2.0\nX-WR-CALNAME:Work\n" + ZONE + "".join("BEGIN:VEVENT\n" + e.strip() + "\nEND:VEVENT\n" for e in events) + "END:VCALENDAR\n"


def days(text, first, last):
    return sorted((str(d), a, b, e.get("summary")) for d, a, b, e in agenda.spread(agenda.read(text), date.fromisoformat(first), date.fromisoformat(last)))


@pytest.mark.parametrize("rule,start,expected", [
    ("FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4", "20261201", ["02", "07", "09", "14"]),
    ("FREQ=WEEKLY;INTERVAL=2", "20261201", ["01", "15", "29"]),
    ("FREQ=DAILY;INTERVAL=10;UNTIL=20261221", "20261201", ["01", "11", "21"]),
    ("FREQ=MONTHLY;BYDAY=2TU", "20261110", ["08"]),
    ("FREQ=MONTHLY;BYDAY=-1FR", "20261127", ["25"]),
    ("FREQ=MONTHLY;BYMONTHDAY=-1", "20261130", ["31"]),
    ("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", "20261130", ["31"]),
    ("FREQ=YEARLY", "20001225", ["25"]),
    ("FREQ=YEARLY;BYMONTH=6", "20000612", []),
    ("FREQ=NONSENSE", "20261201", [])])
def test_calendar_repeats(rule, start, expected):
    out = days(ics(f"DTSTART;VALUE=DATE:{start}\nSUMMARY:x\nRRULE:{rule}"), "2026-12-01", "2026-12-31")
    assert [d[0][-2:] for d in out] == expected


def test_calendar_times_from_another_zone():
    text = ics("DTSTART;TZID=America/New_York:20260105T090000\nDTEND;TZID=America/New_York:20260105T100000\nRRULE:FREQ=WEEKLY\nSUMMARY:Call")
    for day, utc in ((date(2026, 7, 6), 13), (date(2026, 12, 7), 14)):              # summer and winter time in New York
        local = datetime.fromtimestamp(timegm((day.year, day.month, day.day, utc, 0, 0)))
        out = days(text, day.isoformat(), day.isoformat())
        assert [x[1] for x in out] in ([local.strftime("%H:%M")], [])               # empty where that moment is another day
    assert days(ics("DTSTART:20261225T120000\nSUMMARY:Lunch\\, with cake"), "2026-12-25", "2026-12-25") == [("2026-12-25", "12:00", "", "Lunch, with cake")]


def test_calendar_moved_and_cancelled_events():
    text = ics("UID:a\nDTSTART:20261201T100000\nRRULE:FREQ=DAILY;COUNT=4\nEXDATE:20261202T100000\nSUMMARY:Run",
               "UID:a\nRECURRENCE-ID:20261203T100000\nDTSTART:20261203T180000\nSUMMARY:Late run", "UID:b\nDTSTART;VALUE=DATE:20261201\nSTATUS:CANCELLED\nSUMMARY:Off")
    assert [(d[0][-2:], d[1], d[3]) for d in days(text, "2026-12-01", "2026-12-31")] == [("01", "10:00", "Run"), ("03", "18:00", "Late run"), ("04", "10:00", "Run")]


def test_calendar_event_of_several_days():
    assert [d[0][-2:] for d in days(ics("DTSTART;VALUE=DATE:20261224\nDTEND;VALUE=DATE:20261227\nSUMMARY:Trip"), "2026-12-25", "2026-12-31")] == ["25", "26"]


HOLIDAYS = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;VALUE=DATE:20261225\nSUMMARY:Christmas\nDESCRIPTION:Public holiday\nEND:VEVENT\nBEGIN:VEVENT\nDTSTART;VALUE=DATE:20270114\nSUMMARY:Makar Sankranti\nDESCRIPTION:Observance\\nx\nEND:VEVENT\nEND:VCALENDAR"


def test_calendar_own_events_holidays_and_links(tmp_path):
    asked = []

    def fetch(url):
        asked.append(url)
        if "broken" in url:
            raise OSError
        return (HOLIDAYS if "holiday" in url else ics("DTSTART:20261225T150000\nSUMMARY:Meeting") if "work" in url else "<html>").encode()
    a = agenda.Agenda(tmp_path, fetch, more=lambda: [{"title": "Asha's birthday", "md": "12-25", "kind": "birthday"}], country="indian")
    a.refresh()
    a.do("add", {"title": "Maya", "date": "2020-02-29", "time": "10:00", "repeat": "birthday"})
    a.do("add", {"title": "Mum and Dad", "date": "2026-03-04", "repeat": "anniversary"})
    assert a.parties(date(2027, 2, 28)) == a.parties(date(2028, 2, 29)) == [("Maya", "birthday")] and not a.parties(date(2027, 3, 1))
    assert a.today(date(2027, 3, 4)) == ["Mum and Dad's anniversary"] and not a.parties(date(2026, 3, 3))
    (e,) = a.between(date(2028, 2, 29), 1)
    assert (e["title"], e["kind"], e["time"]) == ("Maya's birthday", "birthday", "")
    a.do("remove", e["id"])
    a.do("remove", a.between(date(2027, 3, 4), 1)[0]["id"])
    assert not a.data["own"]
    a.do("add", {"title": " Dinner  with family ", "date": "2026-12-25", "time": "19:30"})
    a.do("add", {"title": "Rent", "date": "2026-11-01", "repeat": "monthly"})
    a.do("feed", {"url": "webcal://example.com/work.ics"})
    now = datetime(2026, 12, 25, 16, 0)
    assert [(e["title"], e["kind"]) for e in a.between(now.date(), 1)] == [("Christmas", "holiday"), ("Asha's birthday", "birthday"), ("Meeting", "calendar"), ("Dinner with family", "own")]
    assert a.today(now.date()) == ["Christmas", "Asha's birthday"]
    assert [e["title"] for e in a.next(10, now=now)] == ["Christmas", "Asha's birthday", "Dinner with family", "Rent", "Makar Sankranti", "Rent"]
    assert a.about()["feeds"][0]["name"] == "Work" and "example.com" not in str(a.about())         # the link is a secret
    for op, v in (("add", {"title": "", "date": "2026-12-25"}), ("add", {"title": "x", "date": "soon"}), ("add", {"title": "x", "date": "2026-12-25", "time": "25:00"}), ("country", "mars"),
                  ("feed", {"url": "file:///c:/x"}), ("feed", {"url": "https://example.com/page"}), ("feed", {"url": "https://example.com/broken"}), ("nonsense", 1)):
        with pytest.raises(agenda.CalendarError):
            a.do(op, v)
    # everything is still there after a restart, also without internet
    b = agenda.Agenda(tmp_path, lambda url: 1 / 0)
    assert len(b.between(now.date(), 1)) == 3
    b.refresh()
    assert len(b.between(now.date(), 1)) == 3 and b.about()["feeds"][0]["wrong"]
    b.do("feed_remove", b.data["feeds"][0]["id"])
    b.do("remove", b.data["own"][0]["id"])
    b.do("country", "")
    assert [e["title"] for e in b.between(now.date(), 1)] == []
