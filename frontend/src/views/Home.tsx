import type { RefObject } from 'react';
import { Maximize2, MicVocal, Search } from 'lucide-react';
import { useQuery } from '../lib/api';
import { greeting, safeTint } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { rendered, usePageReady } from '../lib/perf';
import { useSettings } from '../lib/settings';
import { useStore } from '../lib/store';
import type { Card, Home, Track } from '../lib/types';
import { Cards } from '../components/Cards';
import { TrackTable } from '../components/TrackTable';
import { ArtistLinks, Cover, Equalizer, Link, LoadError, SkeletonCards, SkeletonRows, UriLink } from '../components/ui';

function Hero() {
  const track = useStore((state) => state.player.track);
  const isPlaying = useStore((state) => state.player.is_playing);
  const device = useStore((state) => state.player.device?.name);
  const user = useStore((state) => state.session?.user);
  const setPanel = useStore((state) => state.setPanel);
  const setImmersive = useStore((state) => state.setImmersive);
  const adaptive = useSettings((state) => state.adaptive);
  const tint = adaptive ? safeTint(track?.color) : undefined;
  rendered('Hero');

  if (!track) {
    const first = user?.name?.split(' ')[0];
    return (
      <header className="hero is-idle">
        <div className="hero-text">
          <h1 className="hero-title">{first ? `${greeting()}, ${first}` : greeting()}</h1>
          <p className="hero-meta">Nada tocando ainda. Escolha um álbum abaixo ou procure o que você quer ouvir.</p>
          <div className="hero-actions">
            <button type="button" className="btn btn-light" onClick={() => window.dispatchEvent(new Event('lazulify:search'))}>
              <Search size={16} aria-hidden="true" />
              Buscar
            </button>
            <Link to="#/liked" className="btn btn-on-field">
              Músicas curtidas
            </Link>
          </div>
        </div>
      </header>
    );
  }

  return (
    <header className="hero" style={tint ? { ['--tint' as string]: tint } : undefined}>
      <button type="button" className="hero-art" aria-label="Abrir tela imersiva" onClick={() => setImmersive(true)}>
        <Cover src={track.image_lg ?? track.image} color={track.color} eager />
      </button>
      <div className="hero-text">
        <h1 className={`hero-title${track.name.length > 26 ? ' is-long' : ''}`}>{track.name}</h1>
        <p className="hero-meta">
          <ArtistLinks artists={track.artists} />
          {track.album && (
            <>
              {' · '}
              <UriLink uri={track.album.uri} className="quiet-link">
                {track.album.name}
              </UriLink>
            </>
          )}
        </p>
        <p className={`hero-state${isPlaying ? ' is-playing' : ''}`}>
          <Equalizer paused={!isPlaying} />
          {isPlaying ? `Tocando agora${device ? ` em ${device}` : ''}` : 'Pausada'}
        </p>
        <div className="hero-actions">
          <button type="button" className="btn btn-on-field" onClick={() => setPanel('lyrics')}>
            <MicVocal size={16} aria-hidden="true" />
            Ver letra
          </button>
          <button type="button" className="btn btn-on-field" onClick={() => setImmersive(true)}>
            <Maximize2 size={16} aria-hidden="true" />
            Tela imersiva
          </button>
        </div>
      </div>
    </header>
  );
}

export function HomeView({ scroller }: { scroller: RefObject<HTMLElement | null> }) {
  useTitle(undefined);
  const home = useQuery<Home>('/api/home', 120_000);
  usePageReady(!!home.data);
  return (
    <div className="page">
      <Hero />
      {home.loading && (
        <>
          <section className="section">
            <span className="sk sk-heading" aria-hidden="true" />
            <SkeletonCards />
          </section>
          <section className="section">
            <span className="sk sk-heading" aria-hidden="true" />
            <SkeletonRows count={6} />
          </section>
        </>
      )}
      {home.error && <LoadError message={home.error.message} retry={home.reload} />}
      {home.data?.sections.map((section) => (
        <section className="section" key={section.id} aria-labelledby={`home-${section.id}`}>
          <h2 id={`home-${section.id}`} className="section-title">
            {section.title}
          </h2>
          {section.kind === 'cards' ? (
            <Cards items={section.items as Card[]} label={section.title} />
          ) : (
            <TrackTable
              tracks={section.items as Track[]}
              context={section.context}
              scroller={scroller}
              sortable={false}
              label={section.title}
            />
          )}
        </section>
      ))}
    </div>
  );
}
