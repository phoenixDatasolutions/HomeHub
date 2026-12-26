// The camera of the phone the hub runs on. Home and the page of the phone show the same: one picture, and one button for the other side.
import {h, get, post, act, toast} from '/web/hub.js';

const API = '/api/addons/kiosk/', OTHER = {front: 'back', back: 'front'};
const CSS = `
.cam{gap:14px}.cam .see{position:relative;border-radius:18px;overflow:hidden;background:#000;aspect-ratio:4/3;cursor:zoom-in}.cam .see img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;opacity:0;transition:opacity .25s}.cam .see img.on{opacity:1}
.cam .see.busy img{filter:blur(14px)}.cam .see.busy:after{content:"";position:absolute;left:50%;top:50%;width:38px;height:38px;margin:-19px;border:4px solid #fff5;border-top-color:#fff;border-radius:50%;animation:cam 1s linear infinite}@keyframes cam{to{transform:rotate(1turn)}}
.cam .cam-keys{display:flex;flex-wrap:wrap;gap:8px}.cam .cam-keys button{flex:1 1 auto;min-height:52px;padding:0 18px;font-size:16px}.cam .cam-keys .main{background:var(--k);color:var(--on)}.cam p{margin:0;font-size:14.5px;line-height:1.4;opacity:.72}
.cam.large{position:fixed;inset:0;z-index:60;display:flex;flex-direction:column;background:#000;color:#fff;border-radius:0;padding:12px;margin:0}.cam.large .see{flex:1;min-height:0;aspect-ratio:auto;cursor:zoom-out}.cam.large .k-head,.cam.large p{display:none}`;
const PATH = 'M4 8h3l2-3h6l2 3h3v11H4zM12 17a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7z';

export function camera(root) {
  let side = 'front', live = false, job = 0, since = 0, state = null;
  try { if (localStorage.camera === 'back') side = 'back'; } catch {}
  if (!document.querySelector('#cam-css')) document.head.append(h('style', {id: 'cam-css'}, CSS));
  const sign = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), line = document.createElementNS(sign.namespaceURI, 'path');
  sign.setAttribute('viewBox', '0 0 24 24'); line.setAttribute('d', PATH); line.setAttribute('style', 'fill:none;stroke:currentColor;stroke-width:1.8;stroke-linejoin:round'); sign.append(line);
  const see = h('div', {class: 'see', hidden: true, onclick: () => root.classList.toggle('large')}), text = h('p'), keys = h('div', {class: 'cam-keys'});
  root.className = 'control tile cam'; root.hidden = true; root.replaceChildren(h('div', {class: 'k-head'}, sign, h('span', {}, 'Camera')), see, text, keys);

  const drop = img => { img.onerror = null; img.removeAttribute('src'); img.remove(); };
  function close() { job++; live = false; see.hidden = true; see.classList.remove('busy'); root.classList.remove('large'); see.querySelectorAll('img').forEach(drop); draw(); }

  /** The picture of the other side is on its way while the last one still shows, so nothing jumps. */
  async function open(to) {
    const me = ++job; side = to; live = true; since = Date.now(); see.hidden = false; see.classList.add('busy'); draw();
    try { localStorage.camera = to; } catch {}
    let img;
    try {
      const {ticket} = await post(API + 'look'); if (me !== job) return;
      img = h('img', {alt: `What the ${to} camera sees`}); see.append(img);
      await new Promise((ok, no) => {
        const look = setInterval(() => { if (img.naturalWidth || me !== job) done(ok); }, 60), late = setTimeout(() => done(no), 12000), done = f => { clearInterval(look); clearTimeout(late); f(new Error('The camera gives no picture. Is Home Hub open on the phone, and may it use the camera?')); };
        img.onerror = () => done(no); img.src = `${API}camera?side=${to}&ticket=${ticket}`;
      });
      if (me !== job) return drop(img);
      since = Date.now(); see.style.aspectRatio = `${img.naturalWidth}/${img.naturalHeight}`; img.onerror = null;
      see.querySelectorAll('img').forEach(i => { if (i !== img) setTimeout(drop, 260, i); }); img.classList.add('on'); see.classList.remove('busy');
    } catch (e) { if (img) drop(img); if (me === job) { close(); toast(e.message); } }
  }
  const allow = on => act(async () => { await post('/api/addons/thisphone/set', {camera: on}); await check(); });

  function draw() {
    if (!state) return;
    const on = state.camera, k = JSON.stringify([on, state.here, live, side]); if (draw.k === k) return; draw.k = k;
    text.textContent = live ? 'Tap the picture to make it larger or smaller.' : on ? 'See through the front or the back camera. The phone shows a sign while somebody looks, and no picture is kept.'
      : state.here ? 'The camera is off. Switch it on to look through it from here and from your other devices.' : 'The camera is off. It can only be switched on at the phone itself: Home, Camera.';
    keys.replaceChildren(...(live ? [h('button', {class: 'main', onclick: () => open(OTHER[side])}, `Switch to the ${OTHER[side]} camera`), h('button', {onclick: close}, 'Stop')]
      : on ? [h('button', {class: 'main', onclick: () => open('front')}, 'Front camera'), h('button', {class: 'main', onclick: () => open('back')}, 'Back camera'), state.here && h('button', {onclick: allow(false)}, 'Switch off')]
      : [state.here && h('button', {class: 'main', onclick: allow(true)}, 'Switch the camera on')]).filter(Boolean));
    keys.hidden = !keys.firstChild;
  }
  async function check() {
    const me = job; let s; try { s = await get(API + 'extras'); } catch { return; }
    state = s; root.hidden = !s.own;
    if (live && !s.camera) { close(); toast('The camera was switched off at the phone'); }
    else if (live && me === job && s.side && s.side !== side && Date.now() - since > 3000) open(s.side);          // somebody else who looks chose the other side
    draw();
  }
  check(); setInterval(() => { if (!document.hidden) check(); }, 4000);
  addEventListener('pagehide', close); addEventListener('keydown', e => { if (e.key === 'Escape') root.classList.remove('large'); });
}
