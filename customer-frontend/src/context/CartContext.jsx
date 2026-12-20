import { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useAuth } from './AuthContext';
import {
  GUEST_CART_KEY,
  GUEST_COUPON_KEY,
  getAccountStorageKey,
  getLocalStorage,
  getSessionStorage,
  readStoredJson,
  readStoredValue,
  removeStoredValue,
  writeStoredJson,
  writeStoredValue,
} from '../utils/customerStorage';

const CartContext = createContext(null);

const getIdentity = (user, isAuthenticated) => {
  if (!isAuthenticated) return 'guest';
  return user?.id !== undefined && user?.id !== null ? `user:${user.id}` : 'unresolved';
};

const getCartStorageKey = (identity) => (
  identity === 'guest' ? GUEST_CART_KEY : getAccountStorageKey('cart', identity.slice(5))
);

const getCouponStorageKey = (identity) => (
  identity === 'guest' ? GUEST_COUPON_KEY : getAccountStorageKey('coupon', identity.slice(5))
);

const stableOptionKey = (option) => {
  if (!option || typeof option !== 'object') return option ?? null;
  if (option.id !== undefined && option.id !== null) {
    return [String(option.id), option.price ?? null];
  }
  return Object.fromEntries(
    Object.entries(option).sort(([left], [right]) => left.localeCompare(right))
  );
};

const getVariantKey = (item) => {
  const productId = item?.id ?? item?.productId;
  if (productId === undefined || productId === null) return null;
  return JSON.stringify([
    String(productId),
    stableOptionKey(item.selectedSize),
    stableOptionKey(item.selectedFrame),
    stableOptionKey(item.selectedMat),
  ]);
};

const mergeCartItems = (savedItems, guestItems) => {
  const merged = Array.isArray(savedItems) ? savedItems.map((item) => ({ ...item })) : [];
  (Array.isArray(guestItems) ? guestItems : []).forEach((guestItem) => {
    const key = getVariantKey(guestItem);
    const index = key === null ? -1 : merged.findIndex((item) => getVariantKey(item) === key);
    if (index < 0) {
      merged.push({ ...guestItem });
      return;
    }

    const existing = merged[index];
    const requestedQuantity = (Number(existing.quantity) || 0) + (Number(guestItem.quantity) || 0);
    const stockLimits = [existing.stock, guestItem.stock]
      .filter((stock) => stock !== undefined && stock !== null)
      .map(Number)
      .filter((stock) => Number.isFinite(stock) && stock >= 0);
    const quantity = stockLimits.length
      ? Math.min(requestedQuantity, ...stockLimits)
      : requestedQuantity;

    if (quantity > 0) {
      merged[index] = { ...existing, quantity };
    } else {
      merged.splice(index, 1);
    }
  });
  return merged;
};

const normalizeCoupon = (value) => {
  const code = typeof value === 'string' ? value.trim().toUpperCase() : '';
  return code.length <= 32 ? code : '';
};

export const CartProvider = ({ children }) => {
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const identity = getIdentity(user, isAuthenticated);
  const [activeIdentity, setActiveIdentity] = useState(null);
  const [items, setItems] = useState([]);
  const [isCartOpen, setIsCartOpen] = useState(false);
  const [coupon, setCoupon] = useState('');
  const [couponError, setCouponError] = useState('');
  const [couponSuccess, setCouponSuccess] = useState('');
  const identityRef = useRef(null);
  const memoryCarts = useRef(new Map());
  const memoryCoupons = useRef(new Map());
  const cartReady = !authLoading && identity !== 'unresolved' && activeIdentity === identity;

  useEffect(() => {
    if (authLoading || identity === 'unresolved' || identityRef.current === identity) return;

    const previousIdentity = identityRef.current;
    if (previousIdentity) {
      memoryCarts.current.set(previousIdentity, items);
      memoryCoupons.current.set(previousIdentity, coupon);
    }

    let nextItems = [];
    let nextCoupon = '';
    const sessionStorage = getSessionStorage();
    const localStorage = getLocalStorage();

    if (previousIdentity?.startsWith('user:') && identity === 'guest') {
      removeStoredValue(sessionStorage, GUEST_CART_KEY);
      removeStoredValue(sessionStorage, GUEST_COUPON_KEY);
    } else if (identity === 'guest') {
      const saved = readStoredJson(sessionStorage, GUEST_CART_KEY);
      nextItems = Array.isArray(saved) ? saved : (memoryCarts.current.get('guest') || []);
      nextCoupon = normalizeCoupon(
        readStoredValue(sessionStorage, GUEST_COUPON_KEY) || memoryCoupons.current.get('guest')
      );
    } else {
      const cartKey = getCartStorageKey(identity);
      const couponKey = getCouponStorageKey(identity);
      const savedCart = readStoredJson(localStorage, cartKey);
      const accountItems = Array.isArray(savedCart)
        ? savedCart
        : (memoryCarts.current.get(identity) || []);
      const savedCoupon = normalizeCoupon(
        readStoredValue(localStorage, couponKey) || memoryCoupons.current.get(identity)
      );
      const savedGuestCart = readStoredJson(sessionStorage, GUEST_CART_KEY);
      const guestItems = Array.isArray(savedGuestCart)
        ? savedGuestCart
        : (memoryCarts.current.get('guest') || []);
      const guestCoupon = normalizeCoupon(
        readStoredValue(sessionStorage, GUEST_COUPON_KEY) || memoryCoupons.current.get('guest')
      );

      nextItems = mergeCartItems(accountItems, guestItems);
      nextCoupon = savedCoupon || guestCoupon;
      writeStoredJson(localStorage, cartKey, nextItems);
      writeStoredValue(localStorage, couponKey, nextCoupon);
      removeStoredValue(sessionStorage, GUEST_CART_KEY);
      removeStoredValue(sessionStorage, GUEST_COUPON_KEY);
      memoryCarts.current.delete('guest');
      memoryCoupons.current.delete('guest');
    }

    memoryCarts.current.set(identity, nextItems);
    memoryCoupons.current.set(identity, nextCoupon);
    identityRef.current = identity;
    setItems(nextItems);
    setCoupon(nextCoupon);
    setCouponError('');
    setCouponSuccess('');
    setIsCartOpen(false);
    setActiveIdentity(identity);
  }, [authLoading, identity, items, coupon]);

  useEffect(() => {
    if (!cartReady) return;
    memoryCarts.current.set(identity, items);
    const storage = identity === 'guest' ? getSessionStorage() : getLocalStorage();
    writeStoredJson(storage, getCartStorageKey(identity), items);
  }, [cartReady, identity, items]);

  useEffect(() => {
    if (!cartReady) return;
    memoryCoupons.current.set(identity, coupon);
    const storage = identity === 'guest' ? getSessionStorage() : getLocalStorage();
    writeStoredValue(storage, getCouponStorageKey(identity), coupon);
  }, [cartReady, identity, coupon]);

  const openCart = () => cartReady && setIsCartOpen(true);
  const closeCart = () => setIsCartOpen(false);
  const toggleCart = () => cartReady && setIsCartOpen((previous) => !previous);

  const dynamicItems = useMemo(() => {
    if (!cartReady || !Array.isArray(items)) return [];
    return items.map((item) => ({
      ...item,
      unitPrice: Number(item.price ?? item.unitPrice) || 0,
    }));
  }, [cartReady, items]);

  const calculateUnitPrice = (basePrice = 0) => Number(basePrice) || 0;

  const addToCart = (product, options = {}) => {
    const stock = Number(product?.stock);
    if (!cartReady || !product || !Number.isFinite(stock) || stock < 1) return false;
    const selectedSize = options.size || { id: 'A4', name: 'A4', dimensions: '21 × 29.7 cm (8.3 × 11.7 in)' };
    const selectedFrame = options.frame || { id: 'unframed', name: 'Unframed Print', price: 0 };
    const selectedMat = options.mat || { id: 'none', name: 'Full Bleed', price: 0 };
    const qty = Math.min(Number(product.stock), Math.max(1, Number(options.quantity) || 1));
    const newItem = {
      cartItemId: `${product.id}-${selectedSize.id}-${selectedFrame.id}-${selectedMat.id}`,
      id: product.id,
      title: product.title,
      bengaliTitle: product.bengaliTitle,
      collection: product.collection,
      image: product.image,
      stock: product.stock,
      price: Number(product.price) || 0,
      selectedSize,
      selectedFrame,
      selectedMat,
      unitPrice: Number(product.price) || 0,
      quantity: qty,
    };

    setItems((previousItems) => {
      const safeItems = Array.isArray(previousItems) ? previousItems : [];
      const key = getVariantKey(newItem);
      const index = safeItems.findIndex((item) => getVariantKey(item) === key);
      if (index < 0) return [newItem, ...safeItems];
      return safeItems.map((item, itemIndex) => (
        itemIndex === index
          ? { ...item, quantity: Math.min(stock, (Number(item.quantity) || 0) + qty) }
          : item
      ));
    });
    setIsCartOpen(true);
    return true;
  };

  const removeFromCart = (cartItemId) => {
    if (!cartReady) return;
    setItems((previous) => (Array.isArray(previous)
      ? previous.filter((item) => item.cartItemId !== cartItemId)
      : []));
  };

  const updateQuantity = (cartItemId, newQuantity) => {
    if (!cartReady) return;
    if (newQuantity <= 0) {
      removeFromCart(cartItemId);
      return;
    }
    setItems((previous) => (
      Array.isArray(previous)
        ? previous.map((item) => (
          item.cartItemId === cartItemId
            ? {
              ...item,
              quantity: Number.isFinite(Number(item.stock)) && Number(item.stock) > 0
                ? Math.min(Number(item.stock), newQuantity)
                : newQuantity,
            }
            : item
        ))
        : []
    ));
  };

  const clearCart = () => {
    if (cartReady) setItems([]);
  };

  const removeOrderedItems = (orderedItems) => {
    if (!cartReady || !Array.isArray(orderedItems)) return;
    const storage = identity === 'guest' ? getSessionStorage() : getLocalStorage();
    const storedItems = readStoredJson(storage, getCartStorageKey(identity));
    const currentItems = Array.isArray(storedItems) ? storedItems : items;
    const remaining = currentItems.map((item) => ({ ...item }));

    orderedItems.forEach((orderedItem) => {
      const variantKey = getVariantKey(orderedItem);
      const index = remaining.findIndex((item) => getVariantKey(item) === variantKey);
      if (index < 0) return;
      const item = remaining[index];
      const nextQuantity = (Number(item.quantity) || 0) - (Number(orderedItem.quantity) || 0);
      if (nextQuantity > 0) {
        remaining[index] = { ...item, quantity: nextQuantity };
      } else {
        remaining.splice(index, 1);
      }
    });

    memoryCarts.current.set(identity, remaining);
    writeStoredJson(storage, getCartStorageKey(identity), remaining);
    setItems(remaining);
  };

  const applyCoupon = (code = '') => {
    if (!cartReady) return false;
    const clean = normalizeCoupon(code);
    if (clean) {
      setCoupon(clean);
      setCouponError('');
      setCouponSuccess('Coupon eligibility and discount are confirmed at checkout.');
      return true;
    }
    setCouponError('Enter a coupon code of 32 characters or fewer.');
    setCouponSuccess('');
    return false;
  };

  const removeCoupon = () => {
    if (!cartReady) return;
    setCoupon('');
    setCouponError('');
    setCouponSuccess('');
  };

  const removeCouponIfMatches = (expectedCoupon) => {
    if (!cartReady) return;
    const storage = identity === 'guest' ? getSessionStorage() : getLocalStorage();
    const key = getCouponStorageKey(identity);
    const storedCoupon = readStoredValue(storage, key);
    const currentCoupon = normalizeCoupon(storedCoupon === null ? coupon : storedCoupon);
    if (currentCoupon !== normalizeCoupon(expectedCoupon)) return;
    setCoupon('');
    setCouponError('');
    setCouponSuccess('');
    memoryCoupons.current.set(identity, '');
    writeStoredValue(storage, key, '');
  };

  const itemsCount = dynamicItems.reduce((sum, item) => sum + (Number(item?.quantity) || 0), 0);
  const subtotal = dynamicItems.reduce(
    (sum, item) => sum + (Number(item?.unitPrice) || 0) * (Number(item?.quantity) || 0),
    0
  );
  const discount = 0;
  const shipping = subtotal >= 299 || dynamicItems.length === 0 ? 0 : 49;
  const total = Math.max(0, subtotal - discount + shipping);

  return (
    <CartContext.Provider
      value={{
        items: dynamicItems,
        isCartOpen: cartReady && isCartOpen,
        openCart,
        closeCart,
        toggleCart,
        addToCart,
        removeFromCart,
        updateQuantity,
        clearCart,
        removeOrderedItems,
        coupon: cartReady ? coupon : '',
        couponError: cartReady ? couponError : '',
        couponSuccess: cartReady ? couponSuccess : '',
        applyCoupon,
        removeCoupon,
        removeCouponIfMatches,
        calculateUnitPrice,
        itemsCount,
        subtotal,
        discount,
        shipping,
        total,
        cartReady,
      }}
    >
      {children}
    </CartContext.Provider>
  );
};

export const useCart = () => {
  const context = useContext(CartContext);
  if (!context) {
    throw new Error('useCart must be used within a CartProvider');
  }
  return context;
};
