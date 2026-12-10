import { useEffect } from 'react';

/*
 * The app's own stopwatch, read from the browser (DevTools, or scripts/medir.py):
 *   performance.getEntriesByName('lazulify:first-data')  the first page drawn with its data
 *   performance.getEntriesByName('lazulify:route')       one measure per change of page;
 *                                                        detail.to says which page
 * Render counters stay off unless localStorage['lazulify.debug.renders'] is '1'; when on,
 * window.__lazulifyRenders counts how many times each watched component has rendered.
 */

let firstData = false;
let pending: { key: string; at: number } | null = null;

/** The router says a change of page began. */
export function routeStarted(key: string) {
  pending = { key, at: performance.now() };
}

/**
 * Tell when the frame holding the latest commit is on screen. A window that is not drawing
 * frames (hidden, or parked by its host) never answers, so after a short wait the time of
 * the commit itself is used instead.
 */
function afterPaint(run: (at: number, painted: boolean) => void) {
  const committed = performance.now();
  let done = false;
  const finish = (painted: boolean) => {
    if (done) return;
    done = true;
    window.clearTimeout(timer);
    run(painted ? performance.now() : committed, painted);
  };
  const timer = window.setTimeout(() => finish(false), 80);
  requestAnimationFrame(() => {
    const channel = new MessageChannel();
    channel.port1.onmessage = () => finish(true);
    channel.port2.postMessage(null);
  });
}

/** Called by each page: `ready` turns true when the page is showing its data. */
export function usePageReady(ready: boolean, key = '') {
  useEffect(() => {
    if (!ready) return;
    const route = pending;
    pending = null;
    if (firstData && !route) return;
    afterPaint((at, painted) => {
      try {
        if (!firstData) {
          firstData = true;
          performance.mark('lazulify:first-data', { startTime: at, detail: { painted } });
        }
        if (route) {
          performance.measure('lazulify:route', { start: route.at, end: at, detail: { to: route.key, painted } });
        }
      } catch {
        // Timing is a convenience; a browser that refuses a mark loses nothing else.
      }
    });
  }, [ready, key]);
}

const counting = (() => {
  try {
    return localStorage.getItem('lazulify.debug.renders') === '1';
  } catch {
    return false;
  }
})();
const counts: Record<string, number> = {};
if (counting) (window as unknown as { __lazulifyRenders: Record<string, number> }).__lazulifyRenders = counts;

/** Count one render of a watched component. Free when the counters are off. */
export function rendered(name: string) {
  if (counting) counts[name] = (counts[name] ?? 0) + 1;
}
