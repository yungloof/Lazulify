import { useCoverView } from './coverview';
import { cycleRepeat, next, previous, seekBy, setVolume, toggle, toggleLiked, toggleMute, toggleShuffle } from './actions';
import { goBack, goForward, navigate } from './router';
import { useSettings } from './settings';
import { useStore } from './store';

export const shortcuts: { keys: string; does: string }[] = [
  { keys: 'Espaço', does: 'Tocar ou pausar' },
  { keys: 'Ctrl →', does: 'Próxima faixa' },
  { keys: 'Ctrl ←', does: 'Faixa anterior' },
  { keys: 'Shift →', does: 'Avançar 5 segundos' },
  { keys: 'Shift ←', does: 'Voltar 5 segundos' },
  { keys: 'Ctrl ↑', does: 'Aumentar o volume' },
  { keys: 'Ctrl ↓', does: 'Diminuir o volume' },
  { keys: 'M', does: 'Silenciar' },
  { keys: 'C', does: 'Curtir a faixa atual' },
  { keys: 'S', does: 'Ordem aleatória' },
  { keys: 'R', does: 'Repetir' },
  { keys: 'L', does: 'Abrir ou fechar a letra' },
  { keys: 'Q', does: 'Abrir ou fechar a fila' },
  { keys: 'F', does: 'Tela imersiva' },
  { keys: 'D', does: 'Escolher onde tocar' },
  { keys: 'Ctrl K', does: 'Paleta de comandos' },
  { keys: '/', does: 'Ir para a busca' },
  { keys: 'Ctrl B', does: 'Recolher a barra lateral' },
  { keys: 'Alt ←', does: 'Voltar' },
  { keys: 'Alt →', does: 'Avançar' },
  { keys: 'Esc', does: 'Fechar o que estiver aberto' },
];

const volume = () => useStore.getState().player.device?.volume ?? 50;

function onKeyDown(event: KeyboardEvent) {
  if (event.defaultPrevented || event.isComposing) return;
  const store = useStore.getState();
  const target = event.target instanceof HTMLElement ? event.target : null;
  const typing = !!target?.closest('input, textarea, select, [contenteditable="true"]');
  const mod = event.ctrlKey || event.metaKey;
  const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;

  // A cover open up close takes the keyboard: Esc closes it and nothing else reaches the player.
  const cover = useCoverView.getState();
  if (cover.shown) {
    if (key === 'Escape') {
      event.preventDefault();
      cover.hide();
    }
    return;
  }

  if (mod && key === 'k') {
    event.preventDefault();
    store.setPalette(!store.palette);
    return;
  }
  if (store.palette) return;

  if (key === 'Escape') {
    if (store.immersive) {
      event.preventDefault();
      store.setImmersive(false);
    } else if (typing) {
      target?.blur();
    }
    return;
  }

  if (mod) {
    if (key === 'ArrowRight') next();
    else if (key === 'ArrowLeft') previous();
    else if (key === 'ArrowUp') setVolume(volume() + 5);
    else if (key === 'ArrowDown') setVolume(volume() - 5);
    else if (key === 'b') useSettings.getState().set({ rail: !useSettings.getState().rail });
    else if (key === ',') navigate('#/settings');
    else return;
    event.preventDefault();
    return;
  }

  if (event.altKey) {
    if (key === 'ArrowLeft') {
      event.preventDefault();
      goBack();
    } else if (key === 'ArrowRight') {
      event.preventDefault();
      goForward();
    }
    return;
  }

  if (typing) return;

  if (event.shiftKey && (key === 'ArrowRight' || key === 'ArrowLeft')) {
    if (target?.closest('[role="slider"]')) return;
    event.preventDefault();
    seekBy(key === 'ArrowRight' ? 5000 : -5000);
    return;
  }

  if (key === ' ') {
    // Space on a focused control presses that control; anywhere else it is play/pause.
    if (target?.closest('button, a, summary, [role="slider"], [role="tab"], [role="switch"], [role="radio"]')) return;
    event.preventDefault();
    toggle();
    return;
  }

  if (event.shiftKey && key !== '?') return;

  switch (key) {
    case '/':
      window.dispatchEvent(new Event('lazulify:search'));
      break;
    case 'm':
      toggleMute();
      break;
    case 'c': {
      const uri = store.player.track?.uri;
      if (uri) void toggleLiked(uri);
      break;
    }
    case 's':
      if (store.player.track) toggleShuffle();
      break;
    case 'r':
      if (store.player.track) cycleRepeat();
      break;
    case 'l':
      store.togglePanel('lyrics');
      break;
    case 'q':
      store.togglePanel('queue');
      break;
    case 'f':
      if (store.player.track) store.setImmersive(!store.immersive);
      break;
    case 'd':
      window.dispatchEvent(new Event('lazulify:devices'));
      break;
    case '?':
      navigate('#/settings');
      break;
    default:
      return;
  }
  event.preventDefault();
}

export function installShortcuts() {
  window.addEventListener('keydown', onKeyDown);
}
