import { useState } from 'react';
import { X, Truck, Copy, Check, ExternalLink, Calendar, Bell, AlertCircle } from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';

const COMMON_COURIERS = [
  'Blue Dart',
  'Delhivery',
  'DTDC',
  'India Post',
  'Ekart Logistics',
  'Shadowfax',
  'Xpressbees',
  'Professional Couriers',
];

export default function ManualCourierModal({ order, onClose, onUpdated }) {
  const [courierName, setCourierName] = useState(order.courier_name || order.courierName || '');
  const [awbNumber, setAwbNumber] = useState(order.tracking_number || order.awbNumber || '');
  const [trackingUrl, setTrackingUrl] = useState(order.tracking_url || order.trackingUrl || '');
  const [dispatchDate, setDispatchDate] = useState(
    order.dispatch_date || order.dispatchDate || new Date().toISOString().slice(0, 10)
  );
  const [deliveryNotes, setDeliveryNotes] = useState(order.delivery_notes || order.deliveryNotes || '');
  const [notifyCustomer, setNotifyCustomer] = useState(false);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [notificationStatus, setNotificationStatus] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});

  const handleCopyAwb = async () => {
    if (!awbNumber) return;
    try {
      await navigator.clipboard.writeText(awbNumber);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Fallback
      setCopied(false);
    }
  };

  const handleQuickCourier = (name) => {
    setCourierName(name);
    // Autofill common tracking URLs if empty
    if (!trackingUrl) {
      if (name === 'Delhivery') setTrackingUrl(`https://www.delhivery.com/track/package/${awbNumber || ''}`);
      else if (name === 'Blue Dart') setTrackingUrl(`https://www.bluedart.com/tracking`);
      else if (name === 'DTDC') setTrackingUrl(`https://www.dtdc.in/tracking.asp`);
      else if (name === 'India Post') setTrackingUrl(`https://www.indiapost.gov.in/_layouts/15/dpt.cpt.etracking/etraking.aspx`);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setNotificationStatus(null);
    setFieldErrors({});

    if (notifyCustomer && (!courierName.trim() || !awbNumber.trim())) {
      setError('Courier company name and AWB number are required to send a customer notification.');
      return;
    }

    setSaving(true);
    const payload = {
      expected_updated_at: order.updated_at,
      courier_name: courierName.trim(),
      awb_number: awbNumber.trim(),
      tracking_number: awbNumber.trim(),
      tracking_url: trackingUrl.trim(),
      dispatch_date: dispatchDate || null,
      delivery_notes: deliveryNotes.trim(),
      notify_customer: notifyCustomer,
    };

    try {
      const result = await adminOrdersApi.updateCourier(order.rawId || order.id, payload);
      setSuccess('Courier and AWB details saved successfully.');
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
      setError(getApiErrorMessage(err, 'Failed to update courier details.'));
      setFieldErrors(getApiFieldErrors(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6 backdrop-blur-xs" role="presentation">
      <div className="relative w-full max-w-lg rounded-lg border border-line bg-paper p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2">
            <Truck className="h-5 w-5 text-terracotta" />
            <div>
              <h3 className="font-serif text-lg font-bold text-ink">Manual Courier & AWB</h3>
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
          {/* Quick select courier */}
          <div>
            <label className="block text-xs font-semibold text-muted uppercase tracking-wider mb-1.5">
              Popular Couriers
            </label>
            <div className="flex flex-wrap gap-1.5">
              {COMMON_COURIERS.map((courier) => (
                <button
                  type="button"
                  key={courier}
                  onClick={() => handleQuickCourier(courier)}
                  className={`rounded border px-2.5 py-1 text-xs font-medium transition-colors ${
                    courierName === courier
                      ? 'border-terracotta bg-terracotta/10 text-terracotta font-semibold'
                      : 'border-line bg-linen/50 text-ink/80 hover:bg-sand'
                  }`}
                >
                  {courier}
                </button>
              ))}
            </div>
          </div>

          {/* Courier Company Name */}
          <div>
            <label className="block text-xs font-semibold text-ink mb-1">
              Courier Company Name <span className="text-danger">*</span>
            </label>
            <input
              type="text"
              value={courierName}
              onChange={(e) => setCourierName(e.target.value)}
              placeholder="e.g. Blue Dart, Delhivery, DTDC"
              className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
              required
            />
            {fieldErrors.courier_name && (
              <p className="mt-1 text-xs text-danger">{fieldErrors.courier_name}</p>
            )}
          </div>

          {/* AWB Number with copy button */}
          <div>
            <label className="block text-xs font-semibold text-ink mb-1">
              AWB / Consignment Tracking Number <span className="text-danger">*</span>
            </label>
            <div className="relative flex items-center">
              <input
                type="text"
                value={awbNumber}
                onChange={(e) => setAwbNumber(e.target.value)}
                placeholder="Enter AWB or consignment number"
                className="w-full rounded border border-line bg-linen px-3 py-2 pr-20 text-sm font-mono text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
                required
              />
              <button
                type="button"
                onClick={handleCopyAwb}
                disabled={!awbNumber}
                className="absolute right-1.5 flex items-center gap-1 rounded bg-sand px-2.5 py-1 text-xs font-medium text-ink hover:bg-line transition-colors disabled:opacity-40"
                title="Copy AWB Number"
              >
                {copied ? <Check size={13} className="text-success" /> : <Copy size={13} />}
                <span>{copied ? 'Copied!' : 'Copy'}</span>
              </button>
            </div>
            {fieldErrors.tracking_number && (
              <p className="mt-1 text-xs text-danger">{fieldErrors.tracking_number}</p>
            )}
          </div>

          {/* Tracking URL */}
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="text-xs font-semibold text-ink">
                Tracking URL <span className="text-muted font-normal">(Optional)</span>
              </label>
              {trackingUrl && (
                <a
                  href={trackingUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 text-xs text-terracotta hover:underline"
                >
                  <ExternalLink size={12} /> Test Link
                </a>
              )}
            </div>
            <input
              type="url"
              value={trackingUrl}
              onChange={(e) => setTrackingUrl(e.target.value)}
              placeholder="https://..."
              className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
            />
            {fieldErrors.tracking_url && (
              <p className="mt-1 text-xs text-danger">{fieldErrors.tracking_url}</p>
            )}
          </div>

          {/* Dispatch Date */}
          <div>
            <label className="flex items-center gap-1.5 text-xs font-semibold text-ink mb-1">
              <Calendar size={14} className="text-muted" /> Dispatch Date
            </label>
            <input
              type="date"
              value={dispatchDate}
              onChange={(e) => setDispatchDate(e.target.value)}
              className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none"
            />
          </div>

          {/* Delivery Notes */}
          <div>
            <label className="block text-xs font-semibold text-ink mb-1">
              Delivery Notes <span className="text-muted font-normal">(Customer Visible)</span>
            </label>
            <textarea
              rows={2}
              value={deliveryNotes}
              onChange={(e) => setDeliveryNotes(e.target.value)}
              placeholder="e.g. Fragile glass frame print. Call recipient before delivery."
              className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
            />
          </div>

          {/* Customer Notification Checkbox */}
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
                  Send Customer Notification
                </span>
                <p className="text-xs text-muted mt-0.5">
                  Sends email notification with Order ID, Courier name, AWB, tracking link, and status.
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
              disabled={saving || !courierName || !awbNumber}
              className="btn-primary flex items-center gap-1.5 px-5 py-2 text-sm font-medium disabled:opacity-50"
            >
              {saving ? 'Saving...' : 'Save Courier Details'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
