import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { ArrowDown, ExternalLink, MicVocal, Music2 } from 'lucide-react';
import { useQuery } from '../lib/api';
import { seek } from '../lib/actions';
import { isSpotify } from '../lib/router';
import { currentPosition, useStore } from '../lib/store';
import type { LyricLine, Lyrics, Track } from '../lib/types';
import { Notice } from './ui';

/** A wordless stretch shorter than this is drawn as a pause, not as an interlude. */
const INTERLUDE_FROM = 3000;
/** A song that starts singing later than this opens with an interlude. */
const INTRO_FROM = 5000;

/** Which synced line is being sung right now, or -1 before the first one. */
function useActiveLine(lines: LyricLine[], synced: boolean): number {
  const [index, setIndex] = useState(-1);
  const isPlaying = useStore((state) => state.player.is_playing);
  const stamp = useStore((state) => state.stamp);
  useEffect(() => {
    if (!synced) {
      setIndex(-1);
      return;
    }
    const times = lines.map((line) => line.t ?? 0);
    const find = () => {
      const position = currentPosition() + 150;
      let low = 0;
      let high = times.length - 1;
      let found = -1;
      while (low <= high) {
        const middle = (low + high) >> 1;
        if (times[middle] <= position) {
          found = middle;
          low = middle + 1;
        } else {
          high = middle - 1;
        }
      }
      return found;
    };
    setIndex(find());
    if (!isPlaying) return;
    const timer = window.setInterval(() => setIndex(find()), 90);
    return () => window.clearInterval(timer);
  }, [lines, synced, isPlaying, stamp]);
  return index;
}

/** Three notes for a stretch with no words. While it plays they light up one by one. */
function Interlude({ from, to, active }: { from: number; to: number; active: boolean }) {
  const [lit, setLit] = useState(0);
  const isPlaying = useStore((state) => state.player.is_playing);
  const stamp = useStore((state) => state.stamp);
  useEffect(() => {
    if (!active) {
      setLit(0);
      return;
    }
    const read = () => {
      const done = (currentPosition() - from) / Math.max(1, to - from);
      setLit(Math.max(1, Math.min(3, Math.floor(done * 3) + 1)));
    };
    read();
    if (!isPlaying) return;
    const timer = window.setInterval(read, 200);
    return () => window.clearInterval(timer);
  }, [active, from, to, isPlaying, stamp]);
  return (
    <span className="ly-notes">
      {[1, 2, 3].map((note) => (
        <Music2 key={note} className={note <= lit ? 'is-lit' : undefined} aria-hidden="true" />
      ))}
    </span>
  );
}

/** Where to look by hand when no source we can ask has the words. */
function elsewhere(track: Track) {
  const query = encodeURIComponent(`${track.artists[0]?.name ?? ''} ${track.name.replace(/\s+-\s+.*$/, '')}`.trim());
  return [
    { name: 'Procurar no Genius', href: `https://genius.com/search?q=${query}` },
    { name: 'Procurar no Letras', href: `https://www.letras.mus.br/?q=${query}` },
  ];
}

export function LyricsView({ stage = false }: { stage?: boolean }) {
  const track = useStore((state) => state.player.track);
  const duration = useStore((state) => state.player.duration_ms);
  const { data, error, loading } = useQuery<Lyrics>(track ? `/api/lyrics/${track.id}` : null, 3_600_000);
  const synced = data?.synced === true;

  // A song that opens with a long instrumental gets a line of its own for it.
  const lines = useMemo<LyricLine[]>(() => {
    const rows = data?.lines ?? [];
    const first = rows[0]?.t;
    return data?.synced && first != null && first >= INTRO_FROM ? [{ t: 0, text: '' }, ...rows] : rows;
  }, [data]);

  const active = useActiveLine(lines, synced);
  const box = useRef<HTMLDivElement>(null);
  const [free, setFree] = useState(false);
  const freeTimer = useRef(0);

  const center = (smooth: boolean) => {
    const node = box.current;
    if (!node) return;
    const line = node.querySelector<HTMLElement>('[data-active="true"]');
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches || document.documentElement.dataset.motion === 'reduzido';
    const top = line ? line.offsetTop - node.clientHeight * (stage ? 0.4 : 0.34) : 0;
    node.scrollTo({ top, behavior: smooth && !still ? 'smooth' : 'auto' });
  };

  useLayoutEffect(() => {
    setFree(false);
    box.current?.scrollTo({ top: 0 });
  }, [track?.uri]);

  useEffect(() => {
    if (!free) center(true);
    // Only the line change moves the view; reading ahead by hand pauses it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, data]);

  const wander = () => {
    if (!synced) return;
    setFree(true);
    window.clearTimeout(freeTimer.current);
    freeTimer.current = window.setTimeout(() => setFree(false), 6000);
  };
  useEffect(() => () => window.clearTimeout(freeTimer.current), []);

  if (!track) {
    return (
      <div className={`lyrics${stage ? ' lyrics-stage' : ''}`}>
        <Notice icon={MicVocal} title="A letra aparece aqui">
          Toque uma música e acompanhe a letra no tempo certo.
        </Notice>
      </div>
    );
  }
  if (loading) {
    return (
      <div className={`lyrics${stage ? ' lyrics-stage' : ''}`} aria-busy="true">
        <div className="ly-skeleton" aria-hidden="true">
          {[72, 54, 80, 46, 66, 58, 74, 40].map((width, index) => (
            <span className="sk sk-lyric" style={{ width: `${width}%` }} key={index} />
          ))}
        </div>
      </div>
    );
  }
  if (!data || error) {
    const missing = error?.code === 'no_lyrics';
    return (
      <div className={`lyrics${stage ? ' lyrics-stage' : ''}`}>
        <Notice
          icon={MicVocal}
          title={missing ? 'Sem letra para esta faixa' : 'Não deu para buscar a letra'}
          action={
            missing &&
            elsewhere(track).map((site) => (
              <a key={site.href} className="btn" href={site.href} target="_blank" rel="noreferrer noopener">
                {site.name}
                <ExternalLink size={14} aria-hidden="true" />
              </a>
            ))
          }
        >
          {missing
            ? `Nem ${isSpotify(track.uri) ? 'o Spotify' : 'o arquivo'} nem as fontes de letra ligadas nas configurações têm esta música. Faixas instrumentais ficam assim mesmo. Os botões abrem a busca no navegador.`
            : (error?.message ?? 'Tente de novo em instantes.')}
        </Notice>
      </div>
    );
  }

  return (
    <div className={`lyrics${stage ? ' lyrics-stage' : ''}${synced ? ' is-synced' : ''}`}>
      <div
        className="ly-scroll"
        ref={box}
        onWheel={wander}
        onTouchMove={wander}
        onKeyDown={(event) => ['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown'].includes(event.key) && wander()}
        tabIndex={0}
        aria-label={`Letra de ${track.name}`}
      >
        {!synced && <p className="ly-note">Letra sem marcação de tempo</p>}
        {lines.map((line, index) => {
          if (!synced || line.t == null) {
            return line.text ? (
              <p className="ly-line" key={index}>
                {line.text}
              </p>
            ) : (
              <div className="ly-gap" key={index} aria-hidden="true" />
            );
          }
          const distance = active < 0 ? 2 : Math.min(6, Math.abs(index - active));
          const className = `ly-line${index === active ? ' is-active' : ''}${active >= 0 && index < active ? ' is-past' : ''}`;
          const style = { ['--d' as string]: free ? 0 : distance };
          const from = line.t;
          const until = lines[index + 1]?.t ?? (duration || track.duration_ms);
          // A short breath between two lines stays out of the way; only a real break is shown.
          if (!line.text && until - from < INTERLUDE_FROM) {
            return <div className="ly-gap" key={index} data-active={index === active} aria-hidden="true" />;
          }
          return (
            <button
              type="button"
              className={`${className}${line.text ? '' : ' is-interlude'}`}
              key={index}
              style={style}
              data-active={index === active}
              aria-current={index === active ? 'true' : undefined}
              aria-label={line.text ? undefined : 'Trecho instrumental'}
              onClick={() => {
                setFree(false);
                seek(from);
              }}
            >
              {line.text || <Interlude from={from} to={until} active={index === active} />}
            </button>
          );
        })}
        <p className="ly-credit">Letra por {data.provider}</p>
      </div>
      {free && (
        <button
          type="button"
          className="btn ly-resume"
          onClick={() => {
            setFree(false);
            center(true);
          }}
        >
          <ArrowDown size={15} aria-hidden="true" />
          Voltar à linha atual
        </button>
      )}
    </div>
  );
}
