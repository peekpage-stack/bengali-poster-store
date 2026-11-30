import api from './api';

export const settingsApi = {
  async getSettings() {
    const response = await api.get('/admin-portal/settings/');
    return response.data;
  },

  async updateSettings(payload) {
    const response = await api.put('/admin-portal/settings/', payload);
    return response.data;
  },
};
