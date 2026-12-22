import { createContext, useContext, useEffect, useState } from 'react';
import { authApi } from '../services/api';
import {
  clearCustomerSession,
  clearLegacyCustomerStorage,
  CUSTOMER_REFRESH_KEY,
  CUSTOMER_TOKEN_KEY,
  CUSTOMER_USER_KEY,
  getAccessToken,
  getSessionStorage,
  readStoredValue,
  setMemoryAccessToken,
  writeStoredJson,
  writeStoredValue,
} from '../utils/customerStorage';

const AuthContext = createContext(null);

function formatRetryWait(seconds) {
  const totalSeconds = Number.parseInt(seconds, 10);
  if (!Number.isFinite(totalSeconds) || totalSeconds <= 0) return '';
  if (totalSeconds >= 60) {
    const minutes = Math.max(1, Math.ceil(totalSeconds / 60));
    return `about ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`;
  }
  return `${totalSeconds} ${totalSeconds === 1 ? 'second' : 'seconds'}`;
}

function getAuthFailure(error, action = 'auth') {
  const status = error?.response?.status;
  const data = error?.response?.data;

  if (!error.response) {
    return {
      error: 'Unable to reach the server. Check your connection and try again.',
      fieldErrors: {},
    };
  }
  if (status === 429) {
    const retryAfter = error.response.headers?.['retry-after'] ?? data?.retry_after;
    const rawDetail = data?.error || data?.detail || '';
    const isDefaultThrottle = typeof rawDetail === 'string' && rawDetail.startsWith('Request was throttled.');
    let msg = rawDetail;
    if (!msg || isDefaultThrottle) {
      const waitText = formatRetryWait(retryAfter);
      const prefix = action === 'register'
        ? 'Too many registration attempts.'
        : 'Too many attempts.';
      msg = waitText
        ? `${prefix} Please try again in ${waitText}.`
        : `${prefix} Please try again later.`;
    }
    return { error: msg, fieldErrors: {}, retryAfter };
  }
  if (status === 401) {
    const msg = data?.error || data?.detail || 'Unable to log in. Please check your credentials or try again later.';
    return { error: msg, fieldErrors: {} };
  }
  if (status >= 500) {
    return {
      error: 'The service is temporarily unavailable. Please try again later.',
      fieldErrors: {},
    };
  }

  const fieldErrors = {};
  if (data && typeof data === 'object' && !Array.isArray(data)) {
    Object.entries(data).forEach(([field, messages]) => {
      if (['error', 'detail', 'non_field_errors'].includes(field)) return;
      const key = field === 'full_name' ? 'fullName' : field;
      fieldErrors[key] = (Array.isArray(messages) ? messages : [messages])
        .filter((message) => typeof message === 'string')
        .join(' ');
    });
  }

  const general = data?.error
    || data?.detail
    || (Array.isArray(data?.non_field_errors) ? data.non_field_errors.join(' ') : '')
    || '';
  return {
    error: general || (Object.keys(fieldErrors).length
      ? 'Please review the highlighted fields.'
      : 'The request could not be completed. Please try again.'),
    fieldErrors,
  };
}

function saveAuthSession(user, token, refreshToken) {
  const storage = getSessionStorage();
  writeStoredJson(storage, CUSTOMER_USER_KEY, user);
  writeStoredValue(storage, CUSTOMER_TOKEN_KEY, token);
  if (refreshToken) {
    writeStoredValue(storage, CUSTOMER_REFRESH_KEY, refreshToken);
  } else {
    try {
      storage?.removeItem(CUSTOMER_REFRESH_KEY);
    } catch {
      // Session continues in memory when browser storage is unavailable.
    }
  }
  setMemoryAccessToken(token);
}

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(null);
  const [loading, setLoading] = useState(() => Boolean(getAccessToken()));

  useEffect(() => {
    clearLegacyCustomerStorage();

    const handleUnauthorized = () => {
      clearCustomerSession();
      setUser(null);
      setToken(null);
    };
    window.addEventListener('customer:unauthorized', handleUnauthorized);

    const storedToken = getAccessToken();
    if (!storedToken) {
      return () => window.removeEventListener('customer:unauthorized', handleUnauthorized);
    }

    setMemoryAccessToken(storedToken);
    let active = true;
    authApi.getProfile()
      .then((profile) => {
        if (!active) return;
        setUser(profile);
        writeStoredJson(getSessionStorage(), CUSTOMER_USER_KEY, profile);
        setToken(getAccessToken());
      })
      .catch(() => {
        if (!active) return;
        clearCustomerSession();
        setUser(null);
        setToken(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      window.removeEventListener('customer:unauthorized', handleUnauthorized);
    };
  }, []);

  const login = async (credentials) => {
    setLoading(true);
    try {
      const result = await authApi.login(credentials);
      saveAuthSession(result.user, result.token, result.refreshToken);
      setUser(result.user);
      setToken(result.token);
      return { success: true, user: result.user };
    } catch (error) {
      return { success: false, ...getAuthFailure(error, 'login') };
    } finally {
      setLoading(false);
    }
  };

  const register = async (userData) => {
    setLoading(true);
    try {
      const result = await authApi.register(userData);
      saveAuthSession(result.user, result.token, result.refreshToken);
      setUser(result.user);
      setToken(result.token);
      return { success: true, user: result.user };
    } catch (error) {
      return { success: false, ...getAuthFailure(error, 'register') };
    } finally {
      setLoading(false);
    }
  };

  const logout = () => {
    const refreshToken = readStoredValue(
      getSessionStorage(),
      CUSTOMER_REFRESH_KEY,
    );
    clearCustomerSession();
    setUser(null);
    setToken(null);
    if (refreshToken) {
      authApi.logout(refreshToken).catch(() => {
        console.warn('Customer server-side logout failed; local session was cleared.');
      });
    }
  };

  const updateProfile = async (data) => {
    try {
      const updated = await authApi.updateProfile(data);
      setUser(updated);
      writeStoredJson(getSessionStorage(), CUSTOMER_USER_KEY, updated);
      return { success: true, user: updated };
    } catch (error) {
      return { success: false, ...getAuthFailure(error) };
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: Boolean(token && user),
        loading,
        login,
        register,
        logout,
        updateProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
