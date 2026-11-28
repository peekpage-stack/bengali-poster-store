import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { useAuth } from './AuthContext';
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

const getIdentity = (user, isAuthenticated) => {
  if (!isAuthenticated) return 'guest';
  return user?.id !== undefined && user?.id !== null ? `user:${user.id}` : 'unresolved';
};

const getWishlistStorageKey = (identity) => (
  identity === 'guest' ? GUEST_WISHLIST_KEY : getAccountStorageKey('wishlist', identity.slice(5))
);

const mergeWishlists = (savedItems, guestItems) => {
  const merged = Array.isArray(savedItems) ? [...savedItems] : [];
  const ids = new Set(merged.map((product) => String(product.id)));
  (Array.isArray(guestItems) ? guestItems : []).forEach((product) => {
    if (product?.id !== undefined && !ids.has(String(product.id))) {
      merged.push(product);
      ids.add(String(product.id));
    }
  });
  return merged;
};

export const WishlistProvider = ({ children }) => {
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const identity = getIdentity(user, isAuthenticated);
  const [activeIdentity, setActiveIdentity] = useState(null);
  const [wishlist, setWishlist] = useState([]);
  const identityRef = useRef(null);
  const memoryWishlists = useRef(new Map());
  const wishlistReady = !authLoading && identity !== 'unresolved' && activeIdentity === identity;

  useEffect(() => {
    if (authLoading || identity === 'unresolved' || identityRef.current === identity) return;

    const previousIdentity = identityRef.current;
    if (previousIdentity) memoryWishlists.current.set(previousIdentity, wishlist);

    const sessionStorage = getSessionStorage();
    const localStorage = getLocalStorage();
    let nextWishlist = [];

    if (previousIdentity?.startsWith('user:') && identity === 'guest') {
      removeStoredValue(sessionStorage, GUEST_WISHLIST_KEY);
    } else if (identity === 'guest') {
      const savedGuestWishlist = readStoredJson(sessionStorage, GUEST_WISHLIST_KEY);
      nextWishlist = Array.isArray(savedGuestWishlist)
        ? savedGuestWishlist
        : (memoryWishlists.current.get('guest') || []);
    } else {
      const storageKey = getWishlistStorageKey(identity);
      const savedAccountWishlist = readStoredJson(localStorage, storageKey);
      const accountWishlist = Array.isArray(savedAccountWishlist)
        ? savedAccountWishlist
        : (memoryWishlists.current.get(identity) || []);
      const savedGuestWishlist = readStoredJson(sessionStorage, GUEST_WISHLIST_KEY);
      const guestWishlist = Array.isArray(savedGuestWishlist)
        ? savedGuestWishlist
        : (memoryWishlists.current.get('guest') || []);
      nextWishlist = mergeWishlists(accountWishlist, guestWishlist);
      writeStoredJson(localStorage, storageKey, nextWishlist);
      removeStoredValue(sessionStorage, GUEST_WISHLIST_KEY);
      memoryWishlists.current.delete('guest');
    }

    memoryWishlists.current.set(identity, nextWishlist);
    identityRef.current = identity;
    setWishlist(nextWishlist);
    setActiveIdentity(identity);
  }, [authLoading, identity, wishlist]);

  useEffect(() => {
    if (!wishlistReady) return;
    memoryWishlists.current.set(identity, wishlist);
    const storage = identity === 'guest' ? getSessionStorage() : getLocalStorage();
    writeStoredJson(storage, getWishlistStorageKey(identity), wishlist);
  }, [wishlistReady, identity, wishlist]);

  const toggleWishlist = (product) => {
    if (!wishlistReady || !product || product.id === undefined || product.id === null) return;
    setWishlist((previous) => {
      const safePrevious = Array.isArray(previous) ? previous : [];
      const exists = safePrevious.some((item) => String(item.id) === String(product.id));
      return exists
        ? safePrevious.filter((item) => String(item.id) !== String(product.id))
        : [...safePrevious, product];
    });
  };

  const isInWishlist = (productId) => (
    wishlistReady
    && productId !== undefined
    && productId !== null
    && wishlist.some((product) => String(product.id) === String(productId))
  );

  const removeFromWishlist = (productId) => {
    if (!wishlistReady || productId === undefined || productId === null) return;
    setWishlist((previous) => (
      Array.isArray(previous)
        ? previous.filter((product) => String(product.id) !== String(productId))
        : []
    ));
  };

  const visibleWishlist = wishlistReady && Array.isArray(wishlist) ? wishlist : [];

  return (
    <WishlistContext.Provider
      value={{
        wishlist: visibleWishlist,
        toggleWishlist,
        isInWishlist,
        removeFromWishlist,
        count: visibleWishlist.length,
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
