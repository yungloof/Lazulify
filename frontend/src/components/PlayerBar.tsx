import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { ListMusic, Maximize2, MicVocal, Volume1, Volume2, VolumeX } from 'lucide-react';
import { setVolume, toggleMute } from '../lib/actions';
import { rendered } from '../lib/perf';
import { navigate } from '../lib/router';
import { useStore } from '../lib/store';
import { DevicePicker } from './Devices';
import { Seekbar } from './Seekbar';
import { Transport } from './Transport';
import { ArtistLinks, Cover, HeartButton, IconButton, UriLink } from './ui';

function Volume() {
  const remote = useStore((state) => state.player.device?.volume ?? null);
  const hasDevice = useStore((state) => !!state.player.device);
  const [local, setLocal] = useState<number | null>(null);
  const settle = useRef(0);
  rendered('Volume');
  const value = local ?? remote ?? 0;
  const Icon = value === 0 ? VolumeX : value < 50 ? Volume1 : Volume2;

  const change = (next: number) => {
    const clamped = Math.max(0, Math.min(100, Math.round(next)));
    setLocal(clamped);
    setVolume(clamped);
    window.clearTimeout(settle.current);
    settle.current = window.setTimeout(() => setLocal(null), 1400);
  };
  useEffect(() => () => window.clearTimeout(settle.current), []);

  const fromPointer = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    change(((event.clientX - box.left) / box.width) * 100);
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const step = event.shiftKey ? 10 : 5;
    if (event.key === 'ArrowRight' || event.key === 'ArrowUp') change(value + step);
    else if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') change(value - step);
    else if (event.key === 'Home') change(0);
    else if (event.key === 'End') change(100);
    else return;
    event.preventDefault();
    event.stopPropagation();
  };

  return (
    <div className="volume" onWheel={(event) => hasDevice && change(value + (event.deltaY < 0 ? 4 : -4))}>
      <IconButton
        icon={Icon}
        label={value === 0 ? 'Ligar o som' : 'Silenciar'}
        shortcut="M"
        disabled={!hasDevice || remote === null}
        onClick={toggleMute}
      />
      <div
        className={`slider${hasDevice && remote !== null ? '' : ' is-locked'}`}
        role="slider"
        tabIndex={hasDevice ? 0 : -1}
        aria-label="Volume"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={value}
        aria-valuetext={`${value}%`}
        aria-disabled={!hasDevice}
        style={{ ['--p' as string]: value / 100 }}
        onPointerDown={(event) => {
          if (!hasDevice || event.button !== 0) return;
          event.currentTarget.setPointerCapture(event.pointerId);
          fromPointer(event);
        }}
        onPointerMove={(event) => event.currentTarget.hasPointerCapture(event.pointerId) && fromPointer(event)}
        onKeyDown={onKeyDown}
      >
        <span className="slider-track">
          <span className="slider-fill" />
        </span>
        <span className="slider-head" />
      </div>
    </div>
  );
}

export function PlayerBar() {
  const track = useStore((state) => state.player.track);
  const status = useStore((state) => state.player.status);
  const message = useStore((state) => state.player.message);
  const panel = useStore((state) => state.panel);
  const togglePanel = useStore((state) => state.togglePanel);
  const setImmersive = useStore((state) => state.setImmersive);
  const signedOut = status === 'signed_out';
  rendered('PlayerBar');

  return (
    <footer className="bar" aria-label="Player">
      <div className="bar-now">
        {track ? (
          <>
            <button
              type="button"
              className="bar-cover"
              aria-label="Abrir tela imersiva"
              title="Tela imersiva (F)"
              onClick={() => setImmersive(true)}
            >
              <Cover src={track.image} color={track.color} eager size={60} />
            </button>
            <div className="bar-meta">
              <UriLink uri={track.album?.uri} className="bar-title quiet-link">
                {track.name}
              </UriLink>
              <span className="bar-artists">
                <ArtistLinks artists={track.artists} />
              </span>
            </div>
            <HeartButton uri={track.uri} name={track.name} />
          </>
        ) : signedOut ? (
          <div className="bar-idle">
            <p>Entre com sua conta para tocar</p>
            <button type="button" className="btn btn-primary" onClick={() => navigate('#/settings')}>
              Entrar com Spotify
            </button>
          </div>
        ) : (
          <div className="bar-idle">
            <p>{status === 'connecting' ? 'Conectando ao Spotify' : 'Nada tocando'}</p>
            <small>{message || 'Escolha uma música, ou aperte Ctrl+K para buscar.'}</small>
          </div>
        )}
      </div>

      <div className="bar-center">
        <Transport />
        <Seekbar />
      </div>

      <div className="bar-tools">
        <IconButton
          icon={MicVocal}
          label="Letra"
          shortcut="L"
          pressed={panel === 'lyrics'}
          onClick={() => togglePanel('lyrics')}
        />
        <IconButton
          icon={ListMusic}
          label="Fila"
          shortcut="Q"
          pressed={panel === 'queue'}
          onClick={() => togglePanel('queue')}
        />
        <DevicePicker />
        <Volume />
        <IconButton
          icon={Maximize2}
          label="Tela imersiva"
          shortcut="F"
          disabled={!track}
          onClick={() => setImmersive(true)}
        />
      </div>
    </footer>
  );
}
