import { Circle, XCircle } from 'lucide-react';
import { formatOrderDate, getOrderStatusInfo } from '../utils/orderStatus';

export default function OrderStatusTimeline({ status, statusHistory = [] }) {
  const statusInfo = getOrderStatusInfo(status);
  const hasHistory = Array.isArray(statusHistory) && statusHistory.length > 0;

  const historyList = hasHistory && (
    <ol className="relative mt-4 space-y-3 pl-5 before:absolute before:bottom-3 before:left-[7px] before:top-3 before:w-[2px] before:bg-gradient-to-b before:from-primary/60 before:to-surface-container">
      {statusHistory.map((event, index) => {
        const eventInfo = getOrderStatusInfo(event.status);
        const isLatest = index === 0;
        return (
          <li
            key={`${event.status}-${event.changed_at}-${index}`}
            style={{ animationDelay: `${Math.min(index * 60, 300)}ms` }}
            className="relative flex items-start gap-3 rounded-2xl border border-surface-container bg-surface-container-low p-3.5 shadow-xs animate-cart-item-in"
          >
            <span
              className={`absolute -left-[20px] top-4 flex h-4 w-4 items-center justify-center rounded-full bg-surface ${
                isLatest ? 'ring-4 ring-primary/15' : ''
              }`}
              aria-hidden="true"
            >
              <Circle
                className={`h-3 w-3 ${
                  isLatest ? 'fill-primary text-primary' : 'fill-gold text-gold'
                }`}
              />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-semibold text-on-surface">{eventInfo.label}</p>
                <time className="font-label text-[11px] text-on-surface-variant">
                  {formatOrderDate(event.changed_at)}
                </time>
              </div>
              {event.note && (
                <p className="mt-1.5 break-words text-xs leading-relaxed text-on-surface-variant">
                  {event.note}
                </p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );

  if (status === 'CANCELLED') {
    return (
      <div className="rounded-2xl border border-error/20 bg-error/5 p-4" role="status">
        <div className="flex items-center gap-2 font-semibold text-error">
          <XCircle className="h-5 w-5" />
          <span>Order cancelled</span>
        </div>
        <p className="mt-1 text-sm text-on-surface-variant">
          The current order record is cancelled. No delivery progress is shown.
        </p>
        {historyList || (
          <p className="mt-3 text-xs text-on-surface-variant">
            Historical status dates are not available for this order.
          </p>
        )}
      </div>
    );
  }

  if (!hasHistory) {
    return (
      <div className="rounded-2xl border border-surface-container bg-surface-container-low p-4" role="status">
        <p className="font-semibold text-on-surface">{statusInfo.label}</p>
        <p className="mt-1 text-sm text-on-surface-variant">
          No historical status dates are recorded for this order. The status above is the latest saved status.
        </p>
      </div>
    );
  }

  return (
    <div>
      <p className="font-label text-[11px] font-bold uppercase tracking-widest text-on-surface-variant">
        Recorded status events · current: <span className="text-primary">{statusInfo.label}</span>
      </p>
      {historyList}
    </div>
  );
}
