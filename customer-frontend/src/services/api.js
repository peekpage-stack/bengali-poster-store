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
const MEDIA_ORIGIN = (() => {
  try {
    return new URL(API_BASE_URL, typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:8000').origin;
  } catch {
    return '';
  }
})();

export function resolveMediaUrl(url) {
  if (!url || typeof url !== 'string') return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  if (/^(https?:|data:|blob:)/i.test(trimmed)) return trimmed;
  if (trimmed.startsWith('/')) {
    return MEDIA_ORIGIN ? `${MEDIA_ORIGIN}${trimmed}` : trimmed;
  }
  return MEDIA_ORIGIN ? `${MEDIA_ORIGIN}/${trimmed}` : trimmed;
}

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

  // Image handling: prioritize backend-provided image_url, normalize relative /media/ paths
  const image = resolveMediaUrl(poster.image_url || poster.image || null);
  const framedImage = resolveMediaUrl(poster.framed_image_url || poster.framed_image || null);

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
    framedImage,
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
   * Requests an authoritative server-side dynamic price quote for a poster, size, frame, and quantity.
   */
  calculatePrice: async ({
    posterId,
    size,
    quantity,
    cartSizeQuantity = 0,
    isFramed = false,
    frameType = 'None',
    customOptionId = null,
    collectionId = null,
    collectionOptionName = '',
  }) => {
    const response = await apiClient.post('/products/calculate-price/', {
      poster_id: Number(posterId),
      size,
      quantity: Number(quantity),
      cart_size_quantity: Math.max(0, Number(cartSizeQuantity) || 0),
      is_framed: Boolean(isFramed),
      frame_type: frameType || 'None',
      custom_option_id: customOptionId || null,
      collection_id: collectionId || null,
      collection_option_name: collectionOptionName || '',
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

export const pricingApi = {
  calculate: async (payload) => {
    const response = await apiClient.post('/pricing/calculate/', payload);
    return response.data;
  },
};

export function adaptMerchandise(m) {
  if (!m) return null;
  const sellingPrice = parseFloat(m.selling_price) || 0;
  const originalPrice = m.original_price !== null && m.original_price !== undefined ? parseFloat(m.original_price) : null;
  return {
    id: Number(m.id),
    productType: 'MERCHANDISE',
    title: m.title || '',
    slug: m.slug || String(m.id),
    description: m.description || '',
    sku: m.sku || '',
    category: m.category || null,
    categories: Array.isArray(m.categories) ? m.categories : [],
    categoryDetails: Array.isArray(m.category_details) ? m.category_details : [],
    sellingPrice,
    price: sellingPrice,
    originalPrice,
    discountPct: m.discount_pct ?? null,
    priceRange: m.price_range || { min: sellingPrice.toFixed(2), max: sellingPrice.toFixed(2) },
    stockQuantity: Number(m.stock_quantity ?? 0),
    effectiveStock: Number(m.effective_stock ?? m.stock_quantity ?? 0),
    inStock: Boolean(m.in_stock),
    hasVariants: Boolean(m.has_variants),
    variantOptionsSchema: Array.isArray(m.variant_options_schema) ? m.variant_options_schema : [],
    variants: Array.isArray(m.variants) ? m.variants : [],
    image: m.primary_image_url || (Array.isArray(m.images) && m.images[0]?.image_url) || null,
    images: Array.isArray(m.images) ? m.images : [],
    isFeatured: Boolean(m.is_featured),
    isNewArrival: Boolean(m.is_new_arrival),
    isBestSeller: Boolean(m.is_best_seller),
    isPromotional: Boolean(m.is_promotional),
    badges: Array.isArray(m.badges) ? m.badges : [],
    seoTitle: m.seo_title || '',
    seoDescription: m.seo_description || '',
    relatedProducts: Array.isArray(m.related_products) ? m.related_products.map(adaptMerchandise).filter(Boolean) : [],
  };
}

export const merchandiseApi = {
  getCategories: async (params = {}) => {
    const response = await apiClient.get('/merchandise/categories/', {
      params: { ...params, _ts: Date.now() },
    });
    return Array.isArray(response.data) ? response.data : (response.data?.results || []);
  },
  getCategory: async (slug) => {
    const response = await apiClient.get(`/merchandise/categories/${encodeURIComponent(slug)}/`, {
      params: { _ts: Date.now() },
    });
    return response.data;
  },
  getProducts: async (params = {}) => {
    const apiParams = { _ts: Date.now() };
    if (params.category && params.category !== 'all') apiParams.category = params.category;
    if (params.search && params.search.trim()) apiParams.search = params.search.trim();
    if (params.ordering) apiParams.ordering = params.ordering;
    if (params.page && Number(params.page) > 1) apiParams.page = Number(params.page);
    if (params.pageSize) apiParams.page_size = Number(params.pageSize);
    if (params.featured) apiParams.featured = 'true';
    if (params.newArrival) apiParams.new_arrival = 'true';
    if (params.bestSeller) apiParams.best_seller = 'true';
    if (params.promotional) apiParams.promotional = 'true';
    const response = await apiClient.get('/merchandise/products/', { params: apiParams });
    const data = response.data;
    const rawList = Array.isArray(data) ? data : (data?.results || []);
    return {
      count: typeof data?.count === 'number' ? data.count : rawList.length,
      next: data?.next || null,
      previous: data?.previous || null,
      results: rawList.map(adaptMerchandise).filter(Boolean),
    };
  },
  getBySlug: async (slug) => {
    const response = await apiClient.get(`/merchandise/products/${encodeURIComponent(slug)}/`, {
      params: { _ts: Date.now() },
    });
    return adaptMerchandise(response.data);
  },
  getByIds: async (ids = []) => {
    const uniqueIds = [...new Set((ids || []).map(Number).filter((n) => Number.isInteger(n) && n > 0))];
    if (!uniqueIds.length) return [];
    const response = await apiClient.get('/merchandise/products/', {
      params: { ids: uniqueIds.join(','), page_size: Math.min(60, Math.max(uniqueIds.length, 12)), _ts: Date.now() },
    });
    const rawList = Array.isArray(response.data) ? response.data : (response.data?.results || []);
    return rawList.map(adaptMerchandise).filter(Boolean);
  },
  calculatePrice: async ({ merchandiseProductId, merchandiseVariantId = null, quantity = 1 }) => {
    const response = await apiClient.post('/merchandise/calculate-price/', {
      merchandise_product_id: Number(merchandiseProductId),
      merchandise_variant_id: merchandiseVariantId ? Number(merchandiseVariantId) : null,
      quantity: Number(quantity),
    });
    return response.data;
  },
};

export function adaptUnifiedItem(item) {
  if (!item) return null;
  const pType = String(item.product_type || '').toLowerCase() === 'merchandise' ? 'merchandise' : 'poster';
  const spec = item.product_specific_data || {};
  if (pType === 'merchandise') {
    const minPrice = Number(spec.price_range?.min ?? item.price) || 0;
    const orig = item.original_price !== null && item.original_price !== undefined ? Number(item.original_price) : null;
    return {
      id: item.id,
      productType: 'MERCHANDISE',
      product_type: 'merchandise',
      title: item.name || item.title || '',
      name: item.name || item.title || '',
      slug: item.slug || String(item.id),
      image: item.image || item.image_url || null,
      images: Array.isArray(spec.images) ? spec.images : [],
      price: minPrice,
      sellingPrice: Number(item.price) || minPrice,
      originalPrice: orig,
      discountPct: Number(item.discount_percentage) || 0,
      priceRange: spec.price_range || { min: minPrice.toFixed(2), max: minPrice.toFixed(2) },
      inStock: Boolean(item.in_stock ?? item.is_available),
      effectiveStock: Number(item.stock ?? 0),
      stockQuantity: Number(item.stock ?? 0),
      hasVariants: Boolean(spec.has_variants),
      variants: Array.isArray(spec.available_variants) ? spec.available_variants : [],
      variantOptionsSchema: Array.isArray(spec.variant_options_schema) ? spec.variant_options_schema : [],
      categoryDetails: Array.isArray(item.category_details) ? item.category_details : (item.category ? [{ name: item.category }] : []),
      badges: Array.isArray(item.badges) ? item.badges : [],
      isFeatured: Boolean(item.is_featured),
      isNewArrival: Boolean(item.is_new_arrival),
      isBestSeller: Boolean(item.is_best_seller),
      sku: spec.sku || '',
    };
  }
  const sizePricings = Array.isArray(spec.size_pricings) ? spec.size_pricings : [];
  const availableSizes = Array.isArray(spec.available_sizes) && spec.available_sizes.length > 0 ? spec.available_sizes : ['A4'];
  const orig = item.original_price !== null && item.original_price !== undefined ? Number(item.original_price) : null;
  return {
    id: item.id,
    productType: 'POSTER',
    product_type: 'poster',
    title: item.name || item.title || '',
    name: item.name || item.title || '',
    bengaliTitle: item.bengali_title || '',
    slug: item.slug || String(item.id),
    image: item.image || item.image_url || null,
    framedImage: item.framed_image_url || null,
    price: Number(item.price) || 0,
    startingPrice: Number(item.price) || 0,
    mrp: orig,
    discountPct: Number(item.discount_percentage) || 0,
    stock: Number(item.stock ?? 0),
    isActive: Boolean(item.is_available ?? true),
    category: item.category || 'Posters',
    categoryDisplay: item.category || 'Posters',
    categoryDetails: Array.isArray(item.category_details) ? item.category_details : [],
    badges: Array.isArray(item.badges) ? item.badges : [],
    pricingMode: spec.pricing_mode || 'STANDARD',
    pricingProfileId: spec.pricing_profile_id ?? null,
    pricingProfileName: spec.pricing_profile_name || '',
    allowFramed: spec.frame_options !== false,
    allowUnframed: spec.unframed_options !== false,
    bulkDiscountEnabled: spec.bulk_discount_enabled !== false,
    allowBulkPurchase: spec.allow_bulk_purchase !== false,
    allowIndividualPurchase: spec.allow_individual_purchase !== false,
    sizePricings,
    availableSizes,
    isFeatured: Boolean(item.is_featured),
    isNewArrival: Boolean(item.is_new_arrival),
    isBestSeller: Boolean(item.is_best_seller),
    sku: spec.sku || '',
  };
}

export const unifiedProductsApi = {
  list: async (params = {}, config = {}) => {
    const apiParams = {};
    if (params.productType && params.productType !== 'all') apiParams.product_type = params.productType;
    if (params.category && params.category !== 'all') apiParams.category = params.category;
    if (params.search && params.search.trim()) apiParams.search = params.search.trim();
    if (params.featured) apiParams.featured = 'true';
    if (params.inStock) apiParams.in_stock = 'true';
    if (params.ordering) apiParams.ordering = params.ordering;
    if (params.page) apiParams.page = Number(params.page);
    if (params.pageSize) apiParams.page_size = Number(params.pageSize);
    const response = await apiClient.get('/products/unified/', {
      params: apiParams,
      signal: config.signal,
    });
    const d = response.data || {};
    return {
      count: typeof d.count === 'number' ? d.count : (d.results?.length || 0),
      page: Number(d.page || 1),
      pageSize: Number(d.page_size || params.pageSize || 12),
      totalPages: Number(d.total_pages || 1),
      next: d.next || null,
      previous: d.previous || null,
      catalogVersion: d.catalog_version || null,
      pricingVersion: d.pricing_version || null,
      results: (d.results || []).map(adaptUnifiedItem).filter(Boolean),
    };
  },
};

export const wishlistApi = {
  getAll: async () => {
    const response = await apiClient.get('/auth/wishlist/', {
      params: { _ts: Date.now() },
    });
    const rows = Array.isArray(response.data?.results) ? response.data.results : [];
    return rows.map((row) => {
      const pType = String(row.product_type || 'poster').toLowerCase() === 'merchandise' ? 'merchandise' : 'poster';
      const adapted = pType === 'merchandise'
        ? adaptMerchandise(row.product)
        : adaptProduct(row.product);
      if (!adapted) return null;
      return {
        ...adapted,
        productType: pType.toUpperCase(),
        product_type: pType,
        wishlistId: row.wishlist_id,
        addedAt: row.added_at,
      };
    }).filter(Boolean);
  },
  add: async (productType, productId) => {
    const response = await apiClient.post('/auth/wishlist/', {
      product_type: String(productType || 'poster').toLowerCase(),
      product_id: Number(productId),
    });
    return response.data;
  },
  remove: async (productType, productId) => {
    const response = await apiClient.delete(
      `/auth/wishlist/${encodeURIComponent(String(productType || 'poster').toLowerCase())}/${Number(productId)}/`
    );
    return response.data;
  },
  sync: async (items = []) => {
    const payload = (items || [])
      .filter((item) => item && item.id !== undefined && item.id !== null)
      .map((item) => ({
        product_type: String(item.product_type || item.productType || 'poster').toLowerCase() === 'merchandise'
          ? 'merchandise'
          : 'poster',
        product_id: Number(item.id),
      }))
      .filter((entry) => Number.isInteger(entry.product_id) && entry.product_id > 0);
    const response = await apiClient.post('/auth/wishlist/sync/', { items: payload });
    const rows = Array.isArray(response.data?.results) ? response.data.results : [];
    return {
      synced: Boolean(response.data?.synced),
      addedCount: Number(response.data?.added_count || 0),
      count: Number(response.data?.count || rows.length),
      results: rows.map((row) => {
        const pType = String(row.product_type || 'poster').toLowerCase() === 'merchandise' ? 'merchandise' : 'poster';
        const adapted = pType === 'merchandise'
          ? adaptMerchandise(row.product)
          : adaptProduct(row.product);
        if (!adapted) return null;
        return {
          ...adapted,
          productType: pType.toUpperCase(),
          product_type: pType,
          wishlistId: row.wishlist_id,
          addedAt: row.added_at,
        };
      }).filter(Boolean),
    };
  },
  status: async (productType, productId) => {
    const response = await apiClient.get('/auth/wishlist/status/', {
      params: {
        product_type: String(productType || 'poster').toLowerCase(),
        product_id: Number(productId),
      },
    });
    return response.data;
  },
};

export const homepageApi = {
  getUnifiedProducts: async (limit = 8, config = {}) => {
    const response = await apiClient.get('/homepage/products/', {
      params: { limit },
      signal: config.signal,
    });
    const d = response.data || {};
    return {
      catalogVersion: d.catalog_version || null,
      pricingVersion: d.pricing_version || null,
      featuredProducts: (d.featured_products || []).map(adaptUnifiedItem).filter(Boolean),
      featuredPosters: (d.featured_posters || []).map(adaptProduct).filter(Boolean),
      latestPosters: (d.latest_posters || []).map(adaptProduct).filter(Boolean),
      featuredMerchandise: (d.featured_merchandise || []).map(adaptMerchandise).filter(Boolean),
      newArrivals: (d.new_arrivals || []).map((item) => (
        String(item?.product_type || '').toUpperCase() === 'MERCHANDISE'
          ? adaptMerchandise(item)
          : { ...adaptProduct(item), productType: 'POSTER', product_type: 'poster' }
      )).filter(Boolean),
      bestSellers: (d.best_sellers || []).map((item) => (
        String(item?.product_type || '').toUpperCase() === 'MERCHANDISE'
          ? adaptMerchandise(item)
          : { ...adaptProduct(item), productType: 'POSTER', product_type: 'poster' }
      )).filter(Boolean),
      popularCategories: Array.isArray(d.popular_categories) ? d.popular_categories : [],
      posterCategories: Array.isArray(d.poster_categories) ? d.poster_categories : [],
      merchandiseCategories: Array.isArray(d.merchandise_categories) ? d.merchandise_categories : [],
      featuredCollections: Array.isArray(d.featured_collections) ? d.featured_collections : [],
      recommendedProducts: (d.recommended_products || []).map((item) => (
        String(item?.product_type || '').toUpperCase() === 'MERCHANDISE'
          ? adaptMerchandise(item)
          : { ...adaptProduct(item), productType: 'POSTER', product_type: 'poster' }
      )).filter(Boolean),
    };
  },
};

export default apiClient;
