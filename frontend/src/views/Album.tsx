import type { RefObject } from 'react';
import { useQuery } from '../lib/api';
import { fullDate, kindLabel, plural, span } from '../lib/format';
import { useTitle } from '../lib/hooks';
import { usePageReady } from '../lib/perf';
import type { Album } from '../lib/types';
import { Cards } from '../components/Cards';
import { MoreButton, PageHead, PlayContext, SaveButton, ShuffleContext } from '../components/PageHead';
import { TrackTable } from '../components/TrackTable';
import { ArtistLinks, LoadError, SkeletonHeader, SkeletonRows } from '../components/ui';

export function AlbumView({ id, scroller }: { id: string; scroller: RefObject<HTMLElement | null> }) {
  const album = useQuery<Album>(`/api/album/${id}`, 600_000);
  const data = album.data;
  useTitle(data?.name);
  usePageReady(!!data);

  if (!data) {
    return (
      <div className="page">
        {album.error ? (
          <LoadError message={album.error.message} retry={album.reload} />
        ) : (
          <>
            <SkeletonHeader />
            <SkeletonRows count={10} cover={false} />
          </>
        )}
      </div>
    );
  }

  const artists = data.artists ?? [];
  const discs = new Set(data.tracks.map((track) => track.disc ?? 1));
  return (
    <div className="page">
      <PageHead
        kind="album"
        title={data.name}
        image={data.image_lg ?? data.image}
        artName={artists.length ? `${artists.map((artist) => artist.name).join(', ')} - ${data.name}` : data.name}
        color={data.color}
        meta={
          <>
            {kindLabel[data.kind ?? 'album'] ?? 'Álbum'}
            {artists.length > 0 && (
              <>
                {' · '}
                <ArtistLinks artists={artists} />
              </>
            )}
            {data.year ? ` · ${data.year}` : ''}
            {` · ${plural(data.total, 'faixa', 'faixas')}, ${span(data.duration_ms)}`}
          </>
        }
      >
        <PlayContext uri={data.uri} name={data.name} disabled={data.tracks.length === 0} />
        <ShuffleContext uri={data.uri} name={data.name} disabled={data.tracks.length < 2} />
        <SaveButton uri={data.uri} initial={data.saved} />
        <MoreButton
          uri={data.uri}
          name={data.name}
          pin={{
            uri: data.uri,
            name: data.name,
            type: 'album',
            image: data.image,
            subtitle: ['Álbum', artists[0]?.name].filter(Boolean).join(' · '),
          }}
        />
      </PageHead>

      {[...discs].sort().map((disc) => {
        const tracks = discs.size > 1 ? data.tracks.filter((track) => (track.disc ?? 1) === disc) : data.tracks;
        return (
          <section key={disc} className={discs.size > 1 ? 'section' : undefined} aria-label={discs.size > 1 ? `Disco ${disc}` : undefined}>
            {discs.size > 1 && <h2 className="section-title section-title-small">Disco {disc}</h2>}
            <TrackTable
              tracks={tracks}
              context={data.uri}
              variant="album"
              scroller={scroller}
              mainArtist={artists.length === 1 ? artists[0].uri : null}
              label={`Faixas de ${data.name}`}
            />
          </section>
        );
      })}

      <footer className="fineprint">
        {data.date && <p>{fullDate(data.date)}</p>}
        {data.label && <p>{data.label}</p>}
        {data.copyright.map((line) => (
          <p key={line}>{line}</p>
        ))}
      </footer>

      {data.more.length > 0 && (
        <section className="section" aria-labelledby="album-more">
          <h2 id="album-more" className="section-title">
            Mais de {artists[0]?.name ?? 'este artista'}
          </h2>
          <Cards items={data.more} row label="Outros álbuns do artista" />
        </section>
      )}
    </div>
  );
}
