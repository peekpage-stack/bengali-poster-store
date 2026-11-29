import { useState, useMemo } from 'react';
import { X, CheckCircle2, AlertTriangle, Bell, Clock, AlertCircle } from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';
import { ORDER_STATUS_LABELS } from '../data/orderStatus';

const STATUS_OPTIONS = [
  ['PENDING', 'Order Placed'],
  ['CONFIRMED', 'Confirmed'],
  ['PROCESSING', 'Processing & Printing'],
  ['PACKED', 'Packed'],
  ['SHIPPED', 'Dispatched / In Transit'],
  ['OUT_FOR_DELIVERY', 'Out for Delivery'],
  ['DELIVERED', 'Delivered'],
  ['FAILED_DELIVERY', 'Failed Delivery'],
  ['CANCELLED', 'Cancelled'],
  ['RETURNED', 'Returned'],
  ['REFUNDED', 'Refunded'],
];

export default function ManualStatusModal({ order, onClose, onUpdated }) {
  const [selectedStatus, setSelectedStatus] = useState(order.status);
  const [statusNote, setStatusNote] = useState('');
  const [cancellationReason, setCancellationReason] = useState('');
  const [notifyCustomer, setNotifyCustomer] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [notificationStatus, setNotificationStatus] = useState(null);

  const isChanged = selectedStatus !== order.status;
  const isCancelling = selectedStatus === 'CANCELLED';

  const allowedStatuses = useMemo(() => {
    if (Array.isArray(order.allowed_next_statuses) && order.allowed_next_statuses.length > 0) {
      return [...new Set([order.status, ...order.allowed_next_statuses])];
    }
    return STATUS_OPTIONS.map(([val]) => val);
  }, [order]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setNotificationStatus(null);

    if (isCancelling && !cancellationReason.trim()) {
      setError('A cancellation reason is required when cancelling an order.');
      return;
    }

    setSaving(true);
    const payload = {
      expected_updated_at: order.updated_at,
      status: selectedStatus,
      status_note: statusNote.trim(),
      notify_customer: notifyCustomer,
    };
    if (isCancelling) {
      payload.cancellation_reason = cancellationReason.trim();
    }

    try {
      const result = await adminOrdersApi.updateStatus(order.rawId || order.id, payload);
      setSuccess(`Order status updated to ${ORDER_STATUS_LABELS[selectedStatus] || selectedStatus}.`);
      if (result.notification) {
        setNotificationStatus(result.notification);
      }
      if (onUpdated) {
        onUpdated(result);
      }
      setTimeout(() => {
        onClose();
      }, 1500);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to update order status.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6 backdrop-blur-xs" role="presentation">
      <div className="relative w-full max-w-md rounded-lg border border-line bg-paper p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2">
            <Clock className="h-5 w-5 text-terracotta" />
            <div>
              <h3 className="font-serif text-lg font-bold text-ink">Update Order Status</h3>
              <p className="text-xs text-muted">Order #{order.rawId || order.id} · Current: {ORDER_STATUS_LABELS[order.status] || order.status}</p>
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

        {error && (
          <div className="mt-4 flex items-center gap-2 rounded bg-danger/10 p-3 text-sm text-danger border border-danger/20">
            <AlertCircle size={16} className="shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {success && (
          <div className="mt-4 rounded bg-success/10 p-3 text-sm text-success border border-success/20">
            <p className="font-medium">{success}</p>
            {notificationStatus && (
              <p className="mt-1 text-xs text-ink/80">
                {notificationStatus.success
                  ? `✓ Customer notification dispatched to ${notificationStatus.recipient}.`
                  : `⚠ Notification notice: ${notificationStatus.error}`}
              </p>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-ink mb-1">
              Select New Order Status <span className="text-danger">*</span>
            </label>
            <select
              value={selectedStatus}
              onChange={(e) => setSelectedStatus(e.target.value)}
              className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none"
            >
              {STATUS_OPTIONS.map(([val, label]) => {
                const isAllowed = allowedStatuses.includes(val);
                return (
                  <option key={val} value={val} disabled={!isAllowed && val !== order.status}>
                    {label} {!isAllowed && val !== order.status ? '(Transition not permitted)' : ''}
                  </option>
                );
              })}
            </select>
          </div>

          {/* Cancellation reason when cancelling */}
          {isCancelling && (
            <div className="rounded border border-danger/30 bg-danger/5 p-3">
              <label className="flex items-center gap-1.5 text-xs font-semibold text-danger mb-1">
                <AlertTriangle size={14} /> Cancellation Reason <span className="text-danger">*</span>
              </label>
              <textarea
                rows={2}
                value={cancellationReason}
                onChange={(e) => setCancellationReason(e.target.value)}
                placeholder="Reason for cancellation (will restore inventory)..."
                className="w-full rounded border border-danger/40 bg-linen px-3 py-2 text-sm text-ink placeholder-muted/60 focus:border-danger focus:outline-none"
                required
              />
            </div>
          )}

          {/* Status Note */}
          <div>
            <label className="block text-xs font-semibold text-ink mb-1">
              Status Change Note <span className="text-muted font-normal">(Recorded in Status History)</span>
            </label>
            <textarea
              rows={2}
              value={statusNote}
              onChange={(e) => setStatusNote(e.target.value)}
              placeholder="e.g. Package verified by dispatch lead. Handed over to courier hub."
              className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
            />
          </div>

          {/* Notify Customer Option */}
          <div className="rounded border border-line bg-linen/50 p-3">
            <label className="flex items-start gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={notifyCustomer}
                onChange={(e) => setNotifyCustomer(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
              />
              <div>
                <span className="flex items-center gap-1 text-xs font-semibold text-ink">
                  <Bell size={13} className="text-terracotta" />
                  Notify Customer of Status Update
                </span>
                <p className="text-xs text-muted mt-0.5">
                  Sends customer alert with Order ID, new status, and tracking information.
                </p>
              </div>
            </label>
          </div>

          {/* Action buttons */}
          <div className="flex items-center justify-end gap-2 pt-2 border-t border-line">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="rounded border border-line px-4 py-2 text-sm font-medium text-ink hover:bg-sand transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving || (!isChanged && !statusNote)}
              className="btn-primary flex items-center gap-1.5 px-5 py-2 text-sm font-medium disabled:opacity-50"
            >
              {saving ? 'Updating...' : 'Save Status'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
