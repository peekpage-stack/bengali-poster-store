import axios from 'axios';
import {
  clearCustomerSession,
  getAccessToken,
  getSessionStorage,
  readStoredValue,
  setMemoryAccessToken,
  writeStoredValue,
  CUSTOMER_REFRESH_KEY,
  CUSTOMER_TOKEN_KEY,
} from '../utils/customerStorage';

// Base API URL — configure VITE_API_URL in customer-frontend/.env
const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

const publicAuthClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
});

let refreshRequest = null;

// Request interceptor to attach JWT token if present
apiClient.interceptors.request.use(
  (config) => {
    const token = getAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor to handle common errors gracefully
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const requestUrl = error.config?.url || '';
    const isPublicAuthRequest = /\/auth\/(login|register|password-reset(?:-confirm)?|token\/refresh|logout)\/?$/.test(requestUrl);
    if (
      error.response?.status === 401
      && !isPublicAuthRequest
    ) {
      const request = error.config;
      const refreshToken = readStoredValue(
        getSessionStorage(),
        CUSTOMER_REFRESH_KEY,
      );
      if (request && !request._customerRefreshRetried && refreshToken) {
        request._customerRefreshRetried = true;
        if (!refreshRequest) {
          refreshRequest = publicAuthClient.post('/auth/token/refresh/', {
            refresh: refreshToken,
          })
            .then(({ data }) => {
              if (!data?.access || !data?.refresh) {
                throw new Error('The refresh response did not contain rotated tokens.');
              }
              writeStoredValue(getSessionStorage(), CUSTOMER_TOKEN_KEY, data.access);
              writeStoredValue(getSessionStorage(), CUSTOMER_REFRESH_KEY, data.refresh);
              setMemoryAccessToken(data.access);
              return data.access;
            })
            .catch((refreshError) => {
              clearCustomerSession();
              window.dispatchEvent(new Event('customer:unauthorized'));
              throw refreshError;
            })
            .finally(() => {
              refreshRequest = null;
            });
        }
        try {
          const accessToken = await refreshRequest;
          request.headers.Authorization = `Bearer ${accessToken}`;
          return apiClient(request);
        } catch (refreshError) {
          return Promise.reject(refreshError);
        }
      }
      clearCustomerSession();
      window.dispatchEvent(new Event('customer:unauthorized'));
    }
    return Promise.reject(error);
  }
);

// ==========================================
// POSTER SIZE OPTIONS
// ==========================================

export const PRODUCT_SIZES = [
  {
    id: 'A5',
    name: 'A5',
    dimensions: '14.8 × 21 cm (5.8 × 8.3 in)',
    isPopular: false,
    priceMultiplier: 0.85,
  },
  {
    id: 'A4',
    name: 'A4',
    dimensions: '21 × 29.7 cm (8.3 × 11.7 in)',
    isPopular: true,
    priceMultiplier: 1.0,
  },
  {
    id: 'A3',
    name: 'A3',
    dimensions: '29.7 × 42 cm (11.7 × 16.5 in)',
    isPopular: false,
    priceMultiplier: 2.15,
  },
];

// ==========================================
// BESPOKE ARCHIVAL FRAME FINISHES & MAT OPTIONS
// ==========================================

export const FRAME_FINISHES = [
  {
    id: 'unframed',
    name: 'Unframed Print',
    price: 0,
    description: 'Shipped rolled in archival 3-ply kraft tube',
    colorCode: '#e5e7eb',
  },
  {
    id: 'teak',
    name: 'Plantation Teak',
    price: 299,
    description: 'Hand-waxed solid Burma teakwood frame',
    colorCode: '#6b4423',
  },
  {
    id: 'noir',
    name: 'Architectural Noir',
    price: 249,
    description: 'Sleek matte black aluminum museum frame',
    colorCode: '#1f2937',
  },
  {
    id: 'gold',
    name: 'Vintage Gilded Gold',
    price: 349,
    description: 'Distressed gold leaf heirloom gallery finish',
    colorCode: '#b48325',
  },
];

export const MAT_OPTIONS = [
  {
    id: 'none',
    name: 'Full Bleed (Flush)',
    price: 0,
    description: 'No mat board, print extends to inner edge',
  },
  {
    id: 'ivory',
    name: 'Archival Warm Ivory',
    price: 99,
    description: '2-inch acid-free 4-ply beveled mat board',
  },
  {
    id: 'white',
    name: 'Museum White',
    price: 99,
    description: '2-inch archival cotton rag white mat board',
  },
];

// ==========================================
// PRODUCT DATA ADAPTER
// ==========================================

/**
 * Adapts a Django REST Framework Poster serializer response object
 * into the frontend product representation expected by React components.
 *
 * Backend fields (from PosterSerializer):
 * - id (integer primary key)
 * - title (string)
 * - bengali_title (string)
 * - description (string)
 * - category (string choice, e.g. 'Classic Cinema')
 * - category_display (human readable label, e.g. 'Classic Cinema (সত্যজিৎ, ঋত্বিক, মৃণাল)')
 * - image (string, relative path e.g. '/media/posters/feluda.jpg')
 * - image_url (string, fully-qualified URL e.g. 'http://127.0.0.1:8000/media/posters/feluda.jpg')
 * - base_price (string or number from DecimalField, e.g. '69.00')
 * - stock (integer)
 * - is_active (boolean)
 * - created_at (string ISO timestamp)
 * - updated_at (string ISO timestamp)
 */
export function adaptProduct(poster) {
  if (!poster) return null;

  // Preserve actual numeric database ID
  const id = Number(poster.id);

  // Convert numeric price value safely without losing accuracy
  const price = typeof poster.base_price === 'number'
    ? poster.base_price
    : parseFloat(poster.base_price) || 0;

  // Image handling: prioritize backend-provided image_url, then relative image URI
  const image = poster.image_url || poster.image || null;

  const category = poster.category || 'Classic Cinema';
  const categoryDisplay = poster.category_display || category;
  const sizePricings = Array.isArray(poster.size_pricings) ? poster.size_pricings : [];
  const availableSizes = Array.isArray(poster.available_sizes) && poster.available_sizes.length > 0
    ? poster.available_sizes
    : ['A4'];
  const startingPrice = poster.starting_price !== undefined && poster.starting_price !== null
    ? (parseFloat(poster.starting_price) || price)
    : price;

  return {
    id,
    title: poster.title || '',
    bengaliTitle: poster.bengali_title || '',
    synopsis: poster.description || '',
    description: poster.description || '',
    category,
    categoryDisplay,
    collection: categoryDisplay,
    categories: Array.isArray(poster.categories) ? poster.categories.map(Number) : [],
    categoryDetails: Array.isArray(poster.category_details) ? poster.category_details : [],
    image,
    framedImage: poster.framed_image_url || poster.framed_image || null,
    hoverImage: image, // Single primary artwork image from backend
    price,
    startingPrice,
    mrp: poster.mrp !== null && poster.mrp !== undefined ? parseFloat(poster.mrp) : null,
    discountPct: poster.discount_pct ?? null,
    pricingMode: poster.pricing_mode || 'STANDARD',
    pricingProfileId: poster.pricing_profile ?? null,
    pricingProfileName: poster.pricing_profile_name || '',
    allowFramed: poster.allow_framed !== false,
    allowUnframed: poster.allow_unframed !== false,
    framePricingMode: poster.frame_pricing_mode || '',
    bulkDiscountEnabled: poster.bulk_discount_enabled !== false,
    allowIndividualPurchase: poster.allow_individual_purchase !== false,
    allowBulkPurchase: poster.allow_bulk_purchase !== false,
    sizePricings,
    availableSizes,
    customPricingOptions: Array.isArray(poster.custom_pricing_options) ? poster.custom_pricing_options : [],
    materials: Array.isArray(poster.material_details) ? poster.material_details : [],
    materialNotes: poster.material_notes || '',
    isFeatured: Boolean(poster.is_featured),
    isNewArrival: Boolean(poster.is_new_arrival),
    isBestSeller: Boolean(poster.is_best_seller),
    isTrending: Boolean(poster.is_trending),
    isLimitedEdition: Boolean(poster.is_limited_edition),
    isOnSale: Boolean(poster.is_on_sale),
    customBadges: Array.isArray(poster.custom_badges) ? poster.custom_badges : [],
    badges: Array.isArray(poster.badges) ? poster.badges : [],
    stock: typeof poster.stock === 'number' ? poster.stock : 0,
    isActive: poster.is_active !== false,
    createdAt: poster.created_at,
    updatedAt: poster.updated_at,
    tags: poster.tags
      ? String(poster.tags).split(',').map((t) => t.trim()).filter(Boolean)
      : [category, categoryDisplay].filter(Boolean),
    rating: null,
    reviewsCount: null,
    edition: poster.is_limited_edition ? 'Limited Edition' : null,
    sku: poster.sku || `PP-${String(id).padStart(4, '0')}`,
    curatorNotes: poster.description || null,
    paperSpec: poster.material_notes || '300 GSM Archival Heavyweight Matte Paper',
  };
}

export function buildCollections(products) {
  const grouped = new Map();
  products.forEach((product) => {
    if (!product.category) return;
    const items = grouped.get(product.category) || [];
    items.push(product);
    grouped.set(product.category, items);
  });

  return Array.from(grouped, ([category, items]) => {
    const categoryDisplay = items[0].categoryDisplay || category;
    return {
      id: category.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''),
      category,
      name: category,
      bengaliName: categoryDisplay,
      tagline: `${items.length} active posters`,
      description: `Explore active posters listed in the ${categoryDisplay} category.`,
      count: items.length,
      heroImage: items[0].image,
    };
  });
}

// ==========================================
// API CLIENT IMPLEMENTATION
// ==========================================

export const productsApi = {
  /**
   * Retrieves active posters from GET /api/products/
   * Supports backend parameters:
   * - search: string
   * - category: string
   * - ordering: string ('base_price', '-base_price', '-created_at', etc.)
   *
   * Handles both plain array and paginated { results: [...] } structures.
   * Throws errors on failure — no mock fallback.
   */
  getAll: async (params = {}) => {
    const apiParams = {};

    if (params.search && params.search.trim()) {
      apiParams.search = params.search.trim();
    }

    if (params.categories && Array.isArray(params.categories) && params.categories.length > 0) {
      apiParams.categories = params.categories.join(',');
    } else if (params.category && params.category !== 'All') {
      apiParams.category = params.category;
    }

    if (params.page && Number(params.page) > 1) {
      apiParams.page = Number(params.page);
    }
    if (params.pageSize) {
      apiParams.page_size = Number(params.pageSize);
    }

    if (params.ordering) {
      apiParams.ordering = params.ordering;
    } else if (params.sort) {
      if (params.sort === 'price-low') apiParams.ordering = 'base_price';
      else if (params.sort === 'price-high') apiParams.ordering = '-base_price';
      else if (params.sort === 'newest') apiParams.ordering = '-created_at';
    }

    const response = await apiClient.get('/products/', {
      params: { ...apiParams, _ts: Date.now() },
    });
    const data = response.data;

    // Handle both plain array and paginated { results: [...] } structures
    let rawList = [];
    let count = 0;

    if (Array.isArray(data)) {
      rawList = data;
      count = data.length;
    } else if (data && Array.isArray(data.results)) {
      rawList = data.results;
      count = typeof data.count === 'number' ? data.count : data.results.length;
    } else if (data && typeof data === 'object') {
      rawList = [data];
      count = 1;
    }

    const results = rawList.map(adaptProduct).filter(Boolean);

    return {
      count,
      next: data?.next || null,
      previous: data?.previous || null,
      results,
    };
  },

  /**
   * Fetches active dynamic categories from GET /api/products/public-categories/.
   */
  getCategories: async () => {
    const response = await apiClient.get('/products/public-categories/', {
      params: { _ts: Date.now() },
    });
    const data = response.data;
    const list = Array.isArray(data) ? data : (Array.isArray(data?.results) ? data.results : []);
    return list;
  },

  /**
   * Retrieves a single active poster by numeric database ID from GET /api/products/{id}/
   * Throws error on 404 or network failure — no mock fallback.
   */
  getById: async (id) => {
    const response = await apiClient.get(`/products/${id}/`, {
      params: { _ts: Date.now() },
    });
    return adaptProduct(response.data);
  },

  /**
   * Fetches fresh product & pricing data for a list of numeric poster IDs (used to sync existing cart items).
   */
  getByIds: async (ids = []) => {
    const uniqueIds = [...new Set((ids || []).map((v) => Number(v)).filter((n) => Number.isInteger(n) && n > 0))];
    if (uniqueIds.length === 0) return [];
    const response = await apiClient.get('/products/', {
      params: { ids: uniqueIds.join(','), page_size: Math.min(100, Math.max(uniqueIds.length, 12)), _ts: Date.now() },
    });
    const data = response.data;
    const rawList = Array.isArray(data) ? data : (Array.isArray(data?.results) ? data.results : []);
    return rawList.map(adaptProduct).filter(Boolean);
  },

  /**
   * Requests the shared global mixed-design pricing table from GET /api/products/global-pricing/.
   */
  getGlobalPricing: async () => {
    const response = await apiClient.get('/products/global-pricing/', {
      params: { _ts: Date.now() },
    });
    return response.data;
  },

  /**
   * Requests an authoritative server-side dynamic price quote for a poster, size, and quantity.
   */
  calculatePrice: async ({ posterId, size, quantity, cartSizeQuantity = 0 }) => {
    const response = await apiClient.post('/products/calculate-price/', {
      poster_id: Number(posterId),
      size,
      quantity: Number(quantity),
      cart_size_quantity: Math.max(0, Number(cartSizeQuantity) || 0),
    });
    return response.data;
  },

  /**
   * Requests authoritative server-side mixed-design cart pricing from POST /api/products/calculate-cart-pricing/.
   */
  calculateCartPricing: async (items) => {
    const response = await apiClient.post('/products/calculate-cart-pricing/', { items });
    return response.data;
  },

  /**
   * Retrieves featured products by fetching active posters ordered by newest
   * from GET /api/products/ (since no dedicated /products/featured/ endpoint exists).
   */
  getFeatured: async (limit = 4) => {
    const { results } = await productsApi.getAll({ ordering: '-created_at' });
    return results.slice(0, limit);
  },

  /**
   * Fetches backend-authoritative purchase options (sizes, frame prices,
   * custom options, and collection pricing overrides if in collection context).
   */
  getPurchaseOptions: async (id, collectionSlugOrId = null) => {
    const params = { _ts: Date.now() };
    if (collectionSlugOrId) params.collection = collectionSlugOrId;
    const response = await apiClient.get(`/products/${id}/purchase-options/`, { params });
    return response.data;
  },

  /**
   * Fetches active storefront collections from GET /api/products/public-collections/.
   * Falls back to building category collections only if no custom collections exist.
   */
  getCollections: async (params = {}) => {
    try {
      const apiParams = { _ts: Date.now() };
      if (params.featured) apiParams.featured = 'true';
      if (params.home) apiParams.home = 'true';
      if (params.bundleOnly) apiParams.bundle_only = 'true';
      if (params.search) apiParams.search = params.search;
      if (Array.isArray(params.categories) && params.categories.length > 0) {
        apiParams.category = params.categories.join(',');
      } else if (params.category && params.category !== 'All') {
        apiParams.category = params.category;
      }
      if (params.ordering) apiParams.ordering = params.ordering;

      const response = await apiClient.get('/products/public-collections/', {
        params: apiParams,
      });
      const list = Array.isArray(response.data?.results) ? response.data.results : [];
      return list.map((c) => ({
        ...c,
        id: c.slug || c.id,
        numericId: c.id,
        slug: c.slug,
        name: c.name_en || c.name,
        bengaliName: c.name_bn || c.bengaliName,
        heroImage: c.heroImage || c.banner_url || c.thumbnail_url || null,
      }));
    } catch {
      if (params.featured || params.home || params.bundleOnly) {
        return [];
      }
      // Fallback below keeps storefront working if endpoint is unreachable
      const { results } = await productsApi.getAll();
      return buildCollections(results);
    }
  },

  /** Fetches a single active collection and its active posters with collection pricing. */
  getCollectionById: async (id) => {
    try {
      const response = await apiClient.get(`/products/public-collections/${encodeURIComponent(id)}/`, {
        params: { _ts: Date.now() },
      });
      const col = response.data;
      if (col && Array.isArray(col.items)) {
        return {
          ...col,
          id: col.slug || col.id,
          numericId: col.id,
          name: col.name_en || col.name,
          bengaliName: col.name_bn || col.bengaliName,
          heroImage: col.heroImage || col.banner_url || col.thumbnail_url || null,
          items: col.items.map((raw) => {
            const adapted = adaptProduct(raw);
            return adapted ? { ...adapted, collectionPricing: raw.collection_pricing || null } : null;
          }).filter(Boolean),
        };
      }
    } catch (err) {
      if (err?.response?.status && err.response.status !== 404) {
        throw err;
      }
    }
    const { results } = await productsApi.getAll();
    const collection = buildCollections(results).find((item) => item.id === id);
    if (!collection) throw new Error('Collection not found.');
    return {
      ...collection,
      items: results.filter((product) => product.category === collection.category),
    };
  },
};

export const addressesApi = {
  list: async () => {
    const response = await apiClient.get('/auth/addresses/');
    return response.data;
  },
  create: async (payload) => {
    const response = await apiClient.post('/auth/addresses/', payload);
    return response.data;
  },
  update: async (id, payload) => {
    const response = await apiClient.patch(`/auth/addresses/${id}/`, payload);
    return response.data;
  },
  remove: async (id) => {
    const response = await apiClient.delete(`/auth/addresses/${id}/`);
    return response.data;
  },
  setDefault: async (id) => {
    const response = await apiClient.post(`/auth/addresses/${id}/set-default/`);
    return response.data;
  },
};

export const ordersApi = {
  recoverOrder: async (idempotencyKey) => {
    const response = await apiClient.get('/orders/checkout/recover/', {
      headers: { 'Idempotency-Key': idempotencyKey },
    });
    return response.data;
  },

  previewCheckout: async (payload) => {
    const response = await apiClient.post('/orders/checkout/preview/', payload);
    return response.data;
  },

  createOrder: async (payload, idempotencyKey) => {
    const response = await apiClient.post('/orders/checkout/', payload, {
      headers: { 'Idempotency-Key': idempotencyKey },
    });
    return response.data;
  },

  getMyOrders: async (params = {}) => {
    const response = await apiClient.get('/orders/my-orders/', { params });
    return response.data;
  },

  getMyOrder: async (orderId) => {
    const raw = String(orderId || '').trim();
    if (!raw || !/^[A-Za-z0-9-]+$/.test(raw)) {
      throw new Error('A valid order ID is required.');
    }
    const response = await apiClient.get(`/orders/my-orders/${encodeURIComponent(raw)}/`);
    return response.data;
  },

  downloadInvoicePdf: async (orderIdentifier, displayOrderNumber = '') => {
    const raw = String(orderIdentifier || '').trim();
    if (!raw || !/^[A-Za-z0-9-]+$/.test(raw)) {
      throw new Error('A valid order ID is required.');
    }
    const response = await apiClient.get(`/orders/my-orders/${encodeURIComponent(raw)}/invoice/`, {
      params: { format: 'pdf' },
      responseType: 'blob',
    });
    const blob = new Blob([response.data], { type: 'application/pdf' });
    const url = window.URL.createObjectURL(blob);
    const link = document.createElement('a');
    const safeName = String(displayOrderNumber || raw).replace(/[^A-Za-z0-9_-]/g, '_');
    link.href = url;
    link.setAttribute('download', `PeekPage_Invoice_${safeName}.pdf`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    setTimeout(() => window.URL.revokeObjectURL(url), 1000);
  },

  getById: async (orderId) => ordersApi.getMyOrder(orderId),
};

export function getApiErrorMessage(error) {
  const { response } = error || {};
  const data = response?.data;
  if (!response) return 'Unable to reach the server. Your cart has been kept; retry when the service is available.';
  if (response.status === 401) return 'Your sign-in session has expired. Please sign in again.';
  if (response.status >= 500) return 'The checkout service is temporarily unavailable. Please retry with the same checkout attempt.';
  if (typeof data?.error === 'string') return data.error;
  if (typeof data?.detail === 'string') return data.detail;

  if (data && typeof data === 'object') {
    const messages = Object.entries(data).flatMap(([field, errors]) => {
      const list = Array.isArray(errors) ? errors : [errors];
      return list
        .filter((message) => typeof message === 'string')
        .map((message) => `${field.replaceAll('_', ' ')}: ${message}`);
    });
    if (messages.length) return messages.join(' ');
  }
  return 'The checkout request could not be completed. Review the details and try again.';
}

function adaptCustomerUser(user) {
  return {
    id: user.id,
    fullName: user.full_name,
    email: user.email,
    phone: user.phone,
    dateOfBirth: user.date_of_birth,
    age: user.age,
    isUnder18: user.is_under_18,
    ageCategory: user.age_category,
    guardian: user.guardian || null,
    gender: user.gender,
    whatsappNumber: user.whatsapp_number,
    whatsappCountryCode: user.whatsapp_country_code,
    consentWhatsappTransactional: user.consent_whatsapp_transactional,
    consentEmailTransactional: user.consent_email_transactional,
    consentMarketing: user.consent_marketing,
    createdAt: user.created_at,
  };
}

export const authApi = {
  /**
   * POST /api/auth/login/
   */
  login: async ({ email, phone, password }) => {
    const identifier = email || phone || '';
    const response = await apiClient.post('/auth/login/', {
      identifier,
      password,
    });
    const { user, tokens } = response.data;
    return {
      user: adaptCustomerUser(user),
      token: tokens.access,
      refreshToken: tokens.refresh,
    };
  },

  /**
   * POST /api/auth/register/
   */
  register: async (userData) => {
    const payload = {
      full_name: userData.fullName || userData.full_name,
      email: userData.email,
      phone: userData.phone,
      password: userData.password,
      date_of_birth: userData.date_of_birth || userData.dateOfBirth || null,
      gender: userData.gender || '',
      whatsapp_number: userData.whatsapp_number || userData.whatsappNumber || '',
      whatsapp_country_code: userData.whatsapp_country_code || userData.whatsappCountryCode || '+91',
      same_as_phone: userData.same_as_phone ?? userData.sameAsPhone ?? false,
      consent_whatsapp_transactional: userData.consent_whatsapp_transactional ?? userData.consentWhatsappTransactional ?? true,
      consent_email_transactional: userData.consent_email_transactional ?? userData.consentEmailTransactional ?? true,
      consent_marketing: userData.consent_marketing ?? userData.consentMarketing ?? false,
      guardian_name: userData.guardian_name || userData.guardianName || '',
      guardian_email: userData.guardian_email || userData.guardianEmail || '',
      guardian_phone: userData.guardian_phone || userData.guardianPhone || '',
      guardian_relationship: userData.guardian_relationship || userData.guardianRelationship || '',
      guardian_notify_order_placed: userData.guardian_notify_order_placed ?? userData.guardianNotifyOrderPlaced ?? true,
      guardian_notify_order_status: userData.guardian_notify_order_status ?? userData.guardianNotifyOrderStatus ?? true,
      guardian_notify_payment: userData.guardian_notify_payment ?? userData.guardianNotifyPayment ?? true,
    };
    const response = await apiClient.post('/auth/register/', payload);
    const { user, tokens } = response.data;
    return {
      user: adaptCustomerUser(user),
      token: tokens.access,
      refreshToken: tokens.refresh,
    };
  },

  /**
   * GET /api/auth/me/
   */
  getProfile: async () => {
    const response = await apiClient.get('/auth/me/');
    return adaptCustomerUser(response.data);
  },

  /**
   * PATCH /api/auth/me/
   */
  updateProfile: async (data) => {
    const payload = {};
    if (data.fullName !== undefined) payload.full_name = data.fullName;
    if (data.full_name !== undefined) payload.full_name = data.full_name;
    if (data.email !== undefined) payload.email = data.email;
    if (data.phone !== undefined) payload.phone = data.phone;
    if (data.dateOfBirth !== undefined) payload.date_of_birth = data.dateOfBirth;
    if (data.date_of_birth !== undefined) payload.date_of_birth = data.date_of_birth;
    if (data.gender !== undefined) payload.gender = data.gender;
    if (data.whatsappNumber !== undefined) payload.whatsapp_number = data.whatsappNumber;
    if (data.whatsapp_number !== undefined) payload.whatsapp_number = data.whatsapp_number;
    if (data.whatsappCountryCode !== undefined) payload.whatsapp_country_code = data.whatsappCountryCode;
    if (data.whatsapp_country_code !== undefined) payload.whatsapp_country_code = data.whatsapp_country_code;
    if (data.consentWhatsappTransactional !== undefined) payload.consent_whatsapp_transactional = data.consentWhatsappTransactional;
    if (data.consent_whatsapp_transactional !== undefined) payload.consent_whatsapp_transactional = data.consent_whatsapp_transactional;
    if (data.consentEmailTransactional !== undefined) payload.consent_email_transactional = data.consentEmailTransactional;
    if (data.consent_email_transactional !== undefined) payload.consent_email_transactional = data.consent_email_transactional;
    if (data.consentMarketing !== undefined) payload.consent_marketing = data.consentMarketing;
    if (data.consent_marketing !== undefined) payload.consent_marketing = data.consent_marketing;
    if (data.guardian !== undefined) payload.guardian = data.guardian;

    const response = await apiClient.patch('/auth/me/', payload);
    return adaptCustomerUser(response.data);
  },

  /**
   * POST /api/auth/token/refresh/
   * Payload: { refresh }
   * Response: { access }
   */
  refreshToken: async (refresh) => {
    const response = await publicAuthClient.post('/auth/token/refresh/', { refresh });
    return response.data;
  },

  logout: async (refresh) => {
    const response = await publicAuthClient.post('/auth/logout/', { refresh });
    return response.data;
  },

  requestPasswordReset: async (email) => {
    const response = await publicAuthClient.post('/auth/password-reset/', { email });
    return response.data;
  },

  confirmPasswordReset: async ({ uid, token, new_password, confirm_password }) => {
    const response = await publicAuthClient.post('/auth/password-reset-confirm/', {
      uid,
      token,
      new_password,
      confirm_password,
    });
    return response.data;
  },
};

export const siteContentApi = {
  getSettings: async () => {
    const response = await publicAuthClient.get('/site-content/settings/');
    return response.data;
  },

  getBlock: async (key) => {
    const response = await publicAuthClient.get(`/site-content/${encodeURIComponent(key)}/`);
    return response.data;
  },

  getSocialLinks: async () => {
    const response = await publicAuthClient.get('/site-content/social-links/');
    return response.data;
  },

  getAnnouncements: async (location = '') => {
    const params = { _ts: Date.now() };
    if (location) params.location = location;
    const response = await publicAuthClient.get('/site-content/announcements/', { params });
    return response.data;
  },

  getPromotionalBanners: async (location = '') => {
    const params = { _ts: Date.now() };
    if (location) params.location = location;
    const response = await publicAuthClient.get('/site-content/promotional-banners/', { params });
    return response.data;
  },

  submitContact: async (payload) => {
    const response = await publicAuthClient.post('/site-content/contact/', payload);
    return response.data;
  },
};

export const paymentsApi = {
  getConfiguration: async () => {
    const response = await publicAuthClient.get('/payments/configuration/', { params: { _ts: Date.now() } });
    return response.data;
  },
  getMyPayments: async (params = {}) => {
    const response = await apiClient.get('/orders/payments/', { params });
    return response.data;
  },
  getMyPayment: async (paymentId) => {
    const response = await apiClient.get(`/orders/payments/${encodeURIComponent(paymentId)}/`);
    return response.data;
  },
};

export default apiClient;
