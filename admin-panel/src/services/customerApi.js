import api from './api';

export const customerApi = {
  async getCustomers(params = {}) {
    const response = await api.get('/admin-portal/customers/', { params });
    const results = Array.isArray(response.data) ? response.data : response.data?.results;
    return {
      customers: Array.isArray(results) ? results : [],
      count: response.data?.count ?? (Array.isArray(results) ? results.length : 0),
    };
  },

  async getCustomer(id) {
    const response = await api.get(`/admin-portal/customers/${id}/`);
    return response.data;
  },

  async updateCustomer(id, data) {
    const response = await api.patch(`/admin-portal/customers/${id}/`, data);
    return response.data;
  },

  async deleteCustomer(id) {
    const response = await api.delete(`/admin-portal/customers/${id}/`);
    return response.data;
  },

  async restoreCustomer(id) {
    const response = await api.post(`/admin-portal/customers/${id}/restore/`);
    return response.data;
  },

  async deleteCustomerAddress(customerId, addressId) {
    const response = await api.delete(`/admin-portal/customers/${customerId}/addresses/${addressId}/`);
    return response.data;
  },

  async banCustomer({ userId, email, banType, durationHours, expiresAt, reason }) {
    const payload = {
      ban_type: banType,
      reason: reason?.trim() || '',
    };
    if (userId) payload.user_id = userId;
    if (email) payload.email = email;
    if (banType === 'TEMPORARY') {
      if (expiresAt) {
        payload.expires_at = expiresAt;
      } else {
        payload.duration_hours = Number(durationHours) || 24;
      }
    }

    const response = await api.post('/admin-portal/customers/ban/', payload);
    return response.data;
  },

  async unbanCustomer(userId) {
    const response = await api.post(`/admin-portal/customers/${userId}/unban/`);
    return response.data;
  },

  async unbanByBanId(banId) {
    const response = await api.patch(`/admin-portal/customers/ban/${banId}/`);
    return response.data;
  },

  async undoAction(actionId) {
    const response = await api.post(`/admin-portal/undo/${actionId}/`);
    return response.data;
  },

  async bulkAction(payload) {
    const response = await api.post('/admin-portal/customers/bulk-action/', payload);
    return response.data;
  },

  async downloadCsv(params = {}) {
    const response = await api.get('/admin-portal/customers/export.csv', {
      params,
      responseType: 'blob',
    });
    const disposition = response.headers?.['content-disposition'] || '';
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const filename = match?.[1] || `peekpage_customers_${new Date().toISOString().slice(0, 10)}.csv`;
    const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  },
};
