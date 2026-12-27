"""A calendar: own events, public holidays and festivals, and calendars from Google, Apple or Outlook."""
import os
from datetime import date

from homehub.addon import Addon, HubError, route
from homehub.agenda import Agenda, CalendarError
from homehub.tools import fetch


class Calendar(Addon):
    id = "calendar"
    name = "Calendar"
    about = "Your own events, holidays and festivals, and calendars from Google, Apple or Outlook."
    page = "calendar.html"

    def start(self):
        self.agenda = Agenda(os.path.join(self.hub.dir, "calendar"), fetch, self.changed)
        self.agenda.start()

    def stop(self):
        self.agenda.stop()

    def changed(self):
        self.hub.emit("cards", {})
        self.hub.emit("today", {"today": self.hub.today()})
        self.hub.emit("photos", {})                 # on a birthday, photos of that person come up more often

    def today(self):
        wishes = {f"{name}'s {kind}": f"Happy {kind}, {name}" for name, kind in self.agenda.parties()}
        return [wishes.get(t, t) for t in self.agenda.today()]

    def celebrated(self):
        return [name for name, _ in self.agenda.parties()]

    def trouble(self):
        a = self.agenda
        return next((f"{f['name']} does not answer" for f in a.data["feeds"] if f["id"] in a.wrong), "")

    def card(self):
        special, coming = self.agenda.today(), self.agenda.next(6)
        now = date.today()

        def when(e):
            n = (date.fromisoformat(e["day"]) - now).days
            day = "Today" if n == 0 else "Tomorrow" if n == 1 else date.fromisoformat(e["day"]).strftime("%A") if n < 7 else date.fromisoformat(e["day"]).strftime("%d %b").lstrip("0")
            return day + (", " + e["time"] if e["time"] else "")
        rows = [{"text": e["title"], "value": when(e)} for e in coming if not (e["title"] in special and e["day"] == now.isoformat())]
        return {"icon": "calendar", "value": " and ".join(self.today()[:2]) or "Calendar", "text": "" if rows else "Nothing is planned", "rows": rows[:4]}

    @route("GET", "month")
    def month(self, req):
        try:
            first, days = date.fromisoformat(req.query.get("from", "")), max(1, min(100, int(req.query.get("days", 42))))
        except ValueError:
            raise HubError("Pick a month")
        if not 1971 < first.year < 2100:
            raise HubError("Pick a month between 1972 and 2099")
        return {"events": self.agenda.between(first, days), "about": self.agenda.about()}

    @route("POST", "do")
    def do(self, req):
        b = req.json()
        try:
            self.agenda.do(b.get("op"), b.get("value"))
        except CalendarError as e:
            raise HubError(str(e))
