import { invalidate, revalidate } from './api';
import { useStore } from './store';
import type { PlayerState, Session } from './types';

type Message =
  | { type: 'session'; data: Session }
  | { type: 'player'; data: PlayerState }
  | { type: 'liked'; data: { uri: string; saved: boolean } }
  | { type: 'library'; data: object }
  | { type: 'local'; data: object }
  | { type: 'session_expired'; data: object }
  /** The server served a kept answer for this path and has since fetched a different one. */
  | { type: 'stale'; path: string }
  | { type: 'notice'; data: { text: string; tone?: 'info' | 'error' } };

let socket: WebSocket | null = null;
let retry = 500;
let timer = 0;

function handle(message: Message) {
  const store = useStore.getState();
  switch (message.type) {
    case 'session':
      store.setSession(message.data);
      break;
    case 'player':
      store.applyPlayer(message.data);
      break;
    case 'liked':
      store.setLiked({ [message.data.uri]: message.data.saved });
      invalidate('/api/liked');
      break;
    case 'library':
      invalidate('/api/library');
      break;
    case 'local':
      invalidate('/api/local');
      break;
    case 'stale':
      if (typeof message.path === 'string') revalidate(message.path);
      break;
    case 'session_expired':
      store.toast('Sua sessão do Spotify expirou. Entre de novo para continuar.', 'error', {
        label: 'Entrar',
        run: () => {
          location.hash = '#/settings';
        },
      });
      break;
    case 'notice':
      store.toast(message.data.text, message.data.tone === 'error' ? 'error' : 'info');
      break;
  }
}

function open() {
  window.clearTimeout(timer);
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const next = new WebSocket(`${scheme}://${location.host}/ws`);
  socket = next;
  next.onopen = () => {
    retry = 500;
    useStore.getState().setOnline(true);
  };
  next.onmessage = (event) => {
    try {
      handle(JSON.parse(String(event.data)) as Message);
    } catch {
      // A malformed frame is dropped; the next snapshot replaces it.
    }
  };
  next.onclose = () => {
    if (socket !== next) return;
    socket = null;
    useStore.getState().setOnline(false);
    timer = window.setTimeout(open, retry);
    retry = Math.min(retry * 1.8, 5000);
  };
  next.onerror = () => next.close();
}

/** Keep one live connection to the local server for the life of the window. */
export function connect() {
  if (socket) return;
  open();
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState !== 'visible') return;
    if (socket?.readyState === WebSocket.OPEN) socket.send('sync');
    else if (!socket) open();
  });
}
