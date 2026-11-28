const ORDER_STATUS_DETAILS = {
  PENDING: {
    label: 'Order Placed',
    className: 'bg-primary/10 text-primary',
  },
  PROCESSING: {
    label: 'Processing',
    className: 'bg-secondary-container text-on-surface',
  },
  SHIPPED: {
    label: 'Shipped',
    className: 'bg-primary/10 text-primary',
  },
  OUT_FOR_DELIVERY: {
    label: 'Out for Delivery',
    className: 'bg-secondary-container text-on-surface',
  },
  DELIVERED: {
    label: 'Delivered',
    className: 'bg-secondary-container text-primary',
  },
  CANCELLED: {
    label: 'Cancelled',
    className: 'bg-error/10 text-error',
  },
};

export const ORDER_STATUS_STEPS = [
  { value: 'PENDING', label: 'Order Placed' },
  { value: 'PROCESSING', label: 'Processing' },
  { value: 'SHIPPED', label: 'Shipped' },
  { value: 'OUT_FOR_DELIVERY', label: 'Out for Delivery' },
  { value: 'DELIVERED', label: 'Delivered' },
];

export function getOrderStatusInfo(status) {
  return ORDER_STATUS_DETAILS[status] || {
    label: 'Status update unavailable',
    className: 'bg-surface-container text-on-surface-variant',
  };
}

export function formatOrderDate(value) {
  if (!value) return 'Date unavailable';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Date unavailable';
  return date.toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export function formatOrderAmount(value) {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return '—';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
  }).format(amount);
}
