import { create } from 'zustand';
import { ApiError, get as apiGet, invalidate, post } from './api';
import type { PlayerState, Session } from './types';

export type Toast = {
  id: number;
  text: string;
  tone: 'info' | 'error';
  action?: { label: string; run: () => void };
};

export type Panel = 'queue' | 'lyrics' | null;
/** Which engine the player bar is showing: Spotify's, or this computer's own audio. */
export type Owner = 'web' | 'local';

const emptyPlayer: PlayerState = {
  demo: false,
  status: 'connecting',
  message: '',
  devices: [],
  device: null,
  track: null,
  is_playing: false,
  position_ms: 0,
  duration_ms: 0,
  speed: 1,
  shuffle: false,
  repeat: 'off',
  context_uri: null,
  allows: {},
  queue: [],
  history: [],
  liked: null,
  sleep_remaining: null,
};

type Store = {
  session: Session | null;
  player: PlayerState;
  /** performance.now() at which player.position_ms was true. */
  stamp: number;
  owner: Owner;
  /** What Spotify last reported, kept while local audio owns the bar. */
  remote: PlayerState;
  remoteStamp: number;
  online: boolean;
  liked: Record<string, boolean>;
  toasts: Toast[];
  panel: Panel;
  immersive: boolean;
  palette: boolean;

  setSession: (session: Session) => void;
  setOnline: (online: boolean) => void;
  applyPlayer: (snapshot: PlayerState) => void;
  setOwner: (owner: Owner) => void;
  applyLocal: (state: PlayerState) => void;
  patchPlayer: (patch: Partial<PlayerState>, hold?: boolean) => void;
  setLiked: (flags: Record<string, boolean>) => void;
  togglePanel: (panel: Exclude<Panel, null>) => void;
  setPanel: (panel: Panel) => void;
  setImmersive: (open: boolean) => void;
  setPalette: (open: boolean) => void;
  toast: (text: string, tone?: Toast['tone'], action?: Toast['action']) => void;
  dismiss: (id: number) => void;
};

/* Optimistic changes are held over incoming snapshots until Spotify agrees or
   a short grace period runs out, so a control never flickers back. */
let held: { patch: Partial<PlayerState>; until: number; at: number } | null = null;
const HOLD_MS = 1600;
let toastId = 0;

const storedPanel = (): Panel => {
  const value = localStorage.getItem('lazulify.panel');
  return value === 'queue' || value === 'lyrics' ? value : null;
};

export const useStore = create<Store>((set, get) => ({
  session: null,
  player: emptyPlayer,
  stamp: performance.now(),
  owner: 'web',
  remote: emptyPlayer,
  remoteStamp: performance.now(),
  online: false,
  liked: {},
  toasts: [],
  panel: storedPanel(),
  immersive: false,
  palette: false,

  setSession: (session) => {
    const before = get().session;
    set({ session });
    const changed = !before || before.signed_in !== session.signed_in || before.user?.username !== session.user?.username;
    if (before && changed) {
      set({ liked: {} });
      invalidate('/api/');
    }
  },

  setOnline: (online) => set({ online }),

  applyPlayer: (snapshot) => {
    const now = performance.now();
    let next = snapshot;
    if (held && now < held.until) {
      const merged: PlayerState = { ...snapshot };
      let waiting = false;
      for (const key of Object.keys(held.patch) as (keyof PlayerState)[]) {
        const wanted = held.patch[key];
        if (key === 'position_ms') {
          const playing = held.patch.is_playing ?? snapshot.is_playing;
          const expected = (wanted as number) + (playing ? now - held.at : 0);
          if (Math.abs(snapshot.position_ms - expected) > 2500) {
            merged.position_ms = expected;
            waiting = true;
          }
        } else if (snapshot[key] !== wanted) {
          (merged as Record<string, unknown>)[key] = wanted;
          waiting = true;
        }
      }
      if (!waiting) held = null;
      next = merged;
    } else {
      held = null;
    }
    if (next.track?.uri && typeof next.liked === 'boolean' && get().liked[next.track.uri] !== next.liked) {
      set({ liked: { ...get().liked, [next.track.uri]: next.liked } });
    }
    if (get().owner === 'web') set({ player: next, stamp: now, remote: next, remoteStamp: now });
    else set({ remote: next, remoteStamp: now });
  },

  setOwner: (owner) => {
    if (owner === get().owner) return;
    held = null;
    if (owner === 'web') set({ owner, player: get().remote, stamp: get().remoteStamp });
    else set({ owner });
  },

  applyLocal: (state) => {
    if (get().owner === 'local') set({ player: state, stamp: performance.now() });
  },

  patchPlayer: (patch, hold = true) => {
    const now = performance.now();
    const state = get();
    const position =
      patch.position_ms ?? positionOf(state.player, state.stamp, now);
    if (hold) held = { patch: { ...(held && now < held.until ? held.patch : {}), ...patch }, until: now + HOLD_MS, at: now };
    set({ player: { ...state.player, ...patch, position_ms: position }, stamp: now });
  },

  setLiked: (flags) => set({ liked: { ...get().liked, ...flags } }),

  togglePanel: (panel) => get().setPanel(get().panel === panel ? null : panel),
  setPanel: (panel) => {
    localStorage.setItem('lazulify.panel', panel ?? '');
    set({ panel });
  },
  setImmersive: (immersive) => set({ immersive }),
  setPalette: (palette) => set({ palette }),

  toast: (text, tone = 'info', action) => {
    const id = (toastId += 1);
    set({ toasts: [...get().toasts.filter((item) => item.text !== text).slice(-2), { id, text, tone, action }] });
    window.setTimeout(() => get().dismiss(id), action ? 7000 : 4200);
  },
  dismiss: (id) => set({ toasts: get().toasts.filter((item) => item.id !== id) }),
}));

export function positionOf(player: PlayerState, stamp: number, now = performance.now()): number {
  if (!player.track) return 0;
  const moved = player.is_playing ? (now - stamp) * (player.speed || 1) : 0;
  const limit = player.duration_ms || player.track.duration_ms || 0;
  return Math.max(0, Math.min(limit, player.position_ms + moved));
}

/** The playback position right now, read without subscribing. */
export function currentPosition(): number {
  const { player, stamp } = useStore.getState();
  return positionOf(player, stamp);
}

/** Send one player command; the reply is the new truth. */
export async function command(action: string, args: Record<string, unknown> = {}): Promise<boolean> {
  try {
    const snapshot = await post<PlayerState>(`/api/player/${action}`, args);
    useStore.getState().applyPlayer(snapshot);
    return true;
  } catch (error) {
    held = null;
    apiGet<PlayerState>('/api/player')
      .then((snapshot) => useStore.getState().applyPlayer(snapshot))
      .catch(() => undefined);
    const failure = error instanceof ApiError ? error : new ApiError(0, 'unknown', 'Não deu para enviar o comando.');
    const { toast } = useStore.getState();
    if (failure.code === 'signed_out') {
      toast('Entre com sua conta do Spotify para tocar.', 'info', {
        label: 'Entrar',
        run: () => {
          location.hash = '#/settings';
        },
      });
    } else {
      toast(failure.message, 'error');
    }
    return false;
  }
}
