# Home Hub for Android

One spare phone or tablet is the hub and the display. The app holds the same hub as on a computer, with its own Python, so there is no second device to run it on.

- Android 7 and newer, 32-bit and 64-bit. Tablets and Android TV can install the same file.
- At first only the phone itself can open the hub. A switch on the welcome page lets the other devices on the Wi-Fi in and shows a code to scan. The settings can only be changed on the phone.
- The tile **This phone** has its battery, brightness, volume, night and light sensor. FreeKiosk is not needed.
- It keeps running behind other apps and starts again after a restart. As the home screen of the phone it also opens by itself.
- New versions install over the old one and keep your photos, songs, lists and settings. The test version 0.7.2 is an app of its own, so its photos and settings do not move over. What each version brings is in the [list of versions](../README.md#versions).
- Not in the app: printing and the test page. They need a computer. An iPhone can show the hub, but cannot run it.

## How it is made

| Part | What it does |
|---|---|
| `app/src/main/java/.../HubService.java` | Keeps the hub running and starts Python |
| `app/src/main/java/.../MainActivity.java` | Shows the pages on the whole screen, picks photos |
| `app/src/main/java/.../Device.java` | Brightness, volume, battery, sensors and voice, with the same paths as the REST API of FreeKiosk |
| `app/src/main/python/phonehub.py` | Starts the hub and connects it to `Device` |
| `hub/thisphone.py`, `hub/thisphone.html` | The welcome page, an add-on that is only in the app |

The folder `homehub` goes into the app as it is. [Chaquopy](https://chaquo.com/chaquopy/) brings Python to Android.

## Build and test

GitHub builds a test version for every pull request and tries it on virtual phones: see the workflow `android`. On your own computer, with JDK 17, Python 3.11, the Android SDK and Gradle 9.4.1:

```
cd android
gradle assembleDebug
python test_app.py app/build/outputs/apk/debug/app-debug.apk          # add --real for a phone you use
```

`tests/test_android_hub.py` tests the Python side without Android.

`HomeHub-android.apk` of a release is signed with the key of the project. The test version has its own name (`.test`), so it can be next to the real one. A release needs the key in `HOMEHUB_KEYSTORE` and `HOMEHUB_KEYSTORE_PASSWORD`. The key is never in the repository.
