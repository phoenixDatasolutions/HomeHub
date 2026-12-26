# The Android app

One app: [FreeKiosk](https://github.com/RushB-fr/freekiosk) with the hub inside it. FreeKiosk looks after the device: light, sound, screensaver, waking by movement, camera, locking the device, other apps. The hub looks after the home: photos, music, timers, StandBy and the pages. FreeKiosk is by Rushb and others, under the MIT licence: see [LICENSE](LICENSE) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). It was taken over at version 2.2.1-beta.3 (commit 9b207af).

| Where | What |
|---|---|
| `src/homehub.tsx` | Waits for the hub, gives FreeKiosk its first page and settings, shows the sign of the camera |
| `android/app/src/main/java/io/github/phoenixdatasolutions/homehub` | Starts the hub, and what the hub asks Android itself |
| `android/app/src/main/python/phonehub.py` | Runs the hub, and passes what it wants from the device on to FreeKiosk's REST API |
| `hub` | The page "This device" |
| everything else | FreeKiosk. Our changes in it are marked "Home Hub" |

Left out of FreeKiosk: its cloud, its own updates, the place of the device, and the accessibility service. Its REST API answers only the hub on the same device.

## Build it

Node 20 or newer, Java 17, Python 3.11 and the Android SDK:

```
cd android && npm ci --ignore-scripts && npx patch-package
cd android && ./gradlew assembleRelease -Ptrial
```

`-Ptrial` makes the test version, which runs next to the real app with its own data. Without it the app is the real one and needs the key of Home Hub.
