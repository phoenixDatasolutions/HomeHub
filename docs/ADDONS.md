# Write an add-on

An add-on is one Python file with one class. Put it in `data/addons/` and restart the hub. With the Windows download that is `%LOCALAPPDATA%\HomeHub\addons`: the settings page has a button that opens the folder. The built-in features are add-ons too, so [homehub/addons](../homehub/addons) is full of examples.

## The smallest one

```python
from homehub.addon import Addon

class Hello(Addon):
    id = "hello"                    # lower case letters, digits and _
    name = "Hello"
    about = "Says hello on the home page."

    def card(self):
        return {"icon": "house", "value": "Hello!", "text": "It works"}
```

[examples/countdown.py](../examples/countdown.py) adds settings to this.

## Cards

`card()` returns what the home page shows, or `None` for nothing. It is called often, so it must be quick: do slow work in the background and return what you found last.

| Field | Meaning |
|---|---|
| `value` | The large text |
| `text` | A line below it |
| `icon` | `photo` `music` `weather` `list` `clock` `print` `phone` `house` `chat` `link` `globe` `sun` `moon` `sound` |
| `rows` | A list of `{"text", "note", "value", "until", "zone", "action"}`. A row with only `head` is a small heading between the others. `until` is a unix time and becomes a countdown. `zone`, such as `Europe/London`, becomes the time there |
| `actions` | Buttons: `{"label": "Lamp on", "post": "switch", "body": {"on": true}}` calls your route `switch`. `{"label": "Camera", "href": "http://…"}` opens a page |
| `urgent` | `True` moves the card to the top |
| `link` | Where the title leads, when you have no `page` |

### The controls of the hub on your own page

`/web/controls.js` draws the controls for `music`, `photos`, `phone` and `timers`, the same as on the home page. The sizes are `tile`, `page` and `mini`.

```html
<div id="player"></div>
<script src="/web/controls.js"></script><script type="module">
import {$, listen, controls} from '/web/hub.js';
const hub = controls();
Controls.mount($('#player'), 'music', {size: 'page'});
listen({open: () => hub.start(), ...hub.events});
</script>
```

When something needs attention, such as an empty battery, return one short sentence from `trouble()`. The Status add-on collects them.

Call `self.hub.emit("cards", {})` when something changed, and every open home page updates.

## Settings

```python
settings = [Setting("address", "Address", "address"), Setting("token", "Access token", "secret"), Setting("loud", "Make noise", "toggle", True)]
```

The settings page makes the form. Read a value with `self.setting("address")`. Kinds: `text`, `address`, `folder`, `secret`, `number`, `toggle`, `choice`, `cities` (a list of `{"name", "region", "zone"}` that people can search, sort and remove). Use `address` for a server a `secret` belongs to: when it changes, the secret is forgotten and cannot leak to another server. Never make the path of a program a setting. After a change the hub calls `stop()` and `start()`. Raise `HubError("Fill in the address")` in `start()` to tell the person what is missing.

Keep your own data with `self.data.get(key, default)` and `self.data.set(key, value)`. For files, `self.hub.path("cache", "myaddon")` gives you a folder.

## Routes and pages

```python
page = "door.html"                  # next to your .py file, opens at /a/door

@route("POST", "open")
def open(self, req):                # /api/addons/door/open
    seconds = req.json().get("seconds")
    ...
    return {"opened": True}
```

In the page:

```html
<link rel="stylesheet" href="/web/hub.css">
<main><h1>Front door</h1><section class="card"><button id="open" class="main">Open</button></section></main>
<script type="module">
import {$, post, act, bar, toast} from '/web/hub.js';
bar();
$('#open').onclick = act(async () => { await post('/api/addons/door/open', {seconds: 5}); toast('Opened'); });
</script>
```

Always change things with `POST` through `post()`; that keeps other web sites out.

`hub.css` brings the look of the hub, light and dark. Put what belongs together in a `.card`, and lists in `ul.rows`. A checkbox in `label.tick` is a switch; with the class `check` it is a round box for things that get done. For colors of your own, use the names at the top of [hub.css](../homehub/web/hub.css), such as `var(--lamp)` for what can be touched and `var(--soft)` for small texts.

## Tell the whole house

```python
self.hub.show_notice(self, "Doorbell", "Someone is at the front door", sound=True, button="Coming", post="seen")
self.hub.hide_notice(self)
```

This covers the photos on every photo frame until someone presses the button. Its route must call `hide_notice`. When two add-ons show something, the older one comes back after the newer one is gone.

## Clocks on the photo frames

Return `[{"name": "London", "zone": "Europe/London"}]` from `clocks()`. See [clocks.py](../homehub/addons/clocks.py).

To put a holiday or birthday under the date of the photo frames, return short texts from `today()`. See [calendar.py](../homehub/addons/calendar.py).

## Photos

Base the class on `PhotoSource` and write `photos()` and `photo(id, width)`. See [immich.py](../homehub/addons/immich.py).

For videos, give the entry `"video": seconds` and return the path of an MP4 or MOV file from `video(id)`. For a photo that moves for a moment, give it `"live": True` instead. Only the photo frame gets videos.

## Music

Base the class on `MusicSource`. `search(text)` returns tracks, `open_link(link)` turns a pasted link into one.

Your source gets a line on the music page by itself, with its switch and its settings. These make the line more useful, and all of them are optional:

```python
icon = "disc"                                           # one of the icons in homehub/web/hub.js
short = "Songs, albums and playlists"                   # a few words under the name
sites = (("My service", "https://music.example.com"),)  # buttons that open the place where people find a link
hosts = ("music.example.com",)                          # a pasted link from here offers to switch your source on

def summary(self):                                      # what the line says while it is on
    return "12 songs"
```

A `PhotoSource` gets the same line on the page with the photos.

If the browser can play an address by itself, you are done:

```python
{"id": "1", "title": "Song", "artist": "Band", "art": "", "play": {"type": "audio", "url": "https://…/song.mp3"}}
```

### Your own player

Services such as YouTube and Spotify need their own player. Point to a JavaScript file next to your add-on. Everything else in `play` is handed to it:

```python
"play": {"type": "script", "src": "/addon-files/myservice/my-player.js", "song": "123"}
```

```js
export const size = {width: 320, height: 200};
export async function create(box, play, tell) {
  // Put the player into `box` and start play.song. Keep the hub up to date:
  //   tell({position: 12, duration: 180})      about once a second
  //   tell({playing: false})                   when someone uses the player's own buttons
  //   tell({ended: true})
  //   tell({error: 'Why it does not work', skip: true})
  return {play() {}, pause() {}, seek(seconds) {}, volume(percent) {}, destroy() {}};
}
```

[youtube.py](../homehub/addons/youtube.py) with [youtube-player.js](../homehub/addons/youtube-player.js) is a complete one in about 100 lines. Use the official player of the service and leave its buttons and adverts alone.
