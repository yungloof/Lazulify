import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { Copy, Download, X } from 'lucide-react';
import { post } from '../lib/api';
import { asPng, largest, useCoverView } from '../lib/coverview';
import { useStore } from '../lib/store';
import { IconButton } from './ui';

type Saved = { name: string; folder: string };

/** A cover up close, at the largest size there is, with the two things people want from it. */
export function CoverView() {
  const shown = useCoverView((state) => state.shown);
  return shown ? <View key={shown.src} src={shown.src} name={shown.name} /> : null;
}

function View({ src, name }: { src: string; name: string }) {
  const hide = useCoverView((state) => state.hide);
  const toast = useStore((state) => state.toast);
  // The largest copy first; then the size the page shows; then that one read without asking
  // the server's leave, which always displays but cannot be copied.
  const tries = useMemo(() => {
    const big = largest(src);
    const remote = src.startsWith('http');
    return [...(big === src ? [] : [{ url: big, open: remote }]), { url: src, open: remote }, ...(remote ? [{ url: src, open: false }] : [])];
  }, [src]);
  const [step, setStep] = useState(0);
  const { url, open } = tries[Math.min(step, tries.length - 1)]!;
  const [size, setSize] = useState('');
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const art = useRef<HTMLImageElement>(null);

  useEffect(() => {
    box.current?.querySelector<HTMLButtonElement>('button')?.focus();
  }, []);

  // Tab stays among the three buttons while the cover is open.
  const keys = (event: KeyboardEvent) => {
    if (event.key !== 'Tab') return;
    const stops = [...(box.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') ?? [])];
    const first = stops[0];
    const last = stops[stops.length - 1];
    if (!first || !last) return;
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  const save = async () => {
    setBusy(true);
    try {
      let saved: Saved;
      try {
        saved = await post<Saved>('/api/cover/save', { url, name });
      } catch (error) {
        // The large copy may not exist for this one: the size the page shows always does.
        if (url === src) throw error;
        saved = await post<Saved>('/api/cover/save', { url: src, name });
      }
      toast(`Capa salva em ${saved.folder}: ${saved.name}`);
    } catch (error) {
      toast(error instanceof Error ? error.message : 'Não deu para salvar a capa.', 'error');
    } finally {
      setBusy(false);
    }
  };

  const copy = () => {
    setBusy(true);
    // The clipboard is asked right away, inside the click, and handed the picture when it is ready.
    let written: Promise<void>;
    try {
      written = navigator.clipboard.write([new ClipboardItem({ 'image/png': asPng(art.current) })]);
    } catch (error) {
      written = Promise.reject(error);
    }
    written
      .then(
        () => toast('Capa copiada. Cole onde quiser.'),
        () => toast('Não deu para copiar a imagem. Use Salvar.', 'error'),
      )
      .finally(() => setBusy(false));
  };

  return (
    <div
      ref={box}
      className="coverview"
      role="dialog"
      aria-modal="true"
      aria-label={`Capa de ${name}`}
      onClick={hide}
      onKeyDown={keys}
    >
      <figure className="coverview-fig" onClick={(event) => event.stopPropagation()}>
        <img
          ref={art}
          key={step}
          className="coverview-art"
          src={url}
          alt={`Capa de ${name}`}
          crossOrigin={open ? 'anonymous' : undefined}
          style={{ backgroundImage: `url("${src}")` }}
          draggable={false}
          onLoad={(event) => setSize(`${event.currentTarget.naturalWidth} × ${event.currentTarget.naturalHeight} px`)}
          onError={() => setStep((now) => Math.min(now + 1, tries.length - 1))}
        />
        <figcaption className="coverview-bar">
          <span className="coverview-text">
            <strong>{name}</strong>
            <span>{size || 'Carregando no tamanho maior'}</span>
          </span>
          <button type="button" className="btn" onClick={() => void save()} disabled={busy}>
            <Download size={16} aria-hidden="true" />
            Salvar
          </button>
          <button type="button" className="btn" onClick={copy} disabled={busy}>
            <Copy size={16} aria-hidden="true" />
            Copiar
          </button>
          <IconButton icon={X} label="Fechar" shortcut="Esc" onClick={hide} />
        </figcaption>
      </figure>
    </div>
  );
}
