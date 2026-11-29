export const ORDER_STATUS_OPTIONS = [
  ['PENDING', 'Pending'],
  ['CONFIRMED', 'Confirmed'],
  ['PROCESSING', 'Processing'],
  ['PACKED', 'Packed'],
  ['SHIPPED', 'Shipped'],
  ['OUT_FOR_DELIVERY', 'Out for delivery'],
  ['DELIVERED', 'Delivered'],
  ['CANCELLED', 'Cancelled'],
  ['FAILED_DELIVERY', 'Failed delivery'],
  ['RETURNED', 'Returned'],
  ['REFUNDED', 'Refunded'],
];

export const ORDER_STATUS_LABELS = Object.fromEntries(ORDER_STATUS_OPTIONS);

export const PAYMENT_STATUS_OPTIONS = [
  ['PENDING', 'Payment Pending'],
  ['PAID', 'Paid'],
  ['FAILED', 'Payment Failed'],
  ['REFUNDED', 'Refunded'],
  ['PARTIALLY_REFUNDED', 'Partially Refunded'],
];

export const PAYMENT_STATUS_LABELS = Object.fromEntries(PAYMENT_STATUS_OPTIONS);

export function formatAdminOrderAmount(value) {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return '—';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
  }).format(amount);
}

export function formatAdminOrderDate(value) {
  if (!value) return 'Date unavailable';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Date unavailable';
  return date.toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}
