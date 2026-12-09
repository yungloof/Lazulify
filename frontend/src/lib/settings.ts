import { create } from 'zustand';

export type Theme = 'lapis' | 'abissal' | 'calcita';
export type Vein = 'pirita' | 'cobre' | 'malaquita' | 'rubelita';
export type Density = 'conforto' | 'compacta';
export type LyricSize = 'p' | 'm' | 'g';
export type Motion = 'sistema' | 'reduzido';
export type Column = 'album' | 'plays' | 'added' | 'tempo';
export type Sidebar = 'fixados' | 'biblioteca';

export type Settings = {
  theme: Theme;
  vein: Vein;
  adaptive: boolean;
  density: Density;
  lyricSize: LyricSize;
  lyricBlur: boolean;
  sidebar: Sidebar;
  motion: Motion;
  canvas: boolean;
  rail: boolean;
  columns: Record<Column, boolean>;
};

export const themes: { id: Theme; name: string; note: string; swatch: [string, string, string] }[] = [
  { id: 'lapis', name: 'Lápis-lazúli', note: 'Ultramar noturno', swatch: ['#0A0F2C', '#2B45E0', '#E8ECF7'] },
  { id: 'abissal', name: 'Abissal', note: 'Quase preto, para telas OLED', swatch: ['#04050D', '#2438C4', '#E8ECF7'] },
  { id: 'calcita', name: 'Calcita', note: 'Claro, para salas iluminadas', swatch: ['#EEF1FA', '#2B45E0', '#0A0F2C'] },
];

export const veins: { id: Vein; name: string; color: string }[] = [
  { id: 'pirita', name: 'Pirita', color: '#D8B456' },
  { id: 'cobre', name: 'Cobre', color: '#E39A6B' },
  { id: 'malaquita', name: 'Malaquita', color: '#5FD1A5' },
  { id: 'rubelita', name: 'Rubelita', color: '#F08FB0' },
];

export const columnNames: Record<Column, string> = {
  album: 'Álbum',
  plays: 'Reproduções',
  added: 'Adicionada em',
  tempo: 'BPM e tom',
};

const KEY = 'lazulify.settings.v1';

const defaults: Settings = {
  theme: 'lapis',
  vein: 'pirita',
  adaptive: false,
  density: 'conforto',
  lyricSize: 'm',
  lyricBlur: true,
  sidebar: 'fixados',
  motion: 'sistema',
  canvas: true,
  rail: true,
  columns: { album: true, plays: true, added: true, tempo: false },
};

function read(): Settings {
  try {
    const stored = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Partial<Settings>;
    return { ...defaults, ...stored, columns: { ...defaults.columns, ...(stored.columns ?? {}) } };
  } catch {
    return defaults;
  }
}

function apply(settings: Settings) {
  const root = document.documentElement;
  root.dataset.theme = settings.theme;
  root.dataset.vein = settings.vein;
  root.dataset.density = settings.density;
  root.dataset.lyrics = settings.lyricSize;
  root.dataset.blur = settings.lyricBlur ? 'on' : 'off';
  root.dataset.motion = settings.motion;
  root.style.colorScheme = settings.theme === 'calcita' ? 'light' : 'dark';
  const ground = settings.theme === 'calcita' ? '#E3E8F6' : settings.theme === 'abissal' ? '#020308' : '#070B22';
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', ground);
}

type Store = Settings & {
  set: (patch: Partial<Settings>) => void;
  toggleColumn: (column: Column) => void;
  reset: () => void;
};

export const useSettings = create<Store>((set, get) => {
  const save = () => {
    const { set: _set, toggleColumn: _toggle, reset: _reset, ...values } = get();
    apply(values);
    try {
      localStorage.setItem(KEY, JSON.stringify(values));
    } catch {
      // Private mode or a full disk: the choice still holds for this session.
    }
  };
  const initial = read();
  apply(initial);
  return {
    ...initial,
    set: (patch) => {
      set(patch);
      save();
    },
    toggleColumn: (column) => {
      set({ columns: { ...get().columns, [column]: !get().columns[column] } });
      save();
    },
    reset: () => {
      set(defaults);
      save();
    },
  };
});
