import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ChartNoAxesColumn,
  CornerDownLeft,
  Disc3,
  Heart,
  History,
  House,
  HardDrive,
  ListMusic,
  Maximize2,
  MicVocal,
  Moon,
  Palette as PaletteIcon,
  Pause,
  Play,
  Repeat,
  Search,
  Settings,
  Shuffle,
  SkipBack,
  SkipForward,
  UserRound,
  type LucideIcon,
} from 'lucide-react';
import { prefetch, useQuery } from '../lib/api';
import {
  cycleRepeat,
  next,
  playContext,
  playTrack,
  previous,
  sleepTimer,
  toggle,
  toggleLiked,
  toggleShuffle,
  transfer,
} from '../lib/actions';
import { matches } from '../lib/format';
import { useDebounced } from '../lib/hooks';
import { navigate, pageQuery, searchPath, uriPath, uriQuery } from '../lib/router';
import { themes, useSettings } from '../lib/settings';
import { useStore } from '../lib/store';
import type { Card, SearchResults, Track } from '../lib/types';
import { deviceIcon } from './Devices';
import { Cover } from './ui';

type Entry = {
  id: string;
  group: string;
  label: string;
  sub?: string;
  words?: string;
  icon?: LucideIcon;
  cover?: { src: string | null; kind: string; color?: string | null };
  hint?: string;
  /** The API path of the page this entry opens, warmed while it is the chosen one. */
  warm?: string | null;
  run: () => void;
};

function useCommands(): Entry[] {
  const player = useStore((state) => state.player);
  const liked = useStore((state) => (state.player.track ? state.liked[state.player.track.uri] === true : false));
  const store = useStore.getState();
  const settings = useSettings();
  const track = player.track;

  const list: Entry[] = [];
  if (track) {
    list.push(
      { id: 'toggle', group: 'Reprodução', label: player.is_playing ? 'Pausar' : 'Tocar', icon: player.is_playing ? Pause : Play, hint: 'Espaço', run: toggle },
      { id: 'next', group: 'Reprodução', label: 'Próxima faixa', icon: SkipForward, hint: 'Ctrl →', run: next },
      { id: 'previous', group: 'Reprodução', label: 'Faixa anterior', icon: SkipBack, hint: 'Ctrl ←', run: previous },
      {
        id: 'like',
        group: 'Reprodução',
        label: liked ? `Remover “${track.name}” das curtidas` : `Curtir “${track.name}”`,
        words: 'curtir coração salvar gostei',
        icon: Heart,
        hint: 'C',
        run: () => void toggleLiked(track.uri),
      },
      {
        id: 'shuffle',
        group: 'Reprodução',
        label: player.shuffle ? 'Desligar ordem aleatória' : 'Ligar ordem aleatória',
        words: 'shuffle embaralhar',
        icon: Shuffle,
        hint: 'S',
        run: toggleShuffle,
      },
      { id: 'repeat', group: 'Reprodução', label: 'Mudar repetição', words: 'repeat repetir loop', icon: Repeat, hint: 'R', run: cycleRepeat },
      {
        id: 'immersive',
        group: 'Reprodução',
        label: 'Abrir tela imersiva',
        words: 'tela cheia fullscreen agora',
        icon: Maximize2,
        hint: 'F',
        run: () => store.setImmersive(true),
      },
    );
  }
  list.push(
    { id: 'lyrics', group: 'Painéis', label: 'Mostrar ou esconder a letra', words: 'lyrics', icon: MicVocal, hint: 'L', run: () => store.togglePanel('lyrics') },
    { id: 'queue', group: 'Painéis', label: 'Mostrar ou esconder a fila', words: 'queue próximas', icon: ListMusic, hint: 'Q', run: () => store.togglePanel('queue') },
    { id: 'go-home', group: 'Ir para', label: 'Início', icon: House, run: () => navigate('#/') },
    { id: 'go-search', group: 'Ir para', label: 'Buscar', icon: Search, run: () => navigate('#/search') },
    { id: 'go-recents', group: 'Ir para', label: 'Recentes', words: 'histórico tocadas ouvidas', icon: History, run: () => navigate('#/recents') },
    { id: 'go-liked', group: 'Ir para', label: 'Músicas curtidas', icon: Heart, run: () => navigate('#/liked') },
    { id: 'go-albums', group: 'Ir para', label: 'Álbuns', words: 'biblioteca salvos discos', icon: Disc3, run: () => navigate('#/library/albums') },
    { id: 'go-artists', group: 'Ir para', label: 'Artistas', words: 'biblioteca seguidos', icon: UserRound, run: () => navigate('#/library/artists') },
    { id: 'go-playlists', group: 'Ir para', label: 'Playlists', words: 'biblioteca listas', icon: ListMusic, run: () => navigate('#/library/playlists') },
    { id: 'go-local', group: 'Ir para', label: 'Arquivos locais', words: 'pasta computador mp3 flac música offline', icon: HardDrive, run: () => navigate('#/local') },
    { id: 'go-stats', group: 'Ir para', label: 'Estatísticas', words: 'top mais ouvidas', icon: ChartNoAxesColumn, run: () => navigate('#/stats') },
    { id: 'go-settings', group: 'Ir para', label: 'Configurações', words: 'conta ajustes preferências atalhos', icon: Settings, run: () => navigate('#/settings') },
  );
  for (const device of player.devices) {
    if (device.active) continue;
    list.push({
      id: `device-${device.id}`,
      group: 'Onde tocar',
      label: `Tocar em ${device.name}`,
      words: 'aparelho dispositivo transferir',
      icon: deviceIcon(device),
      run: () => transfer(device.id),
    });
  }
  if (player.status !== 'signed_out') {
    for (const minutes of [15, 30, 60]) {
      list.push({
        id: `sleep-${minutes}`,
        group: 'Timer de sono',
        label: `Parar a música em ${minutes} min`,
        words: 'sleep dormir timer',
        icon: Moon,
        run: () => void sleepTimer(minutes * 60),
      });
    }
    if (player.sleep_remaining) {
      list.push({ id: 'sleep-off', group: 'Timer de sono', label: 'Desligar timer de sono', icon: Moon, run: () => void sleepTimer(null) });
    }
  }
  for (const theme of themes) {
    if (theme.id === settings.theme) continue;
    list.push({
      id: `theme-${theme.id}`,
      group: 'Aparência',
      label: `Tema ${theme.name}`,
      sub: theme.note,
      words: 'tema cor aparência',
      icon: PaletteIcon,
      run: () => settings.set({ theme: theme.id }),
    });
  }
  list.push({
    id: 'density',
    group: 'Aparência',
    label: settings.density === 'compacta' ? 'Listas confortáveis' : 'Listas compactas',
    words: 'densidade linhas',
    icon: PaletteIcon,
    run: () => settings.set({ density: settings.density === 'compacta' ? 'conforto' : 'compacta' }),
  });
  return list;
}

const trackEntry = (track: Track): Entry => ({
  id: `t-${track.uri}`,
  group: 'Músicas',
  label: track.name,
  sub: track.artists.map((artist) => artist.name).join(', '),
  cover: { src: track.image, kind: 'album', color: track.color },
  hint: 'Tocar',
  run: () => playTrack(track),
});

const cardEntry = (card: Card, group: string): Entry => ({
  id: `c-${card.uri}`,
  group,
  label: card.name,
  sub:
    card.type === 'artist'
      ? 'Artista'
      : card.type === 'album'
        ? [card.year, card.artists?.map((artist) => artist.name).join(', ')].filter(Boolean).join(' · ')
        : card.owner?.name
          ? `Playlist de ${card.owner.name}`
          : 'Playlist',
  cover: { src: card.image, kind: card.type, color: card.color },
  hint: 'Abrir',
  warm: uriQuery(card.uri),
  run: () => {
    const to = uriPath(card.uri);
    if (to) navigate(to);
    else playContext(card.uri);
  },
});

/** Ctrl+K: every command and the whole catalogue, from the keyboard. */
export function Palette() {
  const open = useStore((state) => state.palette);
  const setPalette = useStore((state) => state.setPalette);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) node.showModal();
    else if (!open && node.open) node.close();
  }, [open]);

  return (
    <dialog
      ref={dialog}
      className="palette"
      aria-label="Paleta de comandos"
      onClose={() => setPalette(false)}
      onClick={(event) => event.target === dialog.current && setPalette(false)}
    >
      {open && <PaletteBody close={() => setPalette(false)} />}
    </dialog>
  );
}

function PaletteBody({ close }: { close: () => void }) {
  const list = useRef<HTMLDivElement>(null);
  const [text, setText] = useState('');
  const [at, setAt] = useState(0);
  const query = text.trim();
  const settled = useDebounced(query, 140);
  const search = useQuery<SearchResults>(settled.length >= 2 ? `/api/search?q=${encodeURIComponent(settled)}` : null, 300_000);
  const commands = useCommands();

  const entries = useMemo(() => {
    const matched = query ? commands.filter((entry) => matches(`${entry.label} ${entry.group} ${entry.words ?? ''}`, query)) : commands;
    if (!query) return matched;
    const found = settled === query ? search.data : undefined;
    const results: Entry[] = found
      ? [
          ...found.tracks.slice(0, 5).map(trackEntry),
          ...found.artists.slice(0, 3).map((card) => cardEntry(card, 'Artistas')),
          ...found.albums.slice(0, 3).map((card) => cardEntry(card, 'Álbuns')),
          ...found.playlists.slice(0, 3).map((card) => cardEntry(card, 'Playlists')),
        ]
      : [];
    const all: Entry = {
      id: 'search-all',
      group: 'Busca',
      label: `Ver todos os resultados para “${query}”`,
      icon: Search,
      warm: pageQuery(searchPath(query)),
      run: () => navigate(searchPath(query)),
    };
    return [...matched.slice(0, 5), ...results, all];
  }, [commands, query, settled, search.data]);

  useEffect(() => {
    setAt(0);
  }, [query]);

  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [at, entries.length]);

  // The entry under the cursor or the arrow keys is one Enter away: have its page ready.
  const warm = entries[at]?.warm;
  useEffect(() => {
    if (warm) prefetch(warm);
  }, [warm]);

  const choose = (entry: Entry | undefined) => {
    if (!entry) return;
    close();
    entry.run();
  };

  const searching = query.length >= 2 && (settled !== query || search.loading);
  let lastGroup = '';

  return (
      <div className="palette-box">
        <label className="palette-input">
          <Search size={18} aria-hidden="true" />
          <input
            type="text"
            role="combobox"
            aria-expanded="true"
            aria-controls="palette-list"
            aria-activedescendant={entries[at] ? `palette-${entries[at].id}` : undefined}
            aria-label="Buscar comandos, músicas, artistas, álbuns e playlists"
            placeholder="Busque uma música ou digite um comando"
            value={text}
            spellCheck={false}
            autoComplete="off"
            autoFocus
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'ArrowDown') {
                event.preventDefault();
                setAt((value) => (value + 1) % Math.max(1, entries.length));
              } else if (event.key === 'ArrowUp') {
                event.preventDefault();
                setAt((value) => (value - 1 + entries.length) % Math.max(1, entries.length));
              } else if (event.key === 'Enter') {
                event.preventDefault();
                choose(entries[at]);
              }
            }}
          />
          <kbd>Esc</kbd>
        </label>
        <div className="palette-list" id="palette-list" role="listbox" aria-label="Resultados" ref={list} aria-busy={searching}>
          {entries.map((entry, index) => {
            const heading = entry.group !== lastGroup ? entry.group : null;
            lastGroup = entry.group;
            return (
              <div key={entry.id} role="presentation">
                {heading && (
                  <div className="palette-group" role="presentation">
                    {heading}
                  </div>
                )}
                <div
                  id={`palette-${entry.id}`}
                  role="option"
                  aria-selected={index === at}
                  className={`palette-item${index === at ? ' is-on' : ''}`}
                  onPointerMove={() => index !== at && setAt(index)}
                  onClick={() => choose(entry)}
                >
                  {entry.cover ? (
                    <Cover src={entry.cover.src} kind={entry.cover.kind} color={entry.cover.color} className="palette-cover" size={36} />
                  ) : entry.icon ? (
                    <span className="palette-icon">
                      <entry.icon size={17} aria-hidden="true" />
                    </span>
                  ) : null}
                  <span className="palette-text">
                    <span className="palette-label">{entry.label}</span>
                    {entry.sub && <span className="palette-sub">{entry.sub}</span>}
                  </span>
                  {index === at ? (
                    <span className="palette-hint">
                      {entry.cover ? entry.hint : 'Executar'} <CornerDownLeft size={13} aria-hidden="true" />
                    </span>
                  ) : (
                    entry.hint && !entry.cover && <kbd className="palette-key">{entry.hint}</kbd>
                  )}
                </div>
              </div>
            );
          })}
          {searching && <p className="palette-status">Buscando no Spotify</p>}
          {query.length >= 2 && !searching && search.error && <p className="palette-status">{search.error.message}</p>}
        </div>
      </div>
  );
}
