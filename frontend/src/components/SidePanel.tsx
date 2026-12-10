import { memo } from 'react';
import { ListMusic, X } from 'lucide-react';
import { useQuery } from '../lib/api';
import { queueClear, queueJump, queueRemove, toggle } from '../lib/actions';
import { clock } from '../lib/format';
import { rendered } from '../lib/perf';
import { useStore } from '../lib/store';
import type { LocalLibrary, Track } from '../lib/types';
import { Crash } from './Crash';
import { LyricsView } from './Lyrics';
import { SleepButton } from './SleepButton';
import { ArtistLinks, Cover, Equalizer, IconButton, Notice, UriLink } from './ui';

/** The name of the album, playlist or artist the music is playing from. */
function useContextName(uri: string | null): string | null {
  const [origin, kind, id] = (uri ?? '').split(':');
  const liked = !!uri && uri.endsWith(':collection');
  const path =
    liked || origin !== 'spotify' || !id
      ? null
      : kind === 'playlist'
        ? `/api/playlist/${id}?offset=0`
        : kind === 'album' || kind === 'artist'
          ? `/api/${kind}/${id}`
          : null;
  // The page it came from is almost always in hand already; after a restart it is asked for once.
  const page = useQuery<{ name: string }>(path, 600_000);
  const local = useQuery<LocalLibrary>(origin === 'local' ? '/api/local' : null, 600_000);
  if (liked) return 'Músicas curtidas';
  if (origin === 'local') return local.data?.tracks.find((row) => row.album?.uri === uri)?.album?.name ?? null;
  return page.data?.name ?? null;
}

const QueueRow = memo(function QueueRow({
  track,
  state = 'idle',
  removable,
}: {
  track: Track;
  state?: 'idle' | 'playing' | 'paused';
  removable?: boolean;
}) {
  rendered('QueueRow');
  // The current track pauses and resumes; any other row jumps the queue to itself.
  const uid = track.uid;
  const onPlay = state !== 'idle' ? toggle : uid ? () => queueJump(uid) : undefined;
  return (
    <li className={`q-row${state !== 'idle' ? ' is-playing' : ''}`}>
      <button
        type="button"
        className="q-main"
        onClick={onPlay}
        disabled={!onPlay}
        aria-label={state !== 'idle' ? `${track.name}, tocando agora` : `Tocar ${track.name}`}
      >
        <Cover src={track.image} color={track.color} className="q-cover" size={40} />
        <span className="q-text">
          <span className="q-name">
            {state !== 'idle' && <Equalizer paused={state === 'paused'} />}
            {track.name}
          </span>
          <span className="q-sub">{track.artists.map((artist) => artist.name).join(', ')}</span>
        </span>
      </button>
      {removable && track.uid ? (
        <IconButton
          icon={X}
          size={16}
          className="q-remove"
          label={`Tirar ${track.name} da fila`}
          onClick={() => track.uid && queueRemove(track.uid)}
        />
      ) : (
        <span className="q-time">{clock(track.duration_ms)}</span>
      )}
    </li>
  );
});

function QueueView() {
  const track = useStore((state) => state.player.track);
  const isPlaying = useStore((state) => state.player.is_playing);
  const queue = useStore((state) => state.player.queue);
  const history = useStore((state) => state.player.history);
  const contextUri = useStore((state) => state.player.context_uri);
  const from = useContextName(contextUri);
  rendered('Queue');

  if (!track) {
    return (
      <div className="panel-body">
        <Notice icon={ListMusic} title="A fila está vazia">
          Dê dois cliques em uma música para começar. Com o botão direito você coloca qualquer faixa na fila.
        </Notice>
      </div>
    );
  }

  const manual = queue.filter((item) => item.provider === 'queue');
  const rest = queue.filter((item) => item.provider !== 'queue');
  const before = history.slice(-8).reverse();

  return (
    <div className="panel-body queue">
      <section aria-labelledby="q-now">
        <h3 id="q-now" className="panel-heading">
          Tocando agora
          {from && (
            <>
              {' · de '}
              <UriLink uri={contextUri} className="quiet-link">
                {from}
              </UriLink>
            </>
          )}
        </h3>
        <ul className="q-list">
          <QueueRow track={track} state={isPlaying ? 'playing' : 'paused'} />
        </ul>
      </section>

      {manual.length > 0 && (
        <section aria-labelledby="q-manual">
          <div className="panel-heading-row">
            <h3 id="q-manual" className="panel-heading">
              Na fila
            </h3>
            <button type="button" className="text-button" onClick={queueClear}>
              Limpar
            </button>
          </div>
          <ul className="q-list">
            {manual.map((item, index) => (
              <QueueRow
                key={item.uid ?? `${item.uri}-${index}`}
                track={item}
                removable
              />
            ))}
          </ul>
        </section>
      )}

      {rest.length > 0 && (
        <section aria-labelledby="q-next">
          <h3 id="q-next" className="panel-heading">
            A seguir
          </h3>
          <ul className="q-list">
            {rest.map((item, index) => (
              <QueueRow
                key={item.uid ?? `${item.uri}-${index}`}
                track={item}
              />
            ))}
          </ul>
        </section>
      )}

      {queue.length === 0 && <p className="panel-note">Nada mais na fila. A música para quando esta faixa terminar.</p>}

      {before.length > 0 && (
        <section aria-labelledby="q-before" className="q-history">
          <h3 id="q-before" className="panel-heading">
            Tocadas antes
          </h3>
          <ul className="q-list">
            {before.map((item, index) => (
              <li className="q-row is-past" key={`${item.uid ?? item.uri}-${index}`}>
                <span className="q-main">
                  <Cover src={item.image} color={item.color} className="q-cover" size={40} />
                  <span className="q-text">
                    <span className="q-name">{item.name}</span>
                    <span className="q-sub">
                      <ArtistLinks artists={item.artists} />
                    </span>
                  </span>
                </span>
                <span className="q-time">{clock(item.duration_ms)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

/** The right panel: the queue or the lyrics, one at a time. */
export function SidePanel() {
  const panel = useStore((state) => state.panel);
  const setPanel = useStore((state) => state.setPanel);
  if (!panel) return null;
  return (
    <aside className="panel" aria-label={panel === 'queue' ? 'Fila' : 'Letra'}>
      <header className="panel-head">
        <div className="tabs" role="tablist" aria-label="Painel lateral">
          <button
            type="button"
            role="tab"
            aria-selected={panel === 'queue'}
            className={`tab${panel === 'queue' ? ' is-on' : ''}`}
            onClick={() => setPanel('queue')}
          >
            Fila
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={panel === 'lyrics'}
            className={`tab${panel === 'lyrics' ? ' is-on' : ''}`}
            onClick={() => setPanel('lyrics')}
          >
            Letra
          </button>
        </div>
        <div className="panel-tools">
          <SleepButton />
          <IconButton icon={X} label="Fechar painel" onClick={() => setPanel(null)} />
        </div>
      </header>
      <Crash what="O painel" resetKey={panel}>
        {panel === 'queue' ? <QueueView /> : <LyricsView />}
      </Crash>
    </aside>
  );
}
