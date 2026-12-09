import { CircleAlert, X } from 'lucide-react';
import { useStore } from '../lib/store';

export function Toasts() {
  const toasts = useStore((state) => state.toasts);
  const dismiss = useStore((state) => state.dismiss);
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <div className={`toast${toast.tone === 'error' ? ' is-error' : ''}`} key={toast.id}>
          {toast.tone === 'error' && <CircleAlert size={18} aria-hidden="true" />}
          <span>{toast.text}</span>
          {toast.action && (
            <button
              type="button"
              className="text-button"
              onClick={() => {
                toast.action?.run();
                dismiss(toast.id);
              }}
            >
              {toast.action.label}
            </button>
          )}
          <button type="button" className="ib toast-close" aria-label="Dispensar aviso" onClick={() => dismiss(toast.id)}>
            <X size={15} aria-hidden="true" />
          </button>
        </div>
      ))}
    </div>
  );
}
