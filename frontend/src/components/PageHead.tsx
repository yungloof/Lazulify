import { useState, type ReactNode } from 'react';
import { Check, Copy, Ellipsis, Pause, Play, Plus, Shuffle } from 'lucide-react';
import { useQuery } from '../lib/api';
import { copyLink, playContext, setSaved, toggle } from '../lib/actions';
import { safeTint } from '../lib/format';
import { pinItem, type Pinnable } from '../lib/pins';
import { useSettings } from '../lib/settings';
import { useStore } from '../lib/store';
import type { LibraryPage } from '../lib/types';
import { showCover } from '../lib/coverview';
import { openMenu, type MenuItem } from './Menu';
import { Cover, IconButton } from './ui';

type Props = {
  kind: string;
  title: string;
  image: string | null | undefined;
  color?: string | null;
  /** A wide photo to lay behind the field, as artists have. */
  banner?: string | null;
  /** What the cover is called when it is saved; the title when left out. */
  artName?: string;
  meta: ReactNode;
  description?: string;
  children?: ReactNode;
};

/** The coloured field at the top of an album, artist or playlist. */
export function PageHead({ kind, title, image, color, banner, artName, meta, description, children }: Props) {
  const adaptive = useSettings((state) => state.adaptive);
  const tint = adaptive ? safeTint(color) : undefined;
  const size = title.length > 44 ? 'is-long' : title.length > 22 ? 'is-medium' : '';
  return (
    <header className={`page-head${banner ? ' has-banner' : ''}`} style={tint ? { ['--tint' as string]: tint } : undefined}>
      {banner && (
        <div className="page-banner" aria-hidden="true">
          <img src={banner} alt="" decoding="async" draggable={false} />
        </div>
      )}
      {image ? (
        <button
          type="button"
          className="page-art-open"
          aria-label={kind === 'artist' ? `Ver a foto de ${title}` : `Ver a capa de ${title}`}
          onClick={() => showCover(image, artName ?? title)}
        >
          <Cover src={image} color={color} kind={kind} className="page-art" eager />
        </button>
      ) : (
        <Cover src={image} color={color} kind={kind} className="page-art" eager />
      )}
      <div className="page-head-text">
        <h1 className={`page-title ${size}`}>{title}</h1>
        <p className="page-meta">{meta}</p>
        {description && <p className="page-desc">{description}</p>}
        {children && <div className="page-actions">{children}</div>}
      </div>
    </header>
  );
}

const sameContext = (current: string | null, uri: string) =>
  current === uri || (uri.endsWith(':collection') && !!current?.endsWith(':collection'));

/** The labelled play button: starts this album or playlist, or pauses it when it is the one playing. */
export function PlayContext({ uri, name, disabled }: { uri: string; name: string; disabled?: boolean }) {
  const active = useStore((state) => sameContext(state.player.context_uri, uri));
  const playing = useStore((state) => state.player.is_playing) && active;
  return (
    <button
      type="button"
      className="btn btn-light btn-play"
      aria-label={playing ? `Pausar ${name}` : `Tocar ${name}`}
      disabled={disabled}
      onClick={() => (active ? toggle() : playContext(uri))}
    >
      {playing ? (
        <Pause size={17} fill="currentColor" aria-hidden="true" />
      ) : (
        <Play size={17} fill="currentColor" aria-hidden="true" />
      )}
      {playing ? 'Pausar' : 'Tocar'}
    </button>
  );
}

/** Start this album, playlist or artist with the order shuffled. */
export function ShuffleContext({ uri, name, disabled }: { uri: string; name: string; disabled?: boolean }) {
  return (
    <IconButton
      icon={Shuffle}
      size={19}
      className="ib-ring"
      label={`Tocar ${name} em ordem aleatória`}
      disabled={disabled}
      onClick={() => playContext(uri, true)}
    />
  );
}

/** Save to or remove from the library, for albums, playlists and artists. */
export function SaveButton({ uri, initial, follow = false }: { uri: string; initial: boolean; follow?: boolean }) {
  const signedIn = useStore((state) => state.session?.signed_in === true);
  const library = useQuery<LibraryPage>(signedIn ? '/api/library' : null, 120_000);
  const [local, setLocal] = useState<boolean | null>(null);
  const known = library.data?.items.some((item) => item.uri === uri);
  const saved = local ?? known ?? initial;
  if (!signedIn) return null;
  const flip = async () => {
    setLocal(!saved);
    if (!(await setSaved(uri, !saved))) setLocal(saved);
  };
  if (follow) {
    return (
      <button type="button" className={`btn${saved ? ' is-on' : ''}`} aria-pressed={saved} onClick={() => void flip()}>
        {saved ? 'Seguindo' : 'Seguir'}
      </button>
    );
  }
  return (
    <IconButton
      icon={saved ? Check : Plus}
      size={20}
      className="ib-ring"
      pressed={saved}
      label={saved ? 'Remover da biblioteca' : 'Salvar na biblioteca'}
      onClick={() => void flip()}
    />
  );
}

/** The rest: pin to the rail, copy the link, and whatever the page adds. */
export function MoreButton({ uri, name, pin, extra = [] }: { uri: string; name: string; pin?: Pinnable; extra?: MenuItem[] }) {
  return (
    <IconButton
      icon={Ellipsis}
      size={20}
      label={`Mais opções para ${name}`}
      onClick={(event) =>
        openMenu(
          event,
          [
            ...extra,
            ...(pin ? [pinItem(pin)] : []),
            ...(uri.endsWith(':collection') ? [] : [{ label: 'Copiar link', icon: Copy, run: () => void copyLink(uri) }]),
          ],
          `Opções de ${name}`,
        )
      }
    />
  );
}
