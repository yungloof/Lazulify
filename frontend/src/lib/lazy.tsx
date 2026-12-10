import { useEffect, useSyncExternalStore, type ComponentType } from 'react';

/*
 * Parts of the interface that are opened now and then stay out of the first download.
 * Each one loads the first time it is shown, and all of them are fetched in an idle
 * moment after start, so that in practice nothing is ever waited for. Once loaded, a part
 * draws in the same frame it is asked for: there is no placeholder to flash.
 */

const starters: (() => Promise<void>)[] = [];

export function lazily<P extends object>(load: () => Promise<ComponentType<P>>): ComponentType<P> {
  let Ready: ComponentType<P> | null = null;
  let failure: unknown = null;
  let started: Promise<void> | null = null;
  const listeners = new Set<() => void>();
  const tell = () => listeners.forEach((listener) => listener());
  const start = () =>
    (started ??= load().then(
      (component) => {
        Ready = component;
        tell();
      },
      (error: unknown) => {
        failure = error;
        started = null;
        tell();
        // Whoever is showing it has now handed the failure to its error boundary; the next
        // attempt ("try again", or opening it once more) starts from scratch.
        window.setTimeout(() => {
          failure = null;
        }, 0);
      },
    ));
  const subscribe = (listener: () => void) => {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  };
  starters.push(start);

  return function Lazy(props: P) {
    const Component = useSyncExternalStore(subscribe, () => Ready);
    const failed = useSyncExternalStore(subscribe, () => failure);
    useEffect(() => {
      if (!Ready) void start();
    }, []);
    if (failed && !Component) throw failed;
    return Component ? <Component {...props} /> : null;
  };
}

/** Fetch every lazy part now. */
export function loadLazyParts() {
  starters.forEach((start) => void start());
}
