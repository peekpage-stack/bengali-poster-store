import api from './api';

export const inventoryApi = {
  async getOverview() {
    const response = await api.get('/admin-portal/inventory/overview/');
    return response.data;
  },

  async getProducts(params = {}) {
    const response = await api.get('/admin-portal/inventory/products/', { params });
    const results = Array.isArray(response.data) ? response.data : response.data?.results;
    return {
      products: Array.isArray(results) ? results : [],
      count: response.data?.count ?? (Array.isArray(results) ? results.length : 0),
    };
  },

  async getMovements(params = {}) {
    const response = await api.get('/admin-portal/inventory/movements/', { params });
    const results = Array.isArray(response.data) ? response.data : response.data?.results;
    return {
      movements: Array.isArray(results) ? results : [],
      count: response.data?.count ?? (Array.isArray(results) ? results.length : 0),
    };
  },

  async adjustStock({ posterId, movementType, quantityChange, reason, note, orderId }) {
    const payload = {
      poster: posterId,
      movement_type: movementType,
      quantity_change: Number(quantityChange),
      reason: reason?.trim() || '',
      note: note?.trim() || '',
    };
    if (orderId) payload.order = orderId;

    const response = await api.post('/admin-portal/inventory/adjust/', payload);
    return response.data;
  },

  async undoAdjustment(actionId) {
    const response = await api.post(`/admin-portal/undo/${actionId}/`);
    return response.data;
  },

  async bulkAdjustStock(payload) {
    const response = await api.post('/admin-portal/inventory/bulk-adjust/', payload);
    return response.data;
  },

  async downloadCsv(type = 'stock', ids = null) {
    const params = { type };
    if (Array.isArray(ids) && ids.length > 0) {
      params.ids = ids.join(',');
    }
    const response = await api.get('/admin-portal/inventory/export.csv', {
      params,
      responseType: 'blob',
    });
    const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.setAttribute('download', `inventory_${type}_${new Date().toISOString().slice(0, 10)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  },
};
