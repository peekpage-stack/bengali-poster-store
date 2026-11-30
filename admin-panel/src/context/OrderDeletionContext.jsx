import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { CheckCircle2, Clock, LoaderCircle, Undo2, X } from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';
import { useAdminAuth } from './AdminAuthContext';

const OrderDeletionContext = createContext(null);
const TOTAL_WINDOW_SECONDS = 15 * 60;

function formatCountdown(remainingSeconds) {
  const safeSeconds = Math.max(0, Math.floor(remainingSeconds));
  const mins = Math.floor(safeSeconds / 60);
  const secs = safeSeconds % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export function OrderDeletionProvider({ children }) {
  const { admin } = useAdminAuth();
  const [pendingDeletions, setPendingDeletions] = useState([]);
  const [cancellingIds, setCancellingIds] = useState({});
  const [feedbackToasts, setFeedbackToasts] = useState([]);
  const [nowTick, setNowTick] = useState(() => Date.now());
  const clockOffsetRef = useRef(0);
  const finalizingRef = useRef(false);

  const canManageOrders = Boolean(
    admin && (admin.admin_role === 'super_admin' || admin.permissions?.includes('orders'))
  );

  const pushFeedbackToast = useCallback((message, isError = false) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setFeedbackToasts((prev) => [...prev, { id, message, isError }]);
    window.setTimeout(() => {
      setFeedbackToasts((prev) => prev.filter((item) => item.id !== id));
    }, 5000);
  }, []);

  const syncPendingDeletions = useCallback(async () => {
    if (!canManageOrders) {
      setPendingDeletions([]);
      return;
    }
    try {
      const data = await adminOrdersApi.getPendingDeletions();
      if (data?.server_now) {
        const serverMs = new Date(data.server_now).getTime();
        if (Number.isFinite(serverMs)) {
          clockOffsetRef.current = serverMs - Date.now();
        }
      }
      const results = Array.isArray(data?.results) ? data.results : [];
      setPendingDeletions(results);
    } catch {
      // Silent background sync failure; next poll or user action will resync.
    }
  }, [canManageOrders]);

  // Initial sync on login / page load / refresh
  useEffect(() => {
    syncPendingDeletions();
  }, [syncPendingDeletions]);

  // 1-second ticker synchronized with backend expiration timestamps
  useEffect(() => {
    if (!pendingDeletions.length) return undefined;
    const timer = window.setInterval(() => {
      const estimatedServerNow = Date.now() + clockOffsetRef.current;
      setNowTick(Date.now());

      const hasExpired = pendingDeletions.some((item) => {
        const scheduledMs = new Date(item.deletion_scheduled_for).getTime();
        return Number.isFinite(scheduledMs) && estimatedServerNow >= scheduledMs;
      });

      if (hasExpired && !finalizingRef.current) {
        finalizingRef.current = true;
        syncPendingDeletions()
          .then(() => {
            window.dispatchEvent(new CustomEvent('admin:order-deletion-updated', { detail: { type: 'finalized' } }));
          })
          .finally(() => {
            finalizingRef.current = false;
          });
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [pendingDeletions, syncPendingDeletions]);

  const registerPendingDeletion = useCallback((payload) => {
    if (!payload?.order_id || !payload?.deletion_scheduled_for) return;
    if (payload.server_now) {
      const serverMs = new Date(payload.server_now).getTime();
      if (Number.isFinite(serverMs)) {
        clockOffsetRef.current = serverMs - Date.now();
      }
    }
    setPendingDeletions((current) => {
      const filtered = current.filter((item) => item.order_id !== payload.order_id);
      return [...filtered, payload].sort(
        (a, b) => new Date(a.deletion_scheduled_for).getTime() - new Date(b.deletion_scheduled_for).getTime()
      );
    });
    setNowTick(Date.now());
  }, []);

  const cancelDeletion = useCallback(async (orderId) => {
    setCancellingIds((prev) => ({ ...prev, [orderId]: true }));
    try {
      const data = await adminOrdersApi.cancelOrderDeletion(orderId);
      setPendingDeletions((current) => current.filter((item) => item.order_id !== orderId));
      pushFeedbackToast(data?.message || `Deletion cancelled for Order #${orderId}.`);
      window.dispatchEvent(
        new CustomEvent('admin:order-deletion-updated', { detail: { type: 'cancelled', orderId } })
      );
      return data;
    } catch (error) {
      const message = getApiErrorMessage(error, 'Could not cancel order deletion.');
      pushFeedbackToast(message, true);
      await syncPendingDeletions();
      throw error;
    } finally {
      setCancellingIds((prev) => {
        const next = { ...prev };
        delete next[orderId];
        return next;
      });
    }
  }, [pushFeedbackToast, syncPendingDeletions]);

  const estimatedServerNow = nowTick + clockOffsetRef.current;

  return (
    <OrderDeletionContext.Provider
      value={{
        pendingDeletions,
        registerPendingDeletion,
        cancelDeletion,
        syncPendingDeletions,
      }}
    >
      {children}

      {(pendingDeletions.length > 0 || feedbackToasts.length > 0) && (
        <div
          className="fixed bottom-5 left-5 z-[95] flex w-[min(28rem,calc(100vw-2.5rem))] flex-col gap-3 print:hidden"
          aria-live="polite"
        >
          {feedbackToasts.map((toast) => (
            <section
              key={toast.id}
              className={`flex items-center gap-3 rounded-xl border p-4 shadow-2xl ${
                toast.isError
                  ? 'border-danger/40 bg-red-950 text-white'
                  : 'border-emerald-500/40 bg-ink text-linen'
              }`}
              role={toast.isError ? 'alert' : 'status'}
            >
              {toast.isError ? (
                <X size={18} className="shrink-0 text-red-300" />
              ) : (
                <CheckCircle2 size={18} className="shrink-0 text-emerald-400" />
              )}
              <p className="min-w-0 flex-1 text-xs font-medium text-white">{toast.message}</p>
            </section>
          ))}

          {pendingDeletions.map((item) => {
            const scheduledMs = new Date(item.deletion_scheduled_for).getTime();
            const remainingSeconds = Math.max(0, Math.ceil((scheduledMs - estimatedServerNow) / 1000));
            const progressPct = Math.min(100, Math.max(0, (remainingSeconds / TOTAL_WINDOW_SECONDS) * 100));
            const isCancelling = Boolean(cancellingIds[item.order_id]);

            return (
              <section
                key={item.order_id}
                className="overflow-hidden rounded-xl border border-terracotta/40 bg-ink text-linen shadow-2xl"
                role="status"
                data-testid={`pending-order-deletion-${item.order_id}`}
              >
                <div className="flex items-start gap-3 p-4">
                  <Clock size={19} className="mt-0.5 shrink-0 text-terracotta-light" />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-white">
                      Order {item.display_id || `#${item.order_id}`} scheduled for deletion
                    </p>
                    <p className="mt-0.5 text-xs text-linen/80">
                      Time remaining:{' '}
                      <span className="font-mono font-bold text-terracotta-light">
                        {formatCountdown(remainingSeconds)}
                      </span>
                    </p>
                    {item.deletion_scheduled_for_ist && (
                      <p className="mt-0.5 text-[11px] text-linen/60">
                        Deletes at {item.deletion_scheduled_for_ist}
                      </p>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => cancelDeletion(item.order_id)}
                    disabled={isCancelling || remainingSeconds <= 0}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-terracotta px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {isCancelling ? (
                      <>
                        <LoaderCircle size={14} className="animate-spin" /> Cancelling...
                      </>
                    ) : (
                      <>
                        <Undo2 size={14} /> Cancel Deletion
                      </>
                    )}
                  </button>
                </div>
                <div className="h-1 w-full bg-linen/15">
                  <div
                    className="h-full bg-terracotta transition-[width] duration-1000 linear"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
              </section>
            );
          })}
        </div>
      )}
    </OrderDeletionContext.Provider>
  );
}

export function useOrderDeletion() {
  const ctx = useContext(OrderDeletionContext);
  if (!ctx) {
    throw new Error('useOrderDeletion must be used inside OrderDeletionProvider');
  }
  return ctx;
}
