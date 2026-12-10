import { Pause, Play, Repeat, Repeat1, Shuffle, SkipBack, SkipForward } from 'lucide-react';
import { cycleRepeat, next, previous, toggle, toggleShuffle } from '../lib/actions';
import { rendered } from '../lib/perf';
import { useStore } from '../lib/store';
import { IconButton } from './ui';

const repeatLabel = { off: 'Repetir', context: 'Repetindo tudo', track: 'Repetindo a faixa' } as const;

/** Shuffle, previous, play, next, repeat: the same five everywhere they appear. */
export function Transport({ large = false }: { large?: boolean }) {
  const hasTrack = useStore((state) => !!state.player.track);
  const isPlaying = useStore((state) => state.player.is_playing);
  const shuffle = useStore((state) => state.player.shuffle);
  const repeat = useStore((state) => state.player.repeat);
  const allows = useStore((state) => state.player.allows);
  const signedOut = useStore((state) => state.player.status === 'signed_out');
  const off = signedOut || !hasTrack;
  rendered('Transport');
  const size = large ? 22 : 18;
  return (
    <div className={`transport${large ? ' is-large' : ''}`}>
      <IconButton
        icon={Shuffle}
        size={size}
        label={shuffle ? 'Desligar ordem aleatória' : 'Ordem aleatória'}
        shortcut="S"
        pressed={shuffle}
        disabled={off || allows.shuffle === false}
        onClick={toggleShuffle}
      />
      <IconButton
        icon={SkipBack}
        size={size + 2}
        filled
        label="Anterior"
        shortcut="Ctrl+←"
        disabled={off || allows.previous === false}
        onClick={previous}
      />
      <button
        type="button"
        className="play-disc"
        aria-label={isPlaying ? 'Pausar' : 'Tocar'}
        title={isPlaying ? 'Pausar (Espaço)' : 'Tocar (Espaço)'}
        disabled={signedOut}
        onClick={toggle}
      >
        {isPlaying ? (
          <Pause size={large ? 26 : 20} fill="currentColor" aria-hidden="true" />
        ) : (
          <Play size={large ? 26 : 20} fill="currentColor" aria-hidden="true" />
        )}
      </button>
      <IconButton
        icon={SkipForward}
        size={size + 2}
        filled
        label="Próxima"
        shortcut="Ctrl+→"
        disabled={off || allows.next === false}
        onClick={next}
      />
      <IconButton
        icon={repeat === 'track' ? Repeat1 : Repeat}
        size={size}
        label={repeatLabel[repeat]}
        shortcut="R"
        pressed={repeat !== 'off'}
        disabled={off || allows.repeat === false}
        onClick={cycleRepeat}
      />
    </div>
  );
}
