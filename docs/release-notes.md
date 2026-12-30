Home Hub: a photo frame, music player and home screen for a spare phone, tablet, TV or laptop.

**Windows:** download `HomeHub-windows.zip`, extract it and double-click **Start Home Hub**. Nothing else to install. It is not signed, so Windows may warn you: choose More info, then Run anyway. `SHA256SUMS.txt` lets you check the file.

**Android phone or tablet:** download `HomeHub-android.apk` on the phone and open it. It is the hub and the screen at the same time, without a computer, for Android 7 and newer. Android asks whether your browser may install apps: allow it for this once. Later versions install over it and keep everything. Do you have the test version 0.7.2? It is an app of its own, so remove it yourself. That deletes the photos and settings inside it.

**Mac,** macOS 11 or newer: download `HomeHub-mac-apple.dmg` for an Apple chip or `HomeHub-mac-intel.dmg` for an Intel chip, and drag Home Hub into Applications. It is not registered with Apple, so the first time choose Open Anyway in System Settings, Privacy & Security.

**Linux,** 64-bit: download `HomeHub-linux-x64.tar.gz` for a PC or `HomeHub-linux-arm64.tar.gz` for ARM, extract it and run `./start-home-hub`.

**Docker:** see [the guide](https://github.com/phoenixDatasolutions/HomeHub#get-it).

New in 1.2.0:
- **A new look:** dark glass over the earth at night, with your home in the middle. The clock and the controls move a little, so that nothing burns into the screen.
- **Well-known songs from YouTube play.** YouTube refused most of them in 1.0.0.
- **An Update button** in Settings. On Android it loads and installs the next version.
- **Photos from an iPhone** are the right way up.
- **One Android app** that is hub, screen and kiosk in one, built on FreeKiosk. It installs over the version before and keeps everything.
- **The camera** of the Android hub on the home page. Off until you switch it on at that device, also for Home Assistant.
- **An app for Mac and a download for Linux** that need nothing else.
- **Swipe** between the photo frame, StandBy and the night, and between the photo styles. The music goes on.
- **Home Assistant:** the Android hub appears there through MQTT, when you switch it on.
- **Photos by date,** songs by folder and artist, and timers and lists that remember.

Also new since 1.0.0, from 1.1.0:
- **Search YouTube Music:** type a song or an artist on the music page and tap it to play.
- **Playlists, favourites, played lately** and similar songs that keep the music going.
- **Photo frame:** the name of the song and its buttons in a corner. Tap the name for the large player.
- **The code for your other devices** is on the home page, and on the photo frame and StandBy after a tap.
- **Fixed:** in StandBy on a phone, the edge of the buttons for timer, stopwatch and alarms was cut off a little in some minutes.
- **Fixed:** in the Android app, the codes for other devices come when the hub is ready for them.

New in 1.0.0:
- **A new look,** calm and minimal, in white and blue, with a dark theme that follows your device.
- **Whole photos:** the photo frame no longer cuts off the edges of your photos.
- **Included photos:** 24 photos of planes and landscapes, free for every use (CC0), until you add your own.
- **Your own songs:** choose music on your phone, and it plays on every screen, also without internet.
- **All your music in one place:** the music page shows every source, with its switch and all it needs. The same goes for photos.
- **Updates keep everything:** on Windows, photos, music and settings are now outside the program folder. The Android app can be updated without losing anything, too.

New in 0.7.2:
- **The Android app can be downloaded,** as a test version.
- Backups now have the calendar and the looks of StandBy too.
- Pages bridge a short gap in the Wi-Fi without an error.
- StandBy held upright: the digits stay in the middle, and the 6 and 9 have a smooth curve.

New in 0.7.1:
- **Fixed:** after switching the screen of a kiosk phone off and on, it could stay dark. The light now comes back as it was.

New in 0.7.0:
- **The same controls everywhere:** the home page has a tile for the music, the photos, the kiosk phone and the timers, with the main controls right on it. Tap a tile for its page, with the same controls and more. A change on one screen shows on the others.

**To update on Windows:** keep the old version until you have started the new one. It finds your photos, music and settings when both are side by side, or when you put the old folder `data` next to the new **Start Home Hub**. It copies them to a safe place outside the program folder and leaves the original as it is. From then on, updates need nothing from you.

**With git or Docker:** your data stays where it is.

Keep it on your home network: there is no login. This is an early version, so please [report what does not work](https://github.com/phoenixDatasolutions/HomeHub/issues).
