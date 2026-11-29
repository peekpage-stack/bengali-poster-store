import api from './api';

export const notificationApi = {
  async getNotifications(params = {}) {
    const response = await api.get('/admin-portal/notifications/', { params });
    const results = Array.isArray(response.data) ? response.data : response.data?.results;
    return {
      notifications: Array.isArray(results) ? results : [],
      count: response.data?.count ?? (Array.isArray(results) ? results.length : 0),
      unreadCount: response.data?.unread_count ?? 0,
    };
  },

  async getUnreadCount() {
    const response = await api.get('/admin-portal/notifications/unread-count/');
    return response.data?.unread_count ?? 0;
  },

  async markReadUnread(id, isRead) {
    const response = await api.patch(`/admin-portal/notifications/${id}/`, { is_read: Boolean(isRead) });
    window.dispatchEvent(new Event('notifications:updated'));
    return response.data;
  },

  async markAllRead() {
    const response = await api.patch('/admin-portal/notifications/read-all/');
    window.dispatchEvent(new Event('notifications:updated'));
    return response.data;
  },

  async deleteNotification(id) {
    const response = await api.delete(`/admin-portal/notifications/${id}/`);
    window.dispatchEvent(new Event('notifications:updated'));
    return response.data;
  },

  async sendCustomerEmail(payload) {
    const response = await api.post('/admin-portal/notifications/send-customer/', payload);
    window.dispatchEvent(new Event('notifications:updated'));
    return response.data;
  },
};

export default notificationApi;
