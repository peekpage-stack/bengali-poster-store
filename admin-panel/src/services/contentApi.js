import api from './api';

function unwrapList(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.results)) return data.results;
  return [];
}

export const contentApi = {
  // Content Blocks (Banners, Static Pages, Announcement Bar, etc.)
  async getBlocks(params = {}) {
    const response = await api.get('/admin-portal/site-content/blocks/', { params });
    return unwrapList(response.data);
  },
  async createBlock(payload) {
    const response = await api.post('/admin-portal/site-content/blocks/', payload);
    return response.data;
  },
  async updateBlock(id, payload) {
    const response = await api.put(`/admin-portal/site-content/blocks/${id}/`, payload);
    return response.data;
  },
  async deleteBlock(id) {
    const response = await api.delete(`/admin-portal/site-content/blocks/${id}/`);
    return response.data;
  },

  // Key-Value Site Settings (Announcement text, WhatsApp link, Footer note)
  async getSiteSettings(params = {}) {
    const response = await api.get('/admin-portal/site-content/settings/', { params });
    return unwrapList(response.data);
  },
  async createSiteSetting(payload) {
    const response = await api.post('/admin-portal/site-content/settings/', payload);
    return response.data;
  },
  async updateSiteSetting(id, payload) {
    const response = await api.put(`/admin-portal/site-content/settings/${id}/`, payload);
    return response.data;
  },
  async deleteSiteSetting(id) {
    const response = await api.delete(`/admin-portal/site-content/settings/${id}/`);
    return response.data;
  },

  // Social Media Links
  async getSocialLinks(params = {}) {
    const response = await api.get('/admin-portal/site-content/social-links/', { params });
    return unwrapList(response.data);
  },
  async createSocialLink(payload) {
    const response = await api.post('/admin-portal/site-content/social-links/', payload);
    return response.data;
  },
  async updateSocialLink(id, payload) {
    const response = await api.put(`/admin-portal/site-content/social-links/${id}/`, payload);
    return response.data;
  },
  async deleteSocialLink(id) {
    const response = await api.delete(`/admin-portal/site-content/social-links/${id}/`);
    return response.data;
  },

  // Contact Us Enquiries
  async getInquiries(params = {}) {
    const response = await api.get('/admin-portal/site-content/inquiries/', { params });
    return unwrapList(response.data);
  },
  async updateInquiryStatus(id, status) {
    const response = await api.patch(`/admin-portal/site-content/inquiries/${id}/`, { status });
    return response.data;
  },

  // Structured Announcements & Maintenance Notices
  async getAnnouncements() {
    const response = await api.get('/admin-portal/site-content/announcements/');
    return unwrapList(response.data);
  },
  async createAnnouncement(payload) {
    const response = await api.post('/admin-portal/site-content/announcements/', payload);
    return response.data;
  },
  async updateAnnouncement(id, payload) {
    const response = await api.patch(`/admin-portal/site-content/announcements/${id}/`, payload);
    return response.data;
  },
  async deleteAnnouncement(id) {
    const response = await api.delete(`/admin-portal/site-content/announcements/${id}/`);
    return response.data;
  },

  // Promotional Banners & Offer Ribbons
  async getPromoBanners() {
    const response = await api.get('/admin-portal/site-content/promotional-banners/');
    return unwrapList(response.data);
  },
  async createPromoBanner(payload) {
    const response = await api.post('/admin-portal/site-content/promotional-banners/', payload);
    return response.data;
  },
  async updatePromoBanner(id, payload) {
    const response = await api.patch(`/admin-portal/site-content/promotional-banners/${id}/`, payload);
    return response.data;
  },
  async deletePromoBanner(id) {
    const response = await api.delete(`/admin-portal/site-content/promotional-banners/${id}/`);
    return response.data;
  },
};
