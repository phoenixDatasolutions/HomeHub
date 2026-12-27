# Changelog

Repository: [phoenixDatasolutions/HomeHub](https://github.com/phoenixDatasolutions/HomeHub). New work happens on a branch of its own and comes to `main` with each version. A short description of each version is in the [README](README.md#versions).

## 1.3.0, in preparation

### Added

- **Several phones and tablets, one hub.** A phone or tablet with the Android app can become a screen of another Home Hub: on the main hub open Screens, press "Add a screen", and scan the code with the other device. The page Screens then shows its battery and controls its brightness, volume and what it shows. The photos, lists and settings of the device itself stay, and on its page "This phone" it becomes its own hub again. Before it joins, it says which alarms, timers and routines rest in that time.
- The screen finds the main hub again by itself when the router has given that one another address.
- The functions of the device can no longer be used by other apps on it, also when no key is set.

## 1.2.0, in preparation

### Added

- **A new look: layers of glass in ambient light.** The home page shows your home from above: a small house of glass over the turning earth at night, with one of your photos in its window and lines of light to the cities of your world clock. The way of the sun shows how far the day is. There is one look now, and it is dark: the light colours are gone. Settings, Home can show your photos instead of the earth.
- **Protection against burn-in** on OLED screens: the clock, the player and the menu wander from side to side, a little further every minute.
- **The camera of the phone on the home page.** One tap for the front or the back camera, and one tap from one to the other. It is off until you switch it on at the phone, and the phone shows a sign with Stop while somebody looks.
- **An Update button** in Settings. In the Android app it loads the new version over Wi-Fi, checks it, and Android asks you before it goes over the old one. Photos and settings stay. You can also put a version in the File box from another device and install it on the phone. On a computer the button shows whether there is something newer. Nothing is looked up before you tap.
- **Turning the phone** gives the photos on the frame their new places at once. Before, two photos could stay above each other in a narrow strip for a while.
- Repaired: photos of a birthday, of this day in other years and favourites also come more often in the Cinema style.
- Repaired: a quick second swipe also leads from StandBy back to the photos. Before, it did nothing while the page was still gliding into its place.
- Repaired: while the menu of the photo frame is open, the photo stays, also in the moving film. Before, the next one could slide in, and "Hide this photo" then hid that one. The same happened when the bars of Android came up with the tap and changed the size of the page.
- Repaired: on the photo frame, a video could lie over the button that starts it, for 20 minutes at a time. And a page whose controls did not arrive, because the Wi-Fi dropped just then, loads again by itself.
- **Music goes on** when you leave the photo frame for the home page, the music page or the settings of the phone that runs the hub.
- **Swipe on the photo frame**: to the side for StandBy and the night, up or down for another photo style. The music goes on.
- **Settings of this device**: brightness, screensaver, waking by movement, times for a dark screen, lock, PIN, other pages and apps, printing and more, in Settings on the phone and in the look of Home Hub.
- **Home Assistant**: the phone appears there with its sensors and buttons through MQTT, or answers its commands. Both are off until you switch them on.
- **An app for Mac**, for Apple and Intel chips, and **a download for Linux**, for PCs and ARM computers such as a Raspberry Pi. There is nothing else to install, and updates keep your photos, music and settings.
- **Photos by date**: a setting shows them from the oldest to the newest instead of mixed.
- **Your own songs by folder and by artist** on the music page, or all of them mixed.
- **Timers you named come back**: one tap starts "Pasta" with the same time again.
- **Lists remember**: something you bought before comes back when you add it again, instead of standing there twice. The home page shows the shopping list and the to-do list apart from each other.
- A new world clock: a small round clock for each city, full while it is day there and empty at night.
- **Hide a photo, or make it a favourite**, right on the photo frame: tap the photo, then the button. A hidden photo is gone from every screen, is never deleted, and comes back from the Photos page.
- **Favourites and new photos come up more often.** New are the photos of the last 7 days. You can switch it off.
- **Routines**: Morning, Evening and Good night set light, music and volume in one go, at a set time or with one tap on the home page. Nothing starts by itself until you switch it on.
- **The overview of the day** on every photo frame: the date, the weather, holidays, your calendar and your to-do list. The hub phone can read it out, when you switch that on.
- **Other photos on every screen**: tap the photo frame and pick an album for this screen. Every folder inside your photo folder is an album.
- **Birthdays and anniversaries** in the calendar. On the day, the photo frame says "Happy birthday, Maya", and photos of Maya come up more often: photos with the name in their caption and, from Immich, photos of that person.
- **Captions**: write a few words under a photo on the Photos page. Photos from Immich bring their description along.
- **File box**: put a file or a text in on one device and take it out on another. Everything stays on the hub.
- **News**: headlines from the newspapers you pick, on the home page and in the overview of the day. Off until you switch it on.
- **Devices on the network**: which devices are at home, and a note when a new one turns up. Off until you switch it on. It needs a hub on a computer, because Android does not allow it.
- **Speed of the internet**: measure it with one tap on the Status page.
- **Turn a photo** with one tap, on the Photos page. For portraits that earlier versions laid on their side.
- **Removed photos can come back** for 30 days. Before, they were deleted at once.
- **Only good photos from your folder**: blurry and very dark ones, pictures of papers, and all but the best of the same picture stay off the photo frame. Nothing is changed or deleted, photos you added yourself are always shown, and you can switch it off.

### Changed

- The Android app is now built on [FreeKiosk](https://github.com/RushB-fr/freekiosk) by Rushb (MIT licence). It is one app, with one look.
- The clock of StandBy stays on one line when the phone stands upright.

### Fixed

- **Photos you add are the right way up.** Portraits from an iPhone and many other phones lay on their side. Photos that were added before stay as they were saved: turn them with one tap on the Photos page.
- On a Mac the hub answers at once when you share it with other devices. It could take more than a minute.
- A quick swipe on the photo frame counts on a slow or busy device too.
- The front and the back camera could not be switched without stopping first.
- The pages of StandBy did not follow a finger to the side.
- When another Home Hub already runs on the phone, the app says so and offers to try again.
- The photo frame and StandBy load again by themselves when a part of the page did not arrive.
- "Previous photo" works on the moving strip of photos.
- Songs from YouTube Music start at once when the player page on the website cannot be reached. Each one waited six seconds.
- A screen that may not make a sound yet says so when a timer or an alarm rings: tap it once, then it can ring too.

## 1.1.0, part of 1.2.0

### Added

- **Search YouTube Music**: type a song or an artist on the music page and tap a result to play it, or the plus to put it at the end of the list. It needs no key and no account. What you search for goes to YouTube Music. Google does not document this search and may change it; pasted links play without it.
- **Playlists of YouTube Music**: choose Playlists above the results, open one and play all of it, or only the songs you like.
- **Keep going with similar songs**: when the last song of the list plays, songs that fit follow it. The switch is under the list.
- **Favourites and Played lately** on the music page. The heart keeps a song or a playlist. An alarm can start your favourites when you stop it.
- **The song on the photo frame**: its name and the buttons in the corner across from the clock. Tap the name for the large player with the cover or the video, the position and the next song. A setting shows the video all the time.
- **The code for your other devices** is on the home page, and on the photo frame and StandBy after a tap. It also works when a computer runs the hub.
- Remove one song from the list, and see how long a song is.
- Search results stand under the name of the source they come from. When YouTube Music is switched off, the search offers to switch it on.

### Fixed

- **Well-known songs play from YouTube Music.** YouTube refused most of them, because the page around its player had only a number for an address. The player now has a page of its own at an address with a name: on the device that runs the hub it is that device, and for other screens it is a page on the website of Home Hub.
- Songs have the name of the song, not the title of the video, also when you paste a link.
- The list, the place in it, the favourites and what was played stay after a restart.
- Music waits while a timer, an alarm or a message rings, and goes on afterwards.
- When the page that plays is closed and the photo frame is opened instead, the song goes on there, at the same place. It used to say "playing" and stay silent. When no page plays any more, the hub shows a pause after half a minute.
- **Next pressed while a song was still loading** left the page that plays waiting for ever, and no song started on it any more. A pause pressed at that moment holds now, too.
- A song that has not started after ten seconds is not hidden any more: the photo frame shows the video and a button to start it, and the other devices say that it has not started. YouTube may be waiting for a tap or showing an advert.
- A song that does not start is skipped after a while, and after a few of them the music stops and says so.
- On a slow device, the buttons on the home page and on the Photos page could jump away while the page was still loading. They stay in their place now.
- An alarm or a timer that began to ring while the photo frame was fetching its photos could vanish from it and fall silent. It keeps ringing now.
- A timer that was started while the Timers page was loading could be missing on it, and a cancelled one could come back.
- StandBy: on a phone, the edge of the buttons for timer, stopwatch and alarms was cut off by up to 5 pixels in some minutes. The page moves a little every minute to protect the screen, and now there is room for it.
- Android app: after you let the other devices use the hub, the codes and the Wi-Fi form come when the hub has started again for them, and not a moment before.
- The words of the menu stay inside it on phones with a wide font, and StandBy shows all its buttons on a small phone.

### Changed

- A song you tap in a search plays at once, and the songs you added before stay after it. It used to replace the list.
- The hub needs one more small package, segno, to draw the code.
- The guide, the readme and the "Read me" of the Windows version say what to do when the Windows firewall keeps other devices away.
- The tests measure StandBy at both ends of its movement, clean up when they fail, and start a new virtual phone when one crashes.

## 1.0.0, 25 December 2026

### Added

- **A new look**: white cards on a very pale blue by day, deep navy by night, and one clear blue for everything you can touch. The menu is at the bottom of a phone, near the thumb, and at the side of a wide screen. The logo has the same colors.
- **Colors**: a new setting for light, dark or automatic. Automatic follows the device you look at.
- **Whole photos**: the photo frame and StandBy show photos without cutting off their edges, and choose photos that fill the screen together. Switch off "Show whole photos" in the settings to have them fill the screen as before. The home page does not cut much off a photo either.
- **Included photos**: 24 photos of planes and landscapes, so that a new photo frame is never empty. They make room as soon as there are photos of your own, or stay next to them if you like. All are free for every use (CC0), and a page in the settings names who took them.
- **Your own songs**: choose music on your phone, and the hub keeps a copy. It plays on every screen and without internet.
- **All your music in one place**: the music page shows every source in a line, with its switch. A tap opens what it needs right there: add songs or a station, open Spotify or YouTube Music, paste a link. A pasted link offers to switch its source on. On a phone that lies on its side, the player and all sources fit on the screen together. The page with your photos works the same way, and also has the settings of the photo frame.
- **Windows: updates never take your data along.** Photos, music and settings are now in `%LOCALAPPDATA%\HomeHub`, outside the program folder. A folder `data` from an older version, next to the program or in a version beside it, is copied once and every file is compared. The original is never changed or deleted. When there are two sets of data, the hub asks which one to use, never mixes them, and keeps the other.
- **Android app: a version that updates.** It is signed with a key of its own, so the next versions install over it and keep your photos and settings.

### Fixed

- Android app: after the hub had been the home screen of the phone, buttons such as "Photo frame" could do nothing.
- Android app: a folder that Android keeps closed no longer looks like an empty one. The hub says so.
- Android app: "Choose photos" and "Choose music" could do nothing until the app was started again, when the page had changed while Android's list of files was open.
- Android app: the return to the photo frame after five minutes waits while you choose files, and while they are sent.
- Android app: "Choose music" starts in the Music folder of the phone, and no longer with an empty list.
- Android app: "This page" can be chosen as the start page again.
- Android app: switching off "Let the other devices on this Wi-Fi use the hub" also cuts off devices that are connected at that moment. They could go on using the hub. The settings page shows the change at once, too.
- Home page: a tap on the word "Photos" opens the page where you add photos, like a tap on the rest of that tile. It opened the photo frame.
- The hub notices within two seconds that a photo frame has been closed. It could take half a minute, and music could go to the closed frame.
- Music that was started before a photo frame was open now plays on the first frame that opens. It stayed silent.
- Quick taps on the controls keep their order. A Play right after a Pause could arrive first, and then the music was off.

### Changed

- The settings page has the add-ons in groups: music, photos and the rest. On the computer the hub runs on, it also says where your data is.
- When nothing can play yet, the music page offers to play on the device in your hand.
- Settings save themselves when you change them, and the settings of an add-on open with a tap. Addresses, folders and keys still have a Save button.
- The Android app follows the light and dark theme of the phone.
- Android app: the start page says that a phone with a PIN starts the hub after you have unlocked it once.
- The tests use less of the computer they run on, and stop by themselves when they hang.

## 0.7.2, 25 December 2026

### Added

- **The Android app can be downloaded** with each release, as a test version.
- Android app: a code to join the Wi-Fi next to the code of the remote. The password is typed once, stays on the phone and is in no backup.

- Settings, and the start page of the Android app, say who made it.

### Fixed

- Android app: the code with the address was invisible.
- Backups now have the calendar and the looks of StandBy too. Restoring one no longer makes an old timer ring.
- The settings page only shows an address for other devices when they can really use it.
- A page asks again for a moment when the hub does not answer, before it shows an error.

### Changed

- StandBy held upright: the digits stay in the middle when there is a 1 between them, and the 6 and 9 have a smooth curve.
- The large photo on the home page has the same corners as the tiles next to it.

## 0.7.1, 25 December 2026

### Added

- **Android app, in testing.** One spare phone or tablet is the hub and the display, with no computer and without FreeKiosk. It starts by itself after a restart, and the other devices at home get in only when you allow it. GitHub builds it and tries it on virtual phones with Android 8, 11 and 16. See [android](android/README.md).

### Fixed

- After switching the screen of a kiosk phone off and on, it could stay dark. The light now comes back as it was, and the button shows that the screen is off. FreeKiosk without extra rights only turns its light to 0.

## 0.7.0, 25 December 2026

### Added

- **The same controls everywhere.** The home page has a tile for the music, the photos, the kiosk phone and the timers, with the main controls right on it. Tap a tile to open its page: the same controls are there, with more below. StandBy and the small player on the photo frame use them too. A change on one screen shows on the others.
- The music has everything in one place: previous, play, pause, next, the position in the song, volume and mute.
- The photos have a page of their own, with previous, pause, next, brightness and night, and the photos you added.
- For other hubs and add-on pages: `/web/controls.js` draws the controls, see [ADDONS.md](docs/ADDONS.md).

### Changed

- The kiosk phone shows a new brightness or volume on every screen at once.

### Fixed

- The hub could stop looking at the kiosk phone when it asked before StandBy had started.

## 0.6.0, 25 December 2026

### Added

- **Sunrise alarm**: 10, 20 or 30 minutes before an alarm, StandBy slowly turns from black over deep red to a bright morning sky. The light of a kiosk phone goes up with it, and afterwards goes back to how it was. Off until you choose it in the settings of StandBy, for each screen.

## 0.5.0, 25 December 2026

### Added

- **On this day**: photos of this day in earlier years come by more often, with "3 years ago today" on them. When there are none, those of the same week. Immich looks through the last 15 years for them.
- **Screenshots are left out** of the photo folder and Immich. They are recognised by their name, by the note phones put in them, or by the shape of a phone without a camera behind it. Photos you add on purpose are always shown. Can be switched off.
- The photo folder may now hold 30,000 pictures. The frame gets 3,000 of them, others every day.

## 0.4.0, 25 December 2026

### Added

- **iPhone photos, videos and Live Photos** from the photo folder. HEIC photos are shown like any other, videos play now and then without sound, and Live Photos move for a moment. Each can be switched off in the settings. The Windows download has everything in it.
- Photo add-ons can give videos with `video()`.

## 0.3.0, 25 December 2026

### Added

- **Calendar**: your own events, holidays and festivals of 22 countries, and calendars from Google, Apple or Outlook by their iCal link. The home page shows what is next, and the photo frames show the festival or holiday of today under the date.
- **StandBy**: a bedside screen for a phone or tablet on its charger. Six clock faces to swipe between (digital, floating, flip, analog, sun, words) in eight colours, with the date, the festival of the day, the weather and the next alarm. In the dark it turns red and dim, by the light sensor of a kiosk phone. It can go black after a while and wakes with a tap, a hand over the phone, a bump or a lamp.
- **StandBy widgets**: swipe left for two widgets next to each other: clock, month with the next event, weather now, the next hours with rain, world clock, to-do list to tick off, air quality with sunrise and sunset. One swipe further are your photos with a clock.
- **StandBy timers, stopwatch and alarms**: large while they run, and the running timer is also under every clock face. An alarm or a message covers the whole screen, also when it was black.
- **Snooze**: "10 more minutes" next to Stop, in StandBy and on the photo frames.
- **Music and battery in StandBy**: a card with the song, its picture and large buttons for previous, pause and next, and a battery ring that also fills the screen for a moment when the kiosk phone is put on its charger. The song that plays is under the clock as well.

### Fixed

- When the hub refuses a request, the reason now always arrives. Windows sometimes cut the connection first.
- StandBy no longer wakes for a moment because the phone was moved before the screen went black.

## 0.2.0, 25 December 2026

### Added

- **Controls on the home page** for every open photo frame: brightness, music volume, mute, pause, next and previous photo.
- **Night button.** Night by hand ends by itself in the morning, and "no night" ends when the next night begins, so nothing stays dark all day.
- Choose how dark the night is: slightly dim, dim, very dark or black.
- **Kiosk phone:** see its values live, switch its screen off and on, let its brightness follow the room, and let it say something out loud.
- **Light sensor:** photos on the kiosk phone stay bright at night while the lamps are on. Open the frame from the Kiosk phone page to use this.
- The kiosk phone can turn its own screen light down at night and put it back in the morning. Off until you switch it on in the settings.
- **Status:** open screens, disk space, the internet connection and any device you want to watch, such as a router or camera. The home page puts what needs attention at the top.
- Add-ons can report trouble with `trouble()`. The kiosk phone does so when its battery is low, hot or it stops answering.
- **Messages:** show "Dinner is ready" or your own text on every photo frame, from any device. An alarm that is ringing underneath comes back afterwards.
- **Links:** your own buttons on the home page for the camera, the router or any other page.
- **Sleep timer:** music fades out and stops after 15 to 90 minutes. The volume is back to normal next time.
- **Backups:** settings, lists and keys are saved every day in `data/backups`, the last 14 are kept, and the settings page puts one back. Photos and music are not included.
- **World clock** on the home page and the photo frames, starting with Ahmedabad, New York, Los Angeles and London. Search, add, remove and reorder up to eight cities in the settings. Summer time is always right, and it says when it is yesterday or tomorrow there.
- Add-ons can put clocks on the photo frames with `clocks()`, and use a list of cities as a setting.
- **Tests** page (switch it on in Settings): every feature with its tests, what failed and why, pictures of the screens, and a simulator that shows any page at the size of a phone, tablet, photo frame, computer or TV.
- `python tools/run_tests.py` runs all tests in parts at the same time. New tests use the pages in a real browser, with a pretend phone.

### Fixed

- Pages that load on several devices at once no longer lose parts of themselves. The hub refused connections when more than five arrived together.
- A seventh open tab in one browser no longer hangs. Tabs in the background let go of their connection.
- Number settings have limits, so the night can no longer start at hour 99, and an empty field gives a clear message.
- Text in place of a number no longer gives "Something went wrong".
- The kiosk phone no longer shows "None%" when it does not know its battery.
- The song bar on the photo frame no longer covers the clock on narrow screens.
- The kiosk phone no longer stays dark when automatic brightness comes back in the morning.
- Status also warns when the storage of the kiosk phone is almost full.
- The photo frame was a few pixels wider than the screen, which showed as a light line at the edge of touch screens.

## 0.1.1, 24 December 2026

### Added

- **Like an app on an iPhone or iPad**: added to the home screen, the hub opens full screen with its own icon.

## 0.1.0, 24 December 2026

### Added

- **The first version**: photo frame, music, timers, lists, weather, kiosk phone and printer, for a spare phone, tablet, TV or laptop. With a Windows download, and starters for Mac, Linux and Docker.
