import axios from 'axios';

const LEGACY_ADMIN_TOKEN_KEY = 'bc_admin_token';
const LEGACY_ADMIN_USER_KEY = 'bc_admin';

const api = axios.create({
  baseURL: (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api').replace(/\/+$/, ''),
  timeout: 15000,
  withCredentials: true,
});

let csrfToken = null;
let csrfTokenRequest = null;

async function getCsrfToken() {
  if (csrfToken) return csrfToken;
  if (!csrfTokenRequest) {
    csrfTokenRequest = api.get('/admin-portal/csrf/')
      .then(({ data }) => {
        if (typeof data?.csrfToken !== 'string' || !data.csrfToken) {
          throw new Error('The server did not provide a CSRF token.');
        }
        csrfToken = data.csrfToken;
        return csrfToken;
      })
      .finally(() => {
        csrfTokenRequest = null;
      });
  }
  return csrfTokenRequest;
}

export function clearLegacyAdminStorage() {
  try {
    localStorage.removeItem(LEGACY_ADMIN_TOKEN_KEY);
    localStorage.removeItem(LEGACY_ADMIN_USER_KEY);
  } catch {
    // Browser storage may be unavailable.
  }
}

api.interceptors.request.use(async (config) => {
  const method = (config.method || 'get').toLowerCase();
  if (!['get', 'head', 'options', 'trace'].includes(method)) {
    config.headers['X-CSRFToken'] = await getCsrfToken();
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const requestUrl = error.config?.url || '';
    const status = error.response?.status;
    const isCsrfFailure = status === 403
      && String(error.response?.data?.detail || '').startsWith('CSRF Failed:');

    if (isCsrfFailure) {
      csrfToken = null;
      return Promise.reject(error);
    }

    const detailMsg = String(error.response?.data?.detail || '');
    const isAuthExpiredForbidden = status === 403 && (
      /session expired|no longer active|no longer authorized|authorization token is missing|invalid admin token/i.test(detailMsg)
    );
    if ((status === 401 || isAuthExpiredForbidden) && !/\/admin-portal\/login\/?$/.test(requestUrl)) {
      clearLegacyAdminStorage();
      window.dispatchEvent(new Event('admin:unauthorized'));
    }
    return Promise.reject(error);
  }
);

function flattenApiErrors(value, prefix = '') {
  if (value === null || value === undefined) return [];
  if (typeof value === 'string') {
    return [prefix ? `${prefix}: ${value}` : value];
  }
  if (Array.isArray(value)) {
    return value.flatMap((entry, idx) => (
      typeof entry === 'string'
        ? [prefix ? `${prefix}: ${entry}` : entry]
        : flattenApiErrors(entry, prefix ? `${prefix}[${idx}]` : `[${idx}]`)
    ));
  }
  if (typeof value === 'object') {
    return Object.entries(value).flatMap(([key, val]) => {
      const nextPrefix = prefix ? `${prefix}.${key}` : key;
      return flattenApiErrors(val, nextPrefix);
    });
  }
  return [];
}

export function getApiErrorMessage(error, fallback = 'The request could not be completed.') {
  const data = error?.response?.data;
  if (typeof data?.detail === 'string') return data.detail;
  if (typeof data?.error === 'string') return data.error;
  if (typeof data?.message === 'string') return data.message;

  if (data && typeof data === 'object') {
    const messages = flattenApiErrors(data).filter(Boolean);
    if (messages.length) return messages.join(' | ');
  }

  if (typeof data === 'string' && data.trim() && !data.trim().startsWith('<')) {
    return data.trim().slice(0, 400);
  }

  if (error?.request && !error?.response) {
    return 'Unable to reach the server. Check that the backend is running and try again.';
  }
  return error?.message || fallback;
}

export function getApiFieldErrors(error) {
  const data = error.response?.data;
  if (!data || typeof data !== 'object' || Array.isArray(data)) return {};
  const fieldData = data.field_errors && typeof data.field_errors === 'object'
    ? data.field_errors
    : data;

  return Object.fromEntries(
    Object.entries(fieldData)
      .filter(([key]) => !['detail', 'error'].includes(key))
      .map(([key, value]) => [
        key,
        (Array.isArray(value) ? value : [value])
          .filter((item) => typeof item === 'string')
          .join(' '),
      ])
      .filter(([, message]) => message)
  );
}

export default api;
