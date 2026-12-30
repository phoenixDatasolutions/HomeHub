# Home Hub

Turn an old tablet, phone, TV or laptop into a **digital photo frame**, music player and home screen. It is free, runs on your own computer, needs no account or subscription, and you can build on it.

**[Website and download](https://homehub.smitchandarana.com/)** | **[How to use it, with pictures](https://homehub.smitchandarana.com/how-to-use.html)**

![A photo frame with a wooden boathouse on a mountain lake, and a large clock over the photo](docs/frame.jpg)

Guides: [old tablet as a photo frame](https://homehub.smitchandarana.com/old-tablet-photo-frame.html), [Immich photo frame](https://homehub.smitchandarana.com/immich-photo-frame.html), [old phone as a bedside clock](https://homehub.smitchandarana.com/old-phone-bedside-clock.html)

## What it does

- **Photo frame** that shows every photo whole, or fills the screen if you like that better. Photos of the same moment are put side by side, and there are four styles: side by side, moving film, cinema and gallery. Swipe up or down for another style, and to the side for StandBy. The clock takes its colour from the photo and changes corners to spare the screen.
- **On this day:** photos from this day in earlier years come by more often, with how long ago it was. Screenshots are left out. Nothing is ever deleted.
- **Music** from your own songs, internet radio, a search in YouTube Music with playlists, favourites and similar songs, or a pasted Spotify or YouTube link. Your own songs are sorted by folder and artist. Every source is on the music page, with its switch and all it needs. Pick a song on your phone, hear it on the hub.
- **The same controls everywhere:** a tile for the music, the photos, the kiosk phone and the timers on the home page, with play, pause, volume and brightness right on it. Tap it for more. A change on one screen shows on the others. The photos dim at night by themselves.
- **Photos** from a folder, also iPhone photos, videos and Live Photos, from [Immich](https://immich.app), or sent from any phone at home.
- **Timers, alarms, lists and weather** for the whole house. Timers you named and things you bought before come back with one tap.
- **Camera:** see what the camera of the Android hub sees, from the home page. It is off until you switch it on at that device, which shows a sign while somebody looks.
- **Home Assistant:** the Android hub appears there with its sensors and buttons, through MQTT. Off until you switch it on.
- **StandBy**, a bedside screen for a phone on its charger: six clock faces in eight colours, red and dim in the dark, black after a while, awake again with a tap, a hand or a bump. It can wake you with a sunrise: the screen slowly gets light before the alarm.
- **Calendar** with your own events, the holidays and festivals of 22 countries, and your Google, Apple or Outlook calendar by its link.
- **World clock** with your own cities, on the home page and the photo frames.
- **Routines** for morning, evening and good night, with an overview of the day on every photo frame.
- **Birthdays**: the photo frame says "Happy birthday" and shows that person more often.
- **File box** to pass files and texts between phones and computers at home.
- **News** headlines, and a list of the **devices on your network**. Both are off until you switch them on.
- **Messages** such as "Dinner is ready" on every photo frame, and your own **links** on the home page.
- **Status:** see at once when a device stops answering, the disk is full or the kiosk phone runs low.
- **Printer:** send a PDF or picture from any device.
- **Kiosk phone:** when the hub runs on a computer, control an Android screen that runs [FreeKiosk](https://github.com/RushB-fr/freekiosk). Its light sensor can keep the photos bright while the lamps are on.

The photo frame and the music player are the core. The photo and music sources and everything else are add-ons: switch off what you do not need, and [write your own](docs/ADDONS.md) in one Python file.

![The home page: the time over the earth at night, a small glass house, and the controls for music](docs/home.jpg)

![Six StandBy screens for the bedside](docs/standby.jpg)

## Get it

Install it on a computer that is usually on, or use one spare Android phone or tablet as the hub and the screen in one. Every other screen only needs a browser.

**Windows 10 and 11:** [download HomeHub-windows.zip](https://github.com/phoenixDatasolutions/HomeHub/releases/latest/download/HomeHub-windows.zip), extract it, and double-click **Start Home Hub**. There is nothing else to install. The file is not signed, so Windows may warn you: choose More info, then Run anyway.

**Mac**, macOS 11 or newer: download it for an [Apple chip](https://github.com/phoenixDatasolutions/HomeHub/releases/latest/download/HomeHub-mac-apple.dmg) or an [Intel chip](https://github.com/phoenixDatasolutions/HomeHub/releases/latest/download/HomeHub-mac-intel.dmg), and drag Home Hub into Applications. The app is not registered with Apple, so the first time choose Open Anyway in System Settings, Privacy & Security.

**Linux**, 64-bit: download it for a [PC](https://github.com/phoenixDatasolutions/HomeHub/releases/latest/download/HomeHub-linux-x64.tar.gz) or for [ARM](https://github.com/phoenixDatasolutions/HomeHub/releases/latest/download/HomeHub-linux-arm64.tar.gz), extract it and run `./start-home-hub`.

**From the source**, with [Python](https://www.python.org/downloads/) 3.10 or newer:

```
git clone https://github.com/phoenixDatasolutions/HomeHub
cd HomeHub
sh start.sh
```

**Docker**, for a home server or NAS. Set your time zone and photo folders in [compose.yaml](compose.yaml) first:

```
docker compose up -d
```

**One Android phone or tablet and nothing else:** [download the app](https://github.com/phoenixDatasolutions/HomeHub/releases/latest/download/HomeHub-android.apk). It is the hub and the screen at the same time, keeps the screen on, dims it at night and can lock it to Home Hub. For Android 7 and newer. See [android](android/README.md).

## First steps

1. The hub opens in the browser of that computer. In Docker, open port 8090 of the server.
2. **Settings:** give your home a name, pick your city, and switch on the add-ons you want. The sources of photos and music are also on the pages Photos and Music. The top of the page shows the address for your other devices, such as `http://192.168.1.10:8090`.
3. **Photo frame:** open that address on the spare screen, go to Photo frame and tap it for full screen. Set the screen of the device to stay on.
4. **Music:** open the address on your own phone, search or paste a link, and choose which screen plays.

**On an iPhone or iPad**, open Photo frame or the home page in Safari and choose Share, then Add to Home Screen: it opens full screen, like an app. On Android, use Add to Home screen in the browser menu.

**Another device cannot open it?** Both must be on the same network, not the guest Wi-Fi, and the address needs `:8090` at the end.

If the hub opens on its own Windows computer but other devices get no answer, the Windows firewall is most likely blocking it. Windows asks only once. If that question was closed or declined, it keeps blocking and does not ask again:

1. Open **Windows Security > Firewall & network protection > Allow an app through firewall** and choose **Change settings**. Find **Python** or **python.exe**, tick it, and tick **Private** in the same row. If there are several, **Details** shows which one is in your Home Hub folder. If it is not in the list, choose **Allow another app** and pick `app\python\python.exe` in the Home Hub folder.
2. In **Settings > Network & internet**, open your connection and set it to **Private network**.
3. Another security program may have its own firewall. Allow the same file there.

A new version in a new folder may need step 1 again, because Windows remembers the place of the program.

**Update:** your photos, music and settings always stay. From 1.2.0 on, the **Update** button in Settings tells you whether there is a new version, and on Android it installs it too. On Windows, close Home Hub, extract the new version and start it. The data is outside the program folder, in `%LOCALAPPDATA%\HomeHub`. Coming from 0.7.2 or older, keep the old version until you have started the new one: it finds the old `data` folder next to itself or in a version beside it, and copies it. With git, run `git pull`. The Mac app keeps the data in `Library/Application Support/HomeHub` in your home folder, and the Linux download in `~/.local/share/HomeHub`. On Android, install the new version over the old one. The settings are backed up every day; put one back at the bottom of the settings page.

**The Android app is built on [FreeKiosk](https://github.com/RushB-fr/freekiosk)** by Rushb (MIT licence), which looks after the screen, the lock, the camera and the way into Home Assistant. Its licence is in [THIRD-PARTY-NOTICES](android/THIRD-PARTY-NOTICES.md).

## Versions

Every version, the newest first. The [changelog](CHANGELOG.md) has every change, and [All versions](https://homehub.smitchandarana.com/versions.html) has the files to download.

| Version | What it brings |
|---|---|
| **1.2.0**<br>30 December 2026 | **A new look, and one app for the phone or tablet on the wall.** Layers of dark glass over the earth at night, and well-known songs from YouTube now play. The camera on the home page, music that goes on while you look at other pages, swipes between photo frame, StandBy and night, and every setting of the screen in one place, also for Home Assistant. An app for Mac and a download for Linux that need nothing else. Photos by date, songs by folder and artist, and timers and lists that remember. |
| **1.1.0**<br>part of 1.2.0 | **Search YouTube Music.** Type a song or an artist and tap it to play. Playlists, favourites, played lately and similar songs. The photo frame shows the name of the song and its buttons. The code for your other devices is on the home page and the photo frame. Well-known songs that YouTube refused before now play. Also small repairs in StandBy and in the Android app. |
| **1.0.0**<br>25 December 2026 | **A new look, all your music in one place, and updates that keep your data.** A calm design in white and blue with a dark theme, photos shown whole, 24 included photos, and your own songs. The Android app can now be updated without losing anything, and on Windows your photos and settings are kept outside the program folder. |
| **0.7.2**<br>25 December 2026 | **The Android app to download,** as a test version. It also shows a code to join your Wi-Fi. Backups now include the calendar and the looks of StandBy. |
| **0.7.1**<br>25 December 2026 | **The Android app, in testing:** one spare phone is the hub and the display, without a computer. A kiosk phone no longer stays dark after its screen was switched off and on. |
| **0.7.0**<br>25 December 2026 | **The same controls everywhere.** Tiles for music, photos, kiosk phone and timers on the home page, with the main buttons right on them. A change on one screen shows on the others. |
| **0.6.0**<br>25 December 2026 | **Sunrise alarm:** the bedside screen slowly gets light 10, 20 or 30 minutes before the alarm. |
| **0.5.0**<br>25 December 2026 | **On this day:** photos from this day in earlier years come by more often. Screenshots are left out, and the photo folder may hold 30,000 pictures. |
| **0.4.0**<br>25 December 2026 | **iPhone photos, videos and Live Photos** play on the photo frame just as they come from the phone. |
| **0.3.0**<br>25 December 2026 | **Calendar and StandBy.** Your events with the holidays of 22 countries, and a bedside screen with six clock faces, widgets, timers, alarms and snooze. |
| **0.2.0**<br>25 December 2026 | **Control from any device.** Brightness, volume and night for every photo frame, plus a world clock, messages, links, a status page, a sleep timer and daily backups. |
| **0.1.1**<br>24 December 2026 | **Like an app on an iPhone or iPad:** opened from the home screen, the hub fills the screen and has its own icon. |
| **0.1.0**<br>24 December 2026 | **The first version:** photo frame, music, timers, lists, weather, kiosk phone and printer, for Windows, Mac, Linux and Docker. |

Take the newest one: only it gets repairs. How to update is under [First steps](#first-steps).

## Options

| Option | Meaning |
|---|---|
| `--port 8090` | Another port |
| `--data folder` | Where settings, photos, music and your own add-ons are kept. The default is `data`, `%LOCALAPPDATA%\HomeHub` for the Windows download, and the folders under [First steps](#first-steps) for Mac and Linux |
| `--open` | Open the hub in the browser when it starts |
| `--lock-settings` | Settings can only be changed on the computer itself |
| `--only-this-computer` | Do not answer other devices |
| `--host-name hub.example` | An extra name to open the hub by |

## Good to know

- **Keep it at home.** There is no login, so do not put it on the open internet. [SECURITY.md](SECURITY.md) explains what is protected.
- **YouTube Music** can be searched without a key or an account. The hub asks the same address as the website of YouTube Music. YouTube does not document it and its rules for developers do not allow it, so it can stop working at any time. Pasted links play without it.
- **The video of YouTube on the photo frame** has a setting: Video of YouTube on the photos. While it is off, the photos cover the video until you tap the name of the song. YouTube's rules want its player in view.
- **YouTube and Spotify** play in their own official players. Adverts and full songs depend on the account the playing browser is signed in to.
- **Sound needs one tap** in most browsers before a page may play it. The hub shows a button when that is so.
- **iPhone photos and videos:** copy them into the photo folder as they are. HEIC photos, MOV and MP4 videos and Live Photos (the photo and its short video with the same name, side by side) all work, always without sound. A screen that cannot play a video shows the next picture instead. On a 32-bit Raspberry Pi there is no ready-made HEIC reader.

## Build on it

Jellyfin, a doorbell, the bus times: start with [docs/ADDONS.md](docs/ADDONS.md) and the [example](examples/countdown.py). [CONTRIBUTING.md](CONTRIBUTING.md) says how to share it.

MIT licence. Home Hub is not connected to or endorsed by any of the services named here.
