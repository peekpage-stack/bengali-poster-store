import api from './api';
import { adminProductsApi } from './productManagementApi';

export const adminDashboardApi = {
  async getStats(params = {}, signal) {
    const response = await api.get('/orders/admin/dashboard-stats/', { params, signal });
    return response.data;
  },

  async getRecentActivities({ limit = 8, signal } = {}) {
    const response = await api.get('/admin-portal/logs/', {
      params: { limit },
      signal,
    });
    return response.data;
  },
};

// ---------------------------------------------------------------------------
// 2. Poster Catalog Management (PostgreSQL)
// ---------------------------------------------------------------------------
export const getProducts = () => adminProductsApi.getAll();

// ---------------------------------------------------------------------------
// 3. Customer Order Fulfillment (PostgreSQL)
// ---------------------------------------------------------------------------
export function adaptAdminOrder(order) {
  const items = Array.isArray(order.items) ? order.items : [];
  const itemCount = Number.isFinite(order.items_count)
    ? order.items_count
    : items.reduce((total, item) => total + Number(item.quantity || 0), 0);
  const details = items
    .map((item) => `${item.poster_title || item.poster_details?.title || 'Poster'} (${item.size}) × ${item.quantity}`)
    .join(', ');
  const placedDate = new Date(order.created_at);

  return {
    ...order,
    rawId: order.id,
    displayId: `#${order.id}`,
    customer: order.customer_name || order.full_name,
    city: [order.city, order.pincode].filter(Boolean).join(' · '),
    placed: Number.isNaN(placedDate.getTime())
      ? 'Date unavailable'
      : placedDate.toLocaleString('en-IN', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      }),
    items: itemCount,
    details,
    total: Number(order.total_amount),
    trackingNumber: order.tracking_number,
  };
}

export const adminOrdersApi = {
  async getAll(params = {}) {
    const response = await api.get('/orders/admin/orders/', { params });
    return response.data;
  },

  async getById(id) {
    const response = await api.get(`/orders/admin/orders/${id}/`);
    return response.data;
  },

  async updateDelivery(id, payload) {
    const response = await api.patch(`/orders/admin/orders/${id}/delivery/`, payload);
    return response.data;
  },
};
