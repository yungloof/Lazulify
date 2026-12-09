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
   then quietly refreshes when its copy is old. */

type Entry = {
  data?: unknown;
  error?: ApiError;
  at: number;
  promise?: Promise<unknown>;
  version: number;
  listeners: Set<() => void>;
};

const entries = new Map<string, Entry>();
const LIMIT = 240;

function entry(path: string): Entry {
  let found = entries.get(path);
  if (!found) {
    found = { at: 0, version: 0, listeners: new Set() };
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

function load<T>(path: string): Promise<T> {
  const target = entry(path);
  if (target.promise) return target.promise as Promise<T>;
  const promise = get<T>(path)
    .then(
      (data) => {
        target.data = data;
        target.error = undefined;
        target.at = Date.now();
        return data;
      },
      (error: ApiError) => {
        target.error = error;
        throw error;
      },
    )
    .finally(() => {
      target.promise = undefined;
      touch(target);
    });
  target.promise = promise;
  touch(target);
  return promise;
}

export function fetchQuery<T>(path: string, maxAge = 60_000): Promise<T> {
  const target = entry(path);
  if (target.data !== undefined && Date.now() - target.at <= maxAge) return Promise.resolve(target.data as T);
  return load<T>(path);
}

export function peek<T>(path: string): T | undefined {
  return entries.get(path)?.data as T | undefined;
}

/** Warm a page the pointer is resting on, so the click feels instant. */
export function prefetch(path: string) {
  const target = entry(path);
  if (target.data === undefined && !target.promise && !target.error) load(path).catch(() => undefined);
}

/** Forget cached answers under a prefix; anything on screen reloads at once. */
export function invalidate(prefix = '') {
  for (const [key, target] of entries) {
    if (!key.startsWith(prefix)) continue;
    if (target.listeners.size > 0) {
      target.at = 0;
      if (!target.promise) load(key).catch(() => undefined);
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
    const stale = target.data !== undefined && Date.now() - target.at > maxAge;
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
