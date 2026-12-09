import { useEffect, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Command,
  LogOut,
  PanelRight,
  RotateCw,
  Search,
  Settings,
  UserRound,
  X,
} from 'lucide-react';
import { invalidate, post } from '../lib/api';
import { goBack, goForward, navigate, canGoBack, canGoForward, searchPath, useHistoryIndex, useRoute } from '../lib/router';
import { useStore } from '../lib/store';
import type { Session } from '../lib/types';
import { openMenu } from './Menu';
import { IconButton } from './ui';

function SearchBox() {
  const route = useRoute();
  const [text, setText] = useState(route.name === 'search' ? route.q : '');
  const input = useRef<HTMLInputElement>(null);
  const timer = useRef(0);
  const typing = useRef(false);

  // Follow the address when it changes from outside the box (back, forward, palette).
  useEffect(() => {
    if (typing.current) return;
    setText(route.name === 'search' ? route.q : '');
  }, [route.name, route.q]);

  useEffect(() => {
    const focus = () => {
      input.current?.focus();
      input.current?.select();
    };
    window.addEventListener('lazulify:search', focus);
    return () => window.removeEventListener('lazulify:search', focus);
  }, []);

  const go = (value: string, immediate = false) => {
    window.clearTimeout(timer.current);
    const run = () => {
      navigate(searchPath(value.trim()), location.hash.startsWith('#/search'));
      typing.current = false;
    };
    if (immediate) run();
    else timer.current = window.setTimeout(run, 180);
  };

  return (
    <form
      className="field search-box"
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        go(text, true);
      }}
    >
      <Search size={17} aria-hidden="true" />
      <input
        ref={input}
        type="search"
        value={text}
        placeholder="O que você quer ouvir?"
        aria-label="Buscar músicas, artistas, álbuns e playlists"
        spellCheck={false}
        autoComplete="off"
        onChange={(event) => {
          typing.current = true;
          setText(event.target.value);
          go(event.target.value);
        }}
        onKeyDown={(event) => {
          if (event.key === 'Escape') {
            event.currentTarget.blur();
          }
        }}
      />
      {text ? (
        <button
          type="button"
          className="field-clear"
          aria-label="Limpar busca"
          onClick={() => {
            setText('');
            go('', true);
            input.current?.focus();
          }}
        >
          <X size={15} aria-hidden="true" />
        </button>
      ) : (
        <kbd className="field-key" aria-hidden="true">
          /
        </kbd>
      )}
    </form>
  );
}

function Account({ session }: { session: Session }) {
  const toast = useStore((state) => state.toast);
  if (session.demo) {
    return (
      <span className="status-chip" title="Reprodução simulada, sem conta e sem áudio">
        Modo demonstração
      </span>
    );
  }
  if (!session.signed_in || !session.user) {
    return (
      <button type="button" className="btn btn-primary" onClick={() => navigate('#/settings')}>
        Entrar com Spotify
      </button>
    );
  }
  const user = session.user;
  const signOut = async () => {
    try {
      await post('/api/session/logout');
      toast('Você saiu da conta.');
    } catch {
      toast('Não deu para sair agora. Tente de novo.', 'error');
    }
  };
  return (
    <button
      type="button"
      className="account"
      aria-haspopup="menu"
      onClick={(event) =>
        openMenu(
          event,
          [
            { label: 'Configurações', icon: Settings, run: () => navigate('#/settings') },
            null,
            { label: 'Sair da conta', icon: LogOut, run: () => void signOut() },
          ],
          'Conta',
        )
      }
    >
      <span className="avatar">
        {user.image ? <img src={user.image} alt="" /> : <UserRound size={16} aria-hidden="true" />}
      </span>
      <span className="account-name">{user.name}</span>
    </button>
  );
}

export function TopBar() {
  useHistoryIndex();
  const session = useStore((state) => state.session);
  const online = useStore((state) => state.online);
  const setPalette = useStore((state) => state.setPalette);
  const panel = useStore((state) => state.panel);
  const setPanel = useStore((state) => state.setPanel);
  const lastPanel = useRef<'queue' | 'lyrics'>('queue');
  const [turning, setTurning] = useState(false);
  useEffect(() => {
    if (panel) lastPanel.current = panel;
  }, [panel]);
  // Everything on screen is asked for again; what is shown stays until the new answer lands.
  const refresh = () => {
    invalidate('/api/');
    setTurning(true);
    window.setTimeout(() => setTurning(false), 700);
  };
  return (
    <header className="top">
      <div className="top-nav">
        <IconButton icon={ChevronLeft} size={20} label="Voltar" shortcut="Alt+←" disabled={!canGoBack()} onClick={goBack} />
        <IconButton
          icon={ChevronRight}
          size={20}
          label="Avançar"
          shortcut="Alt+→"
          disabled={!canGoForward()}
          onClick={goForward}
        />
        <IconButton
          icon={RotateCw}
          size={17}
          className={turning ? 'is-turning' : ''}
          label="Atualizar esta página"
          onClick={refresh}
        />
      </div>
      <SearchBox />
      <button type="button" className="cmd-button" onClick={() => setPalette(true)} title="Paleta de comandos (Ctrl+K)">
        <Command size={14} aria-hidden="true" />
        <span>Comandos</span>
        <kbd>Ctrl K</kbd>
      </button>
      <div className="top-end">
        {session && !online && (
          <span className="status-chip is-warn" role="status">
            Reconectando
          </span>
        )}
        {session && <Account session={session} />}
        <IconButton icon={Settings} label="Configurações" onClick={() => navigate('#/settings')} />
        <IconButton
          icon={PanelRight}
          label={panel ? 'Fechar painel lateral' : 'Abrir painel lateral'}
          pressed={!!panel}
          onClick={() => setPanel(panel ? null : lastPanel.current)}
        />
      </div>
    </header>
  );
}
