import { prefetch } from './api';
import { fit } from './images';
import { loadLazyParts } from './lazy';
import { usePins } from './pins';
import { uriQuery } from './router';
import { useStore } from './store';

/*
 * Work done while nobody is waiting, so the next thing asked for is already here:
 * the pages pinned to the rail, the lyrics and cover of the track that plays next, and
 * the parts of the interface that are loaded on demand.
 */

/** How many pinned pages are warmed after start; the rest warm on hover like everything else. */
const PINS = 16;

function whenIdle(run: () => void, timeout = 4000) {
  const idle = window.requestIdleCallback as typeof window.requestIdleCallback | undefined;
  if (idle) idle(run, { timeout });
  else window.setTimeout(run, 400);
}

/** One request per idle moment: warming must never crowd out what the user is doing. */
function trickle(paths: string[]) {
  const rest = paths.slice();
  const step = () => {
    const path = rest.shift();
    if (!path) return;
    prefetch(path);
    window.setTimeout(() => whenIdle(step), 150);
  };
  whenIdle(step);
}

let pinsWarmed = false;

function warmPins() {
  const session = useStore.getState().session;
  if (pinsWarmed || !session || !(session.signed_in || session.demo)) return;
  pinsWarmed = true;
  const paths = usePins
    .getState()
    .pins.slice(0, PINS)
    .map((pin) => (pin.type === 'collection' ? '/api/liked?offset=0' : uriQuery(pin.uri)))
    .filter((path): path is string => !!path);
  trickle(paths);
}

let nextUp = '';

/** The track that plays next: its lyrics and its cover are fetched before it starts. */
function warmNext() {
  const next = useStore.getState().player.queue[0];
  if (!next || next.uri === nextUp) return;
  nextUp = next.uri;
  whenIdle(() => {
    if (useStore.getState().player.queue[0]?.uri !== next.uri) return;
    if (next.id) prefetch(`/api/lyrics/${next.id}`, 3_600_000);
    for (const src of [next.image && fit(next.image, 60), next.image_lg]) {
      if (src) new Image().src = src;
    }
  });
}

export function startWarming() {
  useStore.subscribe((state, before) => {
    if (state.session !== before.session) warmPins();
    if (state.player.queue !== before.player.queue) warmNext();
  });
  warmPins();
  warmNext();
  const afterLoad = () =>
    window.setTimeout(() => whenIdle(loadLazyParts), 600);
  if (document.readyState === 'complete') afterLoad();
  else window.addEventListener('load', afterLoad, { once: true });
}
