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

  async getPaymentSettings() {
    const response = await api.get('/admin-portal/payment-settings/');
    return response.data;
  },

  async updatePaymentSettings(data) {
    const response = await api.patch('/admin-portal/payment-settings/', data);
    return response.data;
  },

  async refreshRazorpayStatus(paymentId) {
    const response = await api.post('/admin-portal/payments/refresh-status/', { payment_id: paymentId });
    return response.data;
  },

  async markCodCollected(paymentId) {
    const response = await api.post('/admin-portal/payments/cod/mark-collected/', { payment_id: paymentId });
    return response.data;
  },

  async exportCsv(params = {}) {
    const response = await api.get('/admin-portal/payments/export/', { params, responseType: 'blob' });
    const url = window.URL.createObjectURL(new Blob([response.data], { type: 'text/csv;charset=utf-8;' }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', 'peekpage_payments_export.csv');
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },

  async getMonitoringOverview() {
    const response = await api.get('/admin-portal/payments/monitoring/');
    return response.data;
  },

  async getWebhookLogs(params = {}) {
    const response = await api.get('/admin-portal/payments/webhooks/', { params });
    return response.data;
  },

  async retryWebhookEvent(id) {
    const response = await api.post(`/admin-portal/payments/webhooks/${id}/retry/`);
    return response.data;
  },

  async getDisputes(params = {}) {
    const response = await api.get('/admin-portal/payments/disputes/', { params });
    return response.data;
  },

  async updateDisputeNotes(id, adminNotes) {
    const response = await api.patch(`/admin-portal/payments/disputes/${id}/`, { admin_notes: adminNotes });
    return response.data;
  },

  async getSecurityAlerts(params = {}) {
    const response = await api.get('/admin-portal/payments/security-alerts/', { params });
    return response.data;
  },

  async updateSecurityAlert(id, data) {
    const response = await api.patch(`/admin-portal/payments/security-alerts/${id}/`, data);
    return response.data;
  },

  async getGatewayHealth() {
    const response = await api.get('/admin-portal/payments/gateway-health/');
    return response.data;
  },

  async reconcilePayments(paymentIds, applySafeFixes = false) {
    const response = await api.post('/admin-portal/payments/reconcile/', {
      payment_ids: paymentIds,
      apply_safe_fixes: applySafeFixes,
    });
    return response.data;
  },
};
