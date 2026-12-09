import { useEffect, useRef, useState } from 'react';
import { ChevronDown, Maximize, Minimize } from 'lucide-react';
import { ApiError, post, useQuery } from '../lib/api';
import { safeTint } from '../lib/format';
import { useSettings } from '../lib/settings';
import { useStore } from '../lib/store';
import { LyricsView } from './Lyrics';
import { Seekbar } from './Seekbar';
import { Transport } from './Transport';
import { ArtistLinks, Cover, HeartButton, IconButton, UriLink } from './ui';

/** Full-window now playing: the cover, the lyrics, and nothing else. */
export function Immersive() {
  const open = useStore((state) => state.immersive);
  const setImmersive = useStore((state) => state.setImmersive);
  const track = useStore((state) => state.player.track);
  const desktop = useStore((state) => state.session?.desktop.available === true);
  const showCanvas = useSettings((state) => state.canvas);
  const adaptive = useSettings((state) => state.adaptive);
  const canvas = useQuery<{ url: string | null }>(open && track && showCanvas ? `/api/canvas/${track.id}` : null, 3_600_000);
  const root = useRef<HTMLDivElement>(null);
  const [idle, setIdle] = useState(false);
  const [full, setFull] = useState(false);
  const idleTimer = useRef(0);
  const restore = useRef<HTMLElement | null>(null);
  const nativeFull = useRef(false);

  useEffect(() => {
    if (!open) return;
    restore.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    root.current?.focus({ preventScroll: true });
    const wake = () => {
      setIdle(false);
      window.clearTimeout(idleTimer.current);
      idleTimer.current = window.setTimeout(() => setIdle(true), 3500);
    };
    wake();
    window.addEventListener('pointermove', wake);
    window.addEventListener('keydown', wake);
    const onFull = () => setFull(!!document.fullscreenElement);
    document.addEventListener('fullscreenchange', onFull);
    return () => {
      window.clearTimeout(idleTimer.current);
      window.removeEventListener('pointermove', wake);
      window.removeEventListener('keydown', wake);
      document.removeEventListener('fullscreenchange', onFull);
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
      if (nativeFull.current) {
        nativeFull.current = false;
        setFull(false);
        void post('/api/desktop/fullscreen', { on: false }).catch(() => undefined);
      }
      restore.current?.focus({ preventScroll: true });
    };
  }, [open]);

  useEffect(() => {
    if (open && !track) setImmersive(false);
  }, [open, track, setImmersive]);

  if (!open || !track) return null;

  const toggleFull = async () => {
    try {
      if (desktop) {
        const result = await post<{ fullscreen?: boolean }>('/api/desktop/fullscreen');
        nativeFull.current = result.fullscreen ?? !full;
        setFull(nativeFull.current);
      } else if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else {
        await document.documentElement.requestFullscreen();
      }
    } catch (error) {
      useStore.getState().toast(error instanceof ApiError ? error.message : 'A tela cheia não está disponível aqui.');
    }
  };

  const tint = adaptive ? safeTint(track.color) : undefined;
  const video = canvas.data?.url ?? null;

  return (
    <div
      ref={root}
      className={`stage${idle ? ' is-idle' : ''}${adaptive ? ' is-adaptive' : ''}`}
      role="dialog"
      aria-modal="true"
      aria-label={`Tocando agora: ${track.name}`}
      tabIndex={-1}
      style={tint ? { ['--tint' as string]: tint } : undefined}
    >
      <div className="stage-back" aria-hidden="true">
        {track.image_lg && <img src={track.image_lg} alt="" />}
      </div>

      <div className="stage-top">
        <IconButton icon={ChevronDown} size={22} label="Fechar tela imersiva" shortcut="Esc" onClick={() => setImmersive(false)} />
        <IconButton
          icon={full ? Minimize : Maximize}
          size={19}
          label={full ? 'Sair da tela cheia' : 'Tela cheia'}
          onClick={() => void toggleFull()}
        />
      </div>

      <div className="stage-grid">
        <section className="stage-now" aria-label="Faixa atual">
          <div className={`stage-art${video ? ' has-canvas' : ''}`}>
            {video ? (
              <video src={video} autoPlay loop muted playsInline aria-hidden="true" key={video} />
            ) : (
              <Cover src={track.image_lg ?? track.image} color={track.color} eager />
            )}
          </div>
          <div className="stage-meta">
            <div className="stage-title-row">
              <h2 className="stage-title">{track.name}</h2>
              <HeartButton uri={track.uri} name={track.name} size={22} />
            </div>
            <p className="stage-artists">
              <ArtistLinks artists={track.artists} onNavigate={() => setImmersive(false)} />
              {track.album && (
                <>
                  {' · '}
                  <UriLink uri={track.album.uri} className="quiet-link" onNavigate={() => setImmersive(false)}>
                    {track.album.name}
                  </UriLink>
                </>
              )}
            </p>
          </div>
          <div className="stage-controls">
            <Seekbar className="seek-large" />
            <Transport large />
          </div>
        </section>
        <section className="stage-lyrics" aria-label="Letra">
          <LyricsView stage />
        </section>
      </div>
    </div>
  );
}
