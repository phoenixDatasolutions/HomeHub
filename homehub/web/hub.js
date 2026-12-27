// Shared by all pages. Add-on pages may use it too: import {get, post, h, listen, toast, bar} from '/web/hub.js'
export const $ = s => document.querySelector(s);

/** Make an element: h('button', {class: 'main', onclick: save}, 'Save'). Text is always put in as text, never as HTML. */
export function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k in e && !['list', 'form', 'style'].includes(k)) e[k] = v;
    else e.setAttribute(k === 'class' ? 'class' : k, v === true ? '' : v);
  }
  e.append(...kids.flat().filter(x => x != null && x !== false));
  return e;
}

const PATHS = {
  photo: 'M3 6h18v13H3zM3 16l5-5 4 4 3-3 6 5M16 9.5h.01', music: 'M9 18V5l11-2v13M9 18a3 3 0 1 1-3-3 3 3 0 0 1 3 3zM20 16a3 3 0 1 1-3-3 3 3 0 0 1 3 3z',
  weather: 'M12 3v2M4.6 5.6 6 7M3 13h2M19.4 5.6 18 7M8 13a4 4 0 1 1 7.6-1.7M9 20a3.5 3.5 0 0 1 0-7h.5a4 4 0 0 1 7.6 1.2A3 3 0 0 1 17 20z',
  list: 'M9 6h11M9 12h11M9 18h11M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2', clock: 'M12 21a8 8 0 1 0 0-16 8 8 0 0 0 0 16zM12 9v4l3 2M5 3 2 6M19 3l3 3',
  radio: 'M4 9h16v11H4zM8 9l9-5M9 17a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5zM15 13h2M15 16h2', disc: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 14.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5z',
  server: 'M4 5h16v6H4zM4 13h16v6H4zM8 8h.01M8 16h.01',
  tune: 'M4 7h8.500M17.500 7H20M4 17h2.500M11.500 17H20M15 9.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5zM9 19.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5z',
  print: 'M7 9V3h10v6M7 17H4v-8h16v8h-3M7 14h10v7H7z', phone: 'M7 2h10v20H7zM11 19h2', house: 'M3 11 12 4l9 7M6 9v11h12V9', play: 'M7 4v16l13-8z', pause: 'M8 5v14M16 5v14',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2', moon: 'M20 14.5A8.5 8.5 0 0 1 9.5 4 8.5 8.5 0 1 0 20 14.5z', sound: 'M4 9v6h4l5 4V5L8 9zM16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11', mute: 'M4 9v6h4l5 4V5L8 9zM17 10l4 4M21 10l-4 4',
  chat: 'M4 5h16v11H11l-4 4v-4H4z', link: 'M10 14a4 4 0 0 0 5.7 0l3.5-3.5a4 4 0 0 0-5.7-5.7L12 6.3M14 10a4 4 0 0 0-5.7 0l-3.5 3.5a4 4 0 0 0 5.7 5.7l1.5-1.5', up: 'M12 19V5M6 11l6-6 6 6', fold: 'M6 9l6 6 6-6',
  lock: 'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3', grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', ahead: 'm9 5 7 7-7 7',
  calendar: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4', globe: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c-5 5-5 13 0 18M12 3c5 5 5 13 0 18', down: 'M12 5v14M6 13l6 6 6-6',
  next: 'M5 5v14l10-7zM19 5v14', prev: 'M19 5v14L9 12zM5 5v14', heart: 'M12 20.500 4.300 12.900a4.900 4.900 0 0 1 6.900-6.900l.8.800.8-.800a4.900 4.900 0 0 1 6.900 6.900z', plus: 'M12 5v14M5 12h14', cross: 'M6 6l12 12M18 6 6 18', turn: 'M20 12a8 8 0 1 1-2.500-5.800M20 3v5h-5', dot: 'M12 13a1 1 0 1 0 0-2 1 1 0 0 0 0 2z',
};
export function icon(name) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS(s.namespaceURI, 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'icon'); s.setAttribute('aria-hidden', 'true');
  p.setAttribute('d', PATHS[name] || PATHS.dot); s.append(p);
  return s;
}

/** Three notes. Gives false when the browser stays silent, because nobody has touched the page yet. */
let sound;
export async function ding() {
  sound ||= new AudioContext();
  await Promise.race([sound.resume(), new Promise(r => setTimeout(r, 300))]);
  if (sound.state !== 'running') return false;
  [659, 784, 988].forEach((f, i) => { const o = sound.createOscillator(), v = sound.createGain(), t = sound.currentTime + i * .22; o.frequency.value = f; v.gain.setValueAtTime(0, t); v.gain.linearRampToValueAtTime(.3, t + .02); v.gain.exponentialRampToValueAtTime(.001, t + 1.1); o.connect(v).connect(sound.destination); o.start(t); o.stop(t + 1.2); });
  return true;
}

/** A drawing the hub made, such as a code to scan. */
export function drawing(svg, label) {
  const d = new DOMParser().parseFromString(svg || '<svg></svg>', 'text/html').querySelector('svg');
  d.setAttribute('role', 'img'); d.setAttribute('aria-label', label);
  return document.importNode(d, true);
}

async function read(r) {
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.error || 'The hub gave an error');
  return body;
}
const offline = () => { throw new Error('The hub does not answer. Is it still running?'); };
/** Asks again for a moment: a short gap in the Wi-Fi, or the hub that just started again, is no reason for an error. */
async function ask(path) {
  for (const wait of [400, 800, 1200]) { try { return await fetch(path); } catch { await new Promise(r => setTimeout(r, wait)); } }
  return fetch(path);
}
/** Two questions for the same address can be on their way at once. When the later one is answered first, both get that answer, so that nothing old is drawn over it. */
const asked = new Map();
export async function get(path) {
  const all = asked.get(path) || {n: 0, open: 0, from: 0}, me = ++all.n; asked.set(path, all); all.open++;
  try {
    const d = await ask(path).catch(offline).then(read);
    if (me < all.from) return all.d;
    all.from = me; return all.d = d;
  } finally { if (!--all.open) asked.delete(path); }
}
export const post = (path, body = {}) => fetch(path, {method: 'POST', headers: {'X-Hub': '1'}, body: body instanceof Blob ? body : JSON.stringify(body)}).catch(offline).then(read);

/** Send files one after the other. `to` makes the address for a file, `say` shows how far it is. */
export async function sendFiles(files, to, say) {
  let done = 0, bad = ''; window.busy = true;           // the Android app stays on this page until then
  try { for (const [i, f] of [...files].entries()) { say(`Sending ${i + 1} of ${files.length}`); try { await post(to(f), f); done++; } catch (x) { bad = f.name + ': ' + x.message; } } }
  finally { window.busy = false; say(''); }
  return {done, bad};
}

let toastTimer;
export function toast(text) {
  const t = $('#toast') || document.body.appendChild(h('div', {id: 'toast', role: 'status'}));
  t.textContent = text; t.classList.add('on');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('on'), 3500);
}
/** Run something for a button and show what went wrong, if anything. */
export const act = fn => async e => { try { await fn(e); } catch (x) { toast(x.message); } };

export const clock = (d = new Date()) => d.toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
export const span = s => { s = Math.max(0, Math.round(s)); const m = Math.floor(s / 60), hr = Math.floor(m / 60); return (hr ? hr + ':' + String(m % 60).padStart(2, '0') : m) + ':' + String(s % 60).padStart(2, '0'); };

/** The time somewhere else: there('Europe/London') gives {time: '5:16 AM', day: -1, ahead: -330}, with `ahead` in minutes. Null when this browser does not know the zone. */
const zones = new Map();
export function there(zone, d = new Date()) {
  if (!zones.has(zone)) {
    let f = null;
    try { f = [new Intl.DateTimeFormat([], {hour: 'numeric', minute: '2-digit', timeZone: zone}), new Intl.DateTimeFormat('en-US', {timeZone: zone, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric'})]; } catch {}
    zones.set(zone, f);
  }
  const f = zones.get(zone); if (!f) return null;
  const p = Object.fromEntries(f[1].formatToParts(d).map(x => [x.type, +x.value])), date = Date.UTC(p.year, p.month - 1, p.day), today = Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  return {time: f[0].format(d), hour: p.hour, min: p.minute, day: Math.round((date - today) / 864e5), ahead: (date - today) / 6e4 + (p.hour - d.getHours()) * 60 + p.minute - d.getMinutes()};
}
/** A small round clock for another city: a full disc while it is day there, an empty one at night. It takes the colour of the text around it. */
export function dial(t, e) {
  const NS = 'http://www.w3.org/2000/svg', day = t && t.hour >= 6 && t.hour < 18, ink = day ? 'var(--dial,#0a1a33)' : 'currentColor';
  if (!e) { e = document.createElementNS(NS, 'svg'); e.setAttribute('viewBox', '0 0 40 40'); e.setAttribute('class', 'dial'); e.setAttribute('aria-hidden', 'true'); e.append(document.createElementNS(NS, 'circle'), document.createElementNS(NS, 'path')); }
  const hand = (part, long) => `M20 20l${(long * Math.sin(part * 2 * Math.PI)).toFixed(1)} ${(-long * Math.cos(part * 2 * Math.PI)).toFixed(1)}`, [c, p] = e.children;
  for (const [k, v] of Object.entries({cx: 20, cy: 20, r: 18.5, style: `fill:currentColor;fill-opacity:${day ? 1 : .16};stroke:currentColor;stroke-width:1.6;stroke-opacity:${day ? 1 : .55}`})) c.setAttribute(k, v);
  p.setAttribute('d', t ? hand((t.hour % 12 + t.min / 60) / 12, 8.5) + hand(t.min / 60, 13) : ''); p.setAttribute('style', `fill:none;stroke:${ink};stroke-width:2.6;stroke-linecap:round`);
  return e;
}
/** "5:30 PM" with a small PM, as two pieces for replaceChildren. */
export const pieces = time => { const m = /^(.*\d)(\D+)$/.exec(time); return m ? [m[1], h('small', {class: 'half'}, m[2])] : [time]; };
export const dayName = t => ({'-1': 'yesterday', 1: 'tomorrow'}[t.day] || '');
/** The same in short, for narrow rows: "+9\u00bd h". */
export function offset(t) {
  const a = Math.abs(t.ahead), part = {15: '\u00bc', 30: '\u00bd', 45: '\u00be'}[a % 60] || '';
  return a ? `${t.ahead > 0 ? '+' : '\u2212'}${Math.floor(a / 60) || ''}${part} h` : 'same time';
}
export function apart(t) {
  const a = Math.abs(t.ahead), hr = Math.floor(a / 60), m = a % 60;
  return a ? [hr && hr + ' h', m && m + ' min', t.ahead > 0 ? 'ahead' : 'behind'].filter(Boolean).join(' ') : 'same time as here';
}

/* ---- the light in the room ----
   Three colours of a photo, each as [strength, hue]. Lightness is never taken over: hub.css sets it, so that text is as easy to read with any photo. */
const SKY = {dawn: [[.1, 270], [.09, 30], [.08, 300]], dusk: [[.11, 280], [.1, 15], [.08, 320]], night: [[.12, 272], [.08, 335], [.09, 280]]}, KEEP = 'homehub-light';
/** The mood of the sky. It never gets as bright as day: the look is dark. */
export const sky = (hour = new Date().getHours()) => hour < 5 || hour >= 20 ? 'night' : hour < 8 ? 'dawn' : hour < 17 ? 'night' : 'dusk';
export function lightOf(img) {
  const c = document.createElement('canvas'), n = 12; c.width = c.height = n;
  const x = c.getContext('2d', {willReadFrequently: true}); x.drawImage(img, 0, 0, n, n);
  const d = x.getImageData(0, 0, n, n).data, sums = [[0, 0, 0], [0, 0, 0], [0, 0, 0]], line = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
  for (let i = 0; i < n * n; i++) {
    const [r, g, b] = [line(d[i * 4]), line(d[i * 4 + 1]), line(d[i * 4 + 2])], l = Math.cbrt(.4122 * r + .5363 * g + .0815 * b), m = Math.cbrt(.2119 * r + .6807 * g + .1074 * b), s = Math.cbrt(.0883 * r + .2817 * g + .63 * b);
    const p = 1.978 * l - 2.4286 * m + .4506 * s, q = .0259 * l + .7828 * m - .8087 * s, w = Math.hypot(p, q), sum = sums[i < n * n * .36 ? 0 : i % n >= n / 2 ? 1 : 2];
    sum[0] += p * w; sum[1] += q * w; sum[2] += w;       // strong colours count more than grey ones
  }
  return sums.map(([p, q, w]) => w ? [+Math.max(.025, Math.min(.12, Math.hypot(p, q) / w * 1.2)).toFixed(3), Math.round((Math.atan2(q, p) * 180 / Math.PI + 360) % 360)] : [.02, 260]);
}
/** The light of the last photo, for all pages of this device. keepLight(lightOf(img)) */
export function keepLight(l) { try { l ? localStorage.setItem(KEEP, JSON.stringify(l)) : localStorage.removeItem(KEEP); } catch {} return l; }
const lastLight = () => { try { const l = JSON.parse(localStorage.getItem(KEEP)); return l?.length === 3 && l.flat().every(Number.isFinite) ? l : null; } catch { return null; } };
const layer = () => $('#air') || document.body.appendChild(h('div', {id: 'air', 'aria-hidden': 'true'}));
/** Two layers that fade into each other: only their opacity changes, which costs a phone next to nothing. */
export function air(l) {
  const box = layer(), old = box.querySelector('i.on:not(.art)'), e = h('i', {'aria-hidden': 'true'});
  l.forEach(([c, a], n) => { e.style.setProperty('--c' + (n + 1), c); e.style.setProperty('--h' + (n + 1), a); });
  box.prepend(e); if (old) { e.offsetWidth; old.classList.remove('on'); setTimeout(() => old.remove(), 2600); } else e.style.transition = 'none';
  e.classList.add('on');
}
/** The cover of the song gives its colours to the music page. */
export function cover(url) {
  const box = layer(), old = box.querySelector('.art.on'); if ((old?.dataset.url || '') === (url || '')) return;
  if (old) { old.classList.remove('on'); setTimeout(() => old.remove(), 2600); }
  if (url) { const e = h('i', {class: 'art'}); e.dataset.url = url; e.style.backgroundImage = `url("${url.replace(/["\\\n]/g, encodeURIComponent)}")`; box.append(e); e.offsetWidth; e.classList.add('on'); }
}
/** What can be touched keeps one colour while a page is open: amber, or the strongest colour of the photo. */
export function lamp(l = lastLight()) { const [c, a] = !l ? [.12, 66] : l.reduce((x, y) => y[0] > x[0] ? y : x), r = document.documentElement.style; r.setProperty('--hue', a); r.setProperty('--k', Math.max(.35, Math.min(1.3, c / .09)).toFixed(2)); }

/** Nothing may stand on the same spot for hours, or it burns into an OLED screen. Every two seconds --dx and --dy go on by about half a pixel, between -1 and 1, side to side more than up and down:
    ten minutes to and fro. No transition for it: that would draw at the full rate of the display for as long as it takes.
    A page says how far that is: translate: calc(var(--dx) * 20px) calc(var(--dy) * 12px). It starts in the middle. */
export function roam(root = document.documentElement) {
  let n = 0; const wave = (t, long) => { t = (t / long + .25) % 1; return +(1 - 4 * Math.abs(t - .5)).toFixed(3); };
  return setInterval(() => { n += 1 / 30; root.style.setProperty('--dx', wave(n, 10)); root.style.setProperty('--dy', wave(n, 7)); }, 2000);
}

/** A tile gives way where the finger presses it, like a pane that hangs in the air. */
function lean(e) {
  const t = e.target.closest?.('.part,.control.tile'); if (!t || e.target.closest('button,input,select,textarea,.k-slide,.k-keys,.cam')) return;
  const r = t.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5, most = Math.min(9, 1800 / r.width);
  t.style.setProperty('--rx', (-y * most).toFixed(1) + 'deg'); t.style.setProperty('--ry', (x * most).toFixed(1) + 'deg'); t.classList.add('leans', 'leant');
  const up = () => { t.classList.remove('leant'); for (const k of ['pointerup', 'pointercancel']) removeEventListener(k, up); };
  for (const k of ['pointerup', 'pointercancel']) addEventListener(k, up);
}

let still;
function busy() { document.body.classList.remove('idle'); clearTimeout(still); still = setTimeout(() => document.body.classList.add('idle'), 120000); }
export function bar() {
  const here = location.pathname;
  document.body.classList.add('framed');
  const light = lastLight(); lamp(light); air(light || SKY[sky()]); roam(); busy();
  for (const k of ['pointerdown', 'scroll', 'keydown']) addEventListener(k, busy, {passive: true}); addEventListener('pointerdown', lean, {passive: true});
  document.body.prepend(h('nav', {class: 'bar', 'aria-label': 'Hub'}, [['/', 'Home', 'house'], ['/frame', 'Photo frame', 'photo'], ['/music', 'Music', 'music'], ['/settings', 'Settings', 'tune']]
    .map(([to, name, sign]) => h('a', {href: to, 'aria-current': here === to ? 'page' : null}, icon(sign), name))));
}

/** Who made it, at the end of a page. */
export const signature = () => h('footer', {class: 'by'}, h('img', {src: '/web/icon.svg', width: 40, height: 40, alt: ''}), h('span', {}, 'Made with ', h('span', {class: 'heart', role: 'img', 'aria-label': 'love'}, '\u2665'), ' by Smit', h('small', {}, '\u00a9 2026 Smit')));

/** An id for this tab, so that the hub can tell the screens apart. */
export const screenId = (() => {
  try { return sessionStorage.hub ||= Math.random().toString(36).slice(2, 12); } catch { return Math.random().toString(36).slice(2, 12); }
})();

/** Hear about changes at once: listen({lists: load}). `open` runs after every (re)connect. */
const heard = {};
/** News that comes while an answer is on its way is newer than that answer, and the answer must not undo it:
    const same = noNews(), d = await get('/api/frame'); if (same('notice')) notice(d.notice); */
export const noNews = () => { const then = {...heard}; return event => heard[event] === then[event]; };

/** Is this page inside the app, on the phone the hub runs on? There /web/speaker.html plays the music. */
export const inApp = !!window.ReactNativeWebView && location.hostname === '127.0.0.1';

export function listen(on, {kind = 'page', name = 'Screen', id = ''} = {}) {
  let s;
  const connect = () => {
    s = new EventSource('/api/events?' + new URLSearchParams({kind, name, id, ...(inApp ? {own: 1} : {})}));
    for (const [event, fn] of Object.entries(on)) s.addEventListener(event, event === 'open' ? () => fn() : e => { heard[event] = (heard[event] || 0) + 1; fn(JSON.parse(e.data)); });
  };
  connect();
  // A browser keeps only six connections to one address. Tabs in the background let go of theirs, or the seventh tab would never load.
  // Screens that show photos or make sound stay connected.
  if (kind === 'page') document.addEventListener('visibilitychange', () => { s.close(); if (!document.hidden) connect(); });
  addEventListener('pagehide', () => s.close());
  addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
}

/** Connect the shared controls of controls.js to this hub. Gives the events to hand to listen(). A page that uses it loads /web/controls.js first.
    `cards` are those of /api/home, so that only add-ons that are switched on get asked. */
export function controls() {
  const C = window.Controls, off = 'Night until ';
  let M, L, own = 'Kiosk phone', phone = false, timers = false, names = {}, asked = 0;
  const music = m => {
    M = m; const t = m.queue[m.index]; if (location.pathname === '/music') cover(t?.art);
    C.push('music', {title: t?.title, text: t ? t.artist : location.pathname === '/music' ? 'Pick something to play' : 'Pick something on the music page', art: t?.art, playing: m.playing, pos: m.position, dur: m.duration, volume: m.volume, nothing: !t, still: !t,
      problem: m.error || (t && m.playing && !m.speaker ? 'No photo frame is open. Open it on a screen, or choose where to play.' : '')});
    photos();
  };
  const photos = l => {
    L = l || L; if (!L) return;
    const n = M ? M.screens.filter(s => s.kind === 'frame').length : 0, at = L.until && clock(new Date(L.until * 1000));
    C.push('photos', {title: n ? n + (n === 1 ? ' photo frame is open' : ' photo frames are open') : 'No photo frame is open', text: at ? (L.night ? off + at : 'No night dimming until ' + at) : L.paused ? 'The photos are paused' : '',
      playing: !L.paused, light: L.brightness, light_min: 10, night: L.night});
  };
  const clocks = s => { const a = s.next && new Date(s.next.at * 1000); timers = true;
    C.push('timers', {timers: s.timers, ringing: s.ringing?.label, later: s.now - Date.now() / 1000, text: a ? 'Next alarm ' + (a.toDateString() === new Date().toDateString() ? '' : a.toLocaleDateString([], {weekday: 'long'}) + ', ') + clock(a) : ''}); };
  const kiosk = async last => {
    if (!phone || document.hidden) return;
    try { const s = await get('/api/addons/kiosk/status' + (last === true ? '?last=1' : '')); if (!s.name) return;
      own = s.name; C.push('phone', {name: own, title: s.battery == null ? 'Connected' : `Battery ${s.battery}%`, text: [s.battery != null && (s.charging ? 'charging' : 'not charging'), s.warm && `${Math.round(s.warm)} °C`].filter(Boolean).join(', '), light: s.brightness, volume: s.volume, follow: s.follow, on: s.on});
    } catch (e) { C.push('phone', {name: own, title: 'Not connected', off: true, problem: e.message}); }
  };
  const ways = {
    music: (w, v) => post('/api/music/' + w, w === 'volume' ? {volume: v} : w === 'seek' ? {position: v} : {}),
    photos: (w, v) => w === 'prev' || w === 'next' ? post('/api/frame/step', {by: w === 'next' ? 1 : -1}) : post('/api/screens', {light: {brightness: v}, night: {night: v}, pause: {paused: true}, resume: {paused: false}}[w]),
    phone: (w, v) => post('/api/addons/kiosk/set', w === 'mute' ? {mute: true} : {[w === 'light' ? 'brightness' : w]: v}),
    timers: (w, v) => post('/api/addons/timers/' + {start: 'timer', cancel: 'remove', quiet: 'quiet'}[w], {start: {seconds: v * 60}, cancel: {id: v}, quiet: {}}[w]),
  };
  C.setup({send: (kind, what, value) => ways[kind](what, value), problem: toast, page: kind => names[kind] || {music: '/music', photos: '/frame', phone: '/a/kiosk', timers: '/a/timers'}[kind]});
  const events = {music, screens: photos, timers: clocks, kiosk, position: p => C.push('music', {...C.get('music'), pos: p.position, dur: p.duration})};
  setInterval(kiosk, 8000);
  return {events, async start({kiosk: k, timers: t} = {}) {
    const me = ++asked, same = noNews(); phone = k; const [d, m] = await Promise.all([get('/api/home'), M || get('/api/music')]);
    if (me !== asked) return d;                 // asked again in the meantime
    if (!M) music(m);                           // the tiles come in their order, so that none pushes another one away under a finger
    const has = id => d.cards.some(c => c.id === id); if (k == null) phone = has('kiosk'); if (has('photos')) names.photos = '/a/photos';
    if (same('screens')) photos(d.screens);
    await kiosk(true);
    if (t ?? has('timers')) { const still = noNews(), s = await get('/api/addons/timers/state'); if (still('timers')) clocks(s); }
    kiosk(); return d; }};
}
