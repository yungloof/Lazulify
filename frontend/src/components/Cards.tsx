import { memo, useRef, type MouseEvent } from 'react';
import { Copy, Pause, Play, Image as ImageIcon } from 'lucide-react';
import { copyLink, playContext, toggle } from '../lib/actions';
import { kindLabel } from '../lib/format';
import { useWidth } from '../lib/hooks';
import { pinItem } from '../lib/pins';
import { uriPath, uriQuery } from '../lib/router';
import { useStore } from '../lib/store';
import type { Card } from '../lib/types';
import { showCover } from '../lib/coverview';
import { openMenu } from './Menu';
import { Cover, Link } from './ui';

function subtitle(card: Card): string {
  if (card.subtitle) return card.subtitle;
  if (card.type === 'artist') return 'Artista';
  if (card.type === 'album') {
    const names = card.artists?.map((artist) => artist.name).join(', ');
    const kind = kindLabel[card.kind ?? 'album'] ?? 'Álbum';
    return [card.year, names || kind].filter(Boolean).join(' · ');
  }
  if (card.type === 'playlist') return card.owner?.name ? `De ${card.owner.name}` : 'Playlist';
  return '';
}

const Tile = memo(function Tile({ card, rank, size }: { card: Card; rank?: number; size: number }) {
  const active = useStore((state) => state.player.context_uri === card.uri);
  const playing = useStore((state) => state.player.context_uri === card.uri && state.player.is_playing);
  const to = uriPath(card.uri);
  if (!to) return null;
  const menu = (event: MouseEvent) => {
    event.preventDefault();
    openMenu(
      event,
      [
        { label: 'Tocar', icon: Play, run: () => playContext(card.uri) },
        pinItem({ ...card, subtitle: subtitle(card) }),
        ...(card.image
          ? [{ label: card.type === 'artist' ? 'Ver foto' : 'Ver capa', icon: ImageIcon, run: () => showCover(card.image_lg ?? card.image, card.name) }]
          : []),
        ...(card.type === 'collection' ? [] : [null, { label: 'Copiar link', icon: Copy, run: () => void copyLink(card.uri) }]),
      ],
      `Opções de ${card.name}`,
    );
  };
  return (
    <li className={`card${active ? ' is-playing' : ''}`} onContextMenu={menu}>
      <Link to={to} warm={uriQuery(card.uri)} className="card-link">
        <Cover src={card.image_lg ?? card.image} color={card.color} kind={card.type} className="card-art" size={size} />
        <span className="card-name">
          {rank != null && <span className="card-rank">{rank}</span>}
          {card.name}
        </span>
        <span className="card-sub">{subtitle(card)}</span>
      </Link>
      <button
        type="button"
        className="card-play play-disc"
        aria-label={playing ? `Pausar ${card.name}` : `Tocar ${card.name}`}
        onClick={() => (active ? toggle() : playContext(card.uri))}
      >
        {playing ? <Pause size={20} fill="currentColor" aria-hidden="true" /> : <Play size={20} fill="currentColor" aria-hidden="true" />}
      </button>
    </li>
  );
});

const MIN = 164;
const GAP = 20;

/** A grid of covers. With `row`, only as many as fit on one line. */
export function Cards({ items, row = false, ranked = false, label }: { items: Card[]; row?: boolean; ranked?: boolean; label: string }) {
  const ref = useRef<HTMLUListElement>(null);
  const width = useWidth(ref);
  const columns = Math.max(2, Math.floor((width + GAP) / (MIN + GAP)));
  const shown = row && width > 0 ? items.slice(0, columns) : items;
  // Covers are asked for at the size of a tile, in steps so that resizing the window does not re-ask.
  const tile = width > 0 ? (width - GAP * (columns - 1)) / columns : MIN;
  const size = Math.ceil(tile / 40) * 40;
  return (
    <ul className="cards" ref={ref} aria-label={label} style={{ ['--columns' as string]: columns }}>
      {shown.map((card, index) => (
        <Tile card={card} key={card.uri} rank={ranked ? index + 1 : undefined} size={size} />
      ))}
    </ul>
  );
}
