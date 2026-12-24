// Plays one track with the official Spotify player. See "Your own player" in docs/ADDONS.md.
let api;
const load = () => api ??= new Promise((ok, no) => {
  window.onSpotifyIframeApiReady = ok;
  const s = document.createElement('script');
  s.src = 'https://open.spotify.com/embed/iframe-api/v1';
  s.onerror = () => { api = null; no(new Error('Spotify cannot be reached')); };
  document.head.append(s);
});

export const size = {width: 340, height: 152};

export async function create(box, play, tell) {
  const spotify = await load();
  const spot = document.createElement('div');
  box.append(spot);
  const c = await new Promise(ok => spotify.createController(spot, {uri: play.uri, width: size.width, height: size.height}, ok));
  let begun = false;
  c.addListener('ready', () => c.play());
  c.addListener('playback_update', ({data}) => {
    const position = data.position / 1000, duration = data.duration / 1000;
    if (!data.isPaused) begun = true;
    if (begun && data.isPaused && duration && position >= duration - .5 && /:(track|episode):/.test(play.uri)) { begun = false; return tell({ended: true}); }
    if (begun) tell({position, duration, playing: !data.isPaused});
  });
  return {
    play: () => begun ? c.resume() : c.play(),
    pause: () => c.pause(),
    seek: s => c.seek(s),
    volume: () => {},                                // Spotify's player has no volume control
    destroy: () => c.destroy(),
  };
}
