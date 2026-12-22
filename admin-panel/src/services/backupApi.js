import api from './api';

export const backupApi = {
  async getOverview() {
    const response = await api.get('/admin-portal/backups/');
    return response.data;
  },

  async getDiagnostics() {
    const response = await api.get('/admin-portal/backups/diagnostics/');
    return response.data;
  },

  async getDestinations() {
    const response = await api.get('/admin-portal/backups/destinations/');
    return response.data;
  },

  async saveDestinations(payload) {
    const response = await api.put('/admin-portal/backups/destinations/', payload);
    return response.data;
  },

  async getStatus() {
    const response = await api.get('/admin-portal/backups/status/');
    return response.data;
  },

  async getJobs(params = {}) {
    const response = await api.get('/admin-portal/backups/jobs/', { params });
    return response.data;
  },

  async getJob(jobId) {
    const response = await api.get(`/admin-portal/backups/jobs/${encodeURIComponent(jobId)}/`);
    return response.data;
  },

  async getHistory(params = {}) {
    const response = await api.get('/admin-portal/backups/history/', { params });
    return response.data;
  },

  async getDetail(backupId) {
    const response = await api.get(`/admin-portal/backups/${encodeURIComponent(backupId)}/`);
    return response.data;
  },

  async createBackup(payload = { confirmed: true, backup_type: 'manual', destinations: { vps: true } }) {
    const response = await api.post('/admin-portal/backups/create/', payload);
    return response.data;
  },

  async retryDestination(backupId, destination) {
    const response = await api.post(`/admin-portal/backups/${encodeURIComponent(backupId)}/retry/`, { destination });
    return response.data;
  },

  async verifyBackup(backupId, full = false) {
    const response = await api.post('/admin-portal/backups/verify/', { backup_id: backupId, full });
    return response.data;
  },

  async restoreBackup(payload) {
    const response = await api.post('/admin-portal/backups/restore/', payload);
    return response.data;
  },

  async deleteBackup(backupId, payload) {
    const response = await api.post(`/admin-portal/backups/${encodeURIComponent(backupId)}/delete/`, payload);
    return response.data;
  },

  async getRetention() {
    const response = await api.get('/admin-portal/backups/retention/');
    return response.data;
  },

  async updateRetention(payload) {
    const response = await api.put('/admin-portal/backups/retention/', payload);
    return response.data;
  },

  async previewCleanup() {
    const response = await api.post('/admin-portal/backups/cleanup/', { dry_run: true });
    return response.data;
  },

  async executeCleanup(confirmPassword) {
    const response = await api.post('/admin-portal/backups/cleanup/', {
      dry_run: false,
      confirmed: true,
      confirm_password: confirmPassword,
    });
    return response.data;
  },

  async getSyncStatus() {
    const response = await api.get('/admin-portal/backups/sync-status/');
    return response.data;
  },

  async getSchedule() {
    const response = await api.get('/admin-portal/backups/schedule/');
    return response.data;
  },

  async updateSchedule(payload) {
    const response = await api.put('/admin-portal/backups/schedule/', payload);
    return response.data;
  },

  async getOperationLogs(params = {}) {
    const response = await api.get('/admin-portal/backups/logs/', { params });
    return response.data;
  },

  async exportOperationLogs(params = {}, fileFormat = 'csv') {
    const response = await api.get('/admin-portal/backups/logs/export/', {
      params: { ...params, file_format: fileFormat },
      responseType: 'blob',
    });
    return response.data;
  },

  async getNotifications() {
    const response = await api.get('/admin-portal/backups/notifications/');
    return response.data;
  },

  async markNotificationsRead(id = null) {
    const response = await api.post('/admin-portal/backups/notifications/', id ? { id } : {});
    return response.data;
  },
};

export default backupApi;
