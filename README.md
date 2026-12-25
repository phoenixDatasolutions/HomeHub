# Home Hub

Turn an old tablet, phone, TV or laptop into a **digital photo frame**, music player and home screen. It is free, runs on your own computer, needs no account or subscription, and you can build on it.

**[Website and download](https://phoenixdatasolutions.github.io/HomeHub/)**

![A photo frame with a wooden boathouse on a mountain lake, and a large clock over the photo](docs/frame.jpg)

Guides: [old tablet as a photo frame](https://phoenixdatasolutions.github.io/HomeHub/old-tablet-photo-frame.html), [Immich photo frame](https://phoenixdatasolutions.github.io/HomeHub/immich-photo-frame.html), [old phone as a bedside clock](https://phoenixdatasolutions.github.io/HomeHub/old-phone-bedside-clock.html)

## What it does

- **Photo frame** that shows every photo whole, or fills the screen if you like that better. Photos of the same moment are put side by side, and there are four styles: side by side, moving film, cinema and gallery. The clock takes its colour from the photo and changes corners to spare the screen.
- **On this day:** photos from this day in earlier years come by more often, with how long ago it was. Screenshots are left out. Nothing is ever deleted.
- **Music** from your own songs, internet radio, or a pasted Spotify, YouTube Music or YouTube link. Every source is on the music page, with its switch and all it needs. Pick a song on your phone, hear it on the hub.
- **The same controls everywhere:** a tile for the music, the photos, the kiosk phone and the timers on the home page, with play, pause, volume and brightness right on it. Tap it for more. A change on one screen shows on the others. The photos dim at night by themselves.
- **Photos** from a folder, also iPhone photos, videos and Live Photos, from [Immich](https://immich.app), or sent from any phone at home.
- **Timers, alarms, lists and weather** for the whole house.
- **StandBy**, a bedside screen for a phone on its charger: six clock faces in eight colours, red and dim in the dark, black after a while, awake again with a tap, a hand or a bump. It can wake you with a sunrise: the screen slowly gets light before the alarm.
- **Calendar** with your own events, the holidays and festivals of 22 countries, and your Google, Apple or Outlook calendar by its link.
- **World clock** with your own cities, on the home page and the photo frames.
- **Messages** such as "Dinner is ready" on every photo frame, and your own **links** on the home page.
- **Status:** see at once when a device stops answering, the disk is full or the kiosk phone runs low.
- **Printer:** send a PDF or picture from any device.
- **Kiosk phone:** control an Android screen that runs [FreeKiosk](https://github.com/RushB-fr/freekiosk). Its light sensor can keep the photos bright while the lamps are on.

The photo frame and the music player are the core. The photo and music sources and everything else are add-ons: switch off what you do not need, and [write your own](docs/ADDONS.md) in one Python file.

![The home page with the controls for music and photos](docs/home.jpg)

![Six StandBy screens for the bedside](docs/standby.jpg)

## Get it

Install it on a computer that is usually on. Every other screen only needs a browser.

**Windows 10 and 11:** [download HomeHub-windows.zip](https://github.com/phoenixDatasolutions/HomeHub/releases/latest/download/HomeHub-windows.zip), extract it, and double-click **Start Home Hub**. There is nothing else to install. The file is not signed, so Windows may warn you: choose More info, then Run anyway.

**Mac and Linux**, with [Python](https://www.python.org/downloads/) 3.10 or newer:

```
git clone https://github.com/phoenixDatasolutions/HomeHub
cd HomeHub
sh start.sh
```

**Docker**, for a home server or NAS. Set your time zone and photo folders in [compose.yaml](compose.yaml) first:

```
docker compose up -d
```

**One Android phone and nothing else:** [download the app](https://github.com/phoenixDatasolutions/HomeHub/releases/latest/download/HomeHub-android.apk). It is the hub and the screen at the same time. See [android](android/README.md).

## First steps

1. The hub opens in the browser of that computer. In Docker, open port 8090 of the server.
2. **Settings:** give your home a name, pick your city, and switch on the add-ons you want. The sources of photos and music are also on the pages Photos and Music. The top of the page shows the address for your other devices, such as `http://192.168.1.10:8090`.
3. **Photo frame:** open that address on the spare screen, go to Photo frame and tap it for full screen. Set the screen of the device to stay on.
4. **Music:** open the address on your own phone, search or paste a link, and choose which screen plays.

**On an iPhone or iPad**, open Photo frame or the home page in Safari and choose Share, then Add to Home Screen: it opens full screen, like an app. On Android, use Add to Home screen in the browser menu.

**Another device cannot open it?** Both must be on the same Wi-Fi, not the guest network. On Windows, allow Home Hub (Python) through the firewall for private networks.

**Update:** your photos, music and settings always stay. On Windows, close Home Hub, extract the new version and start it. The data is outside the program folder, in `%LOCALAPPDATA%\HomeHub`. Coming from 0.7.2 or older, keep the old version until you have started the new one: it finds the old `data` folder next to itself or in a version beside it, and copies it. With git, run `git pull`. On Android, install the new version over the old one. The settings are backed up every day; put one back at the bottom of the settings page.

## Options

| Option | Meaning |
|---|---|
| `--port 8090` | Another port |
| `--data folder` | Where settings, photos, music and your own add-ons are kept. The default is `data`, and `%LOCALAPPDATA%\HomeHub` for the Windows download |
| `--open` | Open the hub in the browser when it starts |
| `--lock-settings` | Settings can only be changed on the computer itself |
| `--only-this-computer` | Do not answer other devices |
| `--host-name hub.example` | An extra name to open the hub by |

## Good to know

- **Keep it at home.** There is no login, so do not put it on the open internet. [SECURITY.md](SECURITY.md) explains what is protected.
- **YouTube and Spotify** play in their own official players. Adverts and full songs depend on the account the playing browser is signed in to.
- **Sound needs one tap** in most browsers before a page may play it. The hub shows a button when that is so.
- **iPhone photos and videos:** copy them into the photo folder as they are. HEIC photos, MOV and MP4 videos and Live Photos (the photo and its short video with the same name, side by side) all work, always without sound. A screen that cannot play a video shows the next picture instead. On a 32-bit Raspberry Pi there is no ready-made HEIC reader.

## Build on it

Home Assistant, Jellyfin, a doorbell, the bus times: start with [docs/ADDONS.md](docs/ADDONS.md) and the [example](examples/countdown.py). [CONTRIBUTING.md](CONTRIBUTING.md) says how to share it.

MIT licence. Home Hub is not connected to or endorsed by any of the services named here.
