import { useEffect, useState } from 'react';
import { RefreshCw, X } from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';
import { ORDER_STATUS_LABELS, formatAdminOrderAmount, formatAdminOrderDate } from '../data/orderStatus';
import { StatusBadge } from './OrderRow';

function getLoadError(error) {
  if (error.response?.status === 404) return 'This order could not be found.';
  if (error.response?.status === 401 || error.response?.status === 403) return 'Your administrator session is not authorized to view this order.';
  return getApiErrorMessage(error, 'The order details could not be loaded.');
}

export default function OrderDetailsModal({ orderId, reloadVersion, onClose, onEdit }) {
  const [order, setOrder] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    adminOrdersApi.getById(orderId)
      .then((data) => {
        if (active) setOrder(data);
      })
      .catch((requestError) => {
        if (active) setError(getLoadError(requestError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [orderId, reloadVersion, retry]);

  return (
    <div className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-ink/50 p-3 py-8 sm:p-6" role="presentation">
      <section
        className="my-auto w-full max-w-4xl rounded-xl border border-line bg-white shadow-xl"
        role="dialog"
        aria-modal="true"
        aria-labelledby="order-details-title"
      >
        <header className="flex items-start justify-between gap-4 border-b border-line p-5 sm:p-6">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-terracotta">Order fulfilment</p>
            <h2 id="order-details-title" className="mt-1 text-2xl">Order #{orderId}</h2>
          </div>
          <button type="button" className="rounded p-2 text-muted hover:bg-sand" onClick={onClose} aria-label="Close order details">
            <X size={20} />
          </button>
        </header>

        <div className="max-h-[75vh] overflow-y-auto p-5 sm:p-6">
          {loading && <p className="py-12 text-center text-sm text-muted" role="status">Loading current order details…</p>}
          {!loading && error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
              <p>{error}</p>
              <button type="button" className="btn btn-outline btn-sm mt-3" onClick={() => setRetry((value) => value + 1)}>
                <RefreshCw size={14} /> Retry
              </button>
            </div>
          )}

          {!loading && !error && order && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold">{order.customer_name || order.full_name}</p>
                  <p className="text-xs text-muted">Recipient: {order.full_name}</p>
                  <p className="break-all text-xs text-muted">{order.customer_email}</p>
                  <p className="mt-1 text-xs text-muted">Placed {formatAdminOrderDate(order.created_at)}</p>
                </div>
                <div className="text-right">
                  <StatusBadge status={order.status} />
                  <p className="mt-2 font-semibold">{formatAdminOrderAmount(order.total_amount)}</p>
                </div>
              </div>

              <section className="mt-6">
                <h3 className="text-lg">Purchased items</h3>
                <div className="mt-2 divide-y divide-line rounded-lg border border-line">
                  {(order.items || []).map((item) => (
                    <article key={item.id} className="flex min-w-0 flex-wrap items-center justify-between gap-3 p-3">
                      <div className="min-w-0">
                        <p className="break-words text-sm font-medium">{item.poster_title || item.poster_details?.title || 'Poster'}</p>
                        {item.poster_details?.bengali_title && <p className="break-words text-sm">{item.poster_details.bengali_title}</p>}
                        <p className="mt-1 text-xs text-muted">{item.size} · {item.frame_type} · Qty {item.quantity}</p>
                      </div>
                      <div className="text-right text-xs">
                        <p>{formatAdminOrderAmount(item.price)} each</p>
                        <p className="mt-1 font-semibold">{formatAdminOrderAmount(item.line_subtotal)}</p>
                      </div>
                    </article>
                  ))}
                </div>
              </section>

              <div className="mt-6 grid gap-5 md:grid-cols-2">
                <section>
                  <h3 className="text-lg">Shipping information</h3>
                  <div className="mt-2 break-words rounded-lg border border-line p-3 text-sm">
                    <p>{order.full_name}</p>
                    <p>{order.phone}</p>
                    <p>{order.address}</p>
                    <p>{order.city} · {order.pincode}</p>
                  </div>
                </section>
                <section>
                  <h3 className="text-lg">Delivery details</h3>
                  <div className="mt-2 space-y-2 rounded-lg border border-line p-3 text-sm">
                    <p><span className="text-muted">Courier:</span> {order.courier_name || 'Not assigned'}</p>
                    <p className="break-all"><span className="text-muted">Tracking:</span> {order.tracking_number || 'Not assigned'}</p>
                    <p><span className="text-muted">Customer note:</span> {order.delivery_notes || 'None'}</p>
                    <p><span className="text-muted">Internal note:</span> {order.internal_notes || 'None'}</p>
                    {order.cancellation_reason && <p><span className="text-muted">Cancellation reason:</span> {order.cancellation_reason}</p>}
                    {order.cancelled_at && <p><span className="text-muted">Cancelled:</span> {formatAdminOrderDate(order.cancelled_at)}</p>}
                    {order.status === 'CANCELLED' && (
                      <p className="text-xs text-muted">
                        Inventory restoration: {order.inventory_restored ? 'Recorded' : 'Not recorded; reconciliation may be required'}.
                      </p>
                    )}
                  </div>
                </section>
              </div>

              <section className="mt-6">
                <h3 className="text-lg">Verified status history</h3>
                {order.status_history?.length ? (
                  <ol className="mt-2 space-y-2">
                    {order.status_history.map((event) => (
                      <li key={event.id} className="rounded-lg border border-line p-3 text-sm">
                        <div className="flex flex-wrap justify-between gap-2">
                          <span className="font-semibold">
                            {event.previous_status
                              ? `${ORDER_STATUS_LABELS[event.previous_status] || event.previous_status} → ${ORDER_STATUS_LABELS[event.new_status] || event.new_status}`
                              : ORDER_STATUS_LABELS[event.new_status] || event.new_status}
                          </span>
                          <time className="text-xs text-muted">{formatAdminOrderDate(event.changed_at)}</time>
                        </div>
                        <p className="mt-1 text-xs text-muted">
                          {event.actor_type === 'ADMIN' ? `Administrator ${event.changed_by}` : event.actor_type}
                        </p>
                        {event.customer_visible_note && <p className="mt-2 break-words">{event.customer_visible_note}</p>}
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="mt-2 rounded-lg bg-paper p-3 text-xs text-muted">
                    No historical status events are recorded for this legacy order.
                  </p>
                )}
              </section>

              <div className="mt-6 flex flex-wrap justify-end gap-2 border-t border-line pt-4">
                {order.status !== 'CANCELLED' && (
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => onEdit(order)}>
                    Update delivery
                  </button>
                )}
                <button type="button" className="btn btn-outline btn-sm" onClick={onClose}>Close</button>
              </div>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
