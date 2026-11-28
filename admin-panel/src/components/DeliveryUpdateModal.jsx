import { useMemo, useState } from 'react';
import { X } from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';
import { ORDER_STATUS_LABELS, ORDER_STATUS_OPTIONS, formatAdminOrderDate } from '../data/orderStatus';

export default function DeliveryUpdateModal({ order: initialOrder, onClose, onUpdated }) {
  const [order, setOrder] = useState(initialOrder);
  const [status, setStatus] = useState(initialOrder.status);
  const [courierName, setCourierName] = useState(initialOrder.courier_name || '');
  const [trackingNumber, setTrackingNumber] = useState(initialOrder.tracking_number || '');
  const [deliveryNotes, setDeliveryNotes] = useState(initialOrder.delivery_notes || '');
  const [internalNotes, setInternalNotes] = useState(initialOrder.internal_notes || '');
  const [cancellationReason, setCancellationReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [conflictOrder, setConflictOrder] = useState(null);
  const [auditWarning, setAuditWarning] = useState('');
  const isCancellation = status === 'CANCELLED' && order.status !== 'CANCELLED';
  const options = useMemo(() => (
    [...new Set([order.status, ...(order.allowed_next_statuses || [])])]
      .map((value) => [value, ORDER_STATUS_LABELS[value] || value])
  ), [order]);
  const canSave = !saving && !conflictOrder && !(isCancellation && !order.inventory_deducted);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');
    setFieldErrors({});
    setSaving(true);
    const payload = {
      expected_updated_at: order.updated_at,
      status,
      courier_name: courierName,
      tracking_number: trackingNumber,
      delivery_notes: deliveryNotes,
      internal_notes: internalNotes,
    };
    if (isCancellation) payload.cancellation_reason = cancellationReason;

    try {
      const result = await adminOrdersApi.updateDelivery(order.id, payload);
      setOrder(result.order);
      setStatus(result.order.status);
      setSuccess('The order update was saved.');
      setAuditWarning(result.audit?.recorded === false ? result.audit.warning : '');
      onUpdated(result);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'The order update could not be completed.'));
      setFieldErrors(getApiFieldErrors(requestError));
      if (
        requestError.response?.status === 409
        && requestError.response.data?.code === 'stale_order'
        && requestError.response.data?.current_order
      ) {
        setConflictOrder(requestError.response.data.current_order);
      }
    } finally {
      setSaving(false);
    }
  };

  const reviewLatest = async () => {
    setSaving(true);
    setError('');
    try {
      const latest = await adminOrdersApi.getById(order.id);
      setOrder(latest);
      setStatus(latest.status);
      setConflictOrder(null);
      setFieldErrors({});
      onUpdated({ order: latest, audit: { not_required: true } });
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'The latest order could not be retrieved.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6" role="presentation">
      <section
        className="my-auto w-full max-w-2xl rounded-xl border border-line bg-white shadow-xl"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delivery-update-title"
      >
        <header className="flex items-start justify-between gap-4 border-b border-line p-5 sm:p-6">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-terracotta">Fulfilment update</p>
            <h2 id="delivery-update-title" className="mt-1 text-2xl">Order #{order.id}</h2>
          </div>
          <button type="button" className="rounded p-2 text-muted hover:bg-sand" onClick={onClose} aria-label="Close delivery update">
            <X size={20} />
          </button>
        </header>

        <form onSubmit={submit} className="max-h-[78vh] space-y-4 overflow-y-auto p-5 sm:p-6">
          {error && <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800" role="alert">{error}</p>}
          {success && <p className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900" role="status">{success}</p>}
          {conflictOrder && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950" role="alert">
              <p className="font-semibold">This order changed while you were editing.</p>
              <p className="mt-1">
                Latest saved status: {ORDER_STATUS_LABELS[conflictOrder.status] || conflictOrder.status}
                {' · '}Updated {formatAdminOrderDate(conflictOrder.updated_at)}.
              </p>
              <button type="button" className="btn btn-outline btn-sm mt-3" disabled={saving} onClick={reviewLatest}>
                Load latest and keep my notes
              </button>
              <p className="mt-2 text-xs">Review the current order before submitting again. Your unsaved delivery fields and reason are retained.</p>
            </div>
          )}
          {auditWarning && <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950" role="alert">{auditWarning}</p>}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="order-status">Status</label>
              <select id="order-status" className="field" value={status} onChange={(event) => setStatus(event.target.value)} disabled={saving}>
                {options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              {fieldErrors.status && <p className="mt-1 text-xs text-red-700">{fieldErrors.status}</p>}
            </div>
            <div>
              <label className="label" htmlFor="courier-name">Courier partner</label>
              <input id="courier-name" className="field" maxLength="100" value={courierName} onChange={(event) => setCourierName(event.target.value)} disabled={saving} />
              {fieldErrors.courier_name && <p className="mt-1 text-xs text-red-700">{fieldErrors.courier_name}</p>}
            </div>
          </div>

          <div>
            <label className="label" htmlFor="tracking-number">Tracking number</label>
            <input id="tracking-number" className="field" maxLength="100" value={trackingNumber} onChange={(event) => setTrackingNumber(event.target.value)} disabled={saving} />
            {fieldErrors.tracking_number && <p className="mt-1 text-xs text-red-700">{fieldErrors.tracking_number}</p>}
          </div>

          <div>
            <label className="label" htmlFor="delivery-notes">Customer-visible delivery note</label>
            <textarea id="delivery-notes" className="field min-h-20" maxLength="1000" value={deliveryNotes} onChange={(event) => setDeliveryNotes(event.target.value)} disabled={saving} />
            {fieldErrors.delivery_notes && <p className="mt-1 text-xs text-red-700">{fieldErrors.delivery_notes}</p>}
          </div>

          <div>
            <label className="label" htmlFor="internal-notes">Internal administrator note</label>
            <textarea id="internal-notes" className="field min-h-20" maxLength="5000" value={internalNotes} onChange={(event) => setInternalNotes(event.target.value)} disabled={saving} />
            {fieldErrors.internal_notes && <p className="mt-1 text-xs text-red-700">{fieldErrors.internal_notes}</p>}
          </div>

          {isCancellation && (
            <section className="rounded-lg border border-red-300 bg-red-50 p-4">
              <h3 className="font-semibold text-red-900">Confirm cancellation · terminal action</h3>
              <p className="mt-1 text-sm text-red-900">
                Order #{order.id} is currently {ORDER_STATUS_LABELS[order.status] || order.status}. Eligible cancellation restores the recorded deducted inventory once; it is not a payment refund.
              </p>
              {!order.inventory_deducted && (
                <p className="mt-2 text-sm font-semibold text-red-900">
                  Inventory deduction cannot be verified for this order. Reconcile inventory before cancellation; automatic restocking is disabled.
                </p>
              )}
              <ul className="mt-2 list-inside list-disc text-xs text-red-900">
                {(order.items || []).map((item) => (
                  <li key={item.id}>{item.poster_title || item.poster_details?.title || 'Poster'} — quantity {item.quantity}</li>
                ))}
              </ul>
              <label className="label mt-3 text-red-900" htmlFor="cancellation-reason">Required cancellation reason</label>
              <textarea
                id="cancellation-reason"
                className="field min-h-20"
                maxLength="1000"
                value={cancellationReason}
                onChange={(event) => setCancellationReason(event.target.value)}
                disabled={saving}
                required
              />
              {fieldErrors.cancellation_reason && <p className="mt-1 text-xs text-red-800">{fieldErrors.cancellation_reason}</p>}
            </section>
          )}

          <p className="text-xs text-muted">Purchased quantities, historical prices, order totals, owner and shipping address cannot be edited here.</p>

          <footer className="flex flex-wrap justify-end gap-2 border-t border-line pt-4">
            <button type="button" className="btn btn-outline btn-sm" onClick={onClose} disabled={saving}>Back</button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={!canSave}>
              {saving ? 'Saving…' : isCancellation ? 'Confirm cancellation' : 'Save update'}
            </button>
          </footer>
        </form>
      </section>
    </div>
  );
}
