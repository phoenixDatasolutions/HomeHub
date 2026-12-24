# Home Hub

Turn a spare phone, tablet, TV or old laptop into a photo frame, music player and home screen. It runs on your own computer, needs no account, and you can build on it.

![Three photos side by side with a large clock](docs/frame.jpg)

## What it does

- **Photo frame** that fills the whole screen. Photos of the same moment are put side by side, and there are four styles: side by side, moving film, cinema and gallery. The clock takes its colour from the photo, dims at night and changes corners to spare the screen.
- **Music** from a folder, internet radio, or a pasted YouTube, YouTube Music or Spotify link. Pick a song on your phone, hear it on the hub.
- **Photos** from a folder, from [Immich](https://immich.app), or sent from any phone at home.
- **Timers, alarms, lists and weather** for the whole house.
- **Printer:** send a PDF or picture from any device.
- **Kiosk phone:** control an Android screen that runs [FreeKiosk](https://github.com/RushB-fr/freekiosk).

All of these are add-ons. Switch off what you do not need, and [write your own](docs/ADDONS.md) in one Python file.

![The home page with lists and timers](docs/home.jpg)

## Start

You need [Python](https://www.python.org/downloads/) 3.10 or newer.

```
git clone https://github.com/phoenixDatasolutions/HomeHub
cd HomeHub
python -m pip install Pillow
python -m homehub
```

It prints an address such as `http://192.168.1.10:8090`. Open that on any device at home:

1. **Settings:** pick your folders and switch on the add-ons you want.
2. **Photo frame:** open it on the screen that hangs on the wall or stands in the kitchen, and tap it for full screen.
3. **Music:** open it on your phone, and choose which screen plays.

If other devices cannot open it, allow Python through the firewall of the computer for private networks.

| Option | Meaning |
|---|---|
| `--port 8090` | Another port |
| `--data folder` | Where settings, photos and your own add-ons are kept. The default is `data` |
| `--lock-settings` | Settings can only be changed on the computer itself |
| `--only-this-computer` | Do not answer other devices |
| `--host-name hub.example` | An extra name to open the hub by |

## Good to know

- **Keep it at home.** There is no login, so do not put it on the open internet. [SECURITY.md](SECURITY.md) explains what is protected.
- **YouTube and Spotify** play in their own official players. Adverts and full songs depend on the account the playing browser is signed in to.
- **Sound needs one tap** in most browsers before a page may play it. The hub shows a button when that is so.
- **iPhone photos** in HEIC format are not shown from a folder. Photos you send from the phone itself usually arrive as JPEG.

## Build on it

Home Assistant, Jellyfin, a doorbell, the bus times: start with [docs/ADDONS.md](docs/ADDONS.md) and the [example](examples/countdown.py). [CONTRIBUTING.md](CONTRIBUTING.md) says how to share it.

MIT licence. Home Hub is not connected to or endorsed by any of the services named here.
