import { useState } from 'react';
import { X, Send, Bell, CheckCircle2, AlertCircle, ExternalLink } from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';
import { ORDER_STATUS_LABELS } from '../data/orderStatus';

export default function NotifyCustomerModal({ order, onClose }) {
  const [customNote, setCustomNote] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [successResult, setSuccessResult] = useState(null);

  const courierName = order.courier_name || order.courierName || '';
  const awbNumber = order.tracking_number || order.awbNumber || '';
  const trackingUrl = order.tracking_url || order.trackingUrl || '';
  const recipient = order.customer_email || order.customerEmail || order.phone || order.customer || 'Customer';
  const statusDisplay = ORDER_STATUS_LABELS[order.status] || order.status;

  const canSend = Boolean(courierName && awbNumber && !sending);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!canSend) return;

    setError('');
    setSuccessResult(null);
    setSending(true);

    try {
      const response = await adminOrdersApi.notifyCustomer(order.rawId || order.id, {
        note: customNote.trim(),
      });

      // STRICT CHECK: Only show notification success after notification service confirms success
      if (response && response.success === true) {
        setSuccessResult(response);
      } else {
        setError(response?.error || 'Notification service could not confirm delivery.');
      }
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to send customer notification. Check email configuration.'));
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6 backdrop-blur-xs" role="presentation">
      <div className="relative w-full max-w-lg rounded-lg border border-line bg-paper p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2">
            <Bell className="h-5 w-5 text-terracotta" />
            <div>
              <h3 className="font-serif text-lg font-bold text-ink">Customer Shipping Notification</h3>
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

        {error && (
          <div className="mt-4 flex items-center gap-2 rounded bg-danger/10 p-3 text-sm text-danger border border-danger/20">
            <AlertCircle size={16} className="shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {successResult && (
          <div className="mt-4 rounded bg-success/10 p-4 text-sm text-success border border-success/20">
            <div className="flex items-center gap-2 font-semibold">
              <CheckCircle2 size={18} />
              <span>Notification Sent & Confirmed</span>
            </div>
            <p className="mt-1 text-xs text-ink/80">{successResult.message}</p>
            <div className="mt-2 text-xs text-muted">
              Delivered to: <strong className="text-ink">{successResult.recipient}</strong>
            </div>
          </div>
        )}

        {!successResult ? (
          <form onSubmit={handleSend} className="mt-4 space-y-4">
            {/* Warning if courier or AWB missing */}
            {(!courierName || !awbNumber) && (
              <div className="rounded border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                <strong>Attention:</strong> Courier company name and AWB tracking number must be saved before sending customer shipping updates.
              </div>
            )}

            {/* Notification Preview Content Card */}
            <div className="rounded border border-line bg-linen/60 p-4 space-y-2.5 text-xs">
              <div className="flex justify-between items-center pb-2 border-b border-line/60">
                <span className="font-semibold text-muted uppercase tracking-wider">Preview Notification</span>
                <span className="font-mono text-ink">To: {recipient}</span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div>
                  <span className="text-muted">Order ID:</span>
                  <p className="font-semibold text-ink">#{order.rawId || order.id}</p>
                </div>
                <div>
                  <span className="text-muted">Current Status:</span>
                  <p className="font-semibold text-success">{statusDisplay}</p>
                </div>
                <div>
                  <span className="text-muted">Courier Company:</span>
                  <p className="font-semibold text-ink">{courierName || '—'}</p>
                </div>
                <div>
                  <span className="text-muted">AWB / Tracking Number:</span>
                  <p className="font-mono font-semibold text-ink">{awbNumber || '—'}</p>
                </div>
              </div>

              {trackingUrl && (
                <div className="pt-2 border-t border-line/60">
                  <span className="text-muted">Tracking Link:</span>
                  <p className="truncate text-terracotta flex items-center gap-1 font-mono">
                    <ExternalLink size={11} /> {trackingUrl}
                  </p>
                </div>
              )}
            </div>

            {/* Optional message/note */}
            <div>
              <label className="block text-xs font-semibold text-ink mb-1">
                Additional Note to Customer <span className="text-muted font-normal">(Optional)</span>
              </label>
              <textarea
                rows={2}
                value={customNote}
                onChange={(e) => setCustomNote(e.target.value)}
                placeholder="e.g. Dispatched via express air cargo. Expected delivery in 3-4 days."
                className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-line">
              <button
                type="button"
                onClick={onClose}
                disabled={sending}
                className="rounded border border-line px-4 py-2 text-sm font-medium text-ink hover:bg-sand transition-colors"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!canSend}
                className="btn-primary flex items-center gap-1.5 px-5 py-2 text-sm font-medium disabled:opacity-50"
              >
                <Send size={14} />
                {sending ? 'Sending...' : 'Send Notification'}
              </button>
            </div>
          </form>
        ) : (
          <div className="mt-6 flex justify-end">
            <button
              type="button"
              onClick={onClose}
              className="btn-primary px-5 py-2 text-sm font-medium"
            >
              Close
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
