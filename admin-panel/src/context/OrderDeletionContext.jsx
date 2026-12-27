import { createContext, useCallback, useContext, useState } from 'react';
import { CheckCircle2, X } from 'lucide-react';

const OrderDeletionContext = createContext({
  pendingDeletions: [],
  registerPendingDeletion: () => {},
  syncPendingDeletions: () => Promise.resolve(),
});

/**
 * Legacy 15-minute order deletion timer removed.
 * Orders deleted by administrators are now immediately moved to the centralized Recycle Bin.
 */
export function OrderDeletionProvider({ children }) {
  const [feedbackToasts, setFeedbackToasts] = useState([]);

  const pushFeedbackToast = useCallback((message, isError = false) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setFeedbackToasts((prev) => [...prev.slice(-3), { id, message, isError }]);
    window.setTimeout(() => {
      setFeedbackToasts((prev) => prev.filter((item) => item.id !== id));
    }, 5000);
  }, []);

  const registerPendingDeletion = useCallback((payload) => {
    if (payload?.message) {
      pushFeedbackToast(payload.message, false);
    } else if (payload?.order_id) {
      pushFeedbackToast(`Order #${payload.order_id} moved to the Recycle Bin.`, false);
    }
    window.dispatchEvent(new CustomEvent('admin:order-deletion-updated', { detail: { type: 'moved_to_recycle_bin' } }));
  }, [pushFeedbackToast]);

  const syncPendingDeletions = useCallback(async () => {}, []);

  return (
    <OrderDeletionContext.Provider value={{ pendingDeletions: [], registerPendingDeletion, syncPendingDeletions }}>
      {children}
      {feedbackToasts.length > 0 && (
        <div className="fixed bottom-5 right-5 z-[95] flex w-[360px] max-w-[calc(100vw-2rem)] flex-col gap-2">
          {feedbackToasts.map((toast) => (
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
                onClick={() => setFeedbackToasts((prev) => prev.filter((item) => item.id !== toast.id))}
                aria-label="Dismiss notification"
                className="rounded p-1 text-linen/60 hover:text-white"
              >
                <X size={14} />
              </button>
            </div>
          ))}
        </div>
      )}
    </OrderDeletionContext.Provider>
  );
}

export function useOrderDeletion() {
  return useContext(OrderDeletionContext);
}
