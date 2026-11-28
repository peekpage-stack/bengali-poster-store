import { Circle, XCircle } from 'lucide-react';
import { formatOrderDate, getOrderStatusInfo } from '../utils/orderStatus';

export default function OrderStatusTimeline({ status, statusHistory = [] }) {
  const statusInfo = getOrderStatusInfo(status);
  const hasHistory = Array.isArray(statusHistory) && statusHistory.length > 0;

  const historyList = hasHistory && (
    <ol className="mt-4 space-y-3">
      {statusHistory.map((event, index) => {
        const eventInfo = getOrderStatusInfo(event.status);
        return (
          <li key={`${event.status}-${event.changed_at}-${index}`} className="flex items-start gap-3 rounded-xl bg-surface-container-low p-3">
            <Circle className="mt-0.5 h-4 w-4 flex-shrink-0 fill-primary text-primary" />
            <div className="min-w-0">
              <p className="text-sm font-semibold text-on-surface">{eventInfo.label}</p>
              <time className="mt-0.5 block text-xs text-on-surface-variant">{formatOrderDate(event.changed_at)}</time>
              {event.note && <p className="mt-2 break-words text-sm text-on-surface-variant">{event.note}</p>}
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
      <p className="text-xs font-semibold uppercase tracking-wide text-on-surface-variant">
        Recorded status events · current status: {statusInfo.label}
      </p>
      {historyList}
    </div>
  );
}
