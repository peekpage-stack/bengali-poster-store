import api from './api';

export const adminAuthApi = {
  async login(username, password) {
    const response = await api.post('/admin-portal/login/', { username, password });
    return response.data;
  },

  async verifyToken() {
    const response = await api.get('/admin-portal/verify/');
    return response.data;
  },

  async logout() {
    await api.post('/admin-portal/logout/');
  },
};
