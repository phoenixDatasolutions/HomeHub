"""Weather from Open-Meteo (https://open-meteo.com), which needs no account."""
import threading
import time
import urllib.parse

from homehub.addon import Addon, HubError, Setting
from homehub.tools import fetch_json

NAMES = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog", 51: "Light drizzle", 53: "Drizzle", 55: "Drizzle",
         56: "Icy drizzle", 57: "Icy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Icy rain", 67: "Icy rain", 71: "Light snow",
         73: "Snow", 75: "Heavy snow", 77: "Snow", 80: "Showers", 81: "Showers", 82: "Heavy showers", 85: "Snow showers", 86: "Snow showers",
         95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm"}


class Weather(Addon):
    id = "weather"
    name = "Weather"
    about = "Weather now and for the next days. Your city goes to Open-Meteo to get it."
    settings = [Setting("city", "City"), Setting("units", "Units", "choice", "celsius", choices=[["celsius", "°C"], ["fahrenheit", "°F"]])]

    def start(self):
        self.now, self.facts, self.run = None, None, object()
        if self.setting("city"):
            threading.Thread(target=self.watch, args=(self.run,), daemon=True).start()

    def stop(self):
        self.run = None

    def watch(self, run):
        place = None
        while self.run is run:
            try:
                place = place or self.find()
                self.now = self.load(place)
                self.hub.problems.pop(self.id, None)
                self.hub.emit("cards", {})
                wait = 900
            except (HubError, KeyError, IndexError) as e:
                self.hub.problems[self.id], wait = str(e) if isinstance(e, HubError) else "The weather could not be read", 120
            for _ in range(wait):
                if self.run is not run:
                    return
                time.sleep(1)

    def find(self):
        found = fetch_json("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(self.setting("city"))).get("results")
        if not found:
            raise HubError("This city was not found")
        return found[0]

    def load(self, place):
        d = fetch_json("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
            "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto", "forecast_days": 4,
            "temperature_unit": self.setting("units"), "current": "temperature_2m,apparent_temperature,weather_code",
            "hourly": "temperature_2m,weather_code,precipitation_probability",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset"}))
        c, days = d["current"], d["daily"]
        rows = []
        for i, date in enumerate(days["time"][1:], 1):
            rows.append({"text": time.strftime("%A", time.strptime(date, "%Y-%m-%d")),
                         "value": f"{round(days['temperature_2m_max'][i])}° / {round(days['temperature_2m_min'][i])}°",
                         "note": NAMES.get(days["weather_code"][i], "")})
        rain = days["precipitation_probability_max"][0]
        self.facts = {"temp": round(c["temperature_2m"]), "text": NAMES.get(c["weather_code"], ""), "sunrise": days["sunrise"][0][11:16], "sunset": days["sunset"][0][11:16]}
        return {"icon": "weather", "value": f"{round(c['temperature_2m'])}°",
                "text": f"{NAMES.get(c['weather_code'], '')} in {place['name']}, feels like {round(c['apparent_temperature'])}°"
                        + (f". {rain}% chance of rain" if rain else ""), "rows": rows}

    def card(self):
        if not self.setting("city"):
            return {"icon": "weather", "value": "Weather", "text": "Pick your city in the settings", "link": "/settings#weather"}
        return self.now
