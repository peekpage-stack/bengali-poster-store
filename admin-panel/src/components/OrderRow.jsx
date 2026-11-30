import { ORDER_STATUS_LABELS, PAYMENT_STATUS_LABELS, formatAdminOrderAmount } from '../data/orderStatus';

const STATUS_STYLE = {
  PENDING: 'bg-gold/20 text-[#7a5f1d]',
  CONFIRMED: 'bg-blue-100 text-blue-800',
  PROCESSING: 'bg-terracotta-tint text-terracotta-dark',
  PACKED: 'bg-indigo-100 text-indigo-800',
  SHIPPED: 'bg-sky-100 text-sky-800',
  OUT_FOR_DELIVERY: 'bg-purple-100 text-purple-800',
  DELIVERED: 'bg-emerald-100 text-emerald-800',
  CANCELLED: 'bg-red-100 text-red-800',
  FAILED_DELIVERY: 'bg-rose-100 text-rose-800',
  RETURNED: 'bg-amber-100 text-amber-800',
  REFUNDED: 'bg-zinc-100 text-zinc-800',
};

const PAYMENT_STYLE = {
  PENDING: 'bg-amber-50 text-amber-800 border-amber-200',
  PAID: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  FAILED: 'bg-red-50 text-red-800 border-red-200',
  REFUNDED: 'bg-zinc-100 text-zinc-800 border-zinc-200',
  PARTIALLY_REFUNDED: 'bg-orange-50 text-orange-800 border-orange-200',
};

export const StatusBadge = ({ status, statusDisplay }) => (
  <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold capitalize ${STATUS_STYLE[status] || 'bg-sand text-muted'}`}>
    {ORDER_STATUS_LABELS[status] || statusDisplay || status || 'Status unavailable'}
  </span>
);

export const PaymentBadge = ({ status, paymentMethod }) => (
  <span className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${PAYMENT_STYLE[status] || 'bg-sand border-line text-muted'}`}>
    <span className="h-1.5 w-1.5 rounded-full bg-current opacity-70" />
    {PAYMENT_STATUS_LABELS[status] || status || 'Pending'}
    {paymentMethod ? ` (${paymentMethod})` : ''}
  </span>
);

const INELIGIBLE_DELETION_STATUSES = new Set(['SHIPPED', 'OUT_FOR_DELIVERY', 'DELIVERED']);

export default function OrderRow({
  order,
  onView,
  onDelivery,
  onDelete,
  deliveryLoading = false,
  selected = false,
  onToggleSelect,
}) {
  const canDelete = Boolean(
    onDelete
    && !order.is_deleted
    && !order.deletion_scheduled_for
    && !INELIGIBLE_DELETION_STATUSES.has(order.status)
  );
  return (
    <tr className={`border-t border-line/70 transition-colors ${selected ? 'bg-terracotta-tint/25' : 'hover:bg-sand/20'}`}>
      {onToggleSelect && (
        <td className="w-10 px-4 py-3">
          <input
            type="checkbox"
            checked={selected}
            onChange={() => onToggleSelect(order.id)}
            aria-label={`Select order #${order.id}`}
            className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta cursor-pointer accent-terracotta"
          />
        </td>
      )}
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
        <div className="flex flex-col gap-1.5 items-start">
          <StatusBadge status={order.status} statusDisplay={order.status_display} />
          <PaymentBadge status={order.paymentStatus || order.payment_status} paymentMethod={order.paymentMethod || order.payment_method} />
        </div>
      </td>
      {(onView || onDelivery || onDelete) && (
        <td className="px-4 py-3">
          <div className="flex flex-wrap justify-end gap-2">
            {onView && <button type="button" className="btn btn-outline btn-sm" onClick={() => onView(order.id)}>Details</button>}
            {onDelivery && order.status !== 'CANCELLED' && order.status !== 'REFUNDED' && !order.is_deleted && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => onDelivery(order.id)}
                disabled={deliveryLoading}
              >
                {deliveryLoading ? 'Loading…' : 'Update'}
              </button>
            )}
            {canDelete && (
              <button
                type="button"
                className="btn btn-outline btn-sm border-danger/30 text-danger hover:border-danger hover:bg-red-50"
                onClick={() => onDelete(order)}
                aria-label={`Delete order #${order.id}`}
              >
                Delete
              </button>
            )}
          </div>
        </td>
      )}
    </tr>
  );
}
