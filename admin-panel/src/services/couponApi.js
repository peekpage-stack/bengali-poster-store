import api from './api';

export const couponApi = {
  async getCoupons(params = {}) {
    const response = await api.get('/admin-portal/coupons/', { params });
    const results = Array.isArray(response.data) ? response.data : response.data?.results;
    return {
      coupons: Array.isArray(results) ? results : [],
      count: response.data?.count ?? (Array.isArray(results) ? results.length : 0),
    };
  },

  async getCoupon(idOrCode) {
    const response = await api.get(`/admin-portal/coupons/${idOrCode}/`);
    return response.data;
  },

  async createCoupon(payload) {
    const response = await api.post('/admin-portal/coupons/', payload);
    return response.data;
  },

  async updateCoupon(idOrCode, payload) {
    const response = await api.patch(`/admin-portal/coupons/${idOrCode}/`, payload);
    return response.data;
  },

  async deleteCoupon(idOrCode) {
    const response = await api.delete(`/admin-portal/coupons/${idOrCode}/`);
    return response.data;
  },

  async toggleCouponActive(idOrCode) {
    const response = await api.post(`/admin-portal/coupons/${idOrCode}/toggle-active/`);
    return response.data;
  },

  async getCouponUsages(idOrCode, params = {}) {
    const response = await api.get(`/admin-portal/coupons/${idOrCode}/usages/`, { params });
    return response.data;
  },

  async getCatalogOptions() {
    const [productsRes, categoriesRes, merchRes, merchCatsRes] = await Promise.all([
      api.get('/products/manage/', { params: { page_size: 100, is_archived: false } }),
      api.get('/admin-portal/categories/', { params: { is_active: 'true' } }),
      api.get('/admin-portal/merchandise/products/', { params: { page_size: 100, status: 'active' } }).catch(() => ({ data: [] })),
      api.get('/admin-portal/merchandise/categories/').catch(() => ({ data: [] })),
    ]);

    const extract = (data) => (Array.isArray(data) ? data : data?.results || []);

    return {
      products: extract(productsRes.data),
      categories: extract(categoriesRes.data),
      merchandise: extract(merchRes.data),
      merchandiseCategories: extract(merchCatsRes.data),
    };
  },

  async undoAction(actionId) {
    const response = await api.post(`/admin-portal/undo/${actionId}/`);
    return response.data;
  },
};

export default couponApi;
