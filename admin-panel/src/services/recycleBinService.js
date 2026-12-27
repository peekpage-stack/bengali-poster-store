import api from './api';

export const recycleBinApi = {
  async list(params = {}) {
    const { data } = await api.get('/admin-portal/recycle-bin/', { params });
    return data;
  },
  async restore(id) {
    const { data } = await api.post(`/admin-portal/recycle-bin/${id}/restore/`);
    return data;
  },
  async permanentDelete(id) {
    const { data } = await api.delete(`/admin-portal/recycle-bin/${id}/permanent-delete/`);
    return data;
  },
  async bulkRestore(ids) {
    const { data } = await api.post('/admin-portal/recycle-bin/bulk-restore/', { ids });
    return data;
  },
  async bulkPermanentDelete(ids) {
    const { data } = await api.post('/admin-portal/recycle-bin/bulk-permanent-delete/', { ids });
    return data;
  },
};

export const monitoringApi = {
  async getOverview(params = {}) {
    const { data } = await api.get('/admin-portal/monitoring/overview/', { params });
    return data;
  },
  async getLiveVisitors() {
    const { data } = await api.get('/admin-portal/monitoring/live-visitors/');
    return data;
  },
  async getHealth() {
    const { data } = await api.get('/admin-portal/monitoring/health/');
    return data;
  },
};
