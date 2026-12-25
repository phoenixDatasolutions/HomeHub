# Contributing

Thank you for helping. The easiest way to add something is an add-on: see [docs/ADDONS.md](docs/ADDONS.md).

```
git clone https://github.com/phoenixDatasolutions/HomeHub
cd HomeHub
python -m pip install -e ".[dev]"
python tools/run_tests.py        # everything, in parts at the same time; needs Chrome, Edge or Chromium for the screens
python -m pytest -k night        # some of them
python -m homehub --only-this-computer
```

Before you send a pull request:

- Run the tests, and add one for what you changed.
- Keep it light. New dependencies need a good reason: the hub should run on an old laptop or a Raspberry Pi.
- Build pages with `h()` from `hub.js`. Never put text from a person or a service into `innerHTML`.
- Use official players for music services, and official APIs where there is one that people can use without a key of their own. Add-ons that download or remove adverts will not be accepted.
- There are two exceptions, and we say so openly. The photo frame can cover the video of YouTube with the photos (the setting "Video of YouTube on the photos"), although YouTube's rules want its player in view. And the search in YouTube Music asks the same address as the website of YouTube Music. YouTube does not document it, its rules for developers do not allow it, and it can stop working at any time. `SEARCHES = False` in `homehub/addons/youtube.py` builds a hub without it. Please do not add more exceptions.
- Leave out keys, addresses and photos of your own home.

Ideas that are waiting for someone: Home Assistant, Jellyfin or Navidrome music, search in Spotify, a calendar, translations.
