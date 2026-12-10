import { showCover } from '../lib/coverview';
import {
  memo,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
  type RefObject,
} from 'react';
import { useVirtualizer } from '@tanstack/react-virtual';
import { ArrowDown, ArrowUp, ChevronsUpDown, Clock, Copy, Disc3, Ellipsis, Heart, ListPlus, Pause, Play, UserRound, Image as ImageIcon } from 'lucide-react';
import { copyLink, playTrack, queueAdd, syncLiked, toggle, toggleLiked } from '../lib/actions';
import { added, clock, count } from '../lib/format';
import { useWidth } from '../lib/hooks';
import { rendered } from '../lib/perf';
import { isSpotify, navigate, uriPath, uriQuery } from '../lib/router';
import { useSettings, type Column } from '../lib/settings';
import { useStore } from '../lib/store';
import type { Track } from '../lib/types';
import { openMenu, type MenuItem } from './Menu';
import { ArtistLinks, Cover, Equalizer, Explicit, HeartButton, UriLink } from './ui';

export type TableVariant = 'album' | 'list' | 'playlist' | 'ranked';
type SortKey = 'title' | 'album' | 'plays' | 'added' | 'tempo' | 'time';
type Sort = { key: SortKey; down: boolean } | null;

type Props = {
  tracks: Track[];
  context?: string | null;
  variant?: TableVariant;
  /** The scrolling ancestor; long lists only draw the rows near the viewport. */
  scroller?: RefObject<HTMLElement | null>;
  header?: boolean;
  sortable?: boolean;
  /** Hide the artist line when every artist is this one: a Spotify URI, or a name for local files. */
  mainArtist?: string | null;
  onNearEnd?: () => void;
  label: string;
};

const VIRTUAL_FROM = 80;

function trackMenu(track: Track, context: string | null | undefined, list: Track[], liked: boolean): MenuItem[] {
  const album = uriPath(track.album?.uri);
  const artist = uriPath(track.artists[0]?.uri);
  const items: MenuItem[] = [
    { label: 'Tocar', icon: Play, run: () => playTrack(track, context, list), disabled: !track.playable },
    { label: 'Adicionar à fila', icon: ListPlus, run: () => void queueAdd(track), disabled: !track.playable },
  ];
  // Liking, catalogue pages and share links exist only for what is in Spotify's catalogue.
  if (!isSpotify(track.uri)) return items;
  return [
    ...items,
    null,
    {
      label: liked ? 'Remover das curtidas' : 'Curtir',
      icon: Heart,
      run: () => void toggleLiked(track.uri),
    },
    null,
    { label: 'Ir para o álbum', icon: Disc3, run: () => album && navigate(album), disabled: !album, warm: uriQuery(track.album?.uri) },
    { label: 'Ir para o artista', icon: UserRound, run: () => artist && navigate(artist), disabled: !artist, warm: uriQuery(track.artists[0]?.uri) },
    {
      label: 'Ver capa',
      icon: ImageIcon,
      run: () => showCover(track.image_lg ?? track.image, track.album?.name || track.name),
      disabled: !track.image,
    },
    null,
    { label: 'Copiar link da faixa', icon: Copy, run: () => void copyLink(track.uri) },
  ];
}

type RowProps = {
  track: Track;
  position: number;
  context: string | null | undefined;
  /** The rows as shown, so playback carries on in the order on screen. */
  list: Track[];
  variant: TableVariant;
  columns: Record<Column, boolean>;
  state: 'idle' | 'playing' | 'paused';
  selected: boolean;
  focusable: boolean;
  share: number;
  showArtists: boolean;
  onSelect: (position: number) => void;
};

const Row = memo(function Row({
  track,
  position,
  context,
  list,
  variant,
  columns,
  state,
  selected,
  focusable,
  share,
  showArtists,
  onSelect,
}: RowProps) {
  rendered('TrackRow');
  const active = state !== 'idle';
  const play = () => (active ? toggle() : playTrack(track, context, list));
  const menu = (event: MouseEvent) => {
    event.preventDefault();
    event.stopPropagation();
    onSelect(position);
    openMenu(
      event,
      trackMenu(track, context, list, useStore.getState().liked[track.uri] === true),
      `Opções de ${track.name}`,
    );
  };
  const number = variant === 'album' ? (track.number ?? position + 1) : position + 1;
  return (
    <div
      role="row"
      aria-rowindex={position + 2}
      aria-selected={selected}
      aria-current={active ? 'true' : undefined}
      data-row={position}
      tabIndex={focusable ? 0 : -1}
      className={`tr${active ? ' is-playing' : ''}${selected ? ' is-selected' : ''}${track.playable ? '' : ' is-off'}`}
      onClick={() => onSelect(position)}
      onDoubleClick={play}
      onContextMenu={menu}
    >
      <div role="cell" className="tc tc-index">
        {state === 'idle' ? <span className="tnum">{number}</span> : <Equalizer paused={state === 'paused'} />}
        <button
          type="button"
          className="tplay"
          tabIndex={-1}
          aria-label={state === 'playing' ? `Pausar ${track.name}` : `Tocar ${track.name}`}
          disabled={!track.playable}
          onClick={(event) => {
            event.stopPropagation();
            play();
          }}
          onDoubleClick={(event) => event.stopPropagation()}
        >
          {state === 'playing' ? <Pause size={15} fill="currentColor" /> : <Play size={15} fill="currentColor" />}
        </button>
      </div>
      <div role="cell" className="tc tc-title">
        {variant !== 'album' && <Cover src={track.image} color={track.color} className="tcover" size={40} />}
        <div className="tt">
          <span className="tname">{track.name}</span>
          {(showArtists || track.explicit) && (
            <span className="tsub">
              {track.explicit && <Explicit />}
              {showArtists && <ArtistLinks artists={track.artists} />}
            </span>
          )}
        </div>
      </div>
      {columns.album && (
        <div role="cell" className="tc tc-album">
          <UriLink uri={track.album?.uri} className="quiet-link">
            {track.album?.name ?? ''}
          </UriLink>
        </div>
      )}
      {columns.added && (
        <div role="cell" className="tc tc-added">
          {added(track.added_at)}
        </div>
      )}
      {columns.tempo && (
        <div role="cell" className="tc tc-tempo">
          {track.bpm ? (
            <>
              {track.bpm}
              {track.key && <span className="tkey">{track.camelot ?? track.key}</span>}
            </>
          ) : (
            ''
          )}
        </div>
      )}
      {columns.plays && (
        <div role="cell" className="tc tc-plays">
          {track.playcount != null && (
            <>
              <span>{count(track.playcount)}</span>
              <i className="pbar" style={{ ['--p' as string]: share }} />
            </>
          )}
        </div>
      )}
      <div role="cell" className="tc tc-heart">
        <HeartButton uri={track.uri} name={track.name} />
      </div>
      <div role="cell" className="tc tc-time">
        {clock(track.duration_ms)}
      </div>
      <div role="cell" className="tc tc-more">
        <button
          type="button"
          className="ib tmore"
          tabIndex={-1}
          aria-label={`Mais opções para ${track.name}`}
          aria-haspopup="menu"
          onClick={menu}
          onDoubleClick={(event) => event.stopPropagation()}
        >
          <Ellipsis size={17} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
});

function compare(key: SortKey, a: Track, b: Track): number {
  switch (key) {
    case 'title':
      return a.name.localeCompare(b.name, 'pt-BR');
    case 'album':
      return (a.album?.name ?? '').localeCompare(b.album?.name ?? '', 'pt-BR');
    case 'plays':
      return (a.playcount ?? -1) - (b.playcount ?? -1);
    case 'added':
      return (a.added_at ?? '').localeCompare(b.added_at ?? '');
    case 'tempo':
      return (a.bpm ?? 0) - (b.bpm ?? 0);
    case 'time':
      return a.duration_ms - b.duration_ms;
  }
}

export function TrackTable({
  tracks,
  context,
  variant = 'list',
  scroller,
  header = true,
  sortable = true,
  mainArtist,
  onNearEnd,
  label,
}: Props) {
  rendered('TrackTable');
  const root = useRef<HTMLDivElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const width = useWidth(root);
  const wanted = useSettings((state) => state.columns);
  const density = useSettings((state) => state.density);
  const currentUri = useStore((state) => state.player.track?.uri);
  const isPlaying = useStore((state) => state.player.is_playing);
  const [sort, setSort] = useState<Sort>(null);
  const [selected, setSelected] = useState(-1);

  const rowHeight = density === 'compacta' ? 42 : variant === 'album' ? 50 : 56;

  const columns = useMemo<Record<Column, boolean>>(() => {
    const has = (pick: (track: Track) => unknown) => tracks.some((track) => pick(track) != null);
    return {
      album: variant !== 'album' && wanted.album && width >= 820,
      plays: wanted.plays && width >= 560 && has((track) => track.playcount),
      added: variant === 'playlist' && wanted.added && width >= 980 && has((track) => track.added_at),
      tempo: variant === 'playlist' && wanted.tempo && width >= 1100 && has((track) => track.bpm),
    };
  }, [tracks, variant, wanted, width]);

  const template = useMemo(
    () =>
      [
        '44px',
        'minmax(160px, 5fr)',
        columns.album && 'minmax(0, 3fr)',
        columns.added && '116px',
        columns.tempo && '92px',
        columns.plays && '124px',
        '40px',
        '56px',
        '36px',
      ]
        .filter(Boolean)
        .join(' '),
    [columns],
  );

  const rows = useMemo(() => {
    if (!sort) return tracks;
    const sorted = [...tracks].sort((a, b) => compare(sort.key, a, b));
    return sort.down ? sorted.reverse() : sorted;
  }, [tracks, sort]);

  const peak = useMemo(() => Math.max(1, ...tracks.map((track) => track.playcount ?? 0)), [tracks]);

  useEffect(() => {
    syncLiked(tracks);
  }, [tracks]);

  useEffect(() => {
    setSelected(-1);
  }, [context, sort]);

  const virtual = rows.length > VIRTUAL_FROM && !!scroller;
  const [margin, setMargin] = useState(0);
  useLayoutEffect(() => {
    if (!virtual || !body.current || !scroller?.current) return;
    const measure = () => {
      if (!body.current || !scroller.current) return;
      const next = Math.round(
        body.current.getBoundingClientRect().top - scroller.current.getBoundingClientRect().top + scroller.current.scrollTop,
      );
      setMargin((before) => (before === next ? before : next));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(scroller.current);
    if (scroller.current.firstElementChild) observer.observe(scroller.current.firstElementChild);
    return () => observer.disconnect();
  }, [virtual, scroller, width]);

  const virtualizer = useVirtualizer({
    count: virtual ? rows.length : 0,
    getScrollElement: () => scroller?.current ?? null,
    estimateSize: () => rowHeight,
    overscan: 14,
    scrollMargin: margin,
  });
  useEffect(() => {
    virtualizer.measure();
    // Row height follows the density setting.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rowHeight]);

  const items = virtual ? virtualizer.getVirtualItems() : null;
  const lastShown = items?.length ? items[items.length - 1].index : rows.length - 1;
  useEffect(() => {
    if (virtual && onNearEnd && rows.length > 0 && lastShown >= rows.length - 30) onNearEnd();
  }, [virtual, lastShown, rows.length, onNearEnd]);

  // Short lists still need to ask for the next page as their end scrolls into view.
  useEffect(() => {
    if (virtual || !onNearEnd || !body.current) return;
    const sentinel = body.current.lastElementChild;
    if (!sentinel) return;
    const observer = new IntersectionObserver((entries) => entries[0].isIntersecting && onNearEnd(), {
      root: scroller?.current ?? null,
      rootMargin: '600px',
    });
    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [virtual, onNearEnd, rows.length, scroller]);

  const select = useCallback((position: number) => setSelected(position), []);

  const focusRow = (position: number) => {
    setSelected(position);
    if (virtual) virtualizer.scrollToIndex(position, { align: 'auto' });
    requestAnimationFrame(() => {
      const node = body.current?.querySelector<HTMLElement>(`[data-row="${position}"]`);
      node?.focus({ preventScroll: virtual });
      if (!virtual) node?.scrollIntoView({ block: 'nearest' });
    });
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.target instanceof HTMLElement && event.target.closest('a, button') && event.key === 'Enter') return;
    const at = selected < 0 ? 0 : selected;
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      focusRow(Math.min(rows.length - 1, selected < 0 ? 0 : at + 1));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      focusRow(Math.max(0, at - 1));
    } else if (event.key === 'Home') {
      event.preventDefault();
      focusRow(0);
    } else if (event.key === 'End') {
      event.preventDefault();
      focusRow(rows.length - 1);
    } else if (event.key === 'Enter' && selected >= 0 && rows[selected]) {
      event.preventDefault();
      playTrack(rows[selected], context, rows);
    }
  };

  const head = (key: SortKey, text: string, className: string, icon?: boolean) => {
    const on = sort?.key === key;
    const natural = key === 'plays' || key === 'added';
    const cycle = () =>
      setSort(!on ? { key, down: natural } : sort?.down === natural ? { key, down: !natural } : null);
    return (
      <div
        role="columnheader"
        className={`tc ${className}`}
        aria-sort={on ? (sort?.down ? 'descending' : 'ascending') : undefined}
      >
        {sortable ? (
          <button type="button" className={`th${on ? ' is-on' : ''}`} onClick={cycle} title={`Ordenar por ${text.toLowerCase()}`}>
            {icon ? <Clock size={15} aria-label={text} /> : text}
            {on ? (
              sort?.down ? (
                <ArrowDown size={13} aria-hidden="true" />
              ) : (
                <ArrowUp size={13} aria-hidden="true" />
              )
            ) : (
              <ChevronsUpDown size={12} className="th-idle" aria-hidden="true" />
            )}
          </button>
        ) : icon ? (
          <Clock size={15} aria-label={text} />
        ) : (
          text
        )}
      </div>
    );
  };

  const renderRow = (track: Track, position: number) => (
    <Row
      key={track.uid ?? `${track.uri}-${position}`}
      track={track}
      position={position}
      context={context}
      list={rows}
      variant={variant}
      columns={columns}
      state={track.uri === currentUri ? (isPlaying ? 'playing' : 'paused') : 'idle'}
      selected={position === selected}
      focusable={position === (selected < 0 ? 0 : selected)}
      share={(track.playcount ?? 0) / peak}
      showArtists={
        variant !== 'album' ||
        track.artists.length > 1 ||
        (!!mainArtist && (track.artists[0]?.uri ?? track.artists[0]?.name) !== mainArtist)
      }
      onSelect={select}
    />
  );

  return (
    <div
      ref={root}
      role="table"
      aria-label={label}
      aria-rowcount={rows.length + 1}
      className={`tracks tracks-${variant}`}
      style={{ ['--cols' as string]: template, ['--row' as string]: `${rowHeight}px` }}
      onKeyDown={onKeyDown}
    >
      {header && (
        <div role="row" aria-rowindex={1} className="tr thead">
          <div role="columnheader" className="tc tc-index">
            #
          </div>
          {head('title', 'Título', 'tc-title')}
          {columns.album && head('album', 'Álbum', 'tc-album')}
          {columns.added && head('added', 'Adicionada', 'tc-added')}
          {columns.tempo && head('tempo', 'BPM', 'tc-tempo')}
          {columns.plays && head('plays', 'Reproduções', 'tc-plays')}
          <div role="columnheader" className="tc tc-heart" aria-label="Curtida" />
          {head('time', 'Duração', 'tc-time', true)}
          <div role="columnheader" className="tc tc-more" aria-label="Opções" />
        </div>
      )}
      {virtual && items ? (
        <div ref={body} role="rowgroup" className="tbody" style={{ height: virtualizer.getTotalSize(), position: 'relative' }}>
          {items.map((item) => (
            <div
              key={item.key}
              className="tslot"
              style={{ transform: `translateY(${item.start - virtualizer.options.scrollMargin}px)`, height: rowHeight }}
            >
              {renderRow(rows[item.index], item.index)}
            </div>
          ))}
        </div>
      ) : (
        <div ref={body} role="rowgroup" className="tbody">
          {rows.map(renderRow)}
        </div>
      )}
    </div>
  );
}
