import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react';
import { Check, type LucideIcon } from 'lucide-react';
import { create } from 'zustand';
import { prefetch } from '../lib/api';

export type MenuItem =
  | {
      label: string;
      icon?: LucideIcon;
      run: () => void;
      disabled?: boolean;
      checked?: boolean;
      hint?: string;
      /** The API path of the page this entry opens, warmed while the pointer is on it. */
      warm?: string | null;
    }
  | null;

type Anchor = { x: number; y: number; width?: number; height?: number };
type Open = { anchor: Anchor; items: MenuItem[]; label: string; from: HTMLElement | null; keyboard: boolean };

const useMenu = create<{ open: Open | null }>(() => ({ open: null }));

/** Open a menu at the pointer (context menu) or under the element that asked for it. */
export function openMenu(
  event: { clientX: number; clientY: number; currentTarget: EventTarget | null; detail?: number; type: string },
  items: MenuItem[],
  label = 'Opções',
) {
  const from = event.currentTarget instanceof HTMLElement ? event.currentTarget : null;
  const pointer = event.type === 'contextmenu' && (event.clientX !== 0 || event.clientY !== 0);
  let anchor: Anchor = { x: event.clientX, y: event.clientY };
  if (!pointer && from) {
    const box = from.getBoundingClientRect();
    anchor = { x: box.left, y: box.top, width: box.width, height: box.height };
  }
  useMenu.setState({ open: { anchor, items, label, from, keyboard: event.detail === 0 } });
}

export const closeMenu = () => useMenu.setState({ open: null });

export function MenuHost() {
  const open = useMenu((state) => state.open);
  const ref = useRef<HTMLDivElement>(null);
  const [place, setPlace] = useState<{ left: number; top: number } | null>(null);

  useLayoutEffect(() => {
    if (!open || !ref.current) {
      setPlace(null);
      return;
    }
    const box = ref.current.getBoundingClientRect();
    const { anchor } = open;
    const below = anchor.y + (anchor.height ?? 0) + (anchor.height ? 6 : 0);
    let left = anchor.width ? anchor.x + anchor.width - box.width : anchor.x;
    let top = below;
    if (top + box.height > window.innerHeight - 8) top = Math.max(8, anchor.y - box.height - (anchor.height ? 6 : 0));
    left = Math.max(8, Math.min(left, window.innerWidth - box.width - 8));
    setPlace({ left, top });
    const first = ref.current.querySelector<HTMLElement>('[role^="menuitem"]:not(:disabled)');
    (open.keyboard ? first : ref.current)?.focus({ preventScroll: true });
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const close = () => closeMenu();
    const outside = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) close();
    };
    window.addEventListener('pointerdown', outside, true);
    window.addEventListener('resize', close);
    window.addEventListener('blur', close);
    window.addEventListener('wheel', close, { passive: true });
    return () => {
      window.removeEventListener('pointerdown', outside, true);
      window.removeEventListener('resize', close);
      window.removeEventListener('blur', close);
      window.removeEventListener('wheel', close);
    };
  }, [open]);

  if (!open) return null;

  const finish = (restore: boolean) => {
    const from = open.from;
    closeMenu();
    if (restore) from?.focus({ preventScroll: true });
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const items = Array.from(ref.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]:not(:disabled)') ?? []);
    const at = items.indexOf(document.activeElement as HTMLElement);
    if (event.key === 'Escape' || event.key === 'Tab') {
      event.preventDefault();
      event.stopPropagation();
      finish(true);
    } else if (event.key === 'ArrowDown') {
      event.preventDefault();
      items[(at + 1) % items.length]?.focus();
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      items[(at - 1 + items.length) % items.length]?.focus();
    } else if (event.key === 'Home') {
      event.preventDefault();
      items[0]?.focus();
    } else if (event.key === 'End') {
      event.preventDefault();
      items[items.length - 1]?.focus();
    }
  };

  return (
    <div
      ref={ref}
      className="menu"
      role="menu"
      aria-label={open.label}
      tabIndex={-1}
      style={{ left: place?.left ?? 0, top: place?.top ?? 0, visibility: place ? 'visible' : 'hidden' }}
      onKeyDown={onKeyDown}
      onContextMenu={(event) => event.preventDefault()}
    >
      {open.items.map((item, index) =>
        item === null ? (
          <div className="menu-sep" role="separator" key={index} />
        ) : (
          <button
            key={index}
            type="button"
            role={item.checked === undefined ? 'menuitem' : 'menuitemradio'}
            aria-checked={item.checked}
            className="menu-item"
            disabled={item.disabled}
            onPointerEnter={item.warm ? () => prefetch(item.warm as string) : undefined}
            onFocus={item.warm ? () => prefetch(item.warm as string) : undefined}
            onClick={() => {
              finish(true);
              item.run();
            }}
          >
            {item.icon ? <item.icon size={16} aria-hidden="true" /> : <span className="menu-gap" />}
            <span className="menu-label">{item.label}</span>
            {item.hint && <span className="menu-hint">{item.hint}</span>}
            {item.checked && <Check size={15} aria-hidden="true" />}
          </button>
        ),
      )}
    </div>
  );
}
