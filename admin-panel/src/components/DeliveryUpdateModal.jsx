import { useMemo, useState } from 'react';
import { X, CreditCard, Truck, ShieldAlert, Copy, Check, Bell } from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';
import {
  ORDER_STATUS_LABELS,
  ORDER_STATUS_OPTIONS,
  PAYMENT_STATUS_OPTIONS,
  formatAdminOrderDate,
} from '../data/orderStatus';

export default function DeliveryUpdateModal({ order: initialOrder, onClose, onUpdated }) {
  const [order, setOrder] = useState(initialOrder);
  const [status, setStatus] = useState(initialOrder.status);
  const [paymentStatus, setPaymentStatus] = useState(initialOrder.payment_status || initialOrder.paymentStatus || 'PENDING');
  const [courierName, setCourierName] = useState(initialOrder.courier_name || '');
  const [trackingNumber, setTrackingNumber] = useState(initialOrder.tracking_number || '');
  const [trackingUrl, setTrackingUrl] = useState(initialOrder.tracking_url || '');
  const [dispatchDate, setDispatchDate] = useState(initialOrder.dispatch_date || initialOrder.dispatchDate || '');
  const [deliveryNotes, setDeliveryNotes] = useState(initialOrder.delivery_notes || '');
  const [internalNotes, setInternalNotes] = useState(initialOrder.internal_notes || '');
  const [cancellationReason, setCancellationReason] = useState('');
  const [notifyCustomer, setNotifyCustomer] = useState(false);
  const [copied, setCopied] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [notificationMsg, setNotificationMsg] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [conflictOrder, setConflictOrder] = useState(null);
  const [auditWarning, setAuditWarning] = useState('');

  const isCancellation = status === 'CANCELLED' && order.status !== 'CANCELLED';

  const handleCopyAwb = async () => {
    if (!trackingNumber) return;
    try {
      await navigator.clipboard.writeText(trackingNumber);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const options = useMemo(() => {
    const list = [...new Set([order.status, ...(order.allowed_next_statuses || [])])];
    return list.map((value) => [value, ORDER_STATUS_LABELS[value] || value]);
  }, [order]);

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
      payment_status: paymentStatus,
      courier_name: courierName,
      tracking_number: trackingNumber,
      tracking_url: trackingUrl,
      dispatch_date: dispatchDate || null,
      delivery_notes: deliveryNotes,
      internal_notes: internalNotes,
      notify_customer: notifyCustomer,
    };
    if (isCancellation) payload.cancellation_reason = cancellationReason;

    try {
      const result = await adminOrdersApi.updateDelivery(order.id, payload);
      setOrder(result.order);
      setStatus(result.order.status);
      setPaymentStatus(result.order.payment_status || paymentStatus);
      setSuccess('The order update was saved.');
      if (result.notification) {
        setNotificationMsg(
          result.notification.success
            ? `Customer notification confirmed sent to ${result.notification.recipient}.`
            : `Notification notice: ${result.notification.error}`
        );
      }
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
      setPaymentStatus(latest.payment_status || 'PENDING');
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
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6 backdrop-blur-xs" role="presentation">
      <section
        className="my-auto w-full max-w-2xl rounded-xl border border-line bg-white shadow-xl overflow-hidden"
        role="dialog"
        aria-modal="true"
        aria-labelledby="delivery-update-title"
      >
        <header className="flex items-start justify-between gap-4 border-b border-line bg-sand/20 p-5 sm:p-6">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-terracotta">Fulfilment update</p>
            <h2 id="delivery-update-title" className="font-serif text-2xl font-semibold text-ink mt-0.5">Order #{order.id}</h2>
          </div>
          <button type="button" className="rounded-lg p-2 text-muted hover:bg-sand transition-colors" onClick={onClose} aria-label="Close delivery update">
            <X size={20} />
          </button>
        </header>

        <form onSubmit={submit} className="max-h-[78vh] space-y-4 overflow-y-auto p-5 sm:p-6">
          {error && <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800" role="alert">{error}</p>}
          {success && <p className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900" role="status">{success}</p>}
          {notificationMsg && <p className="rounded-lg border border-sky-200 bg-sky-50 p-3 text-xs text-sky-900">{notificationMsg}</p>}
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

          {/* Statuses Grid (Order Status & Payment Status) */}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="order-status">Order Status</label>
              <select id="order-status" className="field" value={status} onChange={(event) => setStatus(event.target.value)} disabled={saving}>
                {options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              {fieldErrors.status && <p className="mt-1 text-xs text-red-700">{fieldErrors.status}</p>}
            </div>

            <div>
              <label className="label" htmlFor="payment-status">Payment Status</label>
              <select id="payment-status" className="field" value={paymentStatus} onChange={(event) => setPaymentStatus(event.target.value)} disabled={saving}>
                {PAYMENT_STATUS_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
              {fieldErrors.payment_status && <p className="mt-1 text-xs text-red-700">{fieldErrors.payment_status}</p>}
            </div>
          </div>

          {/* Logistics Fields */}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="courier-name">Courier partner</label>
              <input id="courier-name" className="field" maxLength="100" placeholder="e.g. Blue Dart, Delhivery, Ecom Express" value={courierName} onChange={(event) => setCourierName(event.target.value)} disabled={saving} />
              {fieldErrors.courier_name && <p className="mt-1 text-xs text-red-700">{fieldErrors.courier_name}</p>}
            </div>

            <div>
              <label className="label" htmlFor="tracking-number">AWB / Tracking number</label>
              <div className="relative flex items-center">
                <input id="tracking-number" className="field font-mono pr-16" maxLength="100" placeholder="e.g. BLU123456789" value={trackingNumber} onChange={(event) => setTrackingNumber(event.target.value)} disabled={saving} />
                {trackingNumber && (
                  <button
                    type="button"
                    onClick={handleCopyAwb}
                    className="absolute right-1 px-2 py-1 text-xs font-medium rounded bg-sand hover:bg-line text-ink transition-colors flex items-center gap-1"
                    title="Copy AWB Number"
                  >
                    {copied ? <Check size={12} className="text-emerald-600" /> : <Copy size={12} />}
                    <span>{copied ? 'Copied' : 'Copy'}</span>
                  </button>
                )}
              </div>
              {fieldErrors.tracking_number && <p className="mt-1 text-xs text-red-700">{fieldErrors.tracking_number}</p>}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="tracking-url">Deep-link Courier Tracking URL (Optional)</label>
              <input id="tracking-url" type="url" className="field" placeholder="https://tracking.bluedart.com/..." value={trackingUrl} onChange={(event) => setTrackingUrl(event.target.value)} disabled={saving} />
              {fieldErrors.tracking_url && <p className="mt-1 text-xs text-red-700">{fieldErrors.tracking_url}</p>}
            </div>

            <div>
              <label className="label" htmlFor="dispatch-date">Dispatch Date</label>
              <input id="dispatch-date" type="date" className="field" value={dispatchDate} onChange={(event) => setDispatchDate(event.target.value)} disabled={saving} />
            </div>
          </div>

          <div>
            <label className="flex items-center gap-2 rounded border border-line bg-linen/50 p-2.5 cursor-pointer">
              <input type="checkbox" checked={notifyCustomer} onChange={(e) => setNotifyCustomer(e.target.checked)} className="rounded border-line text-terracotta focus:ring-terracotta" />
              <span className="flex items-center gap-1.5 text-xs font-semibold text-ink">
                <Bell size={13} className="text-terracotta" />
                Send customer shipping notification upon save
              </span>
            </label>
          </div>

          <div>
            <label className="label" htmlFor="delivery-notes">Customer-visible delivery note</label>
            <textarea id="delivery-notes" className="field min-h-20" maxLength="1000" placeholder="Note visible to customer on tracking page..." value={deliveryNotes} onChange={(event) => setDeliveryNotes(event.target.value)} disabled={saving} />
            {fieldErrors.delivery_notes && <p className="mt-1 text-xs text-red-700">{fieldErrors.delivery_notes}</p>}
          </div>

          <div>
            <label className="label" htmlFor="internal-notes">Internal administrator note</label>
            <textarea id="internal-notes" className="field min-h-20" maxLength="5000" placeholder="Private notes for packaging and warehouse inspection..." value={internalNotes} onChange={(event) => setInternalNotes(event.target.value)} disabled={saving} />
            {fieldErrors.internal_notes && <p className="mt-1 text-xs text-red-700">{fieldErrors.internal_notes}</p>}
          </div>

          {isCancellation && (
            <section className="rounded-lg border border-red-300 bg-red-50 p-4">
              <h3 className="font-semibold text-red-900 flex items-center gap-1.5">
                <ShieldAlert size={16} /> Confirm cancellation · terminal action
              </h3>
              <p className="mt-1 text-sm text-red-900">
                Order #{order.id} is currently {ORDER_STATUS_LABELS[order.status] || order.status}. Cancellation restores the recorded deducted inventory; it does not issue an automatic payment refund.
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
              <label className="label mt-3 text-red-900" htmlFor="cancellation-reason">Required cancellation reason *</label>
              <textarea
                id="cancellation-reason"
                className="field min-h-20"
                maxLength="1000"
                placeholder="Reason customer or warehouse cancelled this order..."
                value={cancellationReason}
                onChange={(event) => setCancellationReason(event.target.value)}
                disabled={saving}
                required
              />
              {fieldErrors.cancellation_reason && <p className="mt-1 text-xs text-red-800">{fieldErrors.cancellation_reason}</p>}
            </section>
          )}

          <p className="text-xs text-muted">Purchased quantities, historical prices, order totals, and shipping address cannot be modified here.</p>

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
