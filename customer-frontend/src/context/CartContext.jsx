import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useAuth } from './AuthContext';
import { productsApi, siteContentApi } from '../services/api';
import {
  evaluateCartPricing,
  evaluatePosterPricing,
  getAvailableSizeOptions,
  getMinOrderQuantity,
  isEligibleForGlobalPool,
} from '../utils/posterPricing';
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
const PROMO_CODES = new Set(['PEEL10', 'BENGAL10']);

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
    return String(option.id);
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
  return PROMO_CODES.has(code) ? code : '';
};

export const CartProvider = ({ children }) => {
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const identity = getIdentity(user, isAuthenticated);
  const [activeIdentity, setActiveIdentity] = useState(null);
  const [items, setItems] = useState([]);
  const [globalPricingTable, setGlobalPricingTable] = useState(null);
  const [priceRevision, setPriceRevision] = useState(0);
  const [pricingSyncing, setPricingSyncing] = useState(false);
  const [lastSyncedAt, setLastSyncedAt] = useState(null);
  const [pricingUpdatedNotice, setPricingUpdatedNotice] = useState('');
  const [cartToast, setCartToast] = useState(null);
  const [isCartOpen, setIsCartOpen] = useState(false);
  const [coupon, setCoupon] = useState('');
  const [couponError, setCouponError] = useState('');
  const [couponSuccess, setCouponSuccess] = useState('');
  const [shippingCharge, setShippingCharge] = useState(69);
  const [freeShippingThreshold, setFreeShippingThreshold] = useState(0);
  const identityRef = useRef(null);
  const memoryCarts = useRef(new Map());
  const memoryCoupons = useRef(new Map());
  const itemsRef = useRef([]);
  const lastSyncRef = useRef(0);
  const syncInFlightRef = useRef(false);
  const toastTimerRef = useRef(null);
  const cartReady = !authLoading && identity !== 'unresolved' && activeIdentity === identity;

  useEffect(() => {
    itemsRef.current = items;
  }, [items]);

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

  const dismissToast = useCallback(() => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setCartToast(null);
  }, []);

  const showCartToast = useCallback((payload) => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setCartToast({ ...payload, key: Date.now() });
    toastTimerRef.current = setTimeout(() => setCartToast(null), 4200);
  }, []);

  useEffect(() => () => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
  }, []);

  const refreshPricing = useCallback(async ({ includeCartItems = true, force = false, bumpRevision = false } = {}) => {
    const now = Date.now();
    // Short 8s cache lifetime unless explicitly forced
    if (!force && syncInFlightRef.current) return false;
    if (!force && lastSyncRef.current && now - lastSyncRef.current < 8000) return false;

    syncInFlightRef.current = true;
    setPricingSyncing(true);
    try {
      const currentItems = Array.isArray(itemsRef.current) ? itemsRef.current : [];
      const cartProductIds = includeCartItems
        ? [...new Set(currentItems.map((it) => Number(it?.id)).filter((id) => Number.isInteger(id) && id > 0))]
        : [];

      const [globalResp, freshProducts] = await Promise.all([
        productsApi.getGlobalPricing(),
        cartProductIds.length > 0 ? productsApi.getByIds(cartProductIds).catch(() => null) : Promise.resolve(null),
      ]);

      let anyPriceChanged = false;
      if (Array.isArray(globalResp?.size_pricings)) {
        setGlobalPricingTable((prev) => {
          const prevSig = JSON.stringify(prev);
          const nextSig = JSON.stringify(globalResp.size_pricings);
          if (prev && prevSig !== nextSig) {
            anyPriceChanged = true;
          }
          return globalResp.size_pricings;
        });
      }

      if (Array.isArray(freshProducts) && freshProducts.length > 0) {
        const byId = new Map(freshProducts.map((p) => [Number(p.id), p]));
        setItems((prevItems) => {
          if (!Array.isArray(prevItems) || prevItems.length === 0) return prevItems;
          let changed = false;
          const nextItems = prevItems.map((item) => {
            const latest = byId.get(Number(item.id));
            if (!latest) return item;
            const prevPricingSig = JSON.stringify([
              item.pricingMode || 'STANDARD',
              item.bulkDiscountEnabled,
              item.allowIndividualPurchase,
              item.allowBulkPurchase,
              item.sizePricings,
            ]);
            const nextPricingSig = JSON.stringify([
              latest.pricingMode || 'STANDARD',
              latest.bulkDiscountEnabled,
              latest.allowIndividualPurchase,
              latest.allowBulkPurchase,
              latest.sizePricings,
            ]);
            if (prevPricingSig !== nextPricingSig) {
              anyPriceChanged = true;
              changed = true;
            }
            const nextSizeList = getAvailableSizeOptions(latest);
            const stillAvailable = nextSizeList.find((s) => s.id === (item.selectedSize?.id || 'A4'));
            const chosenSize = stillAvailable || nextSizeList[0];
            if (!chosenSize) return item;
            if (item.selectedSize?.id !== chosenSize.id || item.stock !== latest.stock || item.image !== latest.image || item.title !== latest.title) {
              changed = true;
            }
            return {
              ...item,
              title: latest.title,
              bengaliTitle: latest.bengaliTitle,
              image: latest.image || item.image,
              stock: latest.stock,
              price: latest.price,
              pricingMode: latest.pricingMode || 'STANDARD',
              bulkDiscountEnabled: latest.bulkDiscountEnabled !== false,
              allowIndividualPurchase: latest.allowIndividualPurchase !== false,
              allowBulkPurchase: latest.allowBulkPurchase !== false,
              sizePricings: Array.isArray(latest.sizePricings) ? latest.sizePricings : [],
              selectedSize: {
                ...item.selectedSize,
                id: chosenSize.id,
                name: chosenSize.name || chosenSize.id,
                dimensions: chosenSize.dimensions || '',
                basePrice: chosenSize.basePrice,
                isPopular: Boolean(chosenSize.isPopular),
              },
            };
          });
          return changed ? nextItems : prevItems;
        });
      }

      if (anyPriceChanged) {
        setPricingUpdatedNotice('Prices were updated to match the latest store rates.');
      }
      if (bumpRevision || anyPriceChanged) {
        setPriceRevision((v) => v + 1);
      }
      lastSyncRef.current = Date.now();
      setLastSyncedAt(new Date().toISOString());
      return true;
    } catch {
      return false;
    } finally {
      syncInFlightRef.current = false;
      setPricingSyncing(false);
    }
  }, []);

  // Initial fetch on mount
  useEffect(() => {
    refreshPricing({ includeCartItems: true, force: true });
    siteContentApi.getSettings()
      .then((cfg) => {
        const flat = Number(cfg?.default_shipping_charge);
        const free = Number(cfg?.free_shipping_threshold);
        if (Number.isFinite(flat) && flat >= 0) setShippingCharge(flat);
        if (Number.isFinite(free) && free >= 0) setFreeShippingThreshold(free);
      })
      .catch(() => {});
  }, [refreshPricing]);

  // Refetch existing cart items once storage hydrates for active identity
  useEffect(() => {
    if (!cartReady) return;
    if (Array.isArray(itemsRef.current) && itemsRef.current.length > 0) {
      refreshPricing({ includeCartItems: true, force: true });
    }
  }, [cartReady, activeIdentity, refreshPricing]);

  // Refetch when customer returns to the browser tab or focuses the window
  useEffect(() => {
    const handleVisibility = () => {
      if (document.visibilityState === 'visible') {
        refreshPricing({ includeCartItems: true, force: true, bumpRevision: true });
      }
    };
    const handleFocus = () => {
      refreshPricing({ includeCartItems: true, force: false, bumpRevision: true });
    };
    document.addEventListener('visibilitychange', handleVisibility);
    window.addEventListener('focus', handleFocus);
    return () => {
      document.removeEventListener('visibilitychange', handleVisibility);
      window.removeEventListener('focus', handleFocus);
    };
  }, [refreshPricing]);

  // Gentle periodic refresh every 60s while tab is visible & cart is open or non-empty
  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible' && (isCartOpen || itemsRef.current.length > 0)) {
        refreshPricing({ includeCartItems: true, force: true });
      }
    }, 60000);
    return () => clearInterval(timer);
  }, [isCartOpen, refreshPricing]);

  const openCart = useCallback(() => {
    if (!cartReady) return;
    setIsCartOpen(true);
    refreshPricing({ includeCartItems: true, force: true });
  }, [cartReady, refreshPricing]);
  const closeCart = useCallback(() => setIsCartOpen(false), []);
  const toggleCart = useCallback(() => {
    if (!cartReady) return;
    setIsCartOpen((previous) => {
      const next = !previous;
      if (next) refreshPricing({ includeCartItems: true, force: true });
      return next;
    });
  }, [cartReady, refreshPricing]);

  const { items: dynamicItems, sizeGroups } = useMemo(() => {
    if (!cartReady || !Array.isArray(items)) return { items: [], sizeGroups: {} };
    return evaluateCartPricing(items, globalPricingTable);
  }, [cartReady, items, globalPricingTable]);

  const getStandardCartQtyForSize = (sizeId, excludeProductId = null) => {
    if (!Array.isArray(items)) return 0;
    return items.reduce((sum, item) => {
      if (excludeProductId !== null && Number(item?.id) === Number(excludeProductId)) return sum;
      if ((item?.selectedSize?.id || 'A4') !== sizeId) return sum;
      const opt = getAvailableSizeOptions(item).find((o) => o.id === sizeId);
      if (!isEligibleForGlobalPool(item, opt)) return sum;
      return sum + Math.max(1, Number(item?.quantity) || 1);
    }, 0);
  };

  const calculateUnitPrice = (basePrice = 0) => Number(basePrice) || 0;

  const addToCart = (product, options = {}) => {
    if (!cartReady || !product) return { success: false, error: 'Cart is not ready.' };
    const availableSizes = getAvailableSizeOptions(product);
    const requestedSizeId = options.size?.id || (availableSizes.find((s) => s.id === 'A4') || availableSizes[0])?.id;
    const validSize = availableSizes.find((s) => s.id === requestedSizeId);
    if (!validSize) {
      return { success: false, error: `Size ${requestedSizeId || ''} is not available for this poster.` };
    }
    const selectedSize = {
      id: validSize.id,
      name: validSize.name || validSize.id,
      dimensions: validSize.dimensions || '',
      basePrice: validSize.basePrice,
      isPopular: Boolean(validSize.isPopular),
    };
    const selectedFrame = options.frame || { id: 'unframed', name: 'Unframed Print', price: 0 };
    const selectedMat = options.mat || { id: 'none', name: 'Full Bleed', price: 0 };
    const minQty = getMinOrderQuantity(product, selectedSize.id);
    const qty = Math.max(minQty, Math.floor(Number(options.quantity) || 1));
    const pricing = evaluatePosterPricing(product, selectedSize.id, qty, {
      globalPricingTable,
      extraCartQty: isEligibleForGlobalPool(product, validSize)
        ? getStandardCartQtyForSize(selectedSize.id)
        : 0,
    });
    const newItem = {
      cartItemId: `${product.id}-${selectedSize.id}-${selectedFrame.id}-${selectedMat.id}`,
      id: product.id,
      title: product.title,
      bengaliTitle: product.bengaliTitle,
      collection: product.collection,
      image: product.image,
      stock: product.stock,
      price: Number(pricing.regularUnitPrice || product.price) || 0,
      pricingMode: product.pricingMode || 'STANDARD',
      bulkDiscountEnabled: product.bulkDiscountEnabled !== false,
      allowIndividualPurchase: product.allowIndividualPurchase !== false,
      allowBulkPurchase: product.allowBulkPurchase !== false,
      sizePricings: Array.isArray(product.sizePricings) ? product.sizePricings : [],
      selectedSize,
      selectedFrame,
      selectedMat,
      unitPrice: pricing.unitPrice,
      appliedTierLabel: pricing.appliedTierLabel,
      lineTotal: pricing.totalPrice,
      quantity: qty,
    };

    setItems((previousItems) => {
      const safeItems = Array.isArray(previousItems) ? previousItems : [];
      const key = getVariantKey(newItem);
      const index = safeItems.findIndex((item) => getVariantKey(item) === key);
      if (index < 0) return [newItem, ...safeItems];
      return safeItems.map((item, itemIndex) => (
        itemIndex === index
          ? {
            ...item,
            quantity: (Number(item.quantity) || 0) + qty,
            pricingMode: newItem.pricingMode,
            sizePricings: newItem.sizePricings.length ? newItem.sizePricings : item.sizePricings,
          }
          : item
      ));
    });

    if (options.openDrawer === true) {
      setIsCartOpen(true);
    } else if (options.showToast !== false) {
      showCartToast({
        title: product.title,
        size: selectedSize.id,
        quantity: qty,
        image: product.image,
        unitPrice: pricing.unitPrice,
      });
    }
    return { success: true };
  };

  const updateSize = (cartItemId, newSizeId) => {
    if (!cartReady) return { success: false, error: 'Cart is not ready.' };
    const targetItem = (Array.isArray(items) ? items : []).find((item) => item.cartItemId === cartItemId);
    if (!targetItem) return { success: false, error: 'Cart item not found.' };

    const availableSizes = getAvailableSizeOptions(targetItem);
    const validSize = availableSizes.find((s) => s.id === newSizeId);
    if (!validSize) {
      return { success: false, error: `Size ${newSizeId} is not available for "${targetItem.title}".` };
    }
    if (targetItem.selectedSize?.id === validSize.id) {
      return { success: true };
    }

    const updatedSize = {
      id: validSize.id,
      name: validSize.name || validSize.id,
      dimensions: validSize.dimensions || '',
      basePrice: validSize.basePrice,
      isPopular: Boolean(validSize.isPopular),
    };
    const frameId = targetItem.selectedFrame?.id || 'unframed';
    const matId = targetItem.selectedMat?.id || 'none';
    const minQty = getMinOrderQuantity(targetItem, updatedSize.id);
    const nextQty = Math.max(minQty, Math.floor(Number(targetItem.quantity) || 1));
    const newCartItemId = `${targetItem.id}-${updatedSize.id}-${frameId}-${matId}`;
    const updatedPricing = evaluatePosterPricing(targetItem, updatedSize.id, nextQty);

    setItems((previousItems) => {
      const safeItems = Array.isArray(previousItems) ? previousItems : [];
      const currentIdx = safeItems.findIndex((item) => item.cartItemId === cartItemId);
      if (currentIdx < 0) return safeItems;

      const updatedItem = {
        ...safeItems[currentIdx],
        cartItemId: newCartItemId,
        selectedSize: updatedSize,
        price: Number(updatedPricing.regularUnitPrice || safeItems[currentIdx].price) || 0,
        unitPrice: updatedPricing.unitPrice,
        appliedTierLabel: updatedPricing.appliedTierLabel,
        lineTotal: updatedPricing.totalPrice,
        quantity: nextQty,
      };
      const updatedKey = getVariantKey(updatedItem);
      const mergeIdx = safeItems.findIndex(
        (item, idx) => idx !== currentIdx && getVariantKey(item) === updatedKey
      );

      if (mergeIdx >= 0) {
        const mergedQty = (Number(safeItems[mergeIdx].quantity) || 0) + nextQty;
        const stockLimit = Number(updatedItem.stock);
        const finalQty = Number.isFinite(stockLimit) && stockLimit > 0
          ? Math.min(mergedQty, stockLimit)
          : mergedQty;
        return safeItems
          .filter((_, idx) => idx !== currentIdx)
          .map((item) => (
            getVariantKey(item) === updatedKey
              ? { ...item, ...updatedItem, quantity: finalQty }
              : item
          ));
      }

      return safeItems.map((item, idx) => (idx === currentIdx ? updatedItem : item));
    });

    return { success: true };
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
          item.cartItemId === cartItemId ? { ...item, quantity: newQuantity } : item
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
      setCouponSuccess('10% Archival Discount Applied!');
      return true;
    }
    setCouponError('Invalid promo code. Try BENGAL10');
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

  const couponDiscountPercent = coupon ? 10 : 0;
  const itemsCount = dynamicItems.reduce((sum, item) => sum + (Number(item?.quantity) || 0), 0);
  const subtotal = Number(
    (dynamicItems.reduce(
      (sum, item) => sum + Math.round((Number(item?.unitPrice) || 0) * 100) * (Number(item?.quantity) || 0),
      0
    ) / 100).toFixed(2)
  );
  const bulkSavings = Number(
    (dynamicItems.reduce(
      (sum, item) => sum + Math.round((Number(item?.bulkSavings) || 0) * 100),
      0
    ) / 100).toFixed(2)
  );
  const discount = Number(((subtotal * couponDiscountPercent) / 100).toFixed(2));
  const shipping = dynamicItems.length === 0
    ? 0
    : (freeShippingThreshold > 0 && subtotal >= freeShippingThreshold ? 0 : shippingCharge);
  const total = Number(Math.max(0, subtotal - discount + shipping).toFixed(2));

  return (
    <CartContext.Provider
      value={{
        items: dynamicItems,
        sizeGroups,
        globalPricingTable,
        priceRevision,
        pricingSyncing,
        lastSyncedAt,
        pricingUpdatedNotice,
        dismissPricingNotice: () => setPricingUpdatedNotice(''),
        refreshPricing,
        cartToast,
        dismissToast,
        getStandardCartQtyForSize,
        isCartOpen: cartReady && isCartOpen,
        openCart,
        closeCart,
        toggleCart,
        addToCart,
        removeFromCart,
        updateQuantity,
        updateSize,
        clearCart,
        removeOrderedItems,
        coupon: cartReady ? coupon : '',
        couponDiscountPercent: cartReady ? couponDiscountPercent : 0,
        couponError: cartReady ? couponError : '',
        couponSuccess: cartReady ? couponSuccess : '',
        applyCoupon,
        removeCoupon,
        removeCouponIfMatches,
        calculateUnitPrice,
        itemsCount,
        subtotal,
        bulkSavings,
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
