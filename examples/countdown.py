"""An example add-on: how many days until something nice. Copy it to data/addons/ and restart the hub."""
import datetime

from homehub.addon import Addon, HubError, Setting


class Countdown(Addon):
    id = "countdown"
    name = "Countdown"
    about = "Counts the days until a date you are looking forward to."
    settings = [
        Setting("what", "What are you waiting for?", default="Holiday"),
        Setting("day", "Which day?", help="Like 2027-07-14"),
    ]

    def start(self):
        if self.setting("day"):
            self.read_day()             # complain in the settings when the date is wrong

    def read_day(self):
        try:
            return datetime.date.fromisoformat(self.setting("day"))
        except ValueError:
            raise HubError("Write the day like 2027-07-14")

    def card(self):
        if not self.setting("day"):
            return None
        left = (self.read_day() - datetime.date.today()).days
        if left < 0:
            return None
        return {"icon": "clock", "value": "Today!" if left == 0 else f"{left} day" + ("s" if left > 1 else ""), "text": self.setting("what")}
