import { useCallback, useEffect, useRef, type KeyboardEvent, type PointerEvent } from 'react';
import { seek } from '../lib/actions';
import { clock } from '../lib/format';
import { rendered } from '../lib/perf';
import { currentPosition, useStore } from '../lib/store';

/** The gold vein: playback position, drawn straight to the DOM so nothing re-renders per frame. */
export function Seekbar({ className = '' }: { className?: string }) {
  const trackUri = useStore((state) => state.player.track?.uri);
  const duration = useStore((state) => state.player.duration_ms || state.player.track?.duration_ms || 0);
  const isPlaying = useStore((state) => state.player.is_playing);
  const canSeek = useStore((state) => !!state.player.track && state.player.allows.seek !== false);

  rendered('Seekbar');
  const bar = useRef<HTMLDivElement>(null);
  const elapsed = useRef<HTMLSpanElement>(null);
  const tip = useRef<HTMLSpanElement>(null);
  const drag = useRef<number | null>(null);
  const last = useRef({ px: -1, text: '' });

  const paint = useCallback(() => {
    const node = bar.current;
    if (!node) return;
    const position = drag.current ?? currentPosition();
    const ratio = duration > 0 ? Math.min(1, position / duration) : 0;
    const px = Math.round(ratio * node.clientWidth * 2);
    if (px !== last.current.px) {
      last.current.px = px;
      node.style.setProperty('--p', ratio.toFixed(5));
    }
    const text = clock(position);
    if (text !== last.current.text) {
      last.current.text = text;
      if (elapsed.current) elapsed.current.textContent = text;
      node.setAttribute('aria-valuenow', String(Math.round(position / 1000)));
      node.setAttribute('aria-valuetext', `${text} de ${clock(duration)}`);
    }
  }, [duration]);

  useEffect(() => {
    last.current = { px: -1, text: '' };
    paint();
    // A seek, or a report from the server, moves the position without this component rendering.
    const stop = useStore.subscribe((state, before) => {
      if (state.stamp !== before.stamp) paint();
    });
    if (!isPlaying) return stop;
    let frame = requestAnimationFrame(function loop() {
      paint();
      frame = requestAnimationFrame(loop);
    });
    return () => {
      stop();
      cancelAnimationFrame(frame);
    };
  }, [isPlaying, trackUri, paint]);

  const at = (event: PointerEvent<HTMLDivElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    return Math.max(0, Math.min(1, (event.clientX - box.left) / box.width)) * duration;
  };

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (!canSeek || event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = at(event);
    event.currentTarget.classList.add('is-dragging');
    paint();
  };
  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const position = at(event);
    if (tip.current) {
      tip.current.textContent = clock(position);
      event.currentTarget.style.setProperty('--h', duration > 0 ? (position / duration).toFixed(4) : '0');
    }
    if (drag.current === null) return;
    drag.current = position;
    paint();
  };
  const release = (event: PointerEvent<HTMLDivElement>, commit: boolean) => {
    if (drag.current === null) return;
    const target = drag.current;
    drag.current = null;
    event.currentTarget.classList.remove('is-dragging');
    if (commit) seek(target);
    paint();
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (!canSeek) return;
    const step = event.shiftKey ? 15000 : 5000;
    let target: number | null = null;
    if (event.key === 'ArrowRight' || event.key === 'ArrowUp') target = currentPosition() + step;
    else if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') target = currentPosition() - step;
    else if (event.key === 'Home') target = 0;
    else if (event.key === 'End') target = duration - 1000;
    if (target === null) return;
    event.preventDefault();
    event.stopPropagation();
    seek(target);
  };

  return (
    <div className={`seek ${className}`}>
      <span className="seek-time" ref={elapsed}>
        0:00
      </span>
      <div
        ref={bar}
        className={`vein${canSeek ? '' : ' is-locked'}`}
        role="slider"
        tabIndex={canSeek ? 0 : -1}
        aria-label="Posição na faixa"
        aria-valuemin={0}
        aria-valuemax={Math.round(duration / 1000)}
        aria-valuenow={0}
        aria-disabled={!canSeek}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={(event) => release(event, true)}
        onPointerCancel={(event) => release(event, false)}
        onKeyDown={onKeyDown}
      >
        <span className="vein-track">
          <span className="vein-fill" />
        </span>
        <span className="vein-head" />
        <span className="vein-tip" ref={tip} aria-hidden="true" />
      </div>
      <span className="seek-time seek-total">{clock(duration)}</span>
    </div>
  );
}
