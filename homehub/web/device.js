// The settings of the screen this hub runs on, one line for each group. A tap opens that group, in the same look as here.
import {h, get, post, act, icon} from '/web/hub.js';

export const GROUPS = [
  ['display', 'sun', 'Screen', 'Brightness, screensaver, waking by movement, times for a dark screen'],
  ['security', 'lock', 'Lock', 'Stay in Home Hub, start after a restart, blocked web pages'],
  ['assistant', 'house', 'Home Assistant', 'This device with its sensors and buttons in Home Assistant'],
  ['general', 'globe', 'Pages and apps', 'PIN, another web page, videos or an app, printing, language'],
  ['dashboard', 'grid', 'Tiles', 'A first page with large tiles for web pages and apps'],
  ['advanced', 'tune', 'More', 'Certificates, backup of these settings, restart, reset']];

/** Fills the box. It stays hidden where the hub does not run in the app. */
export async function device(box) {
  let s; try { s = await get('/api/addons/thisphone/state'); } catch { return; }
  box.replaceChildren(h('h2', {}, 'This device'), h('p', {class: 'soft'}, s.here ? 'Everything about the screen that shows the hub.' : 'Screen, lock, Home Assistant, other apps and more: open Settings on the device that runs the hub.'),
    ...(s.here ? [h('ul', {class: 'rows'}, GROUPS.map(([id, sign, name, text]) => h('li', {}, h('button', {class: 'go', onclick: act(() => post('/api/addons/thisphone/set', {all: id}))},
      h('span', {class: 'round'}, icon(sign)), h('span', {class: 'grow'}, name, h('small', {}, text)), icon('ahead')))))] : []));
  box.hidden = false;
}
