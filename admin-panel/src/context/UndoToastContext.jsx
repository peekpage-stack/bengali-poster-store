import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { CheckCircle2, LoaderCircle, Undo2, X } from 'lucide-react';
import api, { getApiErrorMessage } from '../services/api';

const UndoToastContext = createContext(null);
const TOAST_DURATION_MS = 5000;

export function UndoToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const dismiss = useCallback((actionId) => {
    setToasts((current) => current.filter((toast) => toast.actionId !== actionId));
  }, []);

  useEffect(() => {
    const showUndoToast = (event) => {
      const { actionId, message, expiresInSeconds } = event.detail || {};
      if (!actionId) return;
      const duration = Math.max(1, Number(expiresInSeconds) || 5) * 1000;
      setToasts((current) => [
        ...current.filter((toast) => toast.actionId !== actionId),
        {
          actionId,
          message: message || 'Action completed.',
          createdAt: Date.now(),
          durationMs: Math.min(duration, TOAST_DURATION_MS),
          expiresAt: Date.now() + Math.min(duration, TOAST_DURATION_MS),
          undoing: false,
        },
      ]);
    };

    window.addEventListener('admin:undo-created', showUndoToast);
    return () => window.removeEventListener('admin:undo-created', showUndoToast);
  }, []);

  useEffect(() => {
    if (!toasts.length) return undefined;
    const timer = window.setInterval(() => {
      const now = Date.now();
      setToasts((current) => current.filter((toast) => toast.undoing || toast.expiresAt > now));
    }, 100);
    return () => window.clearInterval(timer);
  }, [toasts.length]);

  const undo = async (toast) => {
    setToasts((current) => current.map((item) => (
      item.actionId === toast.actionId ? { ...item, undoing: true } : item
    )));
    try {
      await api.post(`/admin-portal/undo/${encodeURIComponent(toast.actionId)}/`);
      dismiss(toast.actionId);
      window.dispatchEvent(new Event('admin:undo-completed'));
    } catch (error) {
      const message = getApiErrorMessage(error, 'Could not undo this action.');
      setToasts((current) => current.map((item) => (
        item.actionId === toast.actionId
          ? {
            ...item,
            message,
            error: true,
            undoing: false,
            expiresAt: Date.now() + 4000,
          }
          : item
      )));
    }
  };

  return (
    <UndoToastContext.Provider value={{ dismiss }}>
      {children}
      <div className="fixed bottom-5 right-5 z-[100] flex w-[min(28rem,calc(100vw-2.5rem))] flex-col gap-3" aria-live="polite">
        {toasts.map((toast) => {
          const remaining = Math.max(0, toast.expiresAt - Date.now());
          const progress = toast.error ? 0 : (remaining / toast.durationMs) * 100;
          return (
            <section
              key={toast.actionId}
              className="overflow-hidden rounded-xl border border-terracotta/40 bg-ink text-linen shadow-2xl animate-fade-in"
              role={toast.error ? 'alert' : 'status'}
            >
              <div className="flex items-center gap-3 p-4">
                {toast.undoing
                  ? <LoaderCircle size={19} className="shrink-0 animate-spin text-terracotta" />
                  : toast.error
                    ? <X size={19} className="shrink-0 text-terracotta" />
                    : <CheckCircle2 size={19} className="shrink-0 text-terracotta" />}
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-white">{toast.message}</p>
                  {!toast.error && <p className="mt-1 text-xs text-linen/70">Undo available for {Math.ceil(remaining / 1000)} seconds</p>}
                </div>
                {!toast.error && (
                  <button
                    type="button"
                    onClick={() => undo(toast)}
                    disabled={toast.undoing || remaining <= 0}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-terracotta px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Undo2 size={14} /> Undo
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => dismiss(toast.actionId)}
                  aria-label="Dismiss notification"
                  className="rounded p-1 text-linen/60 hover:text-white"
                >
                  <X size={15} />
                </button>
              </div>
              {!toast.error && (
                <div className="h-1 bg-white/10">
                  <div
                    className="h-full bg-terracotta transition-[width] duration-100"
                    style={{ width: `${progress}%` }}
                  />
                </div>
              )}
            </section>
          );
        })}
      </div>
    </UndoToastContext.Provider>
  );
}

export const useUndoToast = () => useContext(UndoToastContext);
