import { create } from 'zustand';
import { useStore } from './store';
import type { Track } from './types';

/**
 * What played in this app, newest first: Spotify tracks and local files alike. It lives in
 * this computer's storage and nowhere else.
 */
export type Played = { track: Track; at: number };

const KEY = 'lazulify.recent.v1';
const LIMIT = 150;

function read(): Played[] {
  try {
    const stored = JSON.parse(localStorage.getItem(KEY) ?? '[]') as Played[];
    return Array.isArray(stored) ? stored.filter((row) => row?.track?.uri && typeof row.at === 'number') : [];
  } catch {
    return [];
  }
}

type Store = { tracks: Played[]; clear: () => void };

export const useRecent = create<Store>((set) => ({
  tracks: read(),
  clear: () => {
    set({ tracks: [] });
    try {
      localStorage.removeItem(KEY);
    } catch {
      // Nothing to remove if storage is unavailable.
    }
  },
}));

let last = '';

// A track counts as played once it is the current one and sound is running.
useStore.subscribe((state) => {
  const track = state.player.track;
  if (!track || !state.player.is_playing || track.uri === last) return;
  last = track.uri;
  const { uid: _uid, ...plain } = track;
  const tracks = [
    { track: plain as Track, at: Date.now() },
    ...useRecent.getState().tracks.filter((row) => row.track.uri !== track.uri),
  ].slice(0, LIMIT);
  useRecent.setState({ tracks });
  try {
    localStorage.setItem(KEY, JSON.stringify(tracks));
  } catch {
    // The list still holds for this session.
  }
});
