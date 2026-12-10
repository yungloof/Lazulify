import { useMemo, useState, type RefObject } from 'react';
import { ChartNoAxesColumn } from 'lucide-react';
import { useQuery } from '../lib/api';
import { plural, span } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import { useStore } from '../lib/store';
import type { Card, Stats, StatsRange, Track } from '../lib/types';
import { Cards } from '../components/Cards';
import { TrackTable } from '../components/TrackTable';
import { Chips, Cover, Link, LoadError, Notice, SkeletonCards, SkeletonRows, UriLink } from '../components/ui';

const ranges: { id: StatsRange; name: string }[] = [
  { id: 'short_term', name: 'Últimas 4 semanas' },
  { id: 'medium_term', name: 'Últimos 6 meses' },
  { id: 'long_term', name: 'Último ano' },
];

type AlbumCount = { uri: string; name: string; image: string | null; color: string | null; artist: string; tracks: number };

function topAlbums(tracks: Track[]): AlbumCount[] {
  const found = new Map<string, AlbumCount>();
  for (const track of tracks) {
    if (!track.album?.uri) continue;
    const entry = found.get(track.album.uri);
    if (entry) entry.tracks += 1;
    else {
      found.set(track.album.uri, {
        uri: track.album.uri,
        name: track.album.name,
        image: track.image,
        color: track.color,
        artist: track.artists[0]?.name ?? '',
        tracks: 1,
      });
    }
  }
  return [...found.values()].filter((album) => album.tracks > 1).sort((a, b) => b.tracks - a.tracks).slice(0, 6);
}

export function StatsView({ scroller }: { scroller: RefObject<HTMLElement | null> }) {
  useTitle('Estatísticas');
  const session = useStore((state) => state.session);
  const allowed = !!session && (session.signed_in || session.demo);
  const [range, setRange] = useState<StatsRange>('short_term');
  const stats = useQuery<Stats>(allowed ? `/api/stats?range=${range}` : null, 900_000);
  const data = stats.data;
  usePageReady(!!data || (!!session && !allowed));
  const lead = data?.artists[0];
  const related = useQuery<Card[]>(lead ? `/api/artist/${lead.id}/related` : null, 3_600_000);
  const albums = useMemo(() => topAlbums(data?.tracks ?? []), [data]);
  const total = useMemo(() => (data?.tracks ?? []).reduce((sum, track) => sum + track.duration_ms, 0), [data]);
  const known = useMemo(() => new Set((data?.artists ?? []).map((artist) => artist.uri)), [data]);
  const fresh = (related.data ?? []).filter((artist) => !known.has(artist.uri)).slice(0, 12);

  if (session && !allowed) {
    return (
      <div className="page">
        <h1 className="page-title-plain">Estatísticas</h1>
        <Notice
          icon={ChartNoAxesColumn}
          title="Entre para ver o que você mais ouve"
          action={
            <Link to="#/settings" className="btn btn-primary">
              Entrar com Spotify
            </Link>
          }
        >
          Suas músicas e artistas mais ouvidos por período, e sugestões a partir deles.
        </Notice>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-bar">
        <h1 className="page-title-plain">Estatísticas</h1>
        <Chips options={ranges} value={range} onChange={setRange} label="Período" />
      </div>

      {data?.demo && (
        <p className="banner" role="note">
          Modo demonstração: sem conta, esta página mostra a parada Top 50 Brasil no lugar das suas mais ouvidas.
        </p>
      )}

      {!data && stats.error && <LoadError message={stats.error.message} retry={stats.reload} />}
      {!data && stats.loading && (
        <>
          <section className="section">
            <span className="sk sk-heading" aria-hidden="true" />
            <SkeletonCards />
          </section>
          <section className="section">
            <span className="sk sk-heading" aria-hidden="true" />
            <SkeletonRows count={8} />
          </section>
        </>
      )}

      {data && data.tracks.length === 0 && data.artists.length === 0 && (
        <Notice icon={ChartNoAxesColumn} title="Ainda não há dados neste período">
          O Spotify precisa de algumas semanas de escuta para montar a lista. Tente um período maior.
        </Notice>
      )}

      {data && data.artists.length > 0 && (
        <section className="section" aria-labelledby="stats-artists">
          <h2 id="stats-artists" className="section-title">
            Artistas que você mais ouviu
          </h2>
          <Cards items={data.artists.slice(0, 12)} ranked label="Artistas mais ouvidos" />
        </section>
      )}

      {data && data.tracks.length > 0 && (
        <section className="section" aria-labelledby="stats-tracks">
          <div className="section-bar">
            <h2 id="stats-tracks" className="section-title">
              {data.demo ? 'Top 50 Brasil' : 'Músicas que você mais ouviu'}
            </h2>
            <p className="section-note">
              {plural(data.tracks.length, 'faixa', 'faixas')}, {span(total)} no total
            </p>
          </div>
          <TrackTable tracks={data.tracks} variant="ranked" scroller={scroller} label="Músicas mais ouvidas" />
        </section>
      )}

      {albums.length > 0 && (
        <section className="section" aria-labelledby="stats-albums">
          <h2 id="stats-albums" className="section-title">
            Álbuns que mais aparecem
          </h2>
          <ol className="album-counts">
            {albums.map((album) => (
              <li key={album.uri}>
                <Cover src={album.image} color={album.color} className="ac-cover" size={48} />
                <span className="ac-text">
                  <UriLink uri={album.uri} className="ac-name quiet-link">
                    {album.name}
                  </UriLink>
                  <span className="ac-sub">{album.artist}</span>
                </span>
                <span className="ac-count">{plural(album.tracks, 'faixa', 'faixas')} na lista</span>
              </li>
            ))}
          </ol>
        </section>
      )}

      {lead && fresh.length > 0 && (
        <section className="section" aria-labelledby="stats-discover">
          <h2 id="stats-discover" className="section-title">
            Para descobrir, a partir de {lead.name}
          </h2>
          <Cards items={fresh} label={`Artistas parecidos com ${lead.name}`} />
        </section>
      )}
    </div>
  );
}
