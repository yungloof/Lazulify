import { memo, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode } from 'react';
import { CircleAlert, Heart, Music2, UserRound, type LucideIcon } from 'lucide-react';
import { prefetch } from '../lib/api';
import { toggleLiked } from '../lib/actions';
import { fit } from '../lib/images';
import { isSpotify, navigate, pageQuery, uriPath, uriQuery } from '../lib/router';
import { useStore } from '../lib/store';
import type { ArtistRef } from '../lib/types';

type LinkProps = {
  to: string;
  warm?: string | null;
  className?: string;
  title?: string;
  children: ReactNode;
  tabIndex?: number;
  'aria-label'?: string;
  onNavigate?: () => void;
};

/**
 * An in-app link: real anchor, instant navigation, and a warm-up of the page it opens as
 * soon as the pointer rests on it, the keyboard reaches it, or the button goes down.
 */
export function Link({ to, warm, children, onNavigate, ...rest }: LinkProps) {
  const timer = useRef(0);
  const query = warm === undefined ? pageQuery(to) : warm;
  const now = query
    ? () => {
        window.clearTimeout(timer.current);
        prefetch(query);
      }
    : undefined;
  const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
    event.stopPropagation();
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return;
    }
    event.preventDefault();
    onNavigate?.();
    navigate(to);
  };
  return (
    <a
      href={to}
      onClick={onClick}
      onDoubleClick={(event) => event.stopPropagation()}
      onPointerEnter={query ? () => (timer.current = window.setTimeout(() => prefetch(query), 70)) : undefined}
      onPointerLeave={query ? () => window.clearTimeout(timer.current) : undefined}
      onPointerDown={now}
      onFocus={now}
      {...rest}
    >
      {children}
    </a>
  );
}

export function UriLink({
  uri,
  children,
  className,
  onNavigate,
}: {
  uri: string | null | undefined;
  children: ReactNode;
  className?: string;
  onNavigate?: () => void;
}) {
  const to = uriPath(uri);
  if (!to) return <span className={className}>{children}</span>;
  return (
    <Link to={to} warm={uriQuery(uri)} className={className} onNavigate={onNavigate}>
      {children}
    </Link>
  );
}

export function ArtistLinks({ artists, onNavigate }: { artists: ArtistRef[]; onNavigate?: () => void }) {
  return (
    <>
      {artists.map((artist, index) => (
        <span key={artist.uri ?? index}>
          {index > 0 && ', '}
          <UriLink uri={artist.uri} className="quiet-link" onNavigate={onNavigate}>
            {artist.name}
          </UriLink>
        </span>
      ))}
    </>
  );
}

type CoverProps = {
  src: string | null | undefined;
  color?: string | null;
  kind?: string;
  className?: string;
  eager?: boolean;
  style?: CSSProperties;
  /** How wide it is drawn, in CSS pixels; the picture is asked for at the size that fits. */
  size?: number;
};

export const Cover = memo(function Cover({ src, color, kind = 'album', className = '', eager, style, size }: CoverProps) {
  // If the fitted size is missing for this picture, the address as given is used.
  const [plain, setPlain] = useState<string | null>(null);
  const fitted = src && size && plain !== src ? fit(src, size) : src;
  const Fallback = kind === 'collection' ? Heart : kind === 'artist' ? UserRound : Music2;
  return (
    <span
      className={`cover${kind === 'artist' ? ' cover-round' : ''}${kind === 'collection' && !src ? ' cover-liked' : ''} ${className}`}
      style={{ ...(color && src ? { ['--c' as string]: color } : null), ...style }}
    >
      {src ? (
        <img
          src={fitted ?? undefined}
          alt=""
          loading={eager ? 'eager' : 'lazy'}
          decoding="async"
          draggable={false}
          onError={fitted !== src ? () => setPlain(src) : undefined}
        />
      ) : (
        <Fallback aria-hidden="true" fill={kind === 'collection' ? 'currentColor' : 'none'} />
      )}
    </span>
  );
});

type IconButtonProps = {
  icon: LucideIcon;
  label: string;
  onClick?: (event: MouseEvent<HTMLButtonElement>) => void;
  pressed?: boolean;
  disabled?: boolean;
  className?: string;
  shortcut?: string;
  size?: number;
  filled?: boolean;
  expanded?: boolean;
};

export function IconButton({
  icon: Icon,
  label,
  onClick,
  pressed,
  disabled,
  className = '',
  shortcut,
  size = 18,
  filled,
  expanded,
}: IconButtonProps) {
  return (
    <button
      type="button"
      className={`ib ${pressed ? 'is-on' : ''} ${className}`}
      aria-label={label}
      aria-pressed={pressed}
      aria-expanded={expanded}
      title={shortcut ? `${label} (${shortcut})` : label}
      disabled={disabled}
      onClick={onClick}
      onDoubleClick={(event) => event.stopPropagation()}
    >
      <Icon size={size} aria-hidden="true" fill={filled ? 'currentColor' : 'none'} />
    </button>
  );
}

export function HeartButton({ uri, name, className = '', size = 17 }: { uri: string; name: string; className?: string; size?: number }) {
  const liked = useStore((state) => state.liked[uri] === true);
  if (!isSpotify(uri)) return null;
  return (
    <IconButton
      icon={Heart}
      size={size}
      filled={liked}
      pressed={liked}
      className={`heart ${className}`}
      label={liked ? `Remover “${name}” das curtidas` : `Curtir “${name}”`}
      onClick={(event) => {
        event.stopPropagation();
        void toggleLiked(uri);
      }}
    />
  );
}

/** Three bars that move while music plays and rest when it is paused. */
export function Equalizer({ paused }: { paused?: boolean }) {
  return (
    <span className={`eq${paused ? ' is-paused' : ''}`} aria-hidden="true">
      <i />
      <i />
      <i />
    </span>
  );
}

export function Explicit() {
  return (
    <abbr className="explicit" title="Conteúdo explícito">
      E
    </abbr>
  );
}

export function Notice({
  icon: Icon = CircleAlert,
  title,
  children,
  action,
}: {
  icon?: LucideIcon;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="notice">
      <Icon size={22} aria-hidden="true" />
      <div>
        <p className="notice-title">{title}</p>
        {children && <p className="notice-text">{children}</p>}
        {action && <div className="notice-action">{action}</div>}
      </div>
    </div>
  );
}

export function LoadError({ message, retry }: { message: string; retry: () => void }) {
  return (
    <Notice
      title="Não deu para carregar"
      action={
        <button type="button" className="btn" onClick={retry}>
          Tentar de novo
        </button>
      }
    >
      {message}
    </Notice>
  );
}

export function Chips<T extends string>({
  options,
  value,
  onChange,
  label,
}: {
  options: { id: T; name: string }[];
  value: T;
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <div className="chips" role="tablist" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          role="tab"
          aria-selected={option.id === value}
          className={`chip${option.id === value ? ' is-on' : ''}`}
          onClick={() => onChange(option.id)}
        >
          {option.name}
        </button>
      ))}
    </div>
  );
}

export function SkeletonRows({ count = 8, cover = true }: { count?: number; cover?: boolean }) {
  return (
    <div className="sk-rows" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div className="sk-row" key={index}>
          {cover && <span className="sk sk-cover" />}
          <span className="sk sk-line" style={{ width: `${34 + ((index * 17) % 30)}%` }} />
          <span className="sk sk-line sk-short" />
        </div>
      ))}
    </div>
  );
}

export function SkeletonCards({ count = 6 }: { count?: number }) {
  return (
    <div className="cards" aria-hidden="true">
      {Array.from({ length: count }, (_, index) => (
        <div className="card-sk" key={index}>
          <span className="sk sk-art" />
          <span className="sk sk-line" style={{ width: '70%' }} />
        </div>
      ))}
    </div>
  );
}

export function SkeletonHeader() {
  return (
    <div className="page-head is-loading" aria-hidden="true">
      <span className="sk page-art" />
      <div className="page-head-text">
        <span className="sk sk-title" />
        <span className="sk sk-line" style={{ width: 260 }} />
      </div>
    </div>
  );
}
