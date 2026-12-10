import { useCallback, useEffect, useSyncExternalStore } from 'react';
import type { ApiFailure } from './types';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError(0, 'offline', 'O Lazulify não está respondendo. Veja se o aplicativo continua aberto.');
  }
  if (!response.ok) {
    let failure: Partial<ApiFailure> = {};
    try {
      failure = (await response.json()) as ApiFailure;
    } catch {
      // The body was not JSON; the status alone has to do.
    }
    throw new ApiError(
      response.status,
      failure.error ?? 'http',
      failure.message ?? 'Algo deu errado ao falar com o Spotify. Tente de novo.',
    );
  }
  return (await response.json()) as T;
}

export const get = <T,>(path: string) => request<T>(path);

export const post = <T,>(path: string, body: unknown = {}) =>
  request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

/* A small stale-while-revalidate cache: a page you have seen opens instantly,
   then quietly refreshes when its copy is old. Catalogue answers are also kept
   in this computer's storage, so the first screen of the next session draws
   before the server has said a word. */

type Entry = {
  data?: unknown;
  error?: ApiError;
  at: number;
  promise?: Promise<unknown>;
  version: number;
  listeners: Set<() => void>;
  /** Read from storage and not yet confirmed with the server in this session. */
  restored?: boolean;
  /** The server said this answer changed while a request for it was still in the air. */
  again?: boolean;
};

const entries = new Map<string, Entry>();
const LIMIT = 240;

/* ------------------------------------------------------------ kept on disk */

const STORE = 'lazulify.q:';
const INDEX = 'lazulify.q.index';
const OWNER = 'lazulify.q.owner';
/** Characters, not bytes: the browser allows about five million per origin. */
const STORE_TOTAL = 3_000_000;
const STORE_ENTRY = 400_000;
const STORE_SEARCHES = 12;

/** Only what describes the catalogue and the library; never the session or the player. */
const KEPT = /^\/api\/(?:home$|library$|liked\?|album\/|artist\/|playlist\/|search\?|lyrics\/)/;
/** Later pages of long lists stay out: the first screen is what has to be instant. */
const LATER_PAGE = /[?&]offset=[1-9]/;
const kept = (path: string) => KEPT.test(path) && !LATER_PAGE.test(path);

/** path -> [characters, last used]. */
type Index = Record<string, [number, number]>;
let index: Index | null = null;
let indexDirty = false;
const waiting = new Set<string>();
let flushTimer = 0;

function readIndex(): Index {
  if (index) return index;
  index = {};
  try {
    const stored = JSON.parse(localStorage.getItem(INDEX) ?? '{}') as Index;
    if (stored && typeof stored === 'object') index = stored;
  } catch {
    // An unreadable index only means the stored answers are found again as they are used.
  }
  return index;
}

function forget(path: string) {
  const list = readIndex();
  if (list[path]) {
    delete list[path];
    indexDirty = true;
  }
  try {
    localStorage.removeItem(STORE + path);
  } catch {
    // Nothing to remove where storage is unavailable.
  }
}

function restore(path: string, target: Entry) {
  if (!kept(path)) return;
  try {
    const text = localStorage.getItem(STORE + path);
    if (!text) return;
    const stored = JSON.parse(text) as { at: number; data: unknown };
    if (stored?.data === undefined || typeof stored.at !== 'number') return;
    target.data = stored.data;
    target.at = stored.at;
    target.restored = true;
    readIndex()[path] = [text.length, Date.now()];
    indexDirty = true;
    schedule();
  } catch {
    // A damaged copy is as good as none: the server answers instead.
  }
}

function schedule() {
  if (flushTimer) return;
  const idle = window.requestIdleCallback as typeof window.requestIdleCallback | undefined;
  flushTimer = idle ? idle(flush, { timeout: 2000 }) : window.setTimeout(flush, 300);
}

function trim() {
  const list = readIndex();
  const byAge = Object.entries(list).sort((a, b) => a[1][1] - b[1][1]);
  let total = byAge.reduce((sum, [, [size]]) => sum + size, 0);
  let searches = byAge.filter(([path]) => path.startsWith('/api/search')).length;
  for (const [path, [size]] of byAge) {
    const search = path.startsWith('/api/search');
    if (total <= STORE_TOTAL && !(search && searches > STORE_SEARCHES)) continue;
    forget(path);
    total -= size;
    if (search) searches -= 1;
  }
}

function flush() {
  flushTimer = 0;
  const list = readIndex();
  for (const path of waiting) {
    const target = entries.get(path);
    if (!target || target.data === undefined) continue;
    try {
      const text = JSON.stringify({ at: target.at, data: target.data });
      if (text.length > STORE_ENTRY) {
        forget(path);
        continue;
      }
      localStorage.setItem(STORE + path, text);
      list[path] = [text.length, Date.now()];
      indexDirty = true;
    } catch {
      // Storage is full or closed: make room for the next time and carry on from memory.
      const half = Object.entries(list).sort((a, b) => a[1][1] - b[1][1]);
      half.slice(0, Math.ceil(half.length / 2)).forEach(([old]) => forget(old));
    }
  }
  waiting.clear();
  if (!indexDirty) return;
  trim();
  indexDirty = false;
  try {
    localStorage.setItem(INDEX, JSON.stringify(list));
  } catch {
    // The answers themselves are still there; only their order of use is lost.
  }
}

function keep(path: string) {
  if (!kept(path)) return;
  waiting.add(path);
  schedule();
}

function wipeStored() {
  try {
    for (let at = localStorage.length - 1; at >= 0; at -= 1) {
      const key = localStorage.key(at);
      if (key?.startsWith(STORE)) localStorage.removeItem(key);
    }
    localStorage.removeItem(INDEX);
  } catch {
    // Nothing was stored where storage is unavailable.
  }
  index = {};
  indexDirty = false;
  waiting.clear();
}

/**
 * Say whose answers these are (an account name, 'demo', or '' when signed out). Stored
 * answers left by anyone else are thrown away, and so is whatever was drawn from them;
 * the answer is true when that happened.
 */
export function claimCache(owner: string): boolean {
  let before: string | null = null;
  try {
    before = localStorage.getItem(OWNER);
    if (before !== owner) localStorage.setItem(OWNER, owner);
  } catch {
    return false;
  }
  if (before === owner) return false;
  wipeStored();
  if (before === null) {
    // Nobody had claimed it yet: what this session has fetched so far is this owner's.
    for (const [path, target] of entries) if (target.data !== undefined && !target.restored) keep(path);
    return false;
  }
  invalidate('/api/');
  return true;
}

/* ------------------------------------------------------------------ memory */

function entry(path: string): Entry {
  let found = entries.get(path);
  if (!found) {
    found = { at: 0, version: 0, listeners: new Set() };
    restore(path, found);
    entries.set(path, found);
    if (entries.size > LIMIT) {
      for (const [key, value] of entries) {
        if (value.listeners.size === 0 && !value.promise && key !== path) {
          entries.delete(key);
          if (entries.size <= LIMIT) break;
        }
      }
    }
  }
  return found;
}

function touch(target: Entry) {
  target.version += 1;
  target.listeners.forEach((listener) => listener());
}

/** The same answer as before, down to the last field: nothing on screen needs to move. */
function same(a: unknown, b: unknown): boolean {
  try {
    return JSON.stringify(a) === JSON.stringify(b);
  } catch {
    return false;
  }
}

function load<T>(path: string): Promise<T> {
  const target = entry(path);
  if (target.promise) return target.promise as Promise<T>;
  target.restored = false;
  const promise = get<T>(path)
    .then(
      (data) => {
        const hadError = !!target.error;
        const changed = target.data === undefined || !same(target.data, data);
        if (changed) target.data = data;
        target.error = undefined;
        target.at = Date.now();
        target.promise = undefined;
        keep(path);
        // An identical answer keeps its identity, so a quiet refresh redraws nothing.
        if (changed || hadError) touch(target);
        return target.data as T;
      },
      (error: ApiError) => {
        target.error = error;
        target.promise = undefined;
        touch(target);
        throw error;
      },
    )
    .finally(() => {
      if (!target.again) return;
      target.again = false;
      load(path).catch(() => undefined);
    });
  target.promise = promise;
  return promise;
}

export function fetchQuery<T>(path: string, maxAge = 60_000): Promise<T> {
  const target = entry(path);
  if (target.data !== undefined && !target.restored && Date.now() - target.at <= maxAge) {
    return Promise.resolve(target.data as T);
  }
  return load<T>(path);
}

export function peek<T>(path: string): T | undefined {
  return entries.get(path)?.data as T | undefined;
}

/** Warm a page the pointer is resting on, so the click feels instant. */
export function prefetch(path: string, maxAge = 300_000) {
  const target = entry(path);
  if (target.promise) return;
  const missing = target.data === undefined && !target.error;
  const old = target.data !== undefined && (target.restored || Date.now() - target.at > maxAge);
  if (!missing && !old) return;
  load(path).catch(() => {
    // A warm-up that failed must not greet the visit with its error: the page asks again.
    if (target.data === undefined && target.listeners.size === 0 && entries.get(path) === target) entries.delete(path);
  });
}

/**
 * The server found a newer answer for this path than the one it handed out. Whatever shows
 * it is refreshed in place, with what is on screen staying there until the new one lands.
 */
export function revalidate(path: string) {
  const target = entries.get(path);
  if (!target) return;
  if (target.promise) target.again = true;
  else if (target.listeners.size > 0) load(path).catch(() => undefined);
  else target.at = 0;
}

/** Forget cached answers under a prefix; anything on screen reloads at once. */
export function invalidate(prefix = '') {
  for (const path of Object.keys(readIndex())) if (path.startsWith(prefix)) forget(path);
  if (indexDirty) schedule();
  for (const [key, target] of entries) {
    if (!key.startsWith(prefix)) continue;
    if (target.listeners.size > 0) {
      target.at = 0;
      if (target.promise) target.again = true;
      else load(key).catch(() => undefined);
    } else if (!target.promise) {
      entries.delete(key);
    }
  }
}

export type Query<T> = {
  data: T | undefined;
  error: ApiError | undefined;
  loading: boolean;
  reload: () => void;
};

export function useQuery<T>(path: string | null, maxAge = 60_000): Query<T> {
  const subscribe = useCallback(
    (listener: () => void) => {
      if (!path) return () => undefined;
      const target = entry(path);
      target.listeners.add(listener);
      return () => {
        target.listeners.delete(listener);
      };
    },
    [path],
  );
  useSyncExternalStore(subscribe, () => (path ? entry(path).version : 0));

  useEffect(() => {
    if (!path) return;
    const target = entry(path);
    const missing = target.data === undefined && !target.error;
    const stale = target.data !== undefined && (target.restored || Date.now() - target.at > maxAge);
    if (!target.promise && (missing || stale)) load(path).catch(() => undefined);
  }, [path, maxAge]);

  const target = path ? entry(path) : undefined;
  const reload = useCallback(() => {
    if (path) load(path).catch(() => undefined);
  }, [path]);
  return {
    data: target?.data as T | undefined,
    error: target?.data === undefined ? target?.error : undefined,
    loading: !!target && target.data === undefined && !target.error,
    reload,
  };
}
