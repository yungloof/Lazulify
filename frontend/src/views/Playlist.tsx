import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react';
import { Heart, ListFilter, ListMusic, X, type LucideIcon } from 'lucide-react';
import { fetchQuery, useQuery } from '../lib/api';
import { count, matches, plural, short } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import { useStore } from '../lib/store';
import type { Liked, Playlist, Track } from '../lib/types';
import { MoreButton, PageHead, PlayContext, SaveButton, ShuffleContext } from '../components/PageHead';
import { TrackTable } from '../components/TrackTable';
import { Link, LoadError, Notice, SkeletonHeader, SkeletonRows, UriLink } from '../components/ui';

type Page = { tracks: Track[]; total: number };

/** How many tracks to fetch ahead on open; beyond this, pages load as you scroll or filter. */
const EAGER = 500;

/** Pages of a long track list: the first comes with the page, the rest follow on demand. */
function usePages(key: string, first: Page | undefined, pathFor: (offset: number) => string, wantAll: boolean) {
  const [extra, setExtra] = useState<Track[]>([]);
  const [failed, setFailed] = useState(false);
  const [done, setDone] = useState(false);
  const busy = useRef(false);
  const live = useRef(key);
  const total = first?.total ?? 0;

  useEffect(() => {
    live.current = key;
    busy.current = false;
    setExtra([]);
    setFailed(false);
    setDone(false);
  }, [key, total]);

  const loaded = (first?.tracks.length ?? 0) + extra.length;
  const complete = !first || done || loaded >= total;

  const more = useCallback(() => {
    if (!first || busy.current || complete || failed) return;
    busy.current = true;
    const asked = key;
    fetchQuery<Page>(pathFor(loaded), 300_000)
      .then((page) => {
        if (live.current !== asked) return;
        if (page.tracks.length === 0) setDone(true);
        else setExtra((before) => [...before, ...page.tracks]);
      })
      .catch(() => live.current === asked && setFailed(true))
      .finally(() => {
        if (live.current === asked) busy.current = false;
      });
  }, [first, complete, failed, key, loaded, pathFor]);

  useEffect(() => {
    if (!complete && !failed && (wantAll || loaded < EAGER)) more();
  }, [complete, failed, wantAll, loaded, more]);

  const tracks = useMemo(() => (first ? (extra.length ? [...first.tracks, ...extra] : first.tracks) : []), [first, extra]);
  return {
    tracks,
    loaded,
    complete,
    failed,
    more,
    retry: () => setFailed(false),
  };
}

function FilterBox({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <label className="field field-small page-filter">
      <ListFilter size={15} aria-hidden="true" />
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="Filtrar por título, artista ou álbum"
        aria-label="Filtrar faixas desta lista"
        spellCheck={false}
      />
      {value && (
        <button type="button" className="field-clear" aria-label="Limpar filtro" onClick={() => onChange('')}>
          <X size={14} aria-hidden="true" />
        </button>
      )}
    </label>
  );
}

function TrackList({
  listKey,
  first,
  pathFor,
  context,
  scroller,
  label,
  emptyIcon,
  emptyTitle,
  emptyText,
}: {
  listKey: string;
  first: Page;
  pathFor: (offset: number) => string;
  context: string;
  scroller: RefObject<HTMLElement | null>;
  label: string;
  emptyIcon: LucideIcon;
  emptyTitle: string;
  emptyText: string;
}) {
  const [filter, setFilter] = useState('');
  useEffect(() => setFilter(''), [listKey]);
  const pages = usePages(listKey, first, pathFor, filter !== '');
  const shown = useMemo(() => {
    if (!filter) return pages.tracks;
    return pages.tracks.filter((track) =>
      matches(`${track.name} ${track.artists.map((artist) => artist.name).join(' ')} ${track.album?.name ?? ''}`, filter),
    );
  }, [pages.tracks, filter]);

  if (first.total === 0 || first.tracks.length === 0) {
    return (
      <Notice icon={emptyIcon} title={emptyTitle}>
        {emptyText}
      </Notice>
    );
  }

  return (
    <>
      <div className="list-tools">
        {first.total > 12 && <FilterBox value={filter} onChange={setFilter} />}
        {!pages.complete && !pages.failed && (
          <span className="list-status" role="status">
            Carregando faixas: {count(pages.loaded)} de {count(first.total)}
          </span>
        )}
        {pages.failed && (
          <span className="list-status is-warn" role="status">
            Parte da lista não carregou.{' '}
            <button type="button" className="text-button" onClick={pages.retry}>
              Tentar de novo
            </button>
          </span>
        )}
      </div>
      {shown.length === 0 ? (
        <Notice icon={ListFilter} title={`Nenhuma faixa com “${filter}”`}>
          O filtro olha o título, os artistas e o álbum.
        </Notice>
      ) : (
        <TrackTable
          tracks={shown}
          context={context}
          variant="playlist"
          scroller={scroller}
          onNearEnd={filter ? undefined : pages.more}
          label={label}
        />
      )}
    </>
  );
}

export function PlaylistView({ id, scroller }: { id: string; scroller: RefObject<HTMLElement | null> }) {
  const playlist = useQuery<Playlist>(`/api/playlist/${id}?offset=0`, 300_000);
  const data = playlist.data;
  useTitle(data?.name);
  usePageReady(!!data);
  const pathFor = useCallback((offset: number) => `/api/playlist/${id}?offset=${offset}`, [id]);

  if (!data) {
    return (
      <div className="page">
        {playlist.error ? (
          <LoadError message={playlist.error.message} retry={playlist.reload} />
        ) : (
          <>
            <SkeletonHeader />
            <SkeletonRows count={10} />
          </>
        )}
      </div>
    );
  }

  return (
    <div className="page">
      <PageHead
        kind="playlist"
        title={data.name}
        image={data.image_lg ?? data.image}
        color={data.color}
        description={data.description}
        meta={
          <>
            Playlist
            {data.owner?.name && (
              <>
                {' · de '}
                <UriLink uri={null}>{data.owner.name}</UriLink>
              </>
            )}
            {data.followers ? ` · ${short(data.followers)} salvamentos` : ''}
            {` · ${plural(data.total, 'faixa', 'faixas')}`}
          </>
        }
      >
        <PlayContext uri={data.uri} name={data.name} disabled={data.total === 0} />
        <ShuffleContext uri={data.uri} name={data.name} disabled={data.total < 2} />
        <SaveButton uri={data.uri} initial={false} />
        <MoreButton
          uri={data.uri}
          name={data.name}
          pin={{
            uri: data.uri,
            name: data.name,
            type: 'playlist',
            image: data.image,
            subtitle: ['Playlist', data.owner?.name].filter(Boolean).join(' · '),
          }}
        />
      </PageHead>
      <TrackList
        listKey={`playlist/${id}`}
        first={data}
        pathFor={pathFor}
        context={data.uri}
        scroller={scroller}
        label={`Faixas de ${data.name}`}
        emptyIcon={ListMusic}
        emptyTitle="Esta playlist está vazia"
        emptyText="Quando alguém adicionar músicas, elas aparecem aqui."
      />
    </div>
  );
}

const likedPath = (offset: number) => `/api/liked?offset=${offset}`;

export function LikedView({ scroller }: { scroller: RefObject<HTMLElement | null> }) {
  useTitle('Músicas curtidas');
  const session = useStore((state) => state.session);
  const allowed = !!session && (session.signed_in || session.demo);
  const liked = useQuery<Liked>(allowed ? '/api/liked?offset=0' : null, 60_000);
  const data = liked.data;
  usePageReady(!!data || (!!session && !allowed));

  if (session && !allowed) {
    return (
      <div className="page">
        <h1 className="page-title-plain">Músicas curtidas</h1>
        <Notice
          icon={Heart}
          title="Entre para ver suas curtidas"
          action={
            <Link to="#/settings" className="btn btn-primary">
              Entrar com Spotify
            </Link>
          }
        >
          As músicas que você curte no Spotify aparecem aqui, na ordem em que foram salvas.
        </Notice>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="page">
        {liked.error ? (
          <LoadError message={liked.error.message} retry={liked.reload} />
        ) : (
          <>
            <SkeletonHeader />
            <SkeletonRows count={10} />
          </>
        )}
      </div>
    );
  }

  return (
    <div className="page">
      <PageHead
        kind="collection"
        title="Músicas curtidas"
        image={null}
        meta={<>Playlist · {plural(data.total, 'faixa', 'faixas')}</>}
      >
        <PlayContext uri={data.context} name="Músicas curtidas" disabled={data.total === 0} />
        <ShuffleContext uri={data.context} name="Músicas curtidas" disabled={data.total < 2} />
      </PageHead>
      <TrackList
        listKey={`liked/${session?.user?.username ?? 'demo'}`}
        first={data}
        pathFor={likedPath}
        context={data.context}
        scroller={scroller}
        label="Músicas curtidas"
        emptyIcon={Heart}
        emptyTitle="Nenhuma música curtida ainda"
        emptyText="Toque no coração ao lado de qualquer faixa e ela aparece aqui."
      />
    </div>
  );
}
