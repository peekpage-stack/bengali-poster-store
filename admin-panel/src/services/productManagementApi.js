import api from './api';

const normalizeProduct = (product) => ({
  id: Number(product.id),
  title: product.title || '',
  bengaliTitle: product.bengali_title || '',
  description: product.description || '',
  descriptionBn: product.description_bn || '',
  sku: product.sku || '',
  tags: product.tags || '',
  category: product.category || 'Classic Cinema',
  categoryFk: product.category_fk || null,
  categories: Array.isArray(product.categories) ? product.categories.map(Number) : [],
  categoryDetails: Array.isArray(product.category_details) ? product.category_details : [],
  categoryDisplay: product.category_display || product.category || '',
  image: product.image_url || product.image || '',
  imageAlt: product.image_alt || '',
  basePrice: product.base_price ?? '',
  startingPrice: product.starting_price ?? product.base_price ?? '',
  mrp: product.mrp ?? '',
  costPrice: product.cost_price ?? '',
  discountPct: product.discount_pct ?? null,
  pricingMode: product.pricing_mode || 'STANDARD',
  bulkDiscountEnabled: product.bulk_discount_enabled ?? true,
  allowIndividualPurchase: product.allow_individual_purchase ?? true,
  allowBulkPurchase: product.allow_bulk_purchase ?? true,
  availableSizes: Array.isArray(product.available_sizes) ? product.available_sizes : ['A4'],
  sizePricings: Array.isArray(product.size_pricings) ? product.size_pricings : [],
  stock: product.stock ?? 0,
  lowStockThreshold: product.low_stock_threshold ?? 5,
  isActive: product.is_active ?? true,
  isArchived: product.is_archived ?? false,
  isFeatured: product.is_featured ?? false,
  isNewArrival: product.is_new_arrival ?? false,
  isBestSeller: product.is_best_seller ?? false,
  updatedAt: product.updated_at,
  createdAt: product.created_at,
});

const toFormData = (product) => {
  const formData = new FormData();
  formData.append('title', product.title || '');
  formData.append('bengali_title', product.bengaliTitle || '');
  formData.append('description', product.description || '');
  formData.append('description_bn', product.descriptionBn || '');
  formData.append('sku', product.sku || '');
  formData.append('tags', product.tags || '');
  formData.append('category', product.category || 'Classic Cinema');
  if (Array.isArray(product.categories)) {
    formData.append('categories', JSON.stringify(product.categories.map(Number)));
  }
  formData.append('base_price', String(product.basePrice ?? ''));
  if (product.mrp !== undefined && product.mrp !== '' && product.mrp !== null) {
    formData.append('mrp', String(product.mrp));
  } else {
    formData.append('mrp', '');
  }
  if (product.costPrice !== undefined && product.costPrice !== '' && product.costPrice !== null) {
    formData.append('cost_price', String(product.costPrice));
  } else {
    formData.append('cost_price', '');
  }
  formData.append('stock', String(product.stock ?? 0));
  formData.append('low_stock_threshold', String(product.lowStockThreshold ?? 5));
  formData.append('is_active', String(Boolean(product.isActive)));
  formData.append('is_featured', String(Boolean(product.isFeatured)));
  formData.append('is_new_arrival', String(Boolean(product.isNewArrival)));
  formData.append('is_best_seller', String(Boolean(product.isBestSeller)));
  if (product.pricingMode) {
    formData.append('pricing_mode', String(product.pricingMode));
  }
  if (product.bulkDiscountEnabled !== undefined) {
    formData.append('bulk_discount_enabled', String(Boolean(product.bulkDiscountEnabled)));
  }
  if (product.allowIndividualPurchase !== undefined) {
    formData.append('allow_individual_purchase', String(Boolean(product.allowIndividualPurchase)));
  }
  if (product.allowBulkPurchase !== undefined) {
    formData.append('allow_bulk_purchase', String(Boolean(product.allowBulkPurchase)));
  }
  if (Array.isArray(product.sizePricings) && product.sizePricings.length > 0) {
    formData.append('size_pricings', JSON.stringify(product.sizePricings));
  }
  if (product.confirmUnusualPricing) {
    formData.append('confirm_unusual_pricing', 'true');
  }
  formData.append('image_alt', product.imageAlt || '');
  if (product.imageFile) formData.append('image', product.imageFile);
  return formData;
};

const unwrapList = (data) => {
  const results = Array.isArray(data) ? data : data?.results;
  if (!Array.isArray(results)) {
    throw new Error('The products endpoint returned an unexpected response.');
  }
  return results.map(normalizeProduct);
};

export const adminProductsApi = {
  async getAll(params = {}) {
    const response = await api.get('/products/manage/', { params });
    return unwrapList(response.data);
  },

  async getAllWithMetadata(params = {}) {
    const response = await api.get('/products/manage/', { params });
    const threshold = Number(response.headers['x-low-stock-threshold']);
    return {
      products: unwrapList(response.data),
      lowStockThreshold: Number.isInteger(threshold) && threshold >= 0 ? threshold : null,
    };
  },

  async getById(id) {
    const response = await api.get(`/products/manage/${id}/`);
    return normalizeProduct(response.data);
  },

  async create(product) {
    const response = await api.post('/products/manage/', toFormData(product));
    return normalizeProduct(response.data);
  },

  async update(id, product) {
    const response = await api.patch(`/products/manage/${id}/`, toFormData(product));
    return normalizeProduct(response.data);
  },

  async delete(id) {
    const response = await api.delete(`/products/manage/${id}/`);
    return response.data;
  },

  async duplicate(id) {
    const response = await api.post(`/products/manage/${id}/duplicate/`);
    return normalizeProduct(response.data);
  },

  async archive(id) {
    const response = await api.post(`/products/manage/${id}/archive/`);
    return response.data;
  },

  async activate(id) {
    const response = await api.post(`/products/manage/${id}/activate/`);
    return response.data;
  },

  async removeImage(id) {
    const response = await api.delete(`/products/manage/${id}/image/`);
    return response.data;
  },

  async getPricingDefaults() {
    const response = await api.get('/products/manage/pricing-defaults/');
    return response.data;
  },

  async getPricing(id) {
    const response = await api.get(`/products/manage/${id}/pricing/`);
    return response.data;
  },

  async updatePricing(id, payload) {
    const response = await api.put(`/products/manage/${id}/pricing/`, payload);
    return response.data;
  },

  async getGlobalPricing() {
    const response = await api.get('/products/manage/global-pricing/');
    return response.data;
  },

  async updateGlobalPricing(payload) {
    const response = await api.put('/products/manage/global-pricing/', payload);
    return response.data;
  },

  async bulkPricingAction(payload) {
    const response = await api.post('/products/manage/bulk-pricing/', payload);
    return response.data;
  },

  async bulkUpdateStatus(ids, isActive) {
    const response = await api.patch('/products/manage/bulk-status/', { ids, is_active: isActive });
    return response.data;
  },

  async bulkAction(payload) {
    const response = await api.post('/products/manage/bulk-action/', payload);
    return response.data;
  },

  async getCategories() {
    try {
      const response = await api.get('/products/categories/');
      const results = Array.isArray(response.data) ? response.data : response.data?.results;
      return Array.isArray(results) ? results : [];
    } catch {
      return [];
    }
  },

  getCsvExportUrl() {
    const baseURL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api').replace(/\/+$/, '');
    return `${baseURL}/products/manage/export.csv`;
  },

  async downloadCsv(params = {}) {
    const response = await api.get('/products/manage/export.csv', {
      params,
      responseType: 'blob',
    });
    const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.setAttribute('download', `products_${new Date().toISOString().slice(0, 10)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  },
};
