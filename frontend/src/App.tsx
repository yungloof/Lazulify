import { useEffect, useLayoutEffect, useRef } from 'react';
import { historyIndex, useRoute } from './lib/router';
import { useRailOpen } from './lib/hooks';
import './lib/recent';
import { useStore } from './lib/store';
import { CoverView } from './components/CoverView';
import { Immersive } from './components/Immersive';
import { MenuHost } from './components/Menu';
import { Palette } from './components/Palette';
import { PlayerBar } from './components/PlayerBar';
import { Crash } from './components/Crash';
import { Rail } from './components/Rail';
import { SidePanel } from './components/SidePanel';
import { Toasts } from './components/Toasts';
import { TopBar } from './components/TopBar';
import { AlbumView } from './views/Album';
import { ArtistView } from './views/Artist';
import { HomeView } from './views/Home';
import { LibraryView, type Shelf } from './views/Library';
import { LocalView } from './views/Local';
import { LikedView, PlaylistView } from './views/Playlist';
import { RecentsView } from './views/Recents';
import { SearchView } from './views/Search';
import { SettingsView } from './views/Settings';
import { StatsView } from './views/Stats';

const scrolls = new Map<number, number>();

export function App() {
  const route = useRoute();
  const rail = useRailOpen();
  const panel = useStore((state) => state.panel);
  const immersive = useStore((state) => state.immersive);
  const scroller = useRef<HTMLElement>(null);
  const shown = useRef({ key: route.key, index: historyIndex() });

  // Each step of history remembers how far down you had read.
  useLayoutEffect(() => {
    const node = scroller.current;
    if (!node) return;
    const index = historyIndex();
    if (shown.current.key !== route.key || shown.current.index !== index) {
      shown.current = { key: route.key, index };
      node.scrollTop = scrolls.get(index) ?? 0;
    }
  }, [route.key, route.q]);

  useEffect(() => {
    const node = scroller.current;
    if (!node) return;
    const remember = () => scrolls.set(historyIndex(), node.scrollTop);
    node.addEventListener('scroll', remember, { passive: true });
    return () => node.removeEventListener('scroll', remember);
  }, []);

  let view;
  switch (route.name) {
    case 'search':
      view = <SearchView q={route.q} scroller={scroller} />;
      break;
    case 'album':
      view = <AlbumView id={route.id} scroller={scroller} key={route.id} />;
      break;
    case 'artist':
      view = <ArtistView id={route.id} scroller={scroller} key={route.id} />;
      break;
    case 'playlist':
      view = <PlaylistView id={route.id} scroller={scroller} key={route.id} />;
      break;
    case 'liked':
      view = <LikedView scroller={scroller} />;
      break;
    case 'library':
      view = <LibraryView shelf={route.id as Shelf} />;
      break;
    case 'recents':
      view = <RecentsView scroller={scroller} />;
      break;
    case 'local':
      view = <LocalView scroller={scroller} />;
      break;
    case 'stats':
      view = <StatsView scroller={scroller} />;
      break;
    case 'settings':
      view = <SettingsView />;
      break;
    default:
      view = <HomeView scroller={scroller} />;
  }

  return (
    <>
      <a className="skip" href="#conteudo">
        Pular para o conteúdo
      </a>
      <div
        className={`app${rail ? '' : ' rail-narrow'}${panel ? ' has-panel' : ''}`}
        inert={immersive ? true : undefined}
      >
        <Rail />
        <div className="center">
          <TopBar />
          <main className="main" id="conteudo" ref={scroller} tabIndex={-1}>
            <Crash what="Esta página" resetKey={route.key}>
              {view}
            </Crash>
          </main>
        </div>
        <SidePanel />
        <PlayerBar />
      </div>
      <Immersive />
      <CoverView />
      <Palette />
      <MenuHost />
      <Toasts />
    </>
  );
}
