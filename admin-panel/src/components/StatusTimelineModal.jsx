import { useState, useEffect } from 'react';
import { X, History, User, Clock, ArrowRight, FileText } from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { ORDER_STATUS_LABELS } from '../data/orderStatus';

export default function StatusTimelineModal({ order, onClose }) {
  const [history, setHistory] = useState(order.status_history || []);
  const [loading, setLoading] = useState(!order.status_history);
  const [error, setError] = useState('');

  useEffect(() => {
    let isMounted = true;
    async function fetchHistory() {
      try {
        const data = await adminOrdersApi.getOrderHistory(order.rawId || order.id);
        if (isMounted) {
          setHistory(Array.isArray(data) ? data : data.status_history || []);
        }
      } catch (err) {
        if (isMounted) {
          setError('Could not load status timeline.');
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    }
    if (!order.status_history) {
      fetchHistory();
    }
    return () => {
      isMounted = false;
    };
  }, [order]);

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6 backdrop-blur-xs" role="presentation">
      <div className="relative w-full max-w-lg rounded-lg border border-line bg-paper p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2">
            <History className="h-5 w-5 text-terracotta" />
            <div>
              <h3 className="font-serif text-lg font-bold text-ink">Order Status History</h3>
              <p className="text-xs text-muted">Order #{order.rawId || order.id} · {order.customer || order.full_name}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded p-1 text-muted hover:bg-sand hover:text-ink transition-colors"
            aria-label="Close"
          >
            <X size={18} />
          </button>
        </div>

        <div className="mt-4 max-h-[460px] overflow-y-auto pr-1">
          {loading ? (
            <p className="py-8 text-center text-sm text-muted">Loading status timeline...</p>
          ) : error ? (
            <p className="py-8 text-center text-sm text-danger">{error}</p>
          ) : history.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted">No historical status transitions recorded yet.</p>
          ) : (
            <div className="relative pl-6 space-y-6 before:absolute before:bottom-2 before:left-[11px] before:top-2 before:w-0.5 before:bg-line">
              {history.map((item, idx) => {
                const prev = item.previous_status;
                const next = item.new_status;
                const changedDate = new Date(item.changed_at);
                const formattedDate = Number.isNaN(changedDate.getTime())
                  ? item.changed_at
                  : changedDate.toLocaleString('en-IN', {
                      day: 'numeric',
                      month: 'short',
                      year: 'numeric',
                      hour: '2-digit',
                      minute: '2-digit',
                    });

                return (
                  <div key={item.id || idx} className="relative">
                    {/* Timeline bullet dot */}
                    <div className="absolute -left-[19px] top-1.5 h-3 w-3 rounded-full border-2 border-paper bg-terracotta" />

                    <div className="rounded border border-line bg-linen/50 p-3.5">
                      <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                        {prev ? (
                          <>
                            <span className="text-muted">{ORDER_STATUS_LABELS[prev] || prev}</span>
                            <ArrowRight size={13} className="text-muted" />
                          </>
                        ) : null}
                        <span className="text-terracotta">{ORDER_STATUS_LABELS[next] || next}</span>
                      </div>

                      <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-muted">
                        <span className="flex items-center gap-1">
                          <User size={12} />
                          {item.changed_by || 'System'} ({item.actor_type || 'ADMIN'})
                        </span>
                        <span className="flex items-center gap-1">
                          <Clock size={12} />
                          {formattedDate}
                        </span>
                      </div>

                      {item.customer_visible_note && (
                        <div className="mt-2.5 flex items-start gap-1.5 rounded bg-sand/60 p-2 text-xs text-ink/90">
                          <FileText size={13} className="shrink-0 text-muted mt-0.5" />
                          <span>{item.customer_visible_note}</span>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="mt-6 flex justify-end border-t border-line pt-3">
          <button
            type="button"
            onClick={onClose}
            className="rounded border border-line px-4 py-2 text-sm font-medium text-ink hover:bg-sand transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
