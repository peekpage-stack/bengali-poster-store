import api from './api';

export const paymentApi = {
  async getDashboardStats() {
    const response = await api.get('/admin-portal/payments/dashboard/');
    return response.data;
  },

  async getTransactions(params = {}) {
    const response = await api.get('/admin-portal/payments/', { params });
    return response.data;
  },

  async getTransactionDetails(id) {
    const response = await api.get(`/admin-portal/payments/${id}/`);
    return response.data;
  },

  async verifyTransaction(id) {
    const response = await api.post(`/admin-portal/payments/${id}/verify/`);
    return response.data;
  },

  async initiateRefund(paymentId, data) {
    const response = await api.post(`/admin-portal/payments/${paymentId}/refund/`, data);
    return response.data;
  },

  async getRefundRequests(params = {}) {
    const response = await api.get('/admin-portal/payments/refunds/', { params });
    return response.data;
  },

  async approveRefund(refundId, data = {}) {
    const response = await api.post(`/admin-portal/payments/refunds/${refundId}/approve/`, data);
    return response.data;
  },

  async rejectRefund(refundId, data = {}) {
    const response = await api.post(`/admin-portal/payments/refunds/${refundId}/reject/`, data);
    return response.data;
  },
};
