import { useEffect, useLayoutEffect, useRef } from 'react';
import { historyIndex, useRoute } from './lib/router';
import { useRailOpen } from './lib/hooks';
import './lib/recent';
import { useStore } from './lib/store';
import { useCoverView } from './lib/coverview';
import { lazily } from './lib/lazy';
import { MenuHost } from './components/Menu';
import { PlayerBar } from './components/PlayerBar';
import { Crash } from './components/Crash';
import { Rail } from './components/Rail';
import { SidePanel } from './components/SidePanel';
import { Toasts } from './components/Toasts';
import { TopBar } from './components/TopBar';
import { AlbumView } from './views/Album';
import { ArtistView } from './views/Artist';
import { HomeView } from './views/Home';
import type { Shelf } from './views/Library';
import { LikedView, PlaylistView } from './views/Playlist';
import { RecentsView } from './views/Recents';
import { SearchView } from './views/Search';

/* Pages and layers that are opened now and then: see lib/lazy. */
const LibraryView = lazily(() => import('./views/Library').then((module) => module.LibraryView));
const LocalView = lazily(() => import('./views/Local').then((module) => module.LocalView));
const SettingsView = lazily(() => import('./views/Settings').then((module) => module.SettingsView));
const StatsView = lazily(() => import('./views/Stats').then((module) => module.StatsView));
const Immersive = lazily(() => import('./components/Immersive').then((module) => module.Immersive));
const CoverView = lazily(() => import('./components/CoverView').then((module) => module.CoverView));
const Palette = lazily(() => import('./components/Palette').then((module) => module.Palette));

/** True from the first time `open` is: a layer stays mounted once it has been shown. */
function useEver(open: boolean): boolean {
  const seen = useRef(false);
  if (open) seen.current = true;
  return seen.current;
}

const scrolls = new Map<number, number>();

export function App() {
  const route = useRoute();
  const rail = useRailOpen();
  const panel = useStore((state) => state.panel);
  const immersive = useStore((state) => state.immersive);
  const stage = useEver(immersive);
  const palette = useEver(useStore((state) => state.palette));
  const cover = useEver(useCoverView((state) => state.shown !== null));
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
      {stage && <Immersive />}
      {cover && <CoverView />}
      {palette && <Palette />}
      <MenuHost />
      <Toasts />
    </>
  );
}
