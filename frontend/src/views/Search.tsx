import { useEffect, useRef, useState, type RefObject } from 'react';
import { Search } from 'lucide-react';
import { useQuery } from '../lib/api';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import type { Card, Home, SearchResults } from '../lib/types';
import { Cards } from '../components/Cards';
import { TrackTable } from '../components/TrackTable';
import { Chips, LoadError, Notice, SkeletonCards, SkeletonRows } from '../components/ui';

type Scope = 'all' | 'tracks' | 'artists' | 'albums' | 'playlists';

const scopes: { id: Scope; name: string }[] = [
  { id: 'all', name: 'Tudo' },
  { id: 'tracks', name: 'Músicas' },
  { id: 'artists', name: 'Artistas' },
  { id: 'albums', name: 'Álbuns' },
  { id: 'playlists', name: 'Playlists' },
];

function Browse() {
  const home = useQuery<Home>('/api/home', 120_000);
  const charts = home.data?.sections.find((section) => section.id === 'charts');
  return (
    <>
      <h1 className="page-title-plain">Buscar</h1>
      <p className="lede">
        Digite no campo acima para achar músicas, artistas, álbuns e playlists. De qualquer tela, Ctrl+K abre a busca
        rápida.
      </p>
      {home.loading && (
        <section className="section">
          <span className="sk sk-heading" aria-hidden="true" />
          <SkeletonCards />
        </section>
      )}
      {charts && (
        <section className="section" aria-labelledby="browse-charts">
          <h2 id="browse-charts" className="section-title">
            Paradas
          </h2>
          <Cards items={charts.items as Card[]} label="Paradas" />
        </section>
      )}
    </>
  );
}

export function SearchView({ q, scroller }: { q: string; scroller: RefObject<HTMLElement | null> }) {
  useTitle(q ? `Busca: ${q}` : 'Buscar');
  const [scope, setScope] = useState<Scope>('all');
  const query = useQuery<SearchResults>(q ? `/api/search?q=${encodeURIComponent(q)}` : null, 300_000);
  // Keep the last answer on screen while the next one loads, so typing never blanks the page.
  const last = useRef<SearchResults | undefined>(undefined);
  if (query.data) last.current = query.data;
  if (!q) last.current = undefined;
  const results = query.data ?? last.current;
  usePageReady(!q || !!query.data, q);

  useEffect(() => {
    if (!q) setScope('all');
  }, [q]);

  if (!q) {
    return (
      <div className="page">
        <Browse />
      </div>
    );
  }

  const empty =
    results && !results.tracks.length && !results.artists.length && !results.albums.length && !results.playlists.length;
  const show = (id: Scope) => scope === 'all' || scope === id;

  return (
    <div className="page" aria-busy={query.loading}>
      <div className="page-bar">
        <h1 className="page-title-plain">Resultados para “{q}”</h1>
        <Chips options={scopes} value={scope} onChange={setScope} label="Tipo de resultado" />
      </div>

      {!results && query.loading && (
        <>
          <SkeletonRows count={6} />
          <section className="section">
            <span className="sk sk-heading" aria-hidden="true" />
            <SkeletonCards />
          </section>
        </>
      )}
      {!results && query.error && <LoadError message={query.error.message} retry={query.reload} />}
      {empty && (
        <Notice icon={Search} title={`Nada encontrado para “${q}”`}>
          Confira a grafia ou tente menos palavras. A busca cobre músicas, artistas, álbuns e playlists.
        </Notice>
      )}

      {results && !empty && (
        <div className={query.loading ? 'is-stale' : undefined}>
          {show('tracks') && results.tracks.length > 0 && (
            <section className="section" aria-labelledby="s-tracks">
              <h2 id="s-tracks" className="section-title">
                Músicas
              </h2>
              <TrackTable
                tracks={scope === 'all' ? results.tracks.slice(0, 6) : results.tracks}
                scroller={scroller}
                header={scope !== 'all'}
                sortable={scope !== 'all'}
                label="Músicas encontradas"
              />
            </section>
          )}
          {show('artists') && results.artists.length > 0 && (
            <section className="section" aria-labelledby="s-artists">
              <h2 id="s-artists" className="section-title">
                Artistas
              </h2>
              <Cards items={results.artists} row={scope === 'all'} label="Artistas encontrados" />
            </section>
          )}
          {show('albums') && results.albums.length > 0 && (
            <section className="section" aria-labelledby="s-albums">
              <h2 id="s-albums" className="section-title">
                Álbuns
              </h2>
              <Cards items={results.albums} row={scope === 'all'} label="Álbuns encontrados" />
            </section>
          )}
          {show('playlists') && results.playlists.length > 0 && (
            <section className="section" aria-labelledby="s-playlists">
              <h2 id="s-playlists" className="section-title">
                Playlists
              </h2>
              <Cards items={results.playlists} row={scope === 'all'} label="Playlists encontradas" />
            </section>
          )}
        </div>
      )}
    </div>
  );
}
