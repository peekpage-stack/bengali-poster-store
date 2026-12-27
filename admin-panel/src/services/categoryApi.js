import api from './api';

export const categoryApi = {
  // -------------------------------------------------------------
  // Categories API
  // -------------------------------------------------------------
  async getCategories(params = {}) {
    const response = await api.get('/admin-portal/categories/', { params });
    const results = Array.isArray(response.data) ? response.data : response.data?.results;
    return {
      categories: Array.isArray(results) ? results : [],
      count: response.data?.count ?? (Array.isArray(results) ? results.length : 0),
    };
  },

  async getCategory(id) {
    const response = await api.get(`/admin-portal/categories/${id}/`);
    return response.data;
  },

  async createCategory(payload) {
    // If payload is FormData or contains a thumbnail File, send as FormData
    let body = payload;
    let headers = {};
    if (!(payload instanceof FormData) && payload.thumbnail instanceof File) {
      body = new FormData();
      Object.entries(payload).forEach(([key, val]) => {
        if (val !== undefined && val !== null) {
          body.append(key, val);
        }
      });
      headers['Content-Type'] = 'multipart/form-data';
    } else if (payload instanceof FormData) {
      headers['Content-Type'] = 'multipart/form-data';
    }

    const response = await api.post('/admin-portal/categories/', body, { headers });
    return response.data;
  },

  async updateCategory(id, payload) {
    let body = payload;
    let headers = {};
    if (!(payload instanceof FormData) && payload.thumbnail instanceof File) {
      body = new FormData();
      Object.entries(payload).forEach(([key, val]) => {
        if (val !== undefined && val !== null) {
          body.append(key, val);
        }
      });
      headers['Content-Type'] = 'multipart/form-data';
    } else if (payload instanceof FormData) {
      headers['Content-Type'] = 'multipart/form-data';
    }

    const response = await api.patch(`/admin-portal/categories/${id}/`, body, { headers });
    return response.data;
  },

  async deleteCategory(id, options = {}) {
    const params = {};
    if (options.reassign_to) params.reassign_to = options.reassign_to;
    if (options.mode) params.mode = options.mode;
    const response = await api.delete(`/admin-portal/categories/${id}/`, { params });
    return response.data;
  },

  async getCategoryProducts(id, search = '') {
    const params = search.trim() ? { search: search.trim() } : {};
    const response = await api.get(`/admin-portal/categories/${id}/products/`, { params });
    return response.data;
  },

  async manageCategoryProducts(id, action, productIds) {
    const response = await api.post(`/admin-portal/categories/${id}/products/`, {
      action,
      product_ids: productIds,
    });
    return response.data;
  },

  // -------------------------------------------------------------
  // Collections API
  // -------------------------------------------------------------
  async getCollections(params = {}) {
    const response = await api.get('/admin-portal/collections/', { params });
    const results = Array.isArray(response.data) ? response.data : response.data?.results;
    return {
      collections: Array.isArray(results) ? results : [],
      count: response.data?.count ?? (Array.isArray(results) ? results.length : 0),
    };
  },

  async getCollection(id) {
    const response = await api.get(`/admin-portal/collections/${id}/`);
    return response.data;
  },

  async createCollection(payload) {
    let body = payload;
    let headers = {};
    if (!(payload instanceof FormData) && (payload.thumbnail instanceof File || payload.banner instanceof File)) {
      body = new FormData();
      Object.entries(payload).forEach(([key, val]) => {
        if (val === undefined || val === null) return;
        if (key === 'items_pricing' || key === 'product_ids' || key === 'bundle_materials' || key === 'bundle_size_prices') {
          body.append(key, JSON.stringify(val));
        } else {
          body.append(key, val);
        }
      });
      headers['Content-Type'] = 'multipart/form-data';
    } else if (payload instanceof FormData) {
      headers['Content-Type'] = 'multipart/form-data';
    }
    const response = await api.post('/admin-portal/collections/', body, { headers });
    return response.data;
  },

  async updateCollection(id, payload) {
    let body = payload;
    let headers = {};
    if (!(payload instanceof FormData) && (payload.thumbnail instanceof File || payload.banner instanceof File)) {
      body = new FormData();
      Object.entries(payload).forEach(([key, val]) => {
        if (val === undefined || val === null) return;
        if (key === 'items_pricing' || key === 'product_ids' || key === 'bundle_materials' || key === 'bundle_size_prices') {
          body.append(key, JSON.stringify(val));
        } else {
          body.append(key, val);
        }
      });
      headers['Content-Type'] = 'multipart/form-data';
    } else if (payload instanceof FormData) {
      headers['Content-Type'] = 'multipart/form-data';
    }
    const response = await api.patch(`/admin-portal/collections/${id}/`, body, { headers });
    return response.data;
  },

  async deleteCollection(id) {
    const response = await api.delete(`/admin-portal/collections/${id}/`);
    return response.data;
  },

  async syncCollectionRule(id) {
    const response = await api.post(`/admin-portal/collections/${id}/sync/`);
    return response.data;
  },

  // -------------------------------------------------------------
  // Helper: Catalog posters for manual collection selection
  // -------------------------------------------------------------
  async getCatalogProducts(params = {}) {
    const response = await api.get('/products/manage/', {
      params: { page_size: 100, is_archived: false, ...params }
    });
    const results = Array.isArray(response.data) ? response.data : response.data?.results;
    return Array.isArray(results) ? results : [];
  },

  async undoAction(actionId) {
    const response = await api.post(`/admin-portal/undo/${actionId}/`);
    return response.data;
  },
};

export default categoryApi;
