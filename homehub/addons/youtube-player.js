// Plays one track with the official YouTube player, which is in youtube-frame.html. See "Your own player" in docs/ADDONS.md.
const FILE = '/addon-files/youtube/youtube-frame.html', SITE = 'https://phoenixdatasolutions.github.io/HomeHub/player.html';

/** Where the page with the player can be. YouTube refuses most well-known songs on a page whose address is only a number, so it gets an address with a name. */
export function places({protocol, hostname, port, origin} = location) {
  if (!/^[\d.]+$|^\[/.test(hostname)) return [origin + FILE];
  if (/^127\.|^\[::1\]$/.test(hostname)) return [`${protocol}//localhost${port && ':' + port}${FILE}`, origin + FILE];
  return [SITE, origin + FILE];             // another screen at home: without the website, at least some songs play
}

export const patience = {answer: 20000};              // how long YouTube may take, in thousandths of a second
export const size = {width: 320, height: 200};      // YouTube asks for at least 200 by 200

export async function create(box, play, tell) {
  const frame = document.createElement('iframe'), send = m => frame.contentWindow?.postMessage({homehub: m}, new URL(frame.src).origin);
  Object.assign(frame, {title: 'YouTube', allow: 'autoplay; encrypted-media; fullscreen; picture-in-picture', allowFullscreen: true});
  frame.style.cssText = `display:block;border:0;width:${size.width}px;height:${size.height}px`;
  let heard = () => {}, late;
  const listen = e => { if (e.source === frame.contentWindow && e.origin === new URL(frame.src).origin && e.data?.homehub) heard(e.data.homehub); };
  const stop = () => { removeEventListener('message', listen); frame.remove(); };
  addEventListener('message', listen);
  // The right page says "up" while it loads. One that has loaded and says nothing is an error page, so there is no need to wait longer.
  const open = src => new Promise(ok => { let late = setTimeout(ok, 6000, false); heard = m => { if (m.up) { clearTimeout(late); ok(true); } };
    frame.onload = () => { clearTimeout(late); late = setTimeout(ok, 700, false); }; frame.src = src; if (!frame.isConnected) box.append(frame); });
  try {
    let up = false;
    for (const src of places()) if (!up) up = await open(src);
    if (!up) throw new Error('The page with the YouTube player does not open');
    await new Promise((ok, no) => {
      late = setTimeout(no, patience.answer, new Error('YouTube does not answer'));
      heard = m => { if (m.ready) ok(); if (m.failed) no(new Error(m.failed)); if (m.tell) tell(m.tell); }; send({load: play});
    });
  } catch (e) { stop(); throw e; } finally { clearTimeout(late); }
  return {play: () => send({do: 'play'}), pause: () => send({do: 'pause'}), seek: to => send({do: 'seek', to}), volume: to => send({do: 'volume', to}), destroy: stop};
}
