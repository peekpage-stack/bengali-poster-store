const ORDER_STATUS_DETAILS = {
  PENDING: {
    label: 'Order Placed',
    className: 'bg-primary/10 text-primary',
  },
  CONFIRMED: {
    label: 'Confirmed',
    className: 'bg-primary/12 text-primary',
  },
  PROCESSING: {
    label: 'Processing',
    className: 'bg-secondary-container text-on-surface',
  },
  PACKED: {
    label: 'Packed',
    className: 'bg-amber-100 text-amber-900',
  },
  SHIPPED: {
    label: 'Shipped',
    className: 'bg-sky-100 text-sky-900',
  },
  OUT_FOR_DELIVERY: {
    label: 'Out for Delivery',
    className: 'bg-orange-100 text-orange-900',
  },
  DELIVERED: {
    label: 'Delivered',
    className: 'bg-emerald-100 text-emerald-800',
  },
  CANCELLED: {
    label: 'Cancelled',
    className: 'bg-error/10 text-error',
  },
  FAILED_DELIVERY: {
    label: 'Delivery Attempt Failed',
    className: 'bg-amber-100 text-amber-900',
  },
  RETURNED: {
    label: 'Returned',
    className: 'bg-stone-200 text-stone-800',
  },
  REFUNDED: {
    label: 'Refunded',
    className: 'bg-stone-200 text-stone-800',
  },
};

export const ORDER_STATUS_STEPS = [
  { value: 'PENDING', label: 'Order Placed' },
  { value: 'PROCESSING', label: 'Processing' },
  { value: 'PACKED', label: 'Packed' },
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

export function isSafeTrackingUrl(rawUrl) {
  if (typeof rawUrl !== 'string') return false;
  const trimmed = rawUrl.trim();
  if (!trimmed) return false;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:';
  } catch {
    return false;
  }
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
