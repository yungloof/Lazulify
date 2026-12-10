import { useEffect, useMemo, useState, type MouseEvent } from 'react';
import {
  ArrowUpDown,
  ChartNoAxesColumn,
  Copy,
  Disc3,
  HardDrive,
  Heart,
  History,
  House,
  ListMusic,
  PanelLeft,
  Play,
  Search,
  UserRound,
  Volume2,
  X,
  type LucideIcon,
} from 'lucide-react';
import { useQuery } from '../lib/api';
import { copyLink, playContext } from '../lib/actions';
import { matches } from '../lib/format';
import { useRailOpen } from '../lib/hooks';
import { useHasLibrary } from '../lib/library';
import { pinItem, sortPins, usePins, type PinSort } from '../lib/pins';
import { navigate, uriPath, uriQuery, useRoute } from '../lib/router';
import { useSettings } from '../lib/settings';
import { useStore } from '../lib/store';
import type { Card, LibraryPage } from '../lib/types';
import { openMenu } from './Menu';
import { Cover, IconButton, Link } from './ui';

type Kind = 'all' | 'playlist' | 'album' | 'artist';
type Item = Pick<Card, 'uri' | 'name' | 'type' | 'image' | 'subtitle'>;

const kinds: { id: Kind; name: string }[] = [
  { id: 'playlist', name: 'Playlists' },
  { id: 'album', name: 'Álbuns' },
  { id: 'artist', name: 'Artistas' },
];

const pinSorts: { id: PinSort; name: string }[] = [
  { id: 'manual', name: 'Na ordem em que fixei' },
  { id: 'name', name: 'Por nome' },
  { id: 'type', name: 'Por tipo' },
];

function LibraryItem({ item, current, open }: { item: Item; current: boolean; open: boolean }) {
  const contextUri = useStore((state) => state.player.context_uri);
  const playing = contextUri === item.uri || (item.type === 'collection' && !!contextUri?.endsWith(':collection'));
  const to = uriPath(item.uri);
  if (!to) return null;
  const menu = (event: MouseEvent) => {
    event.preventDefault();
    openMenu(
      event,
      [
        { label: 'Tocar', icon: Play, run: () => playContext(item.uri) },
        pinItem(item),
        ...(item.type === 'collection' ? [] : [null, { label: 'Copiar link', icon: Copy, run: () => void copyLink(item.uri) }]),
      ],
      `Opções de ${item.name}`,
    );
  };
  return (
    <li onContextMenu={menu}>
      <Link
        to={to}
        warm={uriQuery(item.uri)}
        className={`lib-item${current ? ' is-current' : ''}${playing ? ' is-playing' : ''}`}
        title={open ? undefined : item.name}
        aria-label={open ? undefined : item.name}
      >
        <span
          className="lib-cover"
          onDoubleClick={(event) => {
            event.preventDefault();
            playContext(item.uri);
          }}
        >
          <Cover src={item.image} kind={item.type} size={44} />
        </span>
        {open && (
          <span className="lib-text">
            <span className="lib-name">{item.name}</span>
            <span className="lib-sub">{item.subtitle}</span>
          </span>
        )}
        {open && playing && <Volume2 size={15} className="lib-playing" aria-label="Tocando" />}
      </Link>
    </li>
  );
}

function Skeleton({ open }: { open: boolean }) {
  return (
    <div className="lib-skeleton" aria-hidden="true">
      {Array.from({ length: 5 }, (_, index) => (
        <div className="sk-row" key={index}>
          <span className="sk sk-cover" />
          {open && <span className="sk sk-line" style={{ width: `${46 + ((index * 13) % 34)}%` }} />}
        </div>
      ))}
    </div>
  );
}

/** What the user chose to keep one click away. */
function Pinned({ open, currentUri }: { open: boolean; currentUri: string }) {
  const pins = usePins((state) => state.pins);
  const sort = usePins((state) => state.sort);
  const setSort = usePins((state) => state.setSort);
  const hasLibrary = useHasLibrary();
  const shown = useMemo(() => sortPins(pins, sort), [pins, sort]);
  return (
    <section className="lib" aria-labelledby="pin-title">
      {open && (
        <div className="lib-head">
          <h2 id="pin-title" className="lib-title">
            Fixados
          </h2>
          {pins.length > 1 && (
            <IconButton
              icon={ArrowUpDown}
              size={15}
              className="ib-small"
              label="Ordenar fixados"
              onClick={(event) =>
                openMenu(
                  event,
                  pinSorts.map((option) => ({
                    label: option.name,
                    checked: sort === option.id,
                    run: () => setSort(option.id),
                  })),
                  'Ordem dos fixados',
                )
              }
            />
          )}
        </div>
      )}
      {shown.length > 0 ? (
        <ul className="lib-list">
          {shown.map((pin) => (
            <LibraryItem
              key={pin.uri}
              item={pin}
              open={open}
              current={pin.type === 'collection' ? currentUri === 'collection' : pin.uri === currentUri}
            />
          ))}
        </ul>
      ) : (
        open && (
          <div className="lib-empty">
            <p>
              Nada fixado ainda. Clique com o botão direito em um álbum, playlist ou artista e escolha “Fixar na barra
              lateral”.
            </p>
            {hasLibrary ? (
              <button type="button" className="btn" onClick={() => navigate('#/library/playlists')}>
                Ver suas playlists
              </button>
            ) : (
              <button type="button" className="btn btn-primary" onClick={() => navigate('#/settings')}>
                Entrar com Spotify
              </button>
            )}
          </div>
        )
      )}
    </section>
  );
}

/** The whole library in the rail, for those who prefer it to pins. */
function WholeLibrary({ open, currentUri }: { open: boolean; currentUri: string }) {
  const hasLibrary = useHasLibrary();
  const library = useQuery<LibraryPage>(hasLibrary ? '/api/library' : null, 120_000);
  const [kind, setKind] = useState<Kind>('all');
  const [filter, setFilter] = useState('');

  const items = useMemo(() => {
    const all = library.data?.items ?? [];
    return all.filter(
      (item) =>
        (kind === 'all' || item.type === kind || (kind === 'playlist' && item.type === 'collection')) &&
        (!filter || matches(`${item.name} ${item.subtitle ?? ''}`, filter)),
    );
  }, [library.data, kind, filter]);

  return (
    <section className="lib" aria-labelledby="lib-title">
      {open && (
        <div className="lib-head">
          <h2 id="lib-title" className="lib-title">
            Tudo que você salvou
          </h2>
        </div>
      )}
      {!hasLibrary ? (
        open && (
          <div className="lib-empty">
            <p>Suas playlists, álbuns e artistas salvos ficam aqui.</p>
            <button type="button" className="btn btn-primary" onClick={() => navigate('#/settings')}>
              Entrar com Spotify
            </button>
          </div>
        )
      ) : (
        <>
          {open && (
            <div className="lib-tools">
              <div className="chips" role="group" aria-label="Filtrar biblioteca por tipo">
                {kinds.map((option) => (
                  <button
                    key={option.id}
                    type="button"
                    aria-pressed={kind === option.id}
                    className={`chip${kind === option.id ? ' is-on' : ''}`}
                    onClick={() => setKind(kind === option.id ? 'all' : option.id)}
                  >
                    {option.name}
                  </button>
                ))}
              </div>
              <label className="field field-small">
                <Search size={15} aria-hidden="true" />
                <input
                  type="search"
                  value={filter}
                  onChange={(event) => setFilter(event.target.value)}
                  placeholder="Filtrar biblioteca"
                  aria-label="Filtrar biblioteca"
                  spellCheck={false}
                />
                {filter && (
                  <button type="button" className="field-clear" aria-label="Limpar filtro" onClick={() => setFilter('')}>
                    <X size={14} aria-hidden="true" />
                  </button>
                )}
              </label>
            </div>
          )}
          {library.loading ? (
            <Skeleton open={open} />
          ) : library.error ? (
            open && (
              <div className="lib-empty">
                <p>{library.error.message}</p>
                <button type="button" className="btn" onClick={library.reload}>
                  Tentar de novo
                </button>
              </div>
            )
          ) : items.length === 0 ? (
            open && (
              <p className="lib-none">
                {filter || kind !== 'all'
                  ? 'Nada na biblioteca com esse filtro.'
                  : 'Sua biblioteca está vazia. Salve um álbum ou uma playlist e ele aparece aqui.'}
              </p>
            )
          ) : (
            <ul className="lib-list">
              {items.map((item) => (
                <LibraryItem
                  key={item.uri}
                  item={item}
                  open={open}
                  current={item.type === 'collection' ? currentUri === 'collection' : item.uri === currentUri}
                />
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

type NavItem = { to: string; name: string; icon: LucideIcon; on: boolean };

function Nav({ items, open, label }: { items: NavItem[]; open: boolean; label: string }) {
  return (
    <ul className="nav" aria-label={label}>
      {items.map((item) => (
        <li key={item.to}>
          <Link
            to={item.to}
            className={`nav-item${item.on ? ' is-on' : ''}`}
            title={open ? undefined : item.name}
            aria-label={open ? undefined : item.name}
          >
            <item.icon size={19} aria-hidden="true" />
            {open && <span>{item.name}</span>}
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function Rail() {
  const route = useRoute();
  const open = useRailOpen();
  const setSettings = useSettings((state) => state.set);
  const sidebar = useSettings((state) => state.sidebar);
  const hasLibrary = useHasLibrary();
  const library = useQuery<LibraryPage>(hasLibrary ? '/api/library' : null, 120_000);
  const syncPins = usePins((state) => state.sync);

  // Pins start from what is already pinned in Spotify and follow renames and new covers.
  useEffect(() => {
    if (library.data) syncPins(library.data.items);
  }, [library.data, syncPins]);

  const shelf = route.name === 'library' ? route.id : '';
  const places: NavItem[] = [
    { to: '#/', name: 'Início', icon: House, on: route.name === 'home' },
    { to: '#/search', name: 'Buscar', icon: Search, on: route.name === 'search' },
    { to: '#/recents', name: 'Recentes', icon: History, on: route.name === 'recents' },
    { to: '#/stats', name: 'Estatísticas', icon: ChartNoAxesColumn, on: route.name === 'stats' },
  ];
  const shelves: NavItem[] = [
    { to: '#/liked', name: 'Músicas curtidas', icon: Heart, on: route.name === 'liked' },
    { to: '#/library/albums', name: 'Álbuns', icon: Disc3, on: shelf === 'albums' },
    { to: '#/library/artists', name: 'Artistas', icon: UserRound, on: shelf === 'artists' },
    { to: '#/library/playlists', name: 'Playlists', icon: ListMusic, on: shelf === 'playlists' },
    { to: '#/local', name: 'Arquivos locais', icon: HardDrive, on: route.name === 'local' },
  ];
  const currentUri =
    route.name === 'liked'
      ? 'collection'
      : route.id && (route.name === 'album' || route.name === 'artist' || route.name === 'playlist')
        ? `spotify:${route.name}:${route.id}`
        : '';

  return (
    <aside className={`rail${open ? '' : ' is-narrow'}`} aria-label="Navegação e biblioteca">
      <div className="rail-top">
        {open && (
          <Link to="#/" className="brand" aria-label="Lazulify, início">
            <img className="brand-mark" src="/icon.png" alt="" width={32} height={32} draggable={false} />
            Lazulify
          </Link>
        )}
        <IconButton
          icon={PanelLeft}
          label={open ? 'Recolher barra lateral' : 'Expandir barra lateral'}
          shortcut="Ctrl+B"
          onClick={() => setSettings({ rail: !open })}
        />
      </div>

      <div className="rail-body">
        <nav aria-label="Principal">
          <Nav items={places} open={open} label="Lugares" />
          {open && <h2 className="lib-title nav-title">Biblioteca</h2>}
          <Nav items={shelves} open={open} label="Biblioteca" />
        </nav>
        {sidebar === 'biblioteca' ? (
          <WholeLibrary open={open} currentUri={currentUri} />
        ) : (
          <Pinned open={open} currentUri={currentUri} />
        )}
      </div>
    </aside>
  );
}
