import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { useAuth } from './AuthContext';
import { wishlistApi } from '../services/api';
import {
  GUEST_WISHLIST_KEY,
  getAccountStorageKey,
  getLocalStorage,
  getSessionStorage,
  readStoredJson,
  removeStoredValue,
  writeStoredJson,
} from '../utils/customerStorage';

const WishlistContext = createContext(null);

export const normalizeWishlistType = (itemOrType) => {
  const raw = typeof itemOrType === 'string'
    ? itemOrType
    : (itemOrType?.product_type || itemOrType?.productType || 'poster');
  return String(raw).toLowerCase() === 'merchandise' ? 'merchandise' : 'poster';
};

export const getWishlistKey = (id, type = 'poster') => (
  `${normalizeWishlistType(type)}:${String(id)}`
);

const getIdentity = (user, isAuthenticated) => {
  if (!isAuthenticated) return 'guest';
  return user?.id !== undefined && user?.id !== null ? `user:${user.id}` : 'unresolved';
};

const getAccountWishlistCacheKey = (identity) => getAccountStorageKey('wishlist', identity.slice(5));

const mergeWishlists = (savedItems, extraItems) => {
  const merged = [];
  const seen = new Set();
  [...(Array.isArray(savedItems) ? savedItems : []), ...(Array.isArray(extraItems) ? extraItems : [])].forEach((item) => {
    if (!item || item.id === undefined || item.id === null) return;
    const pType = normalizeWishlistType(item);
    const key = getWishlistKey(item.id, pType);
    if (!seen.has(key)) {
      seen.add(key);
      merged.push({ ...item, product_type: pType, productType: pType.toUpperCase() });
    }
  });
  return merged;
};

const readGuestWishlist = () => {
  const local = readStoredJson(getLocalStorage(), GUEST_WISHLIST_KEY);
  if (Array.isArray(local) && local.length > 0) return local;
  // One-time migration from legacy sessionStorage key if present
  const legacy = readStoredJson(getSessionStorage(), GUEST_WISHLIST_KEY);
  if (Array.isArray(legacy) && legacy.length > 0) {
    writeStoredJson(getLocalStorage(), GUEST_WISHLIST_KEY, legacy);
    removeStoredValue(getSessionStorage(), GUEST_WISHLIST_KEY);
    return legacy;
  }
  return Array.isArray(local) ? local : [];
};

export const WishlistProvider = ({ children }) => {
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const identity = getIdentity(user, isAuthenticated);
  const [activeIdentity, setActiveIdentity] = useState(null);
  const [wishlist, setWishlist] = useState([]);
  const [syncError, setSyncError] = useState('');
  const [syncing, setSyncing] = useState(false);
  const identityRef = useRef(null);
  const wishlistReady = !authLoading && identity !== 'unresolved' && activeIdentity === identity;

  useEffect(() => {
    if (authLoading || identity === 'unresolved' || identityRef.current === identity) return;

    const previousIdentity = identityRef.current;
    identityRef.current = identity;
    setSyncError('');

    const local = getLocalStorage();

    if (identity === 'guest') {
      const guestItems = previousIdentity?.startsWith('user:')
        ? []
        : mergeWishlists(readGuestWishlist(), []);
      if (previousIdentity?.startsWith('user:')) {
        removeStoredValue(local, GUEST_WISHLIST_KEY);
      }
      setWishlist(guestItems);
      setActiveIdentity('guest');
      return;
    }

    // Authenticated customer: load cached list first for instant UI, then merge guest items into PostgreSQL
    let cancelled = false;
    const accountCacheKey = getAccountWishlistCacheKey(identity);
    const cachedAccount = readStoredJson(local, accountCacheKey);
    const guestItems = readGuestWishlist();

    setWishlist(mergeWishlists(Array.isArray(cachedAccount) ? cachedAccount : [], guestItems));
    setActiveIdentity(identity);

    const runSync = async () => {
      setSyncing(true);
      try {
        if (guestItems.length > 0) {
          const synced = await wishlistApi.sync(guestItems);
          if (cancelled) return;
          const authoritative = Array.isArray(synced?.results) ? synced.results : [];
          setWishlist(authoritative);
          writeStoredJson(local, accountCacheKey, authoritative);
          // ONLY clear guest localStorage AFTER confirmed 2xx backend sync
          removeStoredValue(local, GUEST_WISHLIST_KEY);
          removeStoredValue(getSessionStorage(), GUEST_WISHLIST_KEY);
        } else {
          const remote = await wishlistApi.getAll();
          if (cancelled) return;
          setWishlist(remote);
          writeStoredJson(local, accountCacheKey, remote);
        }
      } catch {
        if (!cancelled) {
          // Preserve guest items in localStorage so ZERO items are ever lost on failure
          setSyncError('Could not sync wishlist with server. Saved items are kept safely on this device.');
        }
      } finally {
        if (!cancelled) setSyncing(false);
      }
    };

    runSync();
    return () => {
      cancelled = true;
    };
  }, [authLoading, identity]);

  // Persist guest wishlist strictly to localStorage so it survives refresh & tab close
  useEffect(() => {
    if (!wishlistReady || identity !== 'guest') return;
    writeStoredJson(getLocalStorage(), GUEST_WISHLIST_KEY, wishlist);
  }, [wishlistReady, identity, wishlist]);

  // Keep account localStorage cache up to date for instant hydration
  useEffect(() => {
    if (!wishlistReady || !identity.startsWith('user:')) return;
    writeStoredJson(getLocalStorage(), getAccountWishlistCacheKey(identity), wishlist);
  }, [wishlistReady, identity, wishlist]);

  const toggleWishlist = useCallback(async (product, typeOverride = null) => {
    if (!wishlistReady || !product || product.id === undefined || product.id === null) return;
    const pType = normalizeWishlistType(typeOverride || product);
    const key = getWishlistKey(product.id, pType);
    const normalizedItem = { ...product, product_type: pType, productType: pType.toUpperCase() };

    let prevSnapshot = [];
    let wasPresent = false;
    setWishlist((previous) => {
      const safe = Array.isArray(previous) ? previous : [];
      prevSnapshot = safe;
      wasPresent = safe.some((item) => getWishlistKey(item.id, normalizeWishlistType(item)) === key);
      return wasPresent
        ? safe.filter((item) => getWishlistKey(item.id, normalizeWishlistType(item)) !== key)
        : [normalizedItem, ...safe];
    });

    if (identity.startsWith('user:')) {
      try {
        if (wasPresent) {
          await wishlistApi.remove(pType, product.id);
        } else {
          await wishlistApi.add(pType, product.id);
        }
        setSyncError('');
      } catch {
        // Revert optimistic update on server error
        setWishlist(prevSnapshot);
        setSyncError('Could not update your account wishlist. Please try again.');
      }
    }
  }, [wishlistReady, identity]);

  const isInWishlist = useCallback((productId, type = 'poster') => {
    if (!wishlistReady || productId === undefined || productId === null) return false;
    const targetKey = getWishlistKey(productId, type);
    return wishlist.some((item) => getWishlistKey(item.id, normalizeWishlistType(item)) === targetKey);
  }, [wishlistReady, wishlist]);

  const removeFromWishlist = useCallback(async (productId, type = 'poster') => {
    if (!wishlistReady || productId === undefined || productId === null) return;
    const pType = normalizeWishlistType(type);
    const targetKey = getWishlistKey(productId, pType);

    let prevSnapshot = [];
    setWishlist((previous) => {
      const safe = Array.isArray(previous) ? previous : [];
      prevSnapshot = safe;
      return safe.filter((item) => getWishlistKey(item.id, normalizeWishlistType(item)) !== targetKey);
    });

    if (identity.startsWith('user:')) {
      try {
        await wishlistApi.remove(pType, productId);
        setSyncError('');
      } catch {
        setWishlist(prevSnapshot);
        setSyncError('Could not remove item from your account wishlist. Please try again.');
      }
    }
  }, [wishlistReady, identity]);

  const visibleWishlist = wishlistReady && Array.isArray(wishlist) ? wishlist : [];

  return (
    <WishlistContext.Provider
      value={{
        wishlist: visibleWishlist,
        toggleWishlist,
        isInWishlist,
        removeFromWishlist,
        count: visibleWishlist.length,
        syncing,
        syncError,
      }}
    >
      {children}
    </WishlistContext.Provider>
  );
};

export const useWishlist = () => {
  const context = useContext(WishlistContext);
  if (!context) {
    throw new Error('useWishlist must be used within a WishlistProvider');
  }
  return context;
};
