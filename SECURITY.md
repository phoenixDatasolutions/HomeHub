# Security

## What Home Hub protects, and what it does not

Home Hub is made for a **home network you trust**. There is no login: anyone on your network can see the photos, change the music and open the settings. Do not forward its port on your router and do not put it on a public server. To reach it from outside, use a private network such as Tailscale or WireGuard.

What is in place:

- **Other web sites cannot use your hub.** Changes need a header that other sites cannot send, and requests under an unknown host name are refused (DNS rebinding).
- **Keys stay on the hub.** A saved API key is never sent back to a browser, is forgotten when its address changes, and does not follow redirects. It is stored as plain text in the `data` folder, so protect that folder like any other private file.
- **Only the files it should serve.** Pages, photos and music are looked up by id; paths from a request are never used to open a file outside the web folders.
- **Your own files are only read.** The hub can remove photos that were added through the hub, nothing else.
- **Uploaded photos lose their GPS position**, are decoded and saved again, and have a size limit.
- **Screens of another hub are linked with a key.** The code for it shows only on the main hub's own device, works once and for ten minutes, and after ten wrong tries in a minute the hub waits. Every message between the two is signed for that one device, and an old message sent again is refused. A screen does only what is on its own short list: brightness, volume, screen on or off, which page of the hub it shows, a sentence to say, a sound to find it. Remove it on the main hub, and its key is worthless at once. The key is in no backup.
- **These messages are signed, not encrypted**, like the pages of the hub themselves. Somebody in your network could read them, for example the battery level or a sentence to say, but not change them. Keys and settings are never sent.
- **Few dependencies:** Python's standard library, Pillow for photos and segno for the code with the address.

Add-ons are programs. One in `data/addons` can do everything your user account can do, so only use add-ons you have read or trust. They can only be put there on the computer itself, never through the web pages.

Two options for a network with guests: `--lock-settings` lets only the computer itself change settings, and `--only-this-computer` keeps the hub off the network altogether.

## Reporting a problem

Please do not open a public issue. Use **Security → Report a vulnerability** on the GitHub page of this project. Only the newest version gets fixes.

The folder `data` is `%LOCALAPPDATA%\HomeHub` with the Windows download, from version 1.0.0 on.

The daily backups in `data/backups` hold the same keys as the settings themselves. They stay on the computer, and no page can download them. Do not share that folder.
