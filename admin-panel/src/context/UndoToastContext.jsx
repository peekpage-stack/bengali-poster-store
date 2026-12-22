import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { CheckCircle2, LoaderCircle, Undo2, X } from 'lucide-react';
import api, { getApiErrorMessage } from '../services/api';
import { useAdminAuth } from './AdminAuthContext';

const UndoToastContext = createContext(null);
const DEFAULT_UNDO_SECONDS = 30;

export function UndoCountdown({ remainingSeconds }) {
  const secs = Math.max(0, Math.ceil(remainingSeconds));
  return <span className="font-mono font-bold text-terracotta-light">{secs}s</span>;
}

export function UndoNotification({ toast, remainingMs, onUndo, onDismiss }) {
  const progress = toast.error || toast.success
    ? 0
    : Math.min(100, Math.max(0, (remainingMs / toast.durationMs) * 100));
  const remainingSeconds = Math.max(0, Math.ceil(remainingMs / 1000));

  return (
    <section
      className="overflow-hidden rounded-xl border border-terracotta/40 bg-ink text-linen shadow-2xl animate-fade-in"
      role={toast.error ? 'alert' : 'status'}
      data-testid={`undo-toast-${toast.actionId}`}
    >
      <div className="flex items-center gap-3 p-4">
        {toast.undoing
          ? <LoaderCircle size={19} className="shrink-0 animate-spin text-terracotta" />
          : toast.error
            ? <X size={19} className="shrink-0 text-red-400" />
            : <CheckCircle2 size={19} className="shrink-0 text-terracotta" />}
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-white">{toast.message}</p>
          {!toast.error && !toast.success && (
            <p className="mt-1 text-xs text-linen/70">
              Undo available for <UndoCountdown remainingSeconds={remainingSeconds} />
            </p>
          )}
        </div>
        {!toast.error && !toast.success && (
          <button
            type="button"
            onClick={() => onUndo(toast)}
            disabled={toast.undoing || remainingSeconds <= 0}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-terracotta px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Undo2 size={14} /> Undo {remainingSeconds > 0 ? `${remainingSeconds}s` : ''}
          </button>
        )}
        <button
          type="button"
          onClick={() => onDismiss(toast.actionId)}
          aria-label="Dismiss notification"
          className="rounded p-1 text-linen/60 hover:text-white"
        >
          <X size={15} />
        </button>
      </div>
      {!toast.error && !toast.success && (
        <div className="h-1 bg-white/10">
          <div
            className="h-full bg-terracotta transition-[width] duration-200 linear"
            style={{ width: `${progress}%` }}
          />
        </div>
      )}
    </section>
  );
}

/**
 * Global PendingDeletionManager + 30-second server-authoritative Undo system.
 * - Syncs with GET /api/admin-portal/undo/pending/ on load, refresh, and login
 *   so countdown deadlines NEVER reset when refreshing or switching tabs.
 * - Uses server_now clock offset so local clock skew cannot extend expiry.
 */
export function UndoToastProvider({ children }) {
  const { admin } = useAdminAuth();
  const [toasts, setToasts] = useState([]);
  const [nowTick, setNowTick] = useState(() => Date.now());
  const clockOffsetRef = useRef(0);

  const dismiss = useCallback((actionId) => {
    setToasts((current) => current.filter((toast) => toast.actionId !== actionId));
  }, []);

  const syncPendingUndoActions = useCallback(async () => {
    if (!admin) {
      setToasts((current) => current.filter((t) => t.success || t.error));
      return;
    }
    try {
      const { data } = await api.get('/admin-portal/undo/pending/');
      if (data?.server_now) {
        const serverMs = new Date(data.server_now).getTime();
        if (Number.isFinite(serverMs)) {
          clockOffsetRef.current = serverMs - Date.now();
        }
      }
      const pending = Array.isArray(data?.results) ? data.results : [];
      setToasts((current) => {
        const feedbackOnly = current.filter((t) => t.success || t.error || t.undoing);
        const feedbackIds = new Set(feedbackOnly.map((t) => t.actionId));
        const serverToasts = pending
          .filter((item) => !feedbackIds.has(item.action_id))
          .map((item) => {
            const expiryMs = new Date(item.expiry_at).getTime();
            const durationMs = Math.max(1000, (Number(item.duration_seconds) || DEFAULT_UNDO_SECONDS) * 1000);
            return {
              actionId: item.action_id,
              message: item.message || 'Item deleted successfully.',
              durationMs,
              expiresAt: Number.isFinite(expiryMs)
                ? expiryMs
                : Date.now() + clockOffsetRef.current + (Number(item.expires_in_seconds) || DEFAULT_UNDO_SECONDS) * 1000,
              undoing: false,
            };
          });
        return [...feedbackOnly, ...serverToasts];
      });
      setNowTick(Date.now());
    } catch {
      // Background sync failure is silent; action interceptor still populates live toasts.
    }
  }, [admin]);

  useEffect(() => {
    syncPendingUndoActions();
  }, [syncPendingUndoActions]);

  useEffect(() => {
    const showUndoToast = (event) => {
      const { actionId, message, expiresInSeconds, expiryAt } = event.detail || {};
      if (!actionId) return;
      const secs = Math.max(1, Number(expiresInSeconds) || DEFAULT_UNDO_SECONDS);
      const durationMs = secs * 1000;
      const parsedExpiry = expiryAt ? new Date(expiryAt).getTime() : NaN;
      const estimatedServerNow = Date.now() + clockOffsetRef.current;
      const expiresAt = Number.isFinite(parsedExpiry) ? parsedExpiry : estimatedServerNow + durationMs;

      setToasts((current) => [
        ...current.filter((toast) => toast.actionId !== actionId),
        {
          actionId,
          message: message || 'Item deleted successfully.',
          durationMs,
          expiresAt,
          undoing: false,
        },
      ]);
      setNowTick(Date.now());
    };

    window.addEventListener('admin:undo-created', showUndoToast);
    return () => window.removeEventListener('admin:undo-created', showUndoToast);
  }, []);

  useEffect(() => {
    if (!toasts.length) return undefined;
    const timer = window.setInterval(() => {
      const estimatedServerNow = Date.now() + clockOffsetRef.current;
      setNowTick(Date.now());
      setToasts((current) => {
        let expiredAny = false;
        const next = current.filter((toast) => {
          if (toast.undoing) return true;
          const alive = toast.expiresAt > estimatedServerNow;
          if (!alive && !toast.success && !toast.error) expiredAny = true;
          return alive;
        });
        if (expiredAny) {
          window.dispatchEvent(new CustomEvent('admin:undo-expired'));
        }
        return next;
      });
    }, 250);
    return () => window.clearInterval(timer);
  }, [toasts.length]);

  const undo = async (toast) => {
    if (toast.undoing) return;
    setToasts((current) => current.map((item) => (
      item.actionId === toast.actionId ? { ...item, undoing: true } : item
    )));
    try {
      const { data } = await api.post(`/admin-portal/undo/${encodeURIComponent(toast.actionId)}/`);
      const successId = `done-${toast.actionId}`;
      setToasts((current) => [
        ...current.filter((item) => item.actionId !== toast.actionId),
        {
          actionId: successId,
          message: data?.message || 'Deletion undone successfully.',
          success: true,
          durationMs: 4000,
          expiresAt: Date.now() + clockOffsetRef.current + 4000,
          undoing: false,
        },
      ]);
      window.dispatchEvent(new CustomEvent('admin:undo-completed', { detail: { actionId: toast.actionId } }));
    } catch (error) {
      const message = getApiErrorMessage(error, 'Could not undo this action.');
      setToasts((current) => current.map((item) => (
        item.actionId === toast.actionId
          ? {
            ...item,
            message,
            error: true,
            undoing: false,
            expiresAt: Date.now() + clockOffsetRef.current + 5000,
          }
          : item
      )));
    }
  };

  const estimatedServerNow = nowTick + clockOffsetRef.current;

  return (
    <UndoToastContext.Provider value={{ dismiss, syncPendingUndoActions, pendingCount: toasts.filter((t) => !t.error && !t.success).length }}>
      {children}
      <div className="fixed bottom-5 right-5 z-[100] flex w-[min(28rem,calc(100vw-2.5rem))] flex-col gap-3 print:hidden" aria-live="polite">
        {toasts.map((toast) => (
          <UndoNotification
            key={toast.actionId}
            toast={toast}
            remainingMs={Math.max(0, toast.expiresAt - estimatedServerNow)}
            onUndo={undo}
            onDismiss={dismiss}
          />
        ))}
      </div>
    </UndoToastContext.Provider>
  );
}

export const useUndoToast = () => useContext(UndoToastContext);
