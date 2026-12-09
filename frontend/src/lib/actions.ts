import { ApiError, invalidate, post } from './api';
import { begin, beginContext, engine, transferTo } from './engines';
import { isSpotify } from './router';
import { currentPosition, useStore } from './store';
import type { RepeatMode, Track } from './types';

const state = () => useStore.getState();

/** Play one track. `list` is what it was picked from, so playback can carry on down it. */
export function playTrack(track: Track, context?: string | null, list?: Track[]) {
  if (!track.playable) {
    state().toast('Esta faixa não está disponível na sua região.');
    return;
  }
  void begin({ track, context, list });
}

export const playContext = (uri: string, shuffled = false) => beginContext(uri, shuffled);
export const toggle = () => engine().toggle();
export const next = () => engine().next();
export const previous = () => engine().previous();

export function seek(positionMs: number) {
  const { player } = state();
  if (!player.track) return;
  engine().seek(Math.max(0, Math.min(player.duration_ms || player.track.duration_ms, Math.round(positionMs))));
}

export const seekBy = (deltaMs: number) => seek(currentPosition() + deltaMs);

export function setVolume(percent: number) {
  if (!state().player.device) return;
  engine().setVolume(Math.max(0, Math.min(100, Math.round(percent))));
}

let lastVolume = 60;
export function toggleMute() {
  const volume = state().player.device?.volume ?? 0;
  if (volume > 0) {
    lastVolume = volume;
    setVolume(0);
  } else {
    setVolume(lastVolume || 60);
  }
}

export const toggleShuffle = () => engine().setShuffle(!state().player.shuffle);

export function cycleRepeat() {
  const order: RepeatMode[] = ['off', 'context', 'track'];
  engine().setRepeat(order[(order.indexOf(state().player.repeat) + 1) % order.length]);
}

export async function queueAdd(track: Track) {
  if (await engine().queueAdd(track)) state().toast(`“${track.name}” entrou na fila.`);
}

export const queueRemove = (uid: string) => engine().queueRemove(uid);
export const queueJump = (uid: string) => engine().queueJump(uid);
export const queueClear = () => engine().queueClear();
export const transfer = (deviceId: string) => transferTo(deviceId);

export async function sleepTimer(seconds: number | null) {
  if (await engine().sleep(seconds)) {
    state().toast(seconds ? `A música para em ${Math.round(seconds / 60)} min.` : 'Timer de sono desligado.');
  }
}

/** Like or unlike a track. The heart answers at once and reverts if Spotify refuses. */
export async function setLiked(uri: string, saved: boolean) {
  if (!isSpotify(uri)) return;
  const store = state();
  const session = store.session;
  if (!session?.signed_in && !session?.demo) {
    store.toast('Entre com sua conta do Spotify para curtir músicas.', 'info', {
      label: 'Entrar',
      run: () => {
        location.hash = '#/settings';
      },
    });
    return;
  }
  const before = store.liked[uri];
  store.setLiked({ [uri]: saved });
  if (store.player.track?.uri === uri) store.patchPlayer({ liked: saved });
  try {
    await post('/api/library/save', { uris: [uri], saved });
  } catch (error) {
    store.setLiked({ [uri]: before ?? !saved });
    store.toast(error instanceof ApiError ? error.message : 'Não deu para salvar essa mudança.', 'error');
  }
}

export const toggleLiked = (uri: string) => setLiked(uri, !state().liked[uri]);

/** Save or remove an album, playlist or artist from the library. */
export async function setSaved(uri: string, saved: boolean): Promise<boolean> {
  try {
    await post('/api/library/save', { uris: [uri], saved });
    invalidate('/api/library');
    return true;
  } catch (error) {
    state().toast(error instanceof ApiError ? error.message : 'Não deu para salvar essa mudança.', 'error');
    return false;
  }
}

const asked = new Set<string>();
let askedFor = '';

/** Learn which of these tracks are liked, asking only about ones not yet known. */
export function syncLiked(tracks: Track[]) {
  const session = state().session;
  if (!session?.signed_in && !session?.demo) return;
  const who = session.user?.username ?? 'demo';
  if (who !== askedFor) {
    asked.clear();
    askedFor = who;
  }
  const known = state().liked;
  const unknown = tracks
    .map((track) => track.uri)
    .filter((uri) => isSpotify(uri) && !(uri in known) && !asked.has(uri));
  if (unknown.length === 0) return;
  unknown.forEach((uri) => asked.add(uri));
  for (let start = 0; start < unknown.length; start += 100) {
    const chunk = unknown.slice(start, start + 100);
    post<Record<string, boolean>>('/api/library/contains', { uris: chunk })
      .then((flags) => state().setLiked(flags))
      .catch(() => chunk.forEach((uri) => asked.delete(uri)));
  }
}

export async function copyLink(uri: string) {
  const [, kind, id] = uri.split(':');
  try {
    await navigator.clipboard.writeText(`https://open.spotify.com/${kind}/${id}`);
    state().toast('Link copiado.');
  } catch {
    state().toast('Não deu para copiar o link.', 'error');
  }
}
