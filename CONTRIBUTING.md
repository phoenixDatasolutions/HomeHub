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
- Use official players and APIs for music services. Add-ons that download, strip adverts or get around a service's rules will not be accepted.
- Leave out keys, addresses and photos of your own home.

Ideas that are waiting for someone: Home Assistant, Jellyfin or Navidrome music, search in YouTube and Spotify, a calendar, translations.
