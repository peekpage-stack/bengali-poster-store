import { createContext, useCallback, useContext, useState } from 'react';
import { CheckCircle2, X } from 'lucide-react';

const UndoToastContext = createContext({
  pushToast: () => {},
  showMessage: () => {},
});

/**
 * Legacy UndoToastProvider replaced with simple non-timer notifications.
 * Deleted items are now stored centrally in the Admin Recycle Bin.
 */
export function UndoCountdown() {
  return null;
}

export function UndoToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const pushToast = useCallback((message, isError = false) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev.slice(-3), { id, message, isError }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 5000);
  }, []);

  return (
    <UndoToastContext.Provider value={{ pushToast, showMessage: pushToast }}>
      {children}
      {toasts.length > 0 && (
        <div className="fixed bottom-5 right-5 z-[95] flex w-[360px] max-w-[calc(100vw-2rem)] flex-col gap-2">
          {toasts.map((toast) => (
            <div
              key={toast.id}
              role={toast.isError ? 'alert' : 'status'}
              className="flex items-center gap-3 rounded-xl border border-terracotta/40 bg-ink px-4 py-3 text-sm text-linen shadow-2xl"
            >
              {toast.isError
                ? <X size={18} className="shrink-0 text-red-400" />
                : <CheckCircle2 size={18} className="shrink-0 text-terracotta" />}
              <span className="flex-1 text-xs font-medium text-white">{toast.message}</span>
              <button
                type="button"
                onClick={() => dismiss(toast.id)}
                aria-label="Dismiss notification"
                className="rounded p-1 text-linen/60 hover:text-white"
              >
                <X size={14} />
              </button>
            </div>
          ))}
        </div>
      )}
    </UndoToastContext.Provider>
  );
}

export const useUndoToast = () => useContext(UndoToastContext);
