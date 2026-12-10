import { useMemo, type RefObject } from 'react';
import { History } from 'lucide-react';
import { useQuery } from '../lib/api';
import { plural } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import { useRecent } from '../lib/recent';
import { useStore } from '../lib/store';
import type { Card } from '../lib/types';
import { Cards } from '../components/Cards';
import { TrackTable } from '../components/TrackTable';
import { Notice, SkeletonCards } from '../components/ui';

type Recents = { items: Card[]; account: boolean };

/** What played lately: the tracks this app played, and what the account played anywhere. */
export function RecentsView({ scroller }: { scroller: RefObject<HTMLElement | null> }) {
  useTitle('Recentes');
  const played = useRecent((state) => state.tracks);
  const clear = useRecent((state) => state.clear);
  const signedIn = useStore((state) => state.session?.signed_in === true);
  const account = useQuery<Recents>(signedIn ? '/api/recents' : null, 60_000);
  const tracks = useMemo(() => played.map((row) => row.track), [played]);
  const cards = account.data?.items ?? [];
  usePageReady(true);

  return (
    <div className="page">
      <h1 className="page-title-plain">Recentes</h1>

      {tracks.length === 0 && !account.loading && cards.length === 0 && (
        <Notice icon={History} title="Nada tocado ainda">
          O que você tocar no Lazulify aparece aqui, venha do Spotify ou dos seus arquivos. A lista fica só neste
          computador.
        </Notice>
      )}

      {tracks.length > 0 && (
        <section className="section" aria-labelledby="recent-tracks">
          <div className="section-bar">
            <h2 id="recent-tracks" className="section-title">
              Tocadas neste computador
            </h2>
            <button type="button" className="text-button" onClick={clear}>
              Limpar a lista
            </button>
          </div>
          <p className="section-note">
            {plural(tracks.length, 'faixa', 'faixas')}, da mais recente para a mais antiga. Guardadas só aqui.
          </p>
          <TrackTable tracks={tracks} scroller={scroller} sortable={false} label="Faixas tocadas neste computador" />
        </section>
      )}

      {(account.loading || cards.length > 0) && (
        <section className="section" aria-labelledby="recent-account">
          <h2 id="recent-account" className="section-title">
            Tocados na sua conta
          </h2>
          {account.data ? <Cards items={cards} label="Álbuns, playlists e artistas recentes" /> : <SkeletonCards />}
        </section>
      )}
    </div>
  );
}
