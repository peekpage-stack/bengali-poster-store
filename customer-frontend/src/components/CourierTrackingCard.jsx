import { useState } from 'react';
import { Copy, ExternalLink, Truck } from 'lucide-react';
import { getOrderStatusInfo, isSafeTrackingUrl } from '../utils/orderStatus';

/**
 * Displays courier details saved by the admin and renders a safe
 * "Track Your Order" button ONLY when a valid http/https tracking URL exists.
 */
export default function CourierTrackingCard({ order }) {
  const [copyMessage, setCopyMessage] = useState('');
  if (!order) return null;

  const status = getOrderStatusInfo(order.status);
  const safeUrl = isSafeTrackingUrl(order.tracking_url) ? order.tracking_url.trim() : '';

  const handleCopy = async () => {
    if (!order.tracking_number) return;
    try {
      await navigator.clipboard.writeText(order.tracking_number);
      setCopyMessage('AWB copied!');
    } catch {
      setCopyMessage('Unable to copy on this device.');
    }
    setTimeout(() => setCopyMessage(''), 2200);
  };

  return (
    <section className="rounded-3xl border border-surface-container bg-surface-container-lowest p-5 shadow-subtle sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-surface-container pb-3">
        <div className="flex items-center gap-2">
          <Truck className="h-5 w-5 text-primary" />
          <h2 className="font-headline text-xl font-semibold text-on-surface">
            Your Parcel Tracking
          </h2>
        </div>
        <span className={`rounded-full px-3 py-1 text-[11px] font-semibold ${status.className}`}>
          {status.label}
        </span>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 text-sm">
        <div>
          <p className="text-xs font-label text-on-surface-variant">Courier</p>
          <p className="mt-1 font-semibold text-on-surface">
            {order.courier_name || 'Courier not assigned yet'}
          </p>
        </div>
        <div>
          <p className="text-xs font-label text-on-surface-variant">AWB Number</p>
          {order.tracking_number ? (
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <span className="break-all font-mono text-sm font-semibold text-on-surface">
                {order.tracking_number}
              </span>
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex items-center gap-1 rounded-md border border-surface-container px-2 py-0.5 text-[11px] font-label text-primary hover:bg-surface-container"
              >
                <Copy className="h-3 w-3" /> Copy
              </button>
            </div>
          ) : (
            <p className="mt-1 text-xs text-on-surface-variant">
              Available once your parcel is dispatched.
            </p>
          )}
          {copyMessage && (
            <p className="mt-1 text-[11px] font-label text-emerald-700" role="status">
              {copyMessage}
            </p>
          )}
        </div>
      </div>

      {order.delivery_notes && (
        <div className="rounded-xl bg-surface-container-low p-3 text-xs text-on-surface-variant">
          <p className="font-semibold text-on-surface mb-0.5">Delivery Note</p>
          <p className="break-words">{order.delivery_notes}</p>
        </div>
      )}

      {safeUrl && (
        <div className="pt-2 border-t border-surface-container flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[11px] font-label font-semibold text-on-surface-variant">
              Official Courier Tracking Link
            </p>
            <p className="truncate text-[11px] text-on-surface-variant/80">{safeUrl}</p>
          </div>
          <a
            href={safeUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-atelier-cta inline-flex shrink-0 items-center justify-center gap-2 rounded-xl px-5 py-2.5 font-label text-xs font-semibold tracking-wider focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
          >
            <span>Track Your Order</span>
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      )}
    </section>
  );
}
