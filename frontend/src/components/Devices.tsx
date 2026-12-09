import { useEffect, useRef, useState } from 'react';
import {
  Car,
  Check,
  Gamepad2,
  Headphones,
  Laptop,
  MonitorSpeaker,
  RefreshCw,
  Smartphone,
  Speaker,
  Tablet,
  Tv,
  type LucideIcon,
} from 'lucide-react';
import { ApiError, post } from '../lib/api';
import { transfer } from '../lib/actions';
import { command, useStore } from '../lib/store';
import type { Device } from '../lib/types';

const icons: [RegExp, LucideIcon][] = [
  [/phone/i, Smartphone],
  [/tablet/i, Tablet],
  [/tv|cast|stb/i, Tv],
  [/speaker|avr|audio/i, Speaker],
  [/game/i, Gamepad2],
  [/car|auto/i, Car],
  [/head|wear/i, Headphones],
];

export function deviceIcon(device: Device | null): LucideIcon {
  if (!device) return MonitorSpeaker;
  return icons.find(([pattern]) => pattern.test(device.type))?.[1] ?? Laptop;
}

/** Pick where the music plays: any device with Spotify open, or Lazulify's own audio engine. */
export function DevicePicker() {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const devices = useStore((state) => state.player.devices);
  const device = useStore((state) => state.player.device);
  const status = useStore((state) => state.player.status);
  const message = useStore((state) => state.player.message);
  const desktop = useStore((state) => state.session?.desktop.available === true);
  const signedOut = status === 'signed_out';
  const Icon = deviceIcon(device);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      event.stopPropagation();
      setOpen(false);
      box.current?.querySelector<HTMLElement>('.device-button')?.focus();
    };
    window.addEventListener('pointerdown', outside, true);
    window.addEventListener('keydown', escape, true);
    return () => {
      window.removeEventListener('pointerdown', outside, true);
      window.removeEventListener('keydown', escape, true);
    };
  }, [open]);

  useEffect(() => {
    const toggle = () => setOpen((value) => !value);
    window.addEventListener('lazulify:devices', toggle);
    return () => window.removeEventListener('lazulify:devices', toggle);
  }, []);

  const refresh = async () => {
    setBusy(true);
    await command('refresh');
    setBusy(false);
  };

  const openEngine = async () => {
    try {
      await post('/api/desktop/engine_show');
    } catch (error) {
      useStore.getState().toast(error instanceof ApiError ? error.message : 'Não deu para abrir o motor de áudio.', 'error');
    }
  };

  const warn = status === 'no_device' || status === 'offline';
  return (
    <div className="devices" ref={box}>
      <button
        type="button"
        className={`device-button${warn ? ' is-warn' : ''}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        disabled={signedOut}
        title={warn && message ? message : 'Escolher onde tocar (D)'}
        onClick={() => setOpen(!open)}
      >
        <Icon size={17} aria-hidden="true" />
        <span>{device?.name ?? (status === 'connecting' ? 'Conectando' : 'Nenhum aparelho')}</span>
      </button>
      {open && (
        <div className="popover devices-pop" role="dialog" aria-label="Onde tocar">
          <h2 className="pop-title">Onde tocar</h2>
          {devices.length === 0 ? (
            <p className="pop-empty">
              Nenhum aparelho encontrado. Abra o Spotify no celular ou no computador
              {desktop ? ', ou ligue o motor de áudio do Lazulify.' : '.'}
            </p>
          ) : (
            <ul className="device-list" role="radiogroup" aria-label="Aparelhos disponíveis">
              {devices.map((item) => {
                const ItemIcon = deviceIcon(item);
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      role="radio"
                      aria-checked={item.active}
                      className={`device-row${item.active ? ' is-on' : ''}`}
                      onClick={() => {
                        if (!item.active) transfer(item.id);
                        setOpen(false);
                      }}
                    >
                      <ItemIcon size={19} aria-hidden="true" />
                      <span className="device-name">
                        {item.name}
                        <small>{item.active ? 'Tocando aqui' : 'Disponível'}</small>
                      </span>
                      {item.active && <Check size={16} aria-hidden="true" />}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          <div className="pop-actions">
            {desktop && (
              <button type="button" className="btn" onClick={openEngine}>
                Abrir motor de áudio
              </button>
            )}
            <button type="button" className="btn btn-quiet" onClick={refresh} disabled={busy}>
              <RefreshCw size={15} aria-hidden="true" className={busy ? 'spin' : ''} />
              Procurar aparelhos
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
