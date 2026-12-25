// Where music or photos come from, on the page where people use them: one line for each, with its switch.
import {h, icon, get, post, act} from '/web/hub.js';
import {form} from '/web/forms.js';

/** `kind`: music or photos. A tap on a line opens it, and all it needs is inside.
    rooms[id](source, again) may give elements of its own for a line. `paste(text)` plays a pasted link. Sources in `fixed` have no switch here. */
export function sources(box, kind, {order = [], rooms = {}, paste, fixed = []} = {}) {
  const lines = new Map(), place = s => order.indexOf(s.id) + 1 || 99;
  let all = [], open = location.hash.slice(1);
  box.classList.add('sources');

  function inside(s) {
    if (!s.on) return [h('p', {class: 'soft'}, s.about), h('div', {}, h('button', {class: 'main', onclick: act(() => turn(s, true))}, 'Switch on'))];
    const own = rooms[s.id]?.(s, again) || [], set = s.settings.filter(x => x.kind !== 'cities'), input = h('input', {placeholder: 'Paste the link here', 'aria-label': 'Link from ' + s.name, autocomplete: 'off', inputMode: 'url', required: true});
    return [...own,
      s.sites.length > 0 && h('div', {class: 'line'}, s.sites.map((x, i) => h('a', {class: 'button', href: x.url, target: '_blank', rel: 'noopener noreferrer'}, 'Open ' + x.name))),
      s.hosts.length > 0 && paste && h('p', {class: 'soft'}, 'Pick something there, choose Share and copy the link.'),
      s.hosts.length > 0 && paste && h('form', {class: 'line', onsubmit: act(async e => { e.preventDefault(); await paste(input.value.trim()); input.value = ''; })}, input, h('button', {class: 'main'}, 'Play')),
      !own.length && h('p', {class: 'soft'}, s.about),
      set.length > 0 && h('details', {open: !!s.problem || !own.length && !s.sites.length}, h('summary', {}, 'Settings', icon('fold')), form(set, v => post('/api/addon', {id: s.id, settings: v}), {saved: () => setTimeout(again, 900)}))].filter(Boolean);
  }
  async function turn(s, on, show = true) { open = on ? (show ? s.id : open) : open === s.id ? '' : open; await post('/api/addon', {id: s.id, on}); await again(); }
  function line(s) {
    const text = h('small'), room = h('div', {class: 'room', id: 'room-' + s.id}), name = h('button', {type: 'button', class: 'name', 'aria-controls': room.id}, h('span', {class: 'round'}, icon(s.icon)), h('span', {}, s.name, text), icon('fold'));
    const flip = fixed.includes(s.id) ? null : h('input', {type: 'checkbox', role: 'switch', 'aria-label': 'Use ' + s.name}), root = h('li', {class: 'source', id: s.id}, h('div', {class: 'top'}, name, flip), room);
    let now, shown;
    name.onclick = () => { open = open === now.id ? '' : now.id; draw(); };
    if (flip) flip.onchange = act(async () => { try { await turn(now, flip.checked); } catch (x) { flip.checked = now.on; throw x; } });
    return {root, draw(next) {
      now = next; root.classList.toggle('off', !now.on); if (flip) flip.checked = now.on;
      text.textContent = now.on && now.problem || now.text || now.short || now.about; text.className = now.on && now.problem ? 'bad' : '';
      const wide = open === now.id; name.setAttribute('aria-expanded', wide); room.hidden = !wide;
      if (wide && shown !== now.on) { shown = now.on; room.replaceChildren(...inside(now)); }       // only then, so that nothing you type gets lost
      if (!wide) { shown = undefined; room.replaceChildren(); }
    }};
  }
  function draw() {
    for (const s of all) { if (!lines.has(s.id)) lines.set(s.id, line(s)); lines.get(s.id).draw(s); }
    const want = all.map(s => lines.get(s.id).root); if (want.some((e, i) => box.children[i] !== e) || box.children.length !== want.length) box.replaceChildren(...want);
  }
  async function again() { all = (await get('/api/sources?kind=' + kind)).sort((a, b) => place(a) - place(b)); draw(); return all; }
  return {again, turn, get all() { return all; }, show(id) { open = id; draw(); lines.get(id)?.root.scrollIntoView({block: 'nearest', behavior: 'smooth'}); }};
}
