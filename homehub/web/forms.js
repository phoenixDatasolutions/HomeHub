// The fields of the settings, for every page that has some. The place of a setting is where people use the thing.
import {h, act, toast} from '/web/hub.js';

export function field(s) {
  if (s.kind === 'toggle') return h('label', {class: 'tick'}, h('input', {type: 'checkbox', name: s.key, checked: s.value}), h('span', {}, s.label, s.help && h('small', {}, s.help)));
  const input = s.kind === 'choice' ? h('select', {name: s.key}, s.choices.map(([v, l]) => h('option', {value: v, selected: v === s.value}, l)))
    : h('input', {name: s.key, type: {number: 'number', secret: 'password'}[s.kind] || 'text', step: 'any', min: s.low, max: s.high, value: s.value, autocomplete: 'off', placeholder: s.filled ? 'Saved. Type a new one to change it' : ''});
  return h('label', {}, h('span', {}, s.label), input, s.help && h('small', {}, s.help));
}
const values = (f, list) => Object.fromEntries(list.map(s => [s.key, s.kind === 'toggle' ? f.elements[s.key].checked : f.elements[s.key].value]));

/** Simple choices save themselves. What belongs together, such as an address and its key, waits for the button.
    `save` gets the new values, `saved` runs after it, `watch` runs now and at every change. */
export function form(list, save, {saved = () => {}, watch = () => {}} = {}) {
  const own = list.every(s => ['toggle', 'choice', 'number'].includes(s.kind) || s.key === 'home');
  const f = h('form', {class: 'fields' + (own ? '' : ' wide'),
    onsubmit: act(async e => { e.preventDefault(); if (own) return; await save(values(f, list)); toast('Saved'); saved(); }),
    onchange: act(async e => { watch(f); if (!own || !f.reportValidity()) return; const s = list.find(s => s.key === e.target.name); await save({[s.key]: values(f, [s])[s.key]}); toast('Saved'); if (s.key === 'theme') location.reload(); })},
  list.map(field), !own && h('div', {}, h('button', {class: 'main'}, 'Save')));
  watch(f);
  return f;
}

/** The settings of the hub itself, in the groups people think in. The empty one takes what is in no other. */
export const GROUPS = [['Home', ['home', 'theme']], ['Photo frame', []], ['At night', ['night', 'night_level', 'night_from', 'night_to']]];
const night = f => { for (const e of f.elements) if (e.name.startsWith('night_')) e.closest('label').hidden = !f.elements.night.checked; };
export function group(name, all, save) {
  const named = GROUPS.flatMap(g => g[1]), keys = GROUPS.find(g => g[0] === name)[1];
  return form(all.filter(s => keys.length ? keys.includes(s.key) : !named.includes(s.key)), save, keys.includes('night') ? {watch: night} : {});
}
