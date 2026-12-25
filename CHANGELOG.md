# Changelog

Repository: [phoenixDatasolutions/HomeHub](https://github.com/phoenixDatasolutions/HomeHub). Branch of the work below: `hub-controls`, not yet merged into `main`.

## Not released yet

### Added

- **Controls on the home page** for every open photo frame: brightness, music volume, mute, pause, next and previous photo.
- **Night button.** Night by hand ends by itself in the morning, and "no night" ends when the next night begins, so nothing stays dark all day.
- Choose how dark the night is: slightly dim, dim, very dark or black.

### Fixed

- Pages that load on several devices at once no longer lose parts of themselves. The hub refused connections when more than five arrived together.
- A seventh open tab in one browser no longer hangs. Tabs in the background let go of their connection.
- Number settings have limits, so the night can no longer start at hour 99, and an empty field gives a clear message.
- Text in place of a number no longer gives "Something went wrong".
- The kiosk phone no longer shows "None%" when it does not know its battery.
