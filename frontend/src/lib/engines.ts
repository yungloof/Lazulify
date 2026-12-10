import { ApiError, peek, post } from './api';
import { uriQuery } from './router';
import { command, currentPosition, resync, useStore } from './store';
import type { Device, PlayerState, RepeatMode, Source, Track } from './types';

/**
 * Two engines make sound: Spotify's player, commanded through the local API, and this
 * window's own <audio> element. A play request is resolved to a Source by the backend
 * and handed to the engine for that kind; every other control goes to whichever engine
 * is sounding. Nothing outside this file knows there is more than one.
 */

export type PlayRequest = {
  track: Track;
  context?: string | null;
  /** The list the track was picked from, so playback can carry on down it. */
  list?: Track[];
};

type Engine = {
  /** Start a track. `keep` marks a move inside this engine's own queue. */
  play(source: Source, request: PlayRequest, keep: boolean): void;
  toggle(): void;
  next(): void;
  previous(): void;
  seek(positionMs: number): void;
  setVolume(percent: number): void;
  setShuffle(enabled: boolean): void;
  setRepeat(mode: RepeatMode): void;
  queueAdd(track: Track): Promise<boolean>;
  queueRemove(uid: string): void;
  queueJump(uid: string): void;
  queueClear(): void;
  sleep(seconds: number | null): Promise<boolean>;
  /** Go quiet because the other engine is taking over. */
  halt(): void;
};

const store = () => useStore.getState();
const fail = (error: unknown, fallback: string) =>
  store().toast(error instanceof ApiError ? error.message : fallback, 'error');
/** Spotify has somewhere to play: a change can be shown before it is confirmed. */
const canPlay = () => store().player.status === 'ready' || store().player.status === 'idle';
const quietSpotify = () => void post('/api/player/pause').catch(() => undefined);

/* ---------------------------------------------------------------- Spotify */

let volumeTimer = 0;
let volumeWanted = -1;

const web: Engine = {
  play(source, { track, context }) {
    if (store().player.status !== 'signed_out') {
      store().patchPlayer({ track, is_playing: true, position_ms: 0, duration_ms: track.duration_ms });
    }
    const inContext = context?.startsWith('spotify:') ? context : null;
    void command('play', inContext ? { uri: source.url, context: inContext } : { uri: source.url });
  },

  toggle() {
    const { player } = store();
    if (!player.track) {
      void command('toggle');
      return;
    }
    store().patchPlayer({ is_playing: !player.is_playing });
    void command(player.is_playing ? 'pause' : 'resume');
  },

  /** The queue already says what comes next, so the bar shows it before Spotify answers. */
  next() {
    const { player } = store();
    const upcoming = player.queue[0];
    if (upcoming && player.track && player.status !== 'signed_out') {
      store().patchPlayer({ queue: player.queue.slice(1) }, false);
      store().patchPlayer({ track: upcoming, is_playing: true, position_ms: 0, duration_ms: upcoming.duration_ms });
    }
    void command('next');
  },

  /** Past the first seconds, "previous" restarts the track: that much is known at once. */
  previous() {
    if (store().player.track && currentPosition() > 3000) store().patchPlayer({ position_ms: 0 });
    void command('previous');
  },

  seek(positionMs) {
    store().patchPlayer({ position_ms: positionMs });
    void command('seek', { position_ms: positionMs });
  },

  /** Volume follows the pointer at once; the command is paced so a drag stays light. */
  setVolume(percent) {
    const { player } = store();
    if (!player.device) return;
    volumeWanted = percent;
    useStore.setState({
      player: {
        ...player,
        device: { ...player.device, volume: percent },
        devices: player.devices.map((device) => (device.active ? { ...device, volume: percent } : device)),
      },
    });
    if (volumeTimer) return;
    volumeTimer = window.setTimeout(() => {
      volumeTimer = 0;
      void post('/api/player/volume', { percent: volumeWanted }).catch((error: unknown) => {
        fail(error, 'Não deu para mudar o volume.');
        resync();
      });
    }, 90);
  },

  setShuffle(enabled) {
    store().patchPlayer({ shuffle: enabled });
    void command('shuffle', { enabled });
  },

  setRepeat(mode) {
    store().patchPlayer({ repeat: mode });
    void command('repeat', { mode });
  },

  queueAdd(track) {
    if (!track.uri.startsWith('spotify:')) {
      store().toast('A fila do Spotify não aceita arquivos do computador. Toque o arquivo para começar uma fila local.');
      return Promise.resolve(false);
    }
    return command('queue_add', { uri: track.uri });
  },
  queueRemove(uid) {
    store().patchPlayer({ queue: store().player.queue.filter((entry) => entry.uid !== uid) });
    void command('queue_remove', { uid });
  },
  queueJump(uid) {
    const { player } = store();
    const target = player.queue.find((entry) => entry.uid === uid);
    if (target) store().patchPlayer({ track: target, is_playing: true, position_ms: 0, duration_ms: target.duration_ms });
    void command('queue_jump', { uid });
  },
  queueClear() {
    store().patchPlayer({ queue: store().player.queue.filter((entry) => entry.provider !== 'queue') });
    void command('queue_clear');
  },
  sleep: (seconds) => command('sleep', { seconds }),

  halt() {
    if (store().player.is_playing || store().remote.is_playing) quietSpotify();
  },
};

/* ------------------------------------------------------------ this computer */

export const LOCAL_DEVICE = 'lazulify-local';
const VOLUME_KEY = 'lazulify.volume';

type Item = { track: Track; context: string | null; uid: string };

const audio = new Audio();
audio.preload = 'auto';

let current: Item | null = null;
/** What follows from the list the track was picked from. */
let upcoming: Item[] = [];
/** What the listener queued by hand; it plays first. */
let manual: Item[] = [];
let past: Item[] = [];
let natural: Track[] = [];
let shuffled = false;
let repeat: RepeatMode = 'off';
let volume = Number(localStorage.getItem(VOLUME_KEY) ?? 70);
let sleepAt = 0;
let sleepTimer = 0;
let sleepTick = 0;
let uidCount = 0;

if (!Number.isFinite(volume) || volume < 0 || volume > 100) volume = 70;

const item = (track: Track, context: string | null): Item => ({ track, context, uid: `local-${(uidCount += 1)}` });

function mix<T>(items: T[]): T[] {
  const out = items.slice();
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

/** The rest of the list: what comes after the track, or everything else when shuffling. */
function after(track: Track, context: string | null): Item[] {
  const at = natural.findIndex((entry) => entry.uri === track.uri);
  const rest = (shuffled ? natural.filter((_, index) => index !== at) : natural.slice(at + 1)).filter(
    (entry) => entry.playable,
  );
  return (shuffled ? mix(rest) : rest).map((entry) => item(entry, context));
}

function publish() {
  if (!current) return;
  const { remote } = store();
  const device: Device = { id: LOCAL_DEVICE, name: 'Este computador', type: 'computer', volume, active: true };
  const known = Number.isFinite(audio.duration) && audio.duration > 0;
  const length = known ? audio.duration * 1000 : current.track.duration_ms;
  const state: PlayerState = {
    demo: remote.demo,
    status: 'ready',
    message: '',
    devices: [device, ...remote.devices.map((entry) => ({ ...entry, active: false }))],
    device,
    track: current.track,
    is_playing: !audio.paused && !audio.ended,
    position_ms: Math.min(audio.currentTime * 1000, length),
    duration_ms: length,
    speed: audio.playbackRate || 1,
    shuffle: shuffled,
    repeat,
    context_uri: current.context,
    allows: {},
    queue: [
      ...manual.map((entry) => ({ ...entry.track, uid: entry.uid, provider: 'queue' })),
      ...upcoming.slice(0, 60).map((entry) => ({ ...entry.track, uid: entry.uid, provider: 'context' })),
    ],
    history: past.map((entry) => entry.track),
    liked: null,
    sleep_remaining: sleepAt ? Math.max(0, (sleepAt - Date.now()) / 1000) : null,
  };
  store().applyLocal(state);
}

function announce(track: Track) {
  if (!('mediaSession' in navigator)) return;
  navigator.mediaSession.metadata = new MediaMetadata({
    title: track.name,
    artist: track.artists.map((artist) => artist.name).join(', '),
    album: track.album?.name ?? '',
    artwork: track.image ? [{ src: new URL(track.image, location.href).href }] : [],
  });
}

function clearSleep() {
  window.clearTimeout(sleepTimer);
  window.clearInterval(sleepTick);
  sleepAt = 0;
}

/** Move to another item of this queue. `step` updates the queue once its source is known. */
function move(target: Item, step: () => void) {
  void begin({ track: target.track, context: target.context }, step);
}

function advance() {
  const queued = manual[0];
  let pool = upcoming;
  if (!queued && pool.length === 0 && repeat === 'context' && current) {
    const context = current.context;
    const all = natural.filter((entry) => entry.playable);
    pool = (shuffled ? mix(all) : all).map((entry) => item(entry, context));
  }
  const target = queued ?? pool[0];
  if (!target) {
    publish();
    return;
  }
  move(target, () => {
    if (queued) manual = manual.filter((entry) => entry !== target);
    else upcoming = pool.slice(1);
  });
}

for (const event of ['play', 'playing', 'pause', 'seeked', 'durationchange', 'ratechange'] as const) {
  audio.addEventListener(event, publish);
}
audio.addEventListener('timeupdate', () => {
  // The bar counts time on its own between events; correct it only when it has drifted.
  if (current && Math.abs(currentPosition() - audio.currentTime * 1000) > 350) publish();
});
audio.addEventListener('ended', () => {
  if (repeat === 'track') {
    audio.currentTime = 0;
    void audio.play().catch(() => undefined);
    return;
  }
  advance();
});
audio.addEventListener('error', () => {
  if (!current || !audio.getAttribute('src')) return;
  store().toast('Não deu para tocar esse arquivo. O formato pode não ser aceito neste computador.', 'error');
  publish();
});

const local: Engine = {
  play(source, { track, context = null, list }, keep) {
    if (current) past = [...past, current].slice(-50);
    current = item(track, context);
    if (!keep) {
      natural = list && list.length > 0 ? list : [track];
      upcoming = after(track, context);
    }
    audio.src = source.url;
    audio.volume = volume / 100;
    announce(track);
    publish();
    void audio.play().catch(() => publish());
  },

  toggle() {
    if (!current) return;
    if (audio.paused) void audio.play().catch(() => publish());
    else audio.pause();
  },

  next: advance,

  previous() {
    if (!current) return;
    const before = past[past.length - 1];
    if (!before || audio.currentTime > 3) {
      audio.currentTime = 0;
      publish();
      return;
    }
    const leaving = current;
    move(before, () => {
      past = past.slice(0, -1);
      upcoming = [leaving, ...upcoming];
      current = null;
    });
  },

  seek(positionMs) {
    if (!current) return;
    audio.currentTime = positionMs / 1000;
    publish();
  },

  setVolume(percent) {
    volume = percent;
    audio.volume = percent / 100;
    localStorage.setItem(VOLUME_KEY, String(percent));
    publish();
  },

  setShuffle(enabled) {
    shuffled = enabled;
    if (current) upcoming = after(current.track, current.context);
    publish();
  },

  setRepeat(mode) {
    repeat = mode;
    publish();
  },

  queueAdd(track) {
    manual = [...manual, item(track, null)];
    publish();
    return Promise.resolve(true);
  },

  queueRemove(uid) {
    manual = manual.filter((entry) => entry.uid !== uid);
    publish();
  },

  queueJump(uid) {
    const queued = manual.find((entry) => entry.uid === uid);
    const at = upcoming.findIndex((entry) => entry.uid === uid);
    const target = queued ?? upcoming[at];
    if (!target) return;
    move(target, () => {
      if (queued) manual = manual.filter((entry) => entry !== target);
      else upcoming = upcoming.slice(at + 1);
    });
  },

  queueClear() {
    manual = [];
    publish();
  },

  sleep(seconds) {
    clearSleep();
    if (seconds) {
      sleepAt = Date.now() + seconds * 1000;
      sleepTimer = window.setTimeout(() => {
        clearSleep();
        audio.pause();
        publish();
      }, seconds * 1000);
      sleepTick = window.setInterval(publish, 20_000);
    }
    publish();
    return Promise.resolve(true);
  },

  halt() {
    clearSleep();
    current = null;
    upcoming = [];
    manual = [];
    past = [];
    natural = [];
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    if ('mediaSession' in navigator) navigator.mediaSession.metadata = null;
  },
};

/* ------------------------------------------------------------------ router */

const engines: Record<Source['kind'], Engine> = { web, local };
let active: Engine = web;
let ticket = 0;
let switchedAt = 0;

function takeOver(kind: Source['kind']): Engine {
  const engine = engines[kind];
  if (engine !== active) {
    active.halt();
    active = engine;
    switchedAt = performance.now();
    store().setOwner(kind);
  }
  return engine;
}

/**
 * Ask where the track's sound comes from, then play that.
 * `step` is given by an engine moving inside its own queue; it runs once the source is
 * known, and only if that same engine is the one that will play.
 */
export async function begin(request: PlayRequest, step?: () => void): Promise<boolean> {
  const mine = (ticket += 1);
  const { track } = request;
  // A Spotify track asked for while Spotify is the one sounding will almost always play
  // there: the bar shows it now, and is put right if the answer turns out otherwise.
  const ahead = active === web && track.uri.startsWith('spotify:') && canPlay();
  if (ahead) store().patchPlayer({ track, is_playing: true, position_ms: 0, duration_ms: track.duration_ms });
  let source: Source;
  try {
    source = await post<Source>('/api/source', {
      track: { uri: track.uri, name: track.name, artists: track.artists, album: track.album, duration_ms: track.duration_ms },
    });
  } catch (error) {
    if (mine === ticket) {
      fail(error, 'Não deu para começar essa faixa.');
      if (ahead) resync();
    }
    return false;
  }
  if (mine !== ticket) return false;
  const same = active === engines[source.kind];
  const target = takeOver(source.kind);
  if (step && same) step();
  target.play(source, request, !!step && same);
  return true;
}

/** A Spotify album, playlist or artist plays as a whole on Spotify's side. */
export function beginContext(uri: string, shuffled = false) {
  ticket += 1;
  takeOver('web');
  const { player } = store();
  if (canPlay()) {
    // The page's play button answers at once; with the page in hand, so does the bar.
    const page = /^spotify:(album|playlist):/.test(uri) ? peek<{ tracks?: Track[] }>(uriQuery(uri) ?? '') : undefined;
    const first = shuffled || player.shuffle ? undefined : page?.tracks?.find((entry) => entry.playable);
    store().patchPlayer({
      context_uri: uri,
      is_playing: true,
      ...(first ? { track: first, position_ms: 0, duration_ms: first.duration_ms } : null),
    });
  }
  const started = command('play', { uri, context: uri });
  // Shuffle goes on once the context is playing, so it applies to this one.
  if (shuffled && !store().player.shuffle) void started.then((ok) => ok && web.setShuffle(true));
}

export function transferTo(deviceId: string) {
  if (deviceId === LOCAL_DEVICE) return;
  takeOver('web');
  const { player } = store();
  store().patchPlayer(
    {
      devices: player.devices.map((device) => ({ ...device, active: device.id === deviceId })),
      device: player.devices.find((device) => device.id === deviceId) ?? player.device,
    },
    false,
  );
  void command('transfer', { device: deviceId, play: player.is_playing });
}

/** The engine that is sounding now; every transport control goes to it. */
export const engine = (): Engine => active;

const names = (devices: Device[]) => devices.map((device) => device.id + device.name).join('|');

// While this computer plays, Spotify is only watched: if it starts somewhere on its own
// (a phone, another app), it takes the bar back.
useStore.subscribe((state, before) => {
  if (active !== local || state.remote === before.remote) return;
  if (state.remote.is_playing && !before.remote.is_playing) {
    if (performance.now() - switchedAt > 3000) {
      takeOver('web');
      return;
    }
    quietSpotify(); // the tail of a command sent just before the switch
  }
  if (names(state.remote.devices) !== names(before.remote.devices)) publish();
});

if ('mediaSession' in navigator) {
  const bind = (action: MediaSessionAction, run: (details: MediaSessionActionDetails) => void) => {
    try {
      navigator.mediaSession.setActionHandler(action, (details) => {
        if (active === local) run(details);
      });
    } catch {
      /* this action is not offered here */
    }
  };
  bind('play', () => local.toggle());
  bind('pause', () => local.toggle());
  bind('nexttrack', () => local.next());
  bind('previoustrack', () => local.previous());
  bind('seekto', (details) => {
    if (details.seekTime != null) local.seek(details.seekTime * 1000);
  });
}
