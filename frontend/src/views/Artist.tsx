import { useEffect, useState, type RefObject } from 'react';
import { BadgeCheck, ChevronDown } from 'lucide-react';
import { useQuery } from '../lib/api';
import { count, short } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import type { Artist, Card } from '../lib/types';
import { Cards } from '../components/Cards';
import { MoreButton, PageHead, PlayContext, SaveButton, ShuffleContext } from '../components/PageHead';
import { TrackTable } from '../components/TrackTable';
import { Chips, LoadError, SkeletonCards, SkeletonHeader, SkeletonRows } from '../components/ui';

type Shelf = 'popular' | 'albums' | 'singles' | 'compilations';

const shelfNames: Record<Shelf, string> = {
  popular: 'Em alta',
  albums: 'Álbuns',
  singles: 'Singles e EPs',
  compilations: 'Coletâneas',
};

export function ArtistView({ id, scroller }: { id: string; scroller: RefObject<HTMLElement | null> }) {
  const artist = useQuery<Artist>(`/api/artist/${id}`, 600_000);
  const related = useQuery<Card[]>(artist.data ? `/api/artist/${id}/related` : null, 3_600_000);
  const data = artist.data;
  const [shelf, setShelf] = useState<Shelf>('popular');
  const [allTop, setAllTop] = useState(false);
  const [fullBio, setFullBio] = useState(false);
  useTitle(data?.name);
  usePageReady(!!data);

  useEffect(() => {
    setShelf('popular');
    setAllTop(false);
    setFullBio(false);
  }, [id]);

  if (!data) {
    return (
      <div className="page">
        {artist.error ? (
          <LoadError message={artist.error.message} retry={artist.reload} />
        ) : (
          <>
            <SkeletonHeader />
            <SkeletonRows count={5} />
          </>
        )}
      </div>
    );
  }

  const shelves = (Object.keys(shelfNames) as Shelf[]).filter((key) => data[key].length > 0);
  const current = shelves.includes(shelf) ? shelf : shelves[0];
  const top = allTop ? data.top_tracks : data.top_tracks.slice(0, 5);
  const cities = data.cities.filter((city) => city.city).slice(0, 5);
  const peak = Math.max(1, ...cities.map((city) => city.listeners ?? 0));
  const bio = data.bio.trim();
  const longBio = bio.length > 420;

  return (
    <div className="page">
      <PageHead
        kind="artist"
        title={data.name}
        image={data.image_lg ?? data.image}
        color={data.color}
        banner={data.header}
        meta={
          <>
            {data.verified && (
              <span className="verified">
                <BadgeCheck size={16} aria-hidden="true" /> Artista verificado
              </span>
            )}
            {data.monthly_listeners != null && (
              <span title={`${count(data.monthly_listeners)} ouvintes mensais`}>
                {data.verified ? ' · ' : ''}
                {short(data.monthly_listeners)} ouvintes mensais
              </span>
            )}
            {data.followers != null && ` · ${short(data.followers)} seguidores`}
            {data.world_rank ? ` · nº ${data.world_rank} no mundo` : ''}
          </>
        }
      >
        <PlayContext uri={data.uri} name={data.name} disabled={data.top_tracks.length === 0} />
        <ShuffleContext uri={data.uri} name={data.name} disabled={data.top_tracks.length < 2} />
        <SaveButton uri={data.uri} initial={data.saved} follow />
        <MoreButton
          uri={data.uri}
          name={data.name}
          pin={{ uri: data.uri, name: data.name, type: 'artist', image: data.image, subtitle: 'Artista' }}
        />
      </PageHead>

      {data.top_tracks.length > 0 && (
        <section className="section" aria-labelledby="artist-top">
          <h2 id="artist-top" className="section-title">
            Mais tocadas
          </h2>
          <TrackTable
            tracks={top}
            context={data.uri}
            scroller={scroller}
            header={false}
            sortable={false}
            mainArtist={data.uri}
            label={`Mais tocadas de ${data.name}`}
          />
          {data.top_tracks.length > 5 && (
            <button type="button" className="show-all" onClick={() => setAllTop(!allTop)} aria-expanded={allTop}>
              {allTop ? 'Mostrar menos' : `Mostrar as ${data.top_tracks.length} mais tocadas`}
              <ChevronDown size={16} aria-hidden="true" />
            </button>
          )}
        </section>
      )}

      {current && (
        <section className="section" aria-labelledby="artist-disco">
          <div className="section-bar">
            <h2 id="artist-disco" className="section-title">
              Discografia
            </h2>
            {shelves.length > 1 && (
              <Chips
                options={shelves.map((key) => ({ id: key, name: shelfNames[key] }))}
                value={current}
                onChange={setShelf}
                label="Tipo de lançamento"
              />
            )}
          </div>
          <Cards items={data[current]} label={`${shelfNames[current]} de ${data.name}`} />
        </section>
      )}

      {(bio || cities.length > 0) && (
        <section className="section about" aria-labelledby="artist-about">
          <h2 id="artist-about" className="section-title">
            Sobre
          </h2>
          <div className="about-grid">
            {bio && (
              <div className="about-bio">
                <p className="prose">{longBio && !fullBio ? `${bio.slice(0, 420).trimEnd()}…` : bio}</p>
                {longBio && (
                  <button type="button" className="text-button" onClick={() => setFullBio(!fullBio)} aria-expanded={fullBio}>
                    {fullBio ? 'Ler menos' : 'Ler tudo'}
                  </button>
                )}
              </div>
            )}
            {cities.length > 0 && (
              <div className="about-cities">
                <h3 className="about-heading">Onde mais ouvem</h3>
                <ol className="cities">
                  {cities.map((city) => (
                    <li key={`${city.city}-${city.country}`}>
                      <span className="city-name">
                        {city.city}
                        <small>{city.country}</small>
                      </span>
                      <span className="city-count">{count(city.listeners)}</span>
                      <i className="pbar" style={{ ['--p' as string]: (city.listeners ?? 0) / peak }} />
                    </li>
                  ))}
                </ol>
              </div>
            )}
          </div>
        </section>
      )}

      {(related.loading || (related.data?.length ?? 0) > 0) && (
        <section className="section" aria-labelledby="artist-related">
          <h2 id="artist-related" className="section-title">
            Quem ouve também curte
          </h2>
          {related.data ? <Cards items={related.data} label="Artistas parecidos" /> : <SkeletonCards />}
        </section>
      )}
    </div>
  );
}
