import { useSyncExternalStore } from 'react';

export type RouteName =
  | 'home'
  | 'search'
  | 'album'
  | 'artist'
  | 'playlist'
  | 'liked'
  | 'library'
  | 'recents'
  | 'local'
  | 'stats'
  | 'settings';

const shelves = ['albums', 'artists', 'playlists'];
export type Route = { name: RouteName; id: string; q: string; key: string };

const listeners = new Set<() => void>();
let index: number = (history.state as { idx?: number } | null)?.idx ?? 0;
let top = index;
let current = parse(location.hash);

function parse(hash: string): Route {
  const [path = '', query = ''] = hash.replace(/^#\/?/, '').split('?');
  const [name = '', id = ''] = path.split('/');
  const q = new URLSearchParams(query).get('q') ?? '';
  const known: RouteName[] = [
    'search',
    'album',
    'artist',
    'playlist',
    'liked',
    'library',
    'recents',
    'local',
    'stats',
    'settings',
  ];
  const route = (known as string[]).includes(name) ? (name as RouteName) : 'home';
  const needsId = route === 'album' || route === 'artist' || route === 'playlist' || route === 'library';
  if (needsId && (!id || (route === 'library' && !shelves.includes(id)))) return { name: 'home', id: '', q: '', key: 'home' };
  return { name: route, id: decodeURIComponent(id), q, key: needsId ? `${route}/${id}` : route };
}

function emit() {
  current = parse(location.hash);
  listeners.forEach((listener) => listener());
}

window.addEventListener('popstate', () => {
  const state = history.state as { idx?: number } | null;
  if (state?.idx == null) {
    // A plain link or a typed address: adopt it as the next step.
    index += 1;
    top = index;
    history.replaceState({ idx: index }, '');
  } else {
    index = state.idx;
    top = Math.max(top, index);
  }
  emit();
});

export function navigate(to: string, replace = false) {
  const target = to.startsWith('#') ? to : `#${to}`;
  if (target === location.hash) return;
  if (replace) {
    history.replaceState({ idx: index }, '', target);
  } else {
    index += 1;
    top = index;
    history.pushState({ idx: index }, '', target);
  }
  emit();
}

export const historyIndex = () => index;
export const canGoBack = () => index > 0;
export const canGoForward = () => index < top;
export const goBack = () => canGoBack() && history.back();
export const goForward = () => canGoForward() && history.forward();

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
};

export function useRoute(): Route {
  return useSyncExternalStore(subscribe, () => current);
}

/** Re-render when the back/forward availability may have changed. */
export function useHistoryIndex(): number {
  return useSyncExternalStore(subscribe, () => index);
}

/** Whether this is something in Spotify's catalogue: it can be liked, linked and opened there. */
export const isSpotify = (uri: string | null | undefined): uri is string => !!uri && uri.startsWith('spotify:');

/** Where a Spotify URI lives inside the app, or null when it has no page. */
export function uriPath(uri: string | null | undefined): string | null {
  if (!uri) return null;
  const parts = uri.split(':');
  if (parts[0] !== 'spotify') return null;
  if (parts[1] === 'user' && parts[3] === 'collection') return '#/liked';
  if (parts[1] === 'album' || parts[1] === 'artist' || parts[1] === 'playlist') return `#/${parts[1]}/${parts[2]}`;
  return null;
}

/** The API path that backs a page, used to warm it before the click. */
export function uriQuery(uri: string | null | undefined): string | null {
  if (!uri) return null;
  const parts = uri.split(':');
  if (parts[1] === 'album' || parts[1] === 'artist') return `/api/${parts[1]}/${parts[2]}`;
  if (parts[1] === 'playlist') return `/api/playlist/${parts[2]}?offset=0`;
  return null;
}

export const searchPath = (q: string) => (q ? `#/search?q=${encodeURIComponent(q)}` : '#/search');
