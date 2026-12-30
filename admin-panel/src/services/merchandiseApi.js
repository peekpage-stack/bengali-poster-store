import api from './api';

export const adminMerchandiseApi = {
  // Categories (let browser/Axios auto-attach multipart boundary!)
  async getCategories(params = {}) {
    const res = await api.get('/admin-portal/merchandise/categories/', { params });
    return Array.isArray(res.data) ? res.data : (res.data?.results || []);
  },
  async createCategory(formData) {
    const res = await api.post('/admin-portal/merchandise/categories/', formData);
    return res.data;
  },
  async updateCategory(id, formData) {
    const res = await api.patch(`/admin-portal/merchandise/categories/${id}/`, formData);
    return res.data;
  },
  async deleteCategory(id) {
    const res = await api.delete(`/admin-portal/merchandise/categories/${id}/`);
    return res.data;
  },

  // Products (let browser/Axios auto-attach multipart boundary!)
  async getProducts(params = {}) {
    const res = await api.get('/admin-portal/merchandise/products/', { params });
    return res.data;
  },
  async createProduct(formData) {
    const res = await api.post('/admin-portal/merchandise/products/', formData);
    return res.data;
  },
  async updateProduct(id, formData) {
    const res = await api.patch(`/admin-portal/merchandise/products/${id}/`, formData);
    return res.data;
  },
  async deleteProduct(id) {
    const res = await api.delete(`/admin-portal/merchandise/products/${id}/`);
    return res.data;
  },
  async uploadImage(productId, formData) {
    const res = await api.post(`/admin-portal/merchandise/products/${productId}/images/`, formData);
    return res.data;
  },
  async deleteImage(productId, imgId) {
    const res = await api.delete(`/admin-portal/merchandise/products/${productId}/images/${imgId}/`);
    return res.data;
  },
  async setPrimaryImage(productId, imgId) {
    const res = await api.patch(`/admin-portal/merchandise/products/${productId}/images/${imgId}/`, {
      is_primary: true,
    });
    return res.data;
  },
  async adjustStock(productId, payload) {
    const res = await api.post(`/admin-portal/merchandise/products/${productId}/stock/`, payload);
    return res.data;
  },

  // Homepage Management
  async getHomepageConfig() {
    const res = await api.get('/admin-portal/merchandise/homepage-config/');
    return res.data;
  },
  async updateHomepageItem(payload) {
    const res = await api.patch('/admin-portal/merchandise/homepage-config/', payload);
    return res.data;
  },
};
