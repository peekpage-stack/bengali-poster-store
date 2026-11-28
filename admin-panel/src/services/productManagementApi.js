import api from './api';

const normalizeProduct = (product) => ({
  id: Number(product.id),
  title: product.title,
  bengaliTitle: product.bengali_title || '',
  description: product.description || '',
  category: product.category,
  image: product.image_url || product.image || '',
  basePrice: product.base_price,
  stock: product.stock,
  isActive: product.is_active,
  updatedAt: product.updated_at,
});

const toFormData = (product) => {
  const formData = new FormData();
  formData.append('title', product.title);
  formData.append('bengali_title', product.bengaliTitle);
  formData.append('description', product.description);
  formData.append('category', product.category);
  formData.append('base_price', String(product.basePrice));
  formData.append('stock', String(product.stock));
  formData.append('is_active', String(product.isActive));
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
  async getAll() {
    const response = await api.get('/products/manage/');
    return unwrapList(response.data);
  },

  async getAllWithMetadata() {
    const response = await api.get('/products/manage/');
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
    await api.delete(`/products/manage/${id}/`);
  },
};
