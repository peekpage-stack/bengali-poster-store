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

  async getActivityLogs(params = {}, signal) {
    const response = await api.get('/admin-portal/logs/', { params, signal });
    return response.data;
  },

  async exportActivityLogsCsv(params = {}) {
    const response = await api.get('/admin-portal/logs/export.csv', {
      params,
      responseType: 'blob',
    });
    const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.setAttribute('download', `activity_logs_${new Date().toISOString().slice(0, 10)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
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
    courierName: order.courier_name || '',
    trackingNumber: order.tracking_number || '',
    awbNumber: order.awb_number || order.tracking_number || '',
    trackingUrl: order.tracking_url || '',
    dispatchDate: order.dispatch_date || '',
    deliveryNotes: order.delivery_notes || '',
    phone: order.phone || '',
    paymentStatus: order.payment_status || 'PENDING',
    paymentStatusDisplay: order.payment_status_display || order.payment_status || 'Pending',
    paymentMethod: order.payment_method || 'COD',
  };
}

export const adminOrdersApi = {
  async getAll(params = {}) {
    const response = await api.get('/admin-portal/orders/', { params });
    return response.data;
  },

  async getById(id) {
    const response = await api.get(`/admin-portal/orders/${id}/`);
    return response.data;
  },

  async updateDelivery(id, payload) {
    const response = await api.patch(`/admin-portal/orders/${id}/update/`, payload);
    return response.data;
  },

  async updateCourier(id, payload) {
    const response = await api.patch(`/admin-portal/orders/${id}/courier/`, payload);
    return response.data;
  },

  async updateStatus(id, payload) {
    const response = await api.patch(`/admin-portal/orders/${id}/status/`, payload);
    return response.data;
  },

  async notifyCustomer(id, payload = {}) {
    const response = await api.post(`/admin-portal/orders/${id}/notify-customer/`, payload);
    return response.data;
  },

  async getOrderHistory(id) {
    const response = await api.get(`/admin-portal/orders/${id}/history/`);
    return response.data;
  },

  async cancelOrder(id, reason) {
    const response = await api.post(`/admin-portal/orders/${id}/cancel/`, {
      cancellation_reason: reason,
    });
    return response.data;
  },

  async getInvoiceData(id) {
    const response = await api.get(`/admin-portal/orders/${id}/invoice/`);
    return response.data;
  },

  openInvoicePrint(id) {
    window.open(`${api.defaults.baseURL}/admin-portal/orders/${id}/invoice/?type=html`, '_blank', 'noopener,noreferrer');
  },

  async downloadInvoicePdf(id, orderNumber = '') {
    const response = await api.get(`/admin-portal/orders/${id}/invoice/`, {
      params: { format: 'pdf' },
      responseType: 'blob',
    });
    const blob = new Blob([response.data], { type: 'application/pdf' });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    const safeName = String(orderNumber || id).replace(/[^A-Za-z0-9_-]/g, '_');
    link.href = url;
    link.setAttribute('download', `PeekPage_Invoice_${safeName}.pdf`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => window.URL.revokeObjectURL(url), 1000);
  },

  async getPackingSlipData(id) {
    const response = await api.get(`/admin-portal/orders/${id}/packing-slip/`);
    return response.data;
  },

  openPackingSlipPrint(id) {
    window.open(`${api.defaults.baseURL}/admin-portal/orders/${id}/packing-slip/?type=html`, '_blank', 'noopener,noreferrer');
  },

  async downloadOrdersCsv(params = {}) {
    const response = await api.get('/admin-portal/orders/export.csv', {
      params,
      responseType: 'blob',
    });
    const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.setAttribute('download', `orders_export_${new Date().toISOString().slice(0, 10)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  },

  async getReturnRequests(params = {}) {
    const response = await api.get('/admin-portal/orders/returns/', { params });
    return response.data;
  },

  async reviewReturnRequest(returnId, payload) {
    const response = await api.patch(`/admin-portal/orders/returns/${returnId}/`, payload);
    return response.data;
  },

  async createReturnRequest(orderId, payload) {
    const response = await api.post(`/admin-portal/orders/${orderId}/returns/`, payload);
    return response.data;
  },

  async deleteOrder(id) {
    const response = await api.delete(`/admin-portal/orders/${id}/delete/`);
    return response.data;
  },

  async cancelOrderDeletion(id) {
    const response = await api.post(`/admin-portal/orders/${id}/cancel-deletion/`);
    return response.data;
  },

  async getPendingDeletions() {
    const response = await api.get('/admin-portal/orders/pending-deletions/');
    return response.data;
  },

  async bulkUpdateStatus(payload) {
    const response = await api.post('/admin-portal/orders/bulk-status/', payload);
    return response.data;
  },

  async updateShippingAddress(id, payload) {
    const response = await api.patch(`/admin-portal/orders/${id}/shipping-address/`, payload);
    return response.data;
  },

  async getAddressHistory(id) {
    const response = await api.get(`/admin-portal/orders/${id}/address-history/`);
    return response.data;
  },
};
