/* One set of controls for every page: the tiles on the home page, the pages behind them, StandBy and the small player.
   A page says where they go: Controls.mount(element, 'music', {size: 'tile'}). The sizes are tile, page and mini.
   The hub says how things are: Controls.push('music', {title, playing, volume}). What is missing or null is not shown.
   Every part of a kind has the same place, look and name everywhere. This file is the same in the public app and in other hubs. */
(function () {
const SHAPE = {
  play: 'M8 5v14l11-7z', pause: 'M7 5h3.6v14H7zM13.4 5H17v14h-3.6z', next: 'M6 5v14l9-7zM15.6 5H18v14h-2.4z', prev: 'M18 5v14l-9-7zM6 5h2.4v14H6z',
  sound: 'M4 9v6h3.6L13 19V5L7.600 9zM15.500 8.500v7a4 4 0 0 0 0-7zM15.500 4.700v2a5.800 5.800 0 0 1 0 10.600v2a7.700 7.700 0 0 0 0-14.600z', mute: 'M4 9v6h3.600L13 19V5L7.600 9zM21 9.600 19.600 8.200 17.700 10.100 15.800 8.200 14.400 9.600 16.300 11.500 14.400 13.400 15.800 14.800 17.700 12.900 19.600 14.800 21 13.400 19.100 11.500z',
  sun: 'M12 7.500a4.500 4.500 0 1 0 0 9 4.500 4.500 0 0 0 0-9zM11 2h2v3.500h-2zM11 18.500h2V22h-2zM2 11h3.500v2H2zM18.500 11H22v2h-3.500zM4.200 5.600l1.400-1.400 2.500 2.500-1.400 1.400zM15.900 17.300l1.400-1.400 2.500 2.500-1.400 1.400zM18.400 4.200l1.400 1.400-2.500 2.500-1.400-1.400zM6.700 15.900l1.400 1.400-2.500 2.500-1.400-1.400z',
  note: 'M9 4v10.600A3.600 3.600 0 1 0 11 18V8h7V4z', photo: 'M3 5v14h18V5zM5 7h14v7.500l-3.500-3.500-4 4-2.500-2.500L5 16.500zM8 8.500a1.500 1.500 0 1 0 0 3 1.500 1.500 0 0 0 0-3z', phone: 'M7 2v20h10V2zM9 4h6v13H9zM11 18.500h2v1.500h-2z',
  clock: 'M12 5a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM12 7a6.500 6.500 0 1 1 0 13 6.500 6.500 0 0 1 0-13zM11 9v5.500l3.500 2 1-1.700-2.500-1.400V9zM9 1.500h6v2H9z', cross: 'M6.400 5 5 6.400 10.600 12 5 17.600 6.400 19 12 13.400 17.600 19 19 17.600 13.400 12 19 6.400 17.600 5 12 10.600z', open: 'M9 5l7 7-7 7-1.500-1.500L13 12 7.500 6.500z',
};
/* What can be controlled. The order here is the order on the screen. */
const KINDS = {
  music: {name: 'Music', icon: 'note', idle: 'Nothing is playing', keys: ['Previous song', 'Play', 'Pause', 'Next song'], volume: 'Volume of the music'},
  photos: {name: 'Photos', icon: 'photo', idle: 'Photo frame', keys: ['Previous photo', 'Resume photos', 'Pause photos', 'Next photo'], light: 'Brightness of the photos', switches: {night: 'Night'}},
  phone: {name: 'Hub phone', icon: 'phone', idle: '', light: 'Brightness of the phone', volume: 'Volume of the phone', switches: {night: 'Night', follow: 'Follow the room', on: 'Screen on'}},
  timers: {name: 'Timers', icon: 'clock', idle: 'No timer is running', quick: {tile: [5, 10, 30], page: [1, 3, 5, 10, 15, 30, 45, 60], mini: []}},
};
const CSS = `
.control{--k:var(--lamp,#8db9ff);--on:var(--on-lamp,#08234f);--box:var(--tone,color-mix(in srgb,currentColor 13%,transparent));position:relative;display:grid;gap:14px;align-content:start;min-width:0;text-align:left;font-variant-numeric:tabular-nums}
.control *{box-sizing:border-box}.control[hidden],.control [hidden]{display:none!important}
.control svg{display:block;width:26px;height:26px;fill:currentColor;flex:none}
.control .k-head{display:flex;align-items:center;gap:10px;color:inherit;text-decoration:none;font-size:15px;font-weight:600;min-height:24px;opacity:.8}.control .k-head svg{width:20px;height:20px}.control .k-head .k-open{margin-left:auto;opacity:.7}
.control .k-now{display:flex;gap:14px;align-items:center;min-width:0}.control .k-art{width:56px;height:56px;flex:none;border-radius:16px;box-shadow:inset 0 1px 0 #ffffff40,0 12px 22px -12px #000a;background:var(--box) center/cover no-repeat;display:grid;place-items:center}
.control .k-text{min-width:0;flex:1}.control .k-text b,.control .k-text span{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.control .k-text b{font-size:17px;font-weight:600;line-height:1.3;letter-spacing:-.01em}.control .k-text span{opacity:.72;font-size:14.5px;line-height:1.4}
.control button{appearance:none;margin:0;border:0;padding:0;min-height:0;font:inherit;font-weight:600;color:inherit;background:var(--box);cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:8px;border-radius:26px;transition:background-color .15s,transform .15s;-webkit-tap-highlight-color:transparent}
.control button:active{transform:scale(.95)}.control button:disabled,.control input:disabled{opacity:.4;cursor:default}.control :focus-visible{outline:3px solid var(--k);outline-offset:3px}
.control .k-keys{display:flex;justify-content:center;align-items:center;gap:8px}.control .k-keys button{width:48px;height:48px;border-radius:50%;background:none}.control .k-keys button.k-play{width:56px;height:56px;transition:transform .15s;background:var(--k);color:var(--on);box-shadow:inset 0 1px 0 #ffffff73,inset 0 24px 24px -18px #ffffff66,0 12px 26px -12px var(--k)}.control .k-play svg{width:28px;height:28px}
.control .k-slide{display:grid;grid-template-columns:44px minmax(0,1fr) 44px;gap:6px;align-items:center;min-height:44px}.control .k-slide>:first-child{margin-left:-9px;width:44px;height:44px;display:grid;place-items:center;background:none;opacity:.8}.control .k-slide output{text-align:right;font-size:14.5px;opacity:.72}
.control .k-seek{grid-template-columns:46px minmax(0,1fr) 46px}.control .k-seek>:first-child{margin:0;width:auto;height:auto;display:block;font-size:14.5px;opacity:.72}
.control input[type=range]{color:var(--k);appearance:none;-webkit-appearance:none;width:100%;height:36px;margin:0;padding:0;border:0;background:none;cursor:pointer;accent-color:auto;touch-action:pan-y;--rail:color-mix(in srgb,var(--k) 20%,transparent)}
.control input[type=range]::-webkit-slider-runnable-track{height:12px;border-radius:6px;background:linear-gradient(currentColor,currentColor) 0/var(--v,0%) 100% no-repeat,var(--rail)}
.control input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:24px;height:24px;margin-top:-6px;border-radius:50%;background:currentColor;border:0;box-shadow:0 1px 4px #0004}
.control input[type=range]::-moz-range-track{height:12px;border-radius:6px;background:var(--rail)}.control input[type=range]::-moz-range-progress{height:12px;border-radius:6px;background:currentColor}.control input[type=range]::-moz-range-thumb{width:24px;height:24px;border-radius:50%;background:currentColor;border:0}
.control .k-row{display:flex;flex-wrap:wrap;gap:8px}.control .k-row button{min-height:44px;padding:8px 16px}.control .k-row button[aria-pressed=true]{background:var(--k);color:var(--on)}
.control ul{list-style:none;margin:0;padding:0;display:grid;gap:6px}.control li{display:flex;align-items:center;gap:12px;min-height:44px}.control li b{margin-left:auto;font-size:20px;font-weight:600}.control li button{width:44px;height:44px}.control li span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.control li .k-stop{width:auto;padding:0 20px;background:var(--k);color:var(--on)}
.control .k-problem{margin:0;font-size:15px;color:var(--bad,#ffb3a7)}
.control.tile{display:flex;flex-wrap:wrap;gap:12px;align-items:center;align-content:flex-start;padding:18px;border-radius:28px;background:var(--raised,var(--card,#141d2e));box-shadow:var(--lift,none);cursor:pointer;container-type:inline-size}.control.tile input,.control.tile button{cursor:pointer}
.control.tile>*{flex:1 0 100%}.control.tile .k-now{flex:1 1 170px}.control.tile .k-keys{flex:0 0 auto;margin-left:auto;gap:2px}.control.tile .k-keys button:not(.k-play){width:44px}.control.tile .k-text b,.control.tile.idle .k-text span{white-space:normal;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2}.control.tile[data-control=music] .k-now{flex-basis:210px}.control.tile .k-keys button:disabled:not(.k-play){display:none}
@container (max-width:392px){.control.tile[data-control=music]:not(.idle) .k-keys{flex:1 0 100%}}@container (max-width:330px){.control.tile:not(.idle) .k-keys{flex:1 0 100%}}
.control.page{gap:18px;max-width:640px;container-type:inline-size}.control.page .k-art{width:clamp(112px,30vw,184px);height:clamp(112px,30vw,184px);border-radius:24px;transform:perspective(640px) rotateY(22deg) scale(.94);transition:transform .9s cubic-bezier(.2,1.2,.3,1)}.control.page.playing .k-art{transform:perspective(640px) rotateY(0)}.control.page .k-art svg{width:40%;height:40%}.control.page .k-text b{font-size:clamp(22px,4.2vw,28px);white-space:normal;line-height:1.2;padding-bottom:.08em;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3}.control.page .k-text span{font-size:16.5px;margin-top:4px;white-space:normal}.control.page .k-keys{gap:16px}.control.page .k-keys button.k-play{width:68px;height:68px}.control.page .k-play svg{width:32px;height:32px}
.control.mini{display:flex;align-items:center;gap:10px;padding:10px;border-radius:20px}.control.mini .k-now{flex:1;gap:10px}.control.mini .k-art{width:52px;height:52px}.control.mini .k-text b{font-size:16px}.control.mini .k-text span{font-size:14px}.control.mini .k-keys{gap:4px}.control.mini .k-keys button{width:44px;height:44px}.control.mini .k-keys button.k-play{width:48px;height:48px}.control.mini .k-play svg{width:26px;height:26px}
@container (max-width:460px){.control.page .k-art{width:96px;height:96px;border-radius:20px}.control.page .k-text b{font-size:22px}}@container (max-width:290px){.control.page .k-art{width:72px;height:72px}.control.page .k-text b{font-size:18px}}
@media(max-height:520px){.control.page{gap:8px}.control.page .k-text b{-webkit-line-clamp:2}.control.page .k-keys button.k-play{width:56px;height:56px}}
@media(prefers-reduced-motion:reduce){.control button:active{transform:none}.control.page .k-art{transform:none!important;transition:none}}`;

let here = {send: () => Promise.reject(new Error('This page cannot control anything')), problem: () => {}, page: () => ''}, styled = false;
const state = {}, held = {}, places = new Set(), waiting = {};

function el(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) if (v != null) k.startsWith('on') ? e.addEventListener(k.slice(2), v) : k in e && k !== 'list' ? e[k] = v : e.setAttribute(k, v);
  e.append(...kids.flat().filter(x => x != null && x !== false)); return e;
}
function icon(name) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS(s.namespaceURI, 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', SHAPE[name]); s.append(p); return s;
}
const face = (b, name, label) => { if (b.dataset.icon !== name) { b.dataset.icon = name; b.replaceChildren(icon(name)); } if (b.getAttribute('aria-label') !== label) b.setAttribute('aria-label', label); };
const text = (e, t) => { if (e.textContent !== t) e.textContent = t; };
const time = s => { s = Math.max(0, Math.round(s)); const m = Math.floor(s / 60), hr = Math.floor(m / 60); return (hr ? hr + ':' + String(m % 60).padStart(2, '0') : m) + ':' + String(s % 60).padStart(2, '0'); };
const place = s => Math.min(s.dur || 0, (s.pos || 0) + (s.playing && !s.wait ? (Date.now() - s.at) / 1000 : 0));

/* For each kind one command after the other, so that the hub ends with the last touch: sent together, a Pause could arrive after its Play.
   Of a slider only the newest place waits. A command that gets no answer holds up the next one for five seconds at most. */
const line = {};
function send(kind, what, value, s) {
  const l = line[kind] ||= [], last = l[l.length - 1];
  if (l.length > 1 && last.what === what && ['light', 'volume', 'seek'].includes(what)) { last.value = value; last.s = s; return last.done; }
  const job = {what, value, s}; job.done = new Promise((yes, no) => { job.yes = yes; job.no = no; });
  if (l.push(job) === 1) go(kind);
  return job.done;
}
function go(kind) {
  const l = line[kind], job = l[0]; if (!job) return;
  for (const x of Object.values(held[kind] || {})) x.until = Math.max(x.until, Date.now() + 4000);
  const sent = new Promise(yes => yes(here.send(kind, job.what, job.value, job.s))), on = () => { if (l[0] === job) { clearTimeout(late); l.shift(); go(kind); } }, late = setTimeout(on, 5000);
  sent.then(job.yes, job.no); sent.then(on, on);
}

/* A change shows at once, everywhere on this page. Until the hub has it too, older news from the hub does not undo it. */
function change(kind, what, value, patch) {
  const s = state[kind] = {...state[kind], ...patch};
  for (const [k, v] of Object.entries(patch)) if (!['pos', 'at', 'was'].includes(k)) (held[kind] ||= {})[k] = {v, until: Date.now() + 4000};
  draw(kind);
  return send(kind, what, value, s).catch(e => { held[kind] = {}; if (here.refresh) here.refresh(kind); here.problem(e.message); });
}
/* A slider follows the finger, but not every step goes to the hub. */
function drag(kind, what, value, last) {
  const key = kind + what, go = () => { waiting[key] = null; change(kind, what, value, {[what]: value}); };
  clearTimeout(waiting[key]); state[kind] = {...state[kind], [what]: value}; (held[kind] ||= {})[what] = {v: value, until: Date.now() + 4000}; draw(kind);
  if (last) go(); else waiting[key] = setTimeout(go, 180);
}
function push(kind, news) {
  const h = held[kind] || {}, s = {...news, at: Date.now()};
  for (const [k, x] of Object.entries(h)) { if (Date.now() > x.until || !waiting[kind + k] && JSON.stringify(s[k]) === JSON.stringify(x.v)) delete h[k]; else s[k] = x.v; }
  state[kind] = s; draw(kind);
}

function build(root, kind, size) {
  const K = KINDS[kind], u = {}, put = [];
  const slide = (what, sign, label) => {
    const i = el('input', {type: 'range', min: 0, max: 100, 'aria-label': label, 'data-do': what}), o = el('output');
    const left = what === 'volume' ? el('button', {type: 'button', 'data-do': 'mute', onclick: () => { const s = state[kind], loud = s.volume > 0; change(kind, 'mute', null, loud ? {volume: 0, was: s.volume} : {volume: s.was || 40}); }}, icon(sign)) : el('span', {}, icon(sign));
    i.addEventListener('input', () => drag(kind, what, +i.value)); i.addEventListener('change', () => drag(kind, what, +i.value, true));
    u[what] = {row: el('div', {className: 'k-slide'}, left, i, o), i, o, left}; return u[what].row;
  };
  if (size === 'tile') { const to = here.page(kind); put.push(u.head = el(to ? 'a' : 'div', {className: 'k-head', href: to || null}, icon(K.icon), u.name = el('span', {}, K.name), to && el('span', {className: 'k-open'}, icon('open')))); }
  put.push(u.now = el('div', {className: 'k-now'}, u.art = el('div', {className: 'k-art'}, icon(K.icon)), el('div', {className: 'k-text'}, u.title = el('b'), u.text = el('span'))));
  if (kind === 'music' && size !== 'mini') {
    const i = el('input', {type: 'range', min: 0, max: 1, 'aria-label': 'Position in the song', 'data-do': 'seek'}), a = el('span'), b = el('output');
    i.addEventListener('input', () => { u.seeking = Date.now() + 2000; text(a, time(+i.value)); fill(i); });
    i.addEventListener('change', () => { u.seeking = 0; state.music = {...state.music, at: Date.now()}; change('music', 'seek', +i.value, {pos: +i.value}); });
    put.push((u.seek = {row: el('div', {className: 'k-slide k-seek'}, a, i, b), i, a, b}).row);
  }
  if (K.keys) put.push(u.keys = el('div', {className: 'k-keys', role: 'group', 'aria-label': K.name},
    u.prev = el('button', {type: 'button', 'data-do': 'prev', onclick: () => change(kind, 'prev', null, {})}), u.play = el('button', {type: 'button', className: 'k-play', 'data-do': 'toggle', onclick: () => { const on = !state[kind].playing; change(kind, on ? 'resume' : 'pause', null, {playing: on, pos: place(state[kind]), at: Date.now()}); }}),
    u.next = el('button', {type: 'button', 'data-do': 'next', onclick: () => change(kind, 'next', null, {})})));
  if (size !== 'mini') {
    if (K.light) put.push(slide('light', 'sun', K.light));
    if (K.volume) put.push(slide('volume', 'sound', K.volume));
    if (K.switches) put.push(u.switches = el('div', {className: 'k-row'}, Object.entries(K.switches).map(([k, name]) => { const b = el('button', {type: 'button', 'data-do': k, onclick: () => change(kind, k, !state[kind][k], {[k]: !state[kind][k]})}, name); return (u['s_' + k] = b); })));
    if (K.quick) put.push(u.list = el('ul'), el('div', {className: 'k-row'}, K.quick[size].map(m => el('button', {type: 'button', 'data-do': 'start', onclick: () => change(kind, 'start', m, {})}, m + ' min'))));
    put.push(u.problem = el('p', {className: 'k-problem', role: 'status'}));
  }
  root.classList.add('control', size); root.dataset.control = kind; root.replaceChildren(...put);
  if (size === 'tile' && here.page(kind)) root.addEventListener('click', e => { if (!e.composedPath().some(x => x.matches && x.matches('button,input,a,output,.k-slide,.k-keys'))) location.href = here.page(kind); });
  return u;
}
const fill = i => i.style.setProperty('--v', (i.max > 0 ? 100 * i.value / i.max : 0) + '%');

function show(p) {
  const s = state[p.kind], K = KINDS[p.kind], u = p.u;
  p.root.hidden = !s || (p.size === 'mini' && !s.title); if (!s || p.root.hidden) return;
  if (u.name) text(u.name, s.name || K.name);
  const to = p.size === 'tile' && here.page(p.kind); if (to && u.head.getAttribute('href') !== to) u.head.href = to;      // the hub may know the right page only later
  const title = s.title || K.idle, off = !!s.off; p.root.classList.toggle('idle', off || s.nothing === true); p.root.classList.toggle('playing', !!s.playing && !off && !s.nothing); text(u.title, title); text(u.text, s.text || '');
  u.now.hidden = !title && !s.text; u.title.hidden = !title;
  if (u.pic !== (s.art || '')) { if (u.pic && p.size !== 'mini' && !matchMedia('(prefers-reduced-motion:reduce)').matches) u.art.animate([{transform: 'perspective(500px) rotateY(-100deg)'}, {transform: 'perspective(500px) rotateY(0)'}], {duration: 700, easing: 'cubic-bezier(.2,.9,.3,1)'}); u.pic = s.art || ''; u.art.style.backgroundImage = u.pic ? 'url("' + u.pic.replace(/["\\\n]/g, encodeURIComponent) + '")' : ''; u.art.replaceChildren(...(u.pic ? [] : [icon(K.icon)])); }
  u.art.hidden = p.kind !== 'music';
  if (u.keys) {
    face(u.prev, 'prev', K.keys[0]); face(u.next, 'next', K.keys[3]); face(u.play, s.playing ? 'pause' : 'play', K.keys[s.playing ? 2 : 1]);
    u.prev.disabled = u.next.disabled = off || s.still === true; u.play.disabled = off || s.nothing === true;
  }
  if (u.seek) { u.seek.row.hidden = !s.dur; u.seek.i.disabled = off || s.fixed === true; if (s.dur) { u.seek.i.max = s.dur; tick(p); text(u.seek.b, time(s.dur)); } }
  for (const what of ['light', 'volume']) if (u[what]) {
    const v = s[what], w = u[what]; w.row.hidden = v == null; if (v == null) continue;
    w.i.disabled = off; w.i.min = s[what + '_min'] || 0; if (+w.i.value !== v) w.i.value = v; fill(w.i); text(w.o, v + '%');
    if (what === 'volume') { face(w.left, v ? 'sound' : 'mute', v ? 'Mute' : 'Sound on'); w.left.disabled = off; }
  }
  if (u.switches) { let n = 0; for (const k of Object.keys(K.switches)) { const b = u['s_' + k]; b.hidden = s[k] == null; if (!b.hidden) n++; b.disabled = off; b.setAttribute('aria-pressed', String(!!s[k])); } u.switches.hidden = !n; }
  if (u.list) {
    const key = JSON.stringify([s.timers, s.ringing]);
    if (u.shown !== key) { u.shown = key; u.list.replaceChildren(...(s.ringing ? [el('li', {}, el('span', {}, s.ringing), el('b'), el('button', {type: 'button', className: 'k-stop', 'data-do': 'quiet', onclick: () => change(p.kind, 'quiet', null, {ringing: ''})}, 'Stop'))] : []),
      ...(s.timers || []).map(t => el('li', {}, el('span', {}, t.label || 'Timer'), el('b', {'data-end': t.end}), el('button', {type: 'button', 'data-do': 'cancel', 'aria-label': 'Cancel ' + (t.label || 'the timer'), onclick: () => change(p.kind, 'cancel', t.id, {timers: s.timers.filter(x => x.id !== t.id)})}, icon('cross'))))); }
    u.list.hidden = !u.list.children.length; u.now.hidden = !u.list.hidden && !s.title; tick(p);
  }
  if (u.problem) { text(u.problem, s.problem || ''); u.problem.hidden = !s.problem; }
}
function tick(p) {
  const s = state[p.kind], k = p.u.seek; if (!s) return;
  if (k && s.dur && Date.now() > (k.i.dataset.busy || 0) && Date.now() > (p.u.seeking || 0)) { const v = place(s); k.i.value = v; fill(k.i); text(k.a, time(v)); }
  if (p.u.list) for (const b of p.u.list.querySelectorAll('[data-end]')) text(b, time(b.dataset.end - Date.now() / 1000 - (s.later || 0)));
}
function draw(kind) { for (const p of places) if (p.kind === kind) p.root.isConnected || !p.was ? (p.was = p.was || p.root.isConnected, show(p)) : places.delete(p); }
setInterval(() => { for (const p of places) if (!p.root.hidden) tick(p); }, 500);

window.Controls = {
  KINDS, icon, push, get: kind => state[kind],
  /** What this page shows, such as ['music', 'photos']. Only a mini player gives ['mini']: it needs no volume. */
  wanted: () => { const all = [...places].filter(p => p.root.isConnected); return all.length && all.every(p => p.size === 'mini') ? ['mini'] : [...new Set(all.map(p => p.kind))]; },
  /** send(kind, what, value) brings a change to the hub and gives a promise. problem(text) shows what went wrong. page(kind) is where a tile leads. */
  setup(options) { here = {...here, ...options}; },
  mount(root, kind, {size = 'tile'} = {}) {
    if (!styled) { styled = true; document.head.append(el('style', {}, CSS)); }
    for (const p of places) if (p.root === root) places.delete(p);
    const p = {root, kind, size, u: build(root, kind, size)}; places.add(p); show(p); return root;
  },
};
})();
