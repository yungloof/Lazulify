import { Pin as PinIcon, PinOff } from 'lucide-react';
import { create } from 'zustand';
import type { MenuItem } from '../components/Menu';
import { useStore } from './store';
import type { Card } from './types';

/** What the rail needs to draw a pinned album, playlist or artist without asking anyone. */
export type Pin = { uri: string; name: string; type: string; image: string | null; subtitle: string };
export type PinSort = 'manual' | 'name' | 'type';
export type Pinnable = Pick<Card, 'uri' | 'name' | 'type' | 'image'> & { subtitle?: string };

const KEY = 'lazulify.pins.v1';
const typeOrder = ['playlist', 'collection', 'album', 'artist'];

type Stored = { pins: Pin[]; sort: PinSort; seeded: boolean };

function read(): Stored {
  try {
    const stored = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Partial<Stored>;
    const pins = Array.isArray(stored.pins) ? stored.pins.filter((pin) => pin && typeof pin.uri === 'string') : [];
    const sort = stored.sort === 'name' || stored.sort === 'type' ? stored.sort : 'manual';
    return { pins, sort, seeded: stored.seeded === true };
  } catch {
    return { pins: [], sort: 'manual', seeded: false };
  }
}

type Store = Stored & {
  toggle: (item: Pinnable) => boolean;
  setSort: (sort: PinSort) => void;
  /** Bring in what is already pinned in Spotify (once), and keep names and covers current. */
  sync: (library: Card[]) => void;
};

const snapshot = (item: Pinnable): Pin => ({
  uri: item.uri,
  name: item.name,
  type: item.type,
  image: item.image ?? null,
  subtitle: item.subtitle ?? '',
});

export const usePins = create<Store>((set, get) => {
  const save = (next: Partial<Stored>) => {
    set(next);
    const { pins, sort, seeded } = get();
    try {
      localStorage.setItem(KEY, JSON.stringify({ pins, sort, seeded }));
    } catch {
      // Private mode or a full disk: the pins still hold for this session.
    }
  };
  return {
    ...read(),
    toggle: (item) => {
      const pins = get().pins;
      const pinned = pins.some((pin) => pin.uri === item.uri);
      save({ pins: pinned ? pins.filter((pin) => pin.uri !== item.uri) : [...pins, snapshot(item)] });
      return !pinned;
    },
    setSort: (sort) => save({ sort }),
    sync: (library) => {
      const { pins, seeded } = get();
      const known = new Map(library.map((item) => [item.uri, item]));
      let next = pins.map((pin) => {
        const fresh = known.get(pin.uri);
        return fresh && (fresh.name !== pin.name || (fresh.image ?? null) !== pin.image)
          ? { ...pin, name: fresh.name, image: fresh.image ?? null }
          : pin;
      });
      let changed = next.some((pin, index) => pin !== pins[index]);
      if (!seeded) {
        const have = new Set(next.map((pin) => pin.uri));
        const adopted = library.filter((item) => item.pinned && item.type !== 'collection' && !have.has(item.uri));
        next = [...next, ...adopted.map(snapshot)];
        changed = true;
      }
      if (changed) save({ pins: next, seeded: true });
    },
  };
});

/** The pins in the order the rail shows them. */
export function sortPins(pins: Pin[], sort: PinSort): Pin[] {
  if (sort === 'manual') return pins;
  const byName = (a: Pin, b: Pin) => a.name.localeCompare(b.name, 'pt-BR');
  if (sort === 'name') return [...pins].sort(byName);
  return [...pins].sort((a, b) => typeOrder.indexOf(a.type) - typeOrder.indexOf(b.type) || byName(a, b));
}

/** The menu entry that pins or unpins something, worded for its current state. */
export function pinItem(item: Pinnable): MenuItem {
  const pinned = usePins.getState().pins.some((pin) => pin.uri === item.uri);
  return {
    label: pinned ? 'Tirar dos fixados' : 'Fixar na barra lateral',
    icon: pinned ? PinOff : PinIcon,
    run: () => {
      const now = usePins.getState().toggle(item);
      useStore.getState().toast(now ? `“${item.name}” fixado na barra lateral.` : `“${item.name}” saiu dos fixados.`);
    },
  };
}
