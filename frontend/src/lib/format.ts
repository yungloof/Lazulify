const number = new Intl.NumberFormat('pt-BR');
const compact = new Intl.NumberFormat('pt-BR', { notation: 'compact', maximumFractionDigits: 1 });
const day = new Intl.DateTimeFormat('pt-BR', { day: 'numeric', month: 'short', year: 'numeric' });
const longDay = new Intl.DateTimeFormat('pt-BR', { day: 'numeric', month: 'long', year: 'numeric' });

export function clock(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = String(total % 60).padStart(2, '0');
  return hours > 0 ? `${hours}:${String(minutes).padStart(2, '0')}:${seconds}` : `${minutes}:${seconds}`;
}

/** "47 min", "2 h 05 min" or "40 s", for the length of a whole album or playlist. */
export function span(ms: number): string {
  if (ms < 59_500) return `${Math.max(1, Math.round(ms / 1000))} s`;
  const minutes = Math.round(ms / 60000);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, '0')} min`;
}

const size = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 });

/** "3,4 GB" or "512 MB", for space taken on disk. */
export function bytes(value: number): string {
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let amount = Math.max(0, value);
  let unit = 0;
  while (amount >= 1000 && unit < units.length - 1) {
    amount /= 1024;
    unit += 1;
  }
  return `${unit < 2 ? Math.round(amount) : size.format(amount)} ${units[unit]}`;
}

export const count = (value: number | null | undefined) => (value == null ? '' : number.format(value));
export const short = (value: number | null | undefined) => (value == null ? '' : compact.format(value));

export function plural(value: number, one: string, many: string): string {
  return `${number.format(value)} ${value === 1 ? one : many}`;
}

export function added(iso: string | undefined): string {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const days = Math.floor((Date.now() - date.getTime()) / 86_400_000);
  if (days < 1) return 'hoje';
  if (days < 2) return 'ontem';
  if (days < 30) return `há ${days} dias`;
  return day.format(date).replace('.', '');
}

export function fullDate(iso: string | null | undefined): string {
  if (!iso) return '';
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? '' : longDay.format(date);
}

export function greeting(now = new Date()): string {
  const hour = now.getHours();
  if (hour < 5) return 'Boa madrugada';
  if (hour < 12) return 'Bom dia';
  if (hour < 18) return 'Boa tarde';
  return 'Boa noite';
}

export function remaining(seconds: number): string {
  const minutes = Math.ceil(seconds / 60);
  return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} min` : `${minutes} min`;
}

const strip = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase();

/** Accent-insensitive "contains", for filtering lists as you type. */
export function matches(haystack: string, needle: string): boolean {
  return strip(haystack).includes(strip(needle));
}

export const kindLabel: Record<string, string> = {
  album: 'Álbum',
  single: 'Single',
  ep: 'EP',
  compilation: 'Coletânea',
  playlist: 'Playlist',
  artist: 'Artista',
  collection: 'Playlist',
};

/* Colour helpers for cover-tinted fields. */

function channels(hex: string): [number, number, number] | null {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return null;
  const value = parseInt(match[1], 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255];
}

function luminance([r, g, b]: [number, number, number]): number {
  const lin = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

/** Darken a cover colour until light text reads on it at 4.5:1 or better. */
export function safeTint(hex: string | null | undefined): string | undefined {
  if (!hex) return undefined;
  let rgb = channels(hex);
  if (!rgb) return undefined;
  for (let step = 0; step < 24 && luminance(rgb) > 0.13; step += 1) {
    rgb = [Math.round(rgb[0] * 0.9), Math.round(rgb[1] * 0.9), Math.round(rgb[2] * 0.9)];
  }
  // Near-greys carry no colour; let the theme's own field show instead.
  if (Math.max(...rgb) - Math.min(...rgb) < 18) return undefined;
  return `#${rgb.map((c) => c.toString(16).padStart(2, '0')).join('')}`;
}
