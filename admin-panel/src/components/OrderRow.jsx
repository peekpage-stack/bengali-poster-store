import { ORDER_STATUS_LABELS, formatAdminOrderAmount } from '../data/orderStatus';

const STYLE = {
  PENDING: 'bg-gold/20 text-[#7a5f1d]',
  PROCESSING: 'bg-terracotta-tint text-terracotta-dark',
  SHIPPED: 'bg-sky-100 text-sky-800',
  OUT_FOR_DELIVERY: 'bg-purple-100 text-purple-800',
  DELIVERED: 'bg-emerald-100 text-emerald-800',
  CANCELLED: 'bg-red-100 text-red-800',
};

export const StatusBadge = ({ status, statusDisplay }) => (
  <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold capitalize ${STYLE[status] || 'bg-sand'}`}>
    {ORDER_STATUS_LABELS[status] || statusDisplay || 'Status unavailable'}
  </span>
);

export default function OrderRow({ order, onView, onDelivery, deliveryLoading = false }) {
  return (
    <tr className="border-t border-line/70">
      <td className="px-4 py-3">
        <p className="font-semibold text-ink">{order.displayId || `#${order.id}`}</p>
        {order.trackingNumber && (
          <p className="text-[10px] font-mono text-muted">{order.trackingNumber}</p>
        )}
        {order.courier_name && <p className="text-[10px] text-muted">{order.courier_name}</p>}
      </td>
      <td className="px-4 py-3">
        <p className="font-medium text-ink">{order.customer}</p>
        {order.customer_email && <p className="break-all text-xs text-muted">{order.customer_email}</p>}
        {order.full_name && order.full_name !== order.customer && <p className="text-xs text-muted">Recipient: {order.full_name}</p>}
        <p className="text-xs text-muted">{order.city}</p>
      </td>
      <td className="hidden px-4 py-3 text-muted sm:table-cell text-xs">{order.placed}</td>
      <td className="hidden px-4 py-3 md:table-cell">
        <p className="font-medium">{order.items} {order.items === 1 ? 'item' : 'items'}</p>
        {order.details && (
          <p className="text-[11px] text-muted truncate max-w-[220px]" title={order.details}>
            {order.details}
          </p>
        )}
      </td>
      <td className="px-4 py-3">
        <p className="font-semibold">{formatAdminOrderAmount(order.total_amount ?? order.total)}</p>
      </td>
      <td className="px-4 py-3">
        <StatusBadge status={order.status} />
      </td>
      {(onView || onDelivery) && (
        <td className="px-4 py-3">
          <div className="flex flex-wrap gap-2">
            {onView && <button type="button" className="btn btn-outline btn-sm" onClick={() => onView(order.id)}>Details</button>}
            {onDelivery && order.status !== 'CANCELLED' && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => onDelivery(order.id)}
                disabled={deliveryLoading}
              >
                {deliveryLoading ? 'Loading…' : 'Update'}
              </button>
            )}
          </div>
        </td>
      )}
    </tr>
  );
}
