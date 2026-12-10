/*
 * Spotify keeps each cover at a few fixed sizes under the same hash. Asking for the one
 * that fits the place it is drawn keeps lists light: a 40 px row thumbnail has no use for
 * a 640 px file.
 */

type Family = { pattern: RegExp; sizes: [number, string][] };

const families: Family[] = [
  // Album covers: 64, 300 and 640 px.
  {
    pattern: /^(https:\/\/i\.scdn\.co\/image\/ab67616d0000)(?:4851|1e02|b273)([0-9a-f]+)$/,
    sizes: [
      [64, '4851'],
      [300, '1e02'],
      [640, 'b273'],
    ],
  },
  // Artist pictures: 160, 320 and 640 px.
  {
    pattern: /^(https:\/\/i\.scdn\.co\/image\/ab6761610000)(?:f178|5174|e5eb)([0-9a-f]+)$/,
    sizes: [
      [160, 'f178'],
      [320, '5174'],
      [640, 'e5eb'],
    ],
  },
  // Playlist mosaics: 60, 300 and 640 px.
  {
    pattern: /^(https:\/\/mosaic\.scdn\.co\/)(?:60|300|640)(\/[0-9a-f]+)$/,
    sizes: [
      [60, '60'],
      [300, '300'],
      [640, '640'],
    ],
  },
];

/** A little upscaling is invisible; a whole size up is four times the pixels. */
const STRETCH = 1.08;

/** The same picture at the smallest size that still fills `px` CSS pixels on this screen. */
export function fit(src: string, px: number): string {
  const wanted = px * Math.min(window.devicePixelRatio || 1, 3);
  for (const { pattern, sizes } of families) {
    const match = pattern.exec(src);
    if (!match) continue;
    const [, code] = sizes.find(([size]) => size * STRETCH >= wanted) ?? sizes[sizes.length - 1];
    return `${match[1]}${code}${match[2]}`;
  }
  return src;
}
