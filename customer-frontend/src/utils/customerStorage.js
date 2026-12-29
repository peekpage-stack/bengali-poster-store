export const CUSTOMER_USER_KEY = 'peekpage_auth_user';
export const CUSTOMER_TOKEN_KEY = 'peekpage_auth_token';
export const CUSTOMER_REFRESH_KEY = 'peekpage_auth_refresh';

export const GUEST_CART_KEY = 'peekpage_guest_cart';
export const GUEST_CART_SELECTION_KEY = 'peekpage_guest_cart_selection';
export const GUEST_COUPON_KEY = 'peekpage_guest_coupon';
export const GUEST_WISHLIST_KEY = 'peekpage_guest_wishlist';
export const CHECKOUT_SESSION_KEY = 'peekpage_checkout_session';

const LEGACY_CUSTOMER_KEYS = [
  'banglacanvas_auth_user',
  'banglacanvas_auth_token',
  'banglacanvas_auth_refresh',
  'banglacanvas_cart',
  'banglacanvas_coupon',
  'banglacanvas_wishlist',
  'banglacanvas_saved_orders',
];

let memoryAccessToken = null;

export function getSessionStorage() {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function getLocalStorage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

export function readStoredValue(storage, key) {
  try {
    return storage?.getItem(key) ?? null;
  } catch {
    return null;
  }
}

export function writeStoredValue(storage, key, value) {
  try {
    storage?.setItem(key, value);
    return Boolean(storage);
  } catch {
    return false;
  }
}

export function removeStoredValue(storage, key) {
  try {
    storage?.removeItem(key);
  } catch {
    return false;
  }
  return true;
}

export function readStoredJson(storage, key) {
  const value = readStoredValue(storage, key);
  if (!value) return null;
  try {
    return JSON.parse(value);
  } catch {
    return null;
  }
}

export function writeStoredJson(storage, key, value) {
  try {
    return writeStoredValue(storage, key, JSON.stringify(value));
  } catch {
    return false;
  }
}

export function clearLegacyCustomerStorage() {
  const storage = getLocalStorage();
  LEGACY_CUSTOMER_KEYS.forEach((key) => removeStoredValue(storage, key));
}

export function getAccountStorageKey(kind, userId) {
  return `peekpage_${kind}_user_${userId}`;
}

export function setMemoryAccessToken(token) {
  memoryAccessToken = token || null;
}

export function getAccessToken() {
  return readStoredValue(getSessionStorage(), CUSTOMER_TOKEN_KEY) || memoryAccessToken;
}

export function clearCustomerSession() {
  setMemoryAccessToken(null);
  [CUSTOMER_USER_KEY, CUSTOMER_TOKEN_KEY, CUSTOMER_REFRESH_KEY].forEach((key) => {
    removeStoredValue(getSessionStorage(), key);
  });
}

export function getCurrentCustomerId() {
  const user = readStoredJson(getSessionStorage(), CUSTOMER_USER_KEY);
  return user?.id ?? null;
}
