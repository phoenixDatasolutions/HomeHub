// Plays one track with the official YouTube player. See "Your own player" in docs/ADDONS.md.
let api;
const load = () => api ??= new Promise((ok, no) => {
  window.onYouTubeIframeAPIReady = () => ok(window.YT);
  const s = document.createElement('script');
  s.src = 'https://www.youtube.com/iframe_api';
  s.onerror = () => { api = null; no(new Error('YouTube cannot be reached')); };
  document.head.append(s);
});

export const size = {width: 320, height: 200};      // YouTube asks for at least 200 by 200

export async function create(box, play, tell) {
  const YT = await load();
  const spot = document.createElement('div');
  box.append(spot);
  let timer;
  const player = await new Promise(ok => {
    const p = new YT.Player(spot, {
      width: size.width, height: size.height, videoId: play.video,
      playerVars: {autoplay: 1, playsinline: 1, origin: location.origin, ...(play.list ? {listType: 'playlist', list: play.list} : {})},
      events: {
        onReady: () => ok(p),
        onError: e => tell({error: [101, 150].includes(e.data) ? 'The owner does not allow this video outside YouTube' : 'YouTube cannot play this video', skip: true}),
        onStateChange: e => {
          const S = YT.PlayerState;
          if (e.data === S.PLAYING) tell({playing: true});
          if (e.data === S.PAUSED) tell({playing: false});
          const list = p.getPlaylist?.();
          if (e.data === S.ENDED && (!list || p.getPlaylistIndex() >= list.length - 1)) tell({ended: true});
        },
      },
    });
  });
  timer = setInterval(() => tell({position: player.getCurrentTime?.() || 0, duration: player.getDuration?.() || 0}), 1000);
  return {
    play: () => player.playVideo(),
    pause: () => player.pauseVideo(),
    seek: s => player.seekTo(s, true),
    volume: v => player.setVolume(v),
    destroy: () => { clearInterval(timer); player.destroy(); },
  };
}
