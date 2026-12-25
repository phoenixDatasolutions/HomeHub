"""The time in other cities, on the home page and on the photo frames. The browser does the sums, so summer time is always right."""
from homehub.addon import Addon, Setting

CITIES = [{"name": "Ahmedabad", "region": "India", "zone": "Asia/Kolkata"},
          {"name": "New York", "region": "US Eastern", "zone": "America/New_York"},
          {"name": "Los Angeles", "region": "US Pacific", "zone": "America/Los_Angeles"},
          {"name": "London", "region": "United Kingdom", "zone": "Europe/London"}]


class Clocks(Addon):
    id = "clocks"
    name = "World clock"
    about = "The time in other cities, on the home page and on the photo frames."
    settings = [Setting("cities", "Cities", "cities", CITIES, help="The name you search for goes to Open-Meteo to find the city."),
                Setting("frame", "Show on the photo frames", "toggle", True)]

    def card(self):
        rows = [{"text": c["name"], "note": c["region"], "zone": c["zone"]} for c in self.setting("cities")]
        return {"icon": "globe", "value": "World clock", "text": "" if rows else "Add a city in the settings", "rows": rows, "link": "/settings#clocks"}

    def clocks(self):
        return self.setting("cities") if self.setting("frame") else []
