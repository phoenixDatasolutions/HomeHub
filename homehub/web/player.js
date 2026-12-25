// The part that makes sound. It runs on the one screen that is picked as speaker and follows the queue kept by the hub.
import {post} from '/web/hub.js';

/** Plain sound files and streams. Other kinds of players come from add-ons and look the same from outside. */
async function audioPlayer(play, tell, start, blocked) {
  const a = new Audio();
  a.preload = 'auto';
  if (start > 3 && !play.live) a.addEventListener('loadedmetadata', () => { a.currentTime = start; }, {once: true});
  a.addEventListener('ended', () => tell({ended: true}));
  a.addEventListener('error', () => tell({error: play.live ? 'This station does not answer' : 'This file cannot be played', skip: true}));
  a.src = play.url;
  const timer = setInterval(() => { if (!a.paused) tell({position: a.currentTime, duration: Number.isFinite(a.duration) ? a.duration : 0}); }, 1000);
  const go = () => a.play().then(() => blocked(null), e => { if (e.name === 'NotAllowedError') blocked(go); });
  return {
    play: go, pause: () => a.pause(), seek: s => { a.currentTime = s; }, volume: v => { a.volume = v / 100; },
    destroy: () => { clearInterval(timer); blocked(null); a.pause(); a.removeAttribute('src'); a.load(); },
  };
}

export class Speaker {
  /** box: where a player with a picture may appear. blocked(fn): the browser wants a tap first; call fn from that tap.
      late(fn): a player with a picture has not started after ten seconds, so people should see it; late(null) when it has. */
  static patience = 10000;

  constructor({id, box, blocked, late = blocked}) { Object.assign(this, {id, box, blocked, late, turn: -1, player: null, job: 0, seek: null, told: 0, changed: 0}); }

  tell(turn, report) {
    if (turn !== this.turn) return;
    if (report.position > 0 || report.error) { this.began = true; this.started(); }
    // Right after a button press the player may still report how it was before.
    if ('playing' in report && Date.now() - this.changed < 2000) { report = {...report}; delete report.playing; }
    const urgent = report.ended || report.error || report.late || 'playing' in report;
    if (!urgent && (!('position' in report) || Date.now() - this.told < 1500)) return;
    this.told = Date.now();
    post('/api/music/report', {...report, turn, speaker: this.id}).catch(() => {});
  }

  started() { clearTimeout(this.slow); if (this.shown) { this.shown = false; this.late(null); } }

  wait() {
    clearTimeout(this.slow);
    this.slow = setTimeout(() => { if (!this.player || !this.state?.playing) return; this.shown = true; this.late(() => this.player?.play()); this.tell(this.turn, {late: true}); }, Speaker.patience);
  }

  stop() {
    this.started(); this.began = false;
    this.job++; this.loading = false;               // a player that is still being made is not waited for: it may never answer
    this.player?.destroy(); this.player = null; this.playing = null;
    this.box.replaceChildren(); this.box.hidden = true;
  }

  async update(s) {
    const track = s.queue[s.index];
    if (s.speaker !== this.id || !track) { if (this.turn !== -1) this.stop(); this.turn = -1; return; }
    if (s.turn !== this.turn) { this.stop(); this.turn = s.turn; this.seek = s.seek?.n; }
    this.state = s;
    if (!this.player) { if (s.playing && !this.loading) await this.load(track, s.position); return; }
    if (this.playing !== s.playing) { this.playing = s.playing; this.changed = Date.now(); s.playing ? this.player.play() : this.player.pause(); if (s.playing && !this.began && track.play.type === 'script') this.wait(); }
    if (s.seek && s.seek.n !== this.seek) { this.seek = s.seek.n; this.player.seek(s.seek.to); }
    if (s.volume !== this.loud) { this.loud = s.volume; this.player.volume(s.volume); }
  }

  async load(track, start) {
    const job = ++this.job, turn = this.turn, tell = r => this.tell(turn, r);
    this.loading = true;
    let player;
    try {
      if (track.play.type === 'script') {
        const made = await import(track.play.src);
        if (job !== this.job) return;
        const spot = document.createElement('div');
        this.box.replaceChildren(spot); this.box.hidden = false;
        Object.assign(this.box.style, {width: made.size.width + 'px', height: made.size.height + 'px'});
        player = await made.create(spot, track.play, tell);
      } else player = await audioPlayer(track.play, tell, start, this.blocked);
    } catch (e) {
      if (job === this.job) tell({error: e.message || 'This player could not be started', skip: true});
      return;
    } finally { if (job === this.job) this.loading = false; }
    if (job !== this.job) return player.destroy();
    this.player = player; this.loud = null; this.playing = null;
    if (track.play.type === 'script' && start > 3) player.seek(start);         // it played on another page before
    this.update(this.state);
  }
}
