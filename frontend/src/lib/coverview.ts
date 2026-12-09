import { create } from 'zustand';

/** The cover being looked at up close, and what had the focus before it opened. */
type Shown = { src: string; name: string; from: HTMLElement | null };

type State = {
  shown: Shown | null;
  show: (src: string, name: string) => void;
  hide: () => void;
};

export const useCoverView = create<State>((set, get) => ({
  shown: null,
  show: (src, name) =>
    set({ shown: { src, name, from: document.activeElement instanceof HTMLElement ? document.activeElement : null } }),
  hide: () => {
    const from = get().shown?.from;
    set({ shown: null });
    if (from?.isConnected) from.focus();
  },
}));

export const showCover = (src: string | null | undefined, name: string) => {
  if (src) useCoverView.getState().show(src, name);
};

const ALBUM = /^(https:\/\/i\.scdn\.co\/image\/ab67616d0000)(?:b273|1e02|4851)([0-9a-f]+)$/;

/** Spotify keeps album covers at 2000 px as well; the pages only ever ask for 640. */
export const largest = (src: string) => src.replace(ALBUM, (_, head: string, hash: string) => `${head}82c1${hash}`);

/**
 * The picture on screen as PNG, the one image format every clipboard takes. It is drawn from
 * the element that already holds it, so nothing is fetched a second time.
 */
export async function asPng(image: HTMLImageElement | null): Promise<Blob> {
  if (!image) throw new Error('no image');
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  const context = canvas.getContext('2d');
  if (!context) throw new Error('canvas');
  context.drawImage(image, 0, 0);
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('png'))), 'image/png'),
  );
}
