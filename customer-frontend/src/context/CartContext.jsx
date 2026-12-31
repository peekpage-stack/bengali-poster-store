import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useAuth } from './AuthContext';
import { useShipping } from './ShippingContext';
import { getApiErrorMessage, ordersApi, productsApi } from '../services/api';
import { trackMonitoringEvent } from '../utils/monitoring';
import {
  evaluateCartPricing,
  evaluatePosterPricing,
  getAvailableSizeOptions,
  getMinOrderQuantity,
  isEligibleForGlobalPool,
} from '../utils/posterPricing';
import {
  CHECKOUT_SESSION_KEY,
  GUEST_CART_KEY,
  GUEST_CART_SELECTION_KEY,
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

const getSelectionStorageKey = (identity) => (
  identity === 'guest' ? GUEST_CART_SELECTION_KEY : getAccountStorageKey('cart_selection', identity.slice(5))
);

const getCheckoutSessionStorageKey = (identity) => (
  identity === 'guest' ? CHECKOUT_SESSION_KEY : getAccountStorageKey('checkout_session', identity.slice(5))
);

const evaluateItemsWithOverrides = (rawItems, globalPricingTable) => {
  if (!Array.isArray(rawItems) || rawItems.length === 0) return { items: [], sizeGroups: {} };
  const evaluated = evaluateCartPricing(rawItems, globalPricingTable);
  const mergedItems = evaluated.items.map((evalItem) => {
    if (evalItem.isBundle || evalItem.productType === 'MERCHANDISE') return evalItem;
    // Only lock price for custom options or collection overrides; framed & unframed posters
    // dynamically recalculate with quantity tiers & assigned pricing profile!
    const hasHardOverride = Boolean(evalItem.customOptionId) || Boolean(evalItem.collectionId);
    if (hasHardOverride && Number(evalItem.lockedUnitPrice) > 0) {
      const lockedUnit = Number(evalItem.lockedUnitPrice);
      const qty = Math.max(1, Number(evalItem.quantity) || 1);
      return {
        ...evalItem,
        unitPrice: lockedUnit,
        regularUnitPrice: lockedUnit,
        lineTotal: Number((lockedUnit * qty).toFixed(2)),
        bulkSavings: 0,
        bulkDiscountApplied: false,
        appliedTierLabel: evalItem.appliedTierLabel || (
          evalItem.collectionName
            ? `Collection: ${evalItem.collectionName}`
            : `Option: ${evalItem.customOptionName}`
        ),
      };
    }
    return evalItem;
  });
  return { items: mergedItems, sizeGroups: evaluated.sizeGroups };
};

const computeCartTotals = (evaluatedItems, { couponDiscountPercent, freeShippingThreshold, freeShippingEnabled, shippingIsActive, shippingCharge }) => {
  const safeList = Array.isArray(evaluatedItems) ? evaluatedItems : [];
  const itemsCount = safeList.reduce((sum, item) => sum + (Number(item?.quantity) || 0), 0);
  const subtotal = Number(
    (safeList.reduce(
      (sum, item) => sum + Math.round((Number(item?.unitPrice) || 0) * 100) * (Number(item?.quantity) || 0),
      0
    ) / 100).toFixed(2)
  );
  const bulkSavings = Number(
    (safeList.reduce(
      (sum, item) => sum + Math.round((Number(item?.bulkSavings) || 0) * 100),
      0
    ) / 100).toFixed(2)
  );
  const discount = Number(((subtotal * couponDiscountPercent) / 100).toFixed(2));
  let shipping = 0;
  if (safeList.length > 0) {
    if (shippingCharge === null || shippingCharge === undefined) {
      shipping = null;
    } else if (!shippingIsActive || shippingCharge <= 0) {
      shipping = 0;
    } else if (freeShippingEnabled && freeShippingThreshold > 0 && subtotal >= freeShippingThreshold) {
      shipping = 0;
    } else {
      shipping = shippingCharge;
    }
  }
  const total = Number(Math.max(0, subtotal - discount + (shipping ?? 0)).toFixed(2));
  return { itemsCount, subtotal, bulkSavings, discount, shipping, total };
};

const makeCartItemId = (productId, selectedSizeId, isFramed, selectedFrame, selectedMat, customOptionId, collectionId) => (
  `${productId}-${selectedSizeId}-${isFramed ? 'framed' : (selectedFrame?.id || 'unframed')}-${selectedMat?.id || 'none'}-${customOptionId || 'std'}-${collectionId || 'reg'}`
);

const normalizeCheckoutSession = (value) => {
  if (!value || typeof value !== 'object') return { mode: 'cart', items: [] };
  if (value.mode === 'buy_now' && Array.isArray(value.items) && value.items.length > 0) {
    return { mode: 'buy_now', items: value.items };
  }
  return { mode: 'cart', items: [] };
};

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
  if (item?.productType === 'MERCHANDISE') {
    return JSON.stringify([
      'merch',
      String(item.merchandiseProductId || item.id),
      item.merchandiseVariantId ? String(item.merchandiseVariantId) : 'base',
    ]);
  }
  if (item?.isBundle && (item.bundleCollectionId || item.collectionId)) {
    return JSON.stringify([
      'bundle',
      String(item.bundleCollectionId || item.collectionId),
      stableOptionKey(item.selectedSize),
      Boolean(item.isFramed),
    ]);
  }
  const productId = item?.id ?? item?.productId;
  if (productId === undefined || productId === null) return null;
  return JSON.stringify([
    String(productId),
    stableOptionKey(item.selectedSize),
    Boolean(item.isFramed),
    stableOptionKey(item.selectedFrame),
    stableOptionKey(item.selectedMat),
    item.customOptionId ?? null,
    item.collectionId ?? null,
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
  return /^[A-Z0-9_-]{3,32}$/.test(code) ? code : '';
};

export const CartProvider = ({ children }) => {
  const { user, isAuthenticated, loading: authLoading } = useAuth();
  const identity = getIdentity(user, isAuthenticated);
  const [activeIdentity, setActiveIdentity] = useState(null);
  const [items, setItems] = useState([]);
  const [selectedCartItemIds, setSelectedCartItemIds] = useState([]);
  const [checkoutSession, setCheckoutSession] = useState({ mode: 'cart', items: [] });
  const [globalPricingTable, setGlobalPricingTable] = useState(null);
  const [pricingVersion, setPricingVersion] = useState(null);
  const [priceRevision, setPriceRevision] = useState(0);
  const pricingVersionRef = useRef(null);
  const [pricingSyncing, setPricingSyncing] = useState(false);
  const [lastSyncedAt, setLastSyncedAt] = useState(null);
  const [pricingUpdatedNotice, setPricingUpdatedNotice] = useState('');
  const [cartToast, setCartToast] = useState(null);
  const [celebration, setCelebration] = useState(null);
  const [isCartOpen, setIsCartOpen] = useState(false);
  const [coupon, setCoupon] = useState('');
  const [couponError, setCouponError] = useState('');
  const [couponSuccess, setCouponSuccess] = useState('');
  const {
    shippingCharge,
    freeShippingThreshold,
    freeShippingEnabled,
    shippingIsActive,
  } = useShipping();
  const identityRef = useRef(null);
  const memoryCarts = useRef(new Map());
  const memoryCoupons = useRef(new Map());
  const itemsRef = useRef([]);
  const checkoutSessionRef = useRef({ mode: 'cart', items: [] });
  const couponRef = useRef('');
  const lastSyncRef = useRef(0);
  const syncInFlightRef = useRef(false);
  const toastTimerRef = useRef(null);
  const prevUnlockedTiersRef = useRef({});
  const hydratedTiersRef = useRef(false);
  const cartReady = !authLoading && identity !== 'unresolved' && activeIdentity === identity;

  useEffect(() => {
    itemsRef.current = items;
  }, [items]);

  useEffect(() => {
    checkoutSessionRef.current = checkoutSession;
  }, [checkoutSession]);

  useEffect(() => {
    couponRef.current = coupon;
  }, [coupon]);

  useEffect(() => {
    if (authLoading || identity === 'unresolved' || identityRef.current === identity) return;

    const previousIdentity = identityRef.current;
    if (previousIdentity) {
      memoryCarts.current.set(previousIdentity, itemsRef.current);
      memoryCoupons.current.set(previousIdentity, couponRef.current);
    }

    let nextItems = [];
    let nextCoupon = '';
    let nextSelectedIds = null;
    let nextCheckoutSession = { mode: 'cart', items: [] };
    const sessionStorage = getSessionStorage();
    const localStorage = getLocalStorage();

    if (previousIdentity?.startsWith('user:') && identity === 'guest') {
      removeStoredValue(sessionStorage, GUEST_CART_KEY);
      removeStoredValue(sessionStorage, GUEST_CART_SELECTION_KEY);
      removeStoredValue(sessionStorage, GUEST_COUPON_KEY);
      removeStoredValue(sessionStorage, CHECKOUT_SESSION_KEY);
      removeStoredValue(sessionStorage, getSelectionStorageKey(previousIdentity));
      removeStoredValue(sessionStorage, getCheckoutSessionStorageKey(previousIdentity));
    } else if (identity === 'guest') {
      const saved = readStoredJson(sessionStorage, GUEST_CART_KEY);
      nextItems = Array.isArray(saved) ? saved : (memoryCarts.current.get('guest') || []);
      nextCoupon = normalizeCoupon(
        readStoredValue(sessionStorage, GUEST_COUPON_KEY) || memoryCoupons.current.get('guest')
      );
      const savedSel = readStoredJson(sessionStorage, GUEST_CART_SELECTION_KEY);
      nextSelectedIds = Array.isArray(savedSel) ? savedSel : null;
      nextCheckoutSession = normalizeCheckoutSession(
        readStoredJson(sessionStorage, CHECKOUT_SESSION_KEY)
      );
    } else {
      const cartKey = getCartStorageKey(identity);
      const couponKey = getCouponStorageKey(identity);
      const selectionKey = getSelectionStorageKey(identity);
      const checkoutKey = getCheckoutSessionStorageKey(identity);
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

      const savedSel = readStoredJson(sessionStorage, selectionKey);
      const savedGuestSel = readStoredJson(sessionStorage, GUEST_CART_SELECTION_KEY);
      const validIds = new Set(nextItems.map((it) => it.cartItemId));
      if (Array.isArray(savedSel)) {
        const guestIds = Array.isArray(savedGuestSel)
          ? savedGuestSel
          : guestItems.map((it) => it.cartItemId);
        nextSelectedIds = [...new Set([...savedSel, ...guestIds])].filter((id) => validIds.has(id));
      } else if (Array.isArray(savedGuestSel)) {
        const accountIds = accountItems.map((it) => it.cartItemId);
        nextSelectedIds = [...new Set([...accountIds, ...savedGuestSel])].filter((id) => validIds.has(id));
      }

      // Preserve a pending guest Buy Now session across login redirect,
      // while never leaking another authenticated user's session.
      const savedAccountSession = normalizeCheckoutSession(readStoredJson(sessionStorage, checkoutKey));
      const savedGuestSession = previousIdentity?.startsWith('user:')
        ? { mode: 'cart', items: [] }
        : normalizeCheckoutSession(readStoredJson(sessionStorage, CHECKOUT_SESSION_KEY));
      if (savedGuestSession.mode === 'buy_now') {
        nextCheckoutSession = savedGuestSession;
        writeStoredJson(sessionStorage, checkoutKey, nextCheckoutSession);
      } else {
        nextCheckoutSession = savedAccountSession;
      }

      writeStoredJson(localStorage, cartKey, nextItems);
      writeStoredValue(localStorage, couponKey, nextCoupon);
      removeStoredValue(sessionStorage, GUEST_CART_KEY);
      removeStoredValue(sessionStorage, GUEST_CART_SELECTION_KEY);
      removeStoredValue(sessionStorage, GUEST_COUPON_KEY);
      removeStoredValue(sessionStorage, CHECKOUT_SESSION_KEY);
      memoryCarts.current.delete('guest');
      memoryCoupons.current.delete('guest');
    }

    const validNextIds = new Set(nextItems.map((it) => it.cartItemId));
    const resolvedSelectedIds = Array.isArray(nextSelectedIds)
      ? nextSelectedIds.filter((id) => validNextIds.has(id))
      : nextItems.map((it) => it.cartItemId);

    memoryCarts.current.set(identity, nextItems);
    memoryCoupons.current.set(identity, nextCoupon);
    identityRef.current = identity;
    setItems(nextItems);
    setSelectedCartItemIds(resolvedSelectedIds);
    setCheckoutSession(nextCheckoutSession);
    setCoupon(nextCoupon);
    setCouponError('');
    setCouponSuccess('');
    setIsCartOpen(false);
    setActiveIdentity(identity);
  }, [authLoading, identity]);

  useEffect(() => {
    if (!cartReady) return;
    memoryCarts.current.set(identity, items);
    const storage = identity === 'guest' ? getSessionStorage() : getLocalStorage();
    writeStoredJson(storage, getCartStorageKey(identity), items);
  }, [cartReady, identity, items]);

  useEffect(() => {
    if (!cartReady) return;
    writeStoredJson(getSessionStorage(), getSelectionStorageKey(identity), selectedCartItemIds);
  }, [cartReady, identity, selectedCartItemIds]);

  useEffect(() => {
    if (!cartReady) return;
    const key = getCheckoutSessionStorageKey(identity);
    const storage = getSessionStorage();
    if (checkoutSession?.mode === 'buy_now' && checkoutSession.items?.length > 0) {
      writeStoredJson(storage, key, checkoutSession);
    } else {
      removeStoredValue(storage, key);
    }
  }, [cartReady, identity, checkoutSession]);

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

  const triggerCelebration = useCallback((type = 'add', message = '') => {
    setCelebration({ key: `${type}-${Date.now()}`, type, message });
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
      const currentSession = checkoutSessionRef.current;
      const buyNowIds = currentSession?.mode === 'buy_now' && Array.isArray(currentSession.items)
        ? currentSession.items.map((it) => Number(it?.id)).filter((id) => Number.isInteger(id) && id > 0)
        : [];
      const cartProductIds = includeCartItems
        ? [...new Set([
            ...currentItems.filter((it) => it?.productType !== 'MERCHANDISE' && !it?.isBundle).map((it) => Number(it?.id)).filter((id) => Number.isInteger(id) && id > 0),
            ...buyNowIds,
          ])]
        : buyNowIds;

      const [globalResp, freshProducts] = await Promise.all([
        productsApi.getGlobalPricing(),
        cartProductIds.length > 0 ? productsApi.getByIds(cartProductIds).catch(() => null) : Promise.resolve(null),
      ]);

      let anyPriceChanged = false;
      if (globalResp?.pricing_version) {
        if (pricingVersionRef.current && pricingVersionRef.current !== globalResp.pricing_version) {
          anyPriceChanged = true;
        }
        pricingVersionRef.current = globalResp.pricing_version;
        setPricingVersion(globalResp.pricing_version);
      }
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
        const syncItemList = (prevItems) => {
          if (!Array.isArray(prevItems) || prevItems.length === 0) return prevItems;
          let changed = false;
          const nextItems = prevItems.map((item) => {
            if (item.isBundle || item.productType === 'MERCHANDISE') return item;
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
              image: item.isFramed && latest.framedImage ? latest.framedImage : (latest.image || item.image),
              framedImage: latest.framedImage || item.framedImage || null,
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
        };
        setItems(syncItemList);
        setCheckoutSession((prev) => {
          if (prev?.mode !== 'buy_now' || !Array.isArray(prev.items) || prev.items.length === 0) return prev;
          const synced = syncItemList(prev.items);
          return synced === prev.items ? prev : { ...prev, items: synced };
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

  // Initial fetch on mount (shipping config comes from centralized ShippingContext)
  useEffect(() => {
    refreshPricing({ includeCartItems: true, force: true });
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
      if (document.visibilityState === 'visible' && document.body.dataset.razorpayOpen !== '1') {
        refreshPricing({ includeCartItems: true, force: true, bumpRevision: true });
      }
    };
    const handleFocus = () => {
      if (document.body.dataset.razorpayOpen !== '1') {
        refreshPricing({ includeCartItems: true, force: false, bumpRevision: true });
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);
    window.addEventListener('focus', handleFocus);
    return () => {
      document.removeEventListener('visibilitychange', handleVisibility);
      window.removeEventListener('focus', handleFocus);
    };
  }, [refreshPricing]);

  // Gentle periodic refresh every 60s while tab is visible, cart is open/non-empty, and Razorpay modal is NOT open
  useEffect(() => {
    const timer = setInterval(() => {
      if (
        document.visibilityState === 'visible'
        && document.body.dataset.razorpayOpen !== '1'
        && (isCartOpen || itemsRef.current.length > 0)
      ) {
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
    return evaluateItemsWithOverrides(items, globalPricingTable);
  }, [cartReady, items, globalPricingTable]);

  const selectedIdSet = useMemo(() => {
    const validIds = new Set((Array.isArray(items) ? items : []).map((it) => it.cartItemId));
    return new Set(selectedCartItemIds.filter((id) => validIds.has(id)));
  }, [items, selectedCartItemIds]);

  const { items: selectedItems, sizeGroups: selectedSizeGroups } = useMemo(() => {
    if (!cartReady || !Array.isArray(items) || selectedIdSet.size === 0) {
      return { items: [], sizeGroups: {} };
    }
    const rawSelected = items.filter((it) => selectedIdSet.has(it.cartItemId));
    return evaluateItemsWithOverrides(rawSelected, globalPricingTable);
  }, [cartReady, items, selectedIdSet, globalPricingTable]);

  const { items: buyNowItems, sizeGroups: buyNowSizeGroups } = useMemo(() => {
    if (!cartReady || checkoutSession?.mode !== 'buy_now' || !Array.isArray(checkoutSession.items)) {
      return { items: [], sizeGroups: {} };
    }
    return evaluateItemsWithOverrides(checkoutSession.items, globalPricingTable);
  }, [cartReady, checkoutSession, globalPricingTable]);

  const getStandardCartQtyForSize = (sizeId, excludeProductId = null, profileId = null) => {
    if (!Array.isArray(items)) return 0;
    return items.reduce((sum, item) => {
      if (item?.isBundle || item?.productType === 'MERCHANDISE') return sum;
      if (excludeProductId !== null && Number(item?.id) === Number(excludeProductId)) return sum;
      if ((item?.selectedSize?.id || 'A4') !== sizeId) return sum;
      const opt = getAvailableSizeOptions(item).find((o) => o.id === sizeId);
      if (!isEligibleForGlobalPool(item, opt)) return sum;
      if (profileId !== null) {
        const itemProfId = opt?.pricingProfileId ?? item?.pricingProfileId ?? null;
        if (String(itemProfId ?? 'default') !== String(profileId ?? 'default')) return sum;
      }
      return sum + Math.max(1, Number(item?.quantity) || 1);
    }, 0);
  };

  const calculateUnitPrice = (basePrice = 0) => Number(basePrice) || 0;

  const buildNormalizedCartItem = (product, options = {}, { extraCartQty = 0 } = {}) => {
    if (!product) return { success: false, error: 'Product details are unavailable.' };
    if (product.stock !== undefined && product.stock !== null && Number(product.stock) <= 0) {
      return { success: false, error: `"${product.title}" is currently out of stock.` };
    }
    const availableSizes = getAvailableSizeOptions(product);
    if (!availableSizes.length) {
      return { success: false, error: `No poster sizes are currently available for "${product.title}".` };
    }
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
    const isFramed = Boolean(options.isFramed);
    const framePrice = Number(options.framePrice || 0);
    const customOptionId = options.customOptionId ?? null;
    const customOptionName = options.customOptionName || '';
    const collectionId = options.collectionId ?? null;
    const collectionName = options.collectionName || '';
    const collectionOptionName = options.collectionOptionName || '';
    const pricingSource = options.pricingSource || '';
    const lockedUnitPrice = (customOptionId || collectionId) && options.unitPriceOverride !== undefined && options.unitPriceOverride !== null
      ? Number(options.unitPriceOverride)
      : null;
    const minQty = getMinOrderQuantity(product, selectedSize.id);
    const rawQty = Math.max(minQty, Math.floor(Number(options.quantity) || 1));
    const stockLimit = Number(product.stock);
    const qty = Number.isFinite(stockLimit) && stockLimit > 0 ? Math.min(rawQty, stockLimit) : rawQty;
    const pricing = evaluatePosterPricing(product, selectedSize.id, qty, {
      globalPricingTable,
      extraCartQty: (!isFramed && !customOptionId && !collectionId && isEligibleForGlobalPool(product, validSize))
        ? extraCartQty
        : 0,
    });
    const effUnitPrice = lockedUnitPrice !== null && lockedUnitPrice > 0 ? lockedUnitPrice : pricing.unitPrice;
    const effImage = isFramed && product.framedImage ? product.framedImage : (options.imageOverride || product.image);
    const cartItemId = makeCartItemId(
      product.id,
      selectedSize.id,
      isFramed,
      selectedFrame,
      selectedMat,
      customOptionId,
      collectionId
    );
    const newItem = {
      cartItemId,
      id: product.id,
      title: product.title,
      bengaliTitle: product.bengaliTitle,
      collection: product.collection,
      baseImage: product.image,
      image: effImage,
      framedImage: product.framedImage || null,
      stock: product.stock,
      price: Number(pricing.regularUnitPrice || product.price) || 0,
      pricingMode: product.pricingMode || 'STANDARD',
      pricingProfileId: validSize.pricingProfileId ?? product.pricingProfileId ?? null,
      pricingProfileName: validSize.pricingProfileName || product.pricingProfileName || '',
      bulkDiscountEnabled: product.bulkDiscountEnabled !== false,
      allowIndividualPurchase: product.allowIndividualPurchase !== false,
      allowBulkPurchase: product.allowBulkPurchase !== false,
      sizePricings: Array.isArray(product.sizePricings) ? product.sizePricings : [],
      selectedSize,
      selectedFrame,
      selectedMat,
      isFramed,
      framePrice,
      customOptionId,
      customOptionName,
      collectionId,
      collectionName,
      collectionOptionName,
      pricingSource,
      lockedUnitPrice,
      unitPrice: effUnitPrice,
      appliedTierLabel: options.appliedTierLabel || pricing.appliedTierLabel,
      lineTotal: Number((effUnitPrice * qty).toFixed(2)),
      quantity: qty,
    };
    return { success: true, item: newItem, pricing, selectedSize, qty };
  };

  const addToCart = (product, options = {}) => {
    if (!cartReady || !product) return { success: false, error: 'Cart is not ready.' };
    const availableSizes = getAvailableSizeOptions(product);
    const requestedSizeId = options.size?.id || (availableSizes.find((s) => s.id === 'A4') || availableSizes[0])?.id;
    const built = buildNormalizedCartItem(product, options, {
      extraCartQty: requestedSizeId ? getStandardCartQtyForSize(requestedSizeId) : 0,
    });
    if (!built.success) return built;
    const { item: newItem, pricing, selectedSize, qty } = built;

    setItems((previousItems) => {
      const safeItems = Array.isArray(previousItems) ? previousItems : [];
      const key = getVariantKey(newItem);
      const index = safeItems.findIndex((item) => getVariantKey(item) === key);
      if (index < 0) return [newItem, ...safeItems];
      return safeItems.map((item, itemIndex) => {
        if (itemIndex !== index) return item;
        const requestedQty = (Number(item.quantity) || 0) + qty;
        const stockLimit = Number(newItem.stock ?? item.stock);
        const clampedQty = Number.isFinite(stockLimit) && stockLimit > 0
          ? Math.min(requestedQty, stockLimit)
          : requestedQty;
        return {
          ...item,
          quantity: clampedQty,
          stock: newItem.stock ?? item.stock,
          pricingMode: newItem.pricingMode,
          sizePricings: newItem.sizePricings.length ? newItem.sizePricings : item.sizePricings,
        };
      });
    });

    setSelectedCartItemIds((prev) => (prev.includes(newItem.cartItemId) ? prev : [newItem.cartItemId, ...prev]));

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
    triggerCelebration('add', 'Great choice! Added to your bag! ✨');
    trackMonitoringEvent('add_to_cart', product.title);
    return { success: true };
  };

  const buildNormalizedBundleItem = (collection, options = {}) => {
    if (!collection) return { success: false, error: 'Collection details are unavailable.' };
    const colId = Number(collection.numericId || collection.id);
    if (!Number.isInteger(colId) || colId <= 0) {
      return { success: false, error: 'Invalid collection bundle.' };
    }
    const bundleStock = collection.bundle_stock !== undefined && collection.bundle_stock !== null
      ? Number(collection.bundle_stock)
      : 99;
    if (Number.isFinite(bundleStock) && bundleStock <= 0) {
      return { success: false, error: `"${collection.name || collection.name_en || 'Collection'}" is currently out of stock.` };
    }
    const sizeId = String(options.sizeId || 'A4').toUpperCase();
    const isFramed = Boolean(options.isFramed);
    const bundleUnitPrice = Number(options.unitPrice || collection.bundle_price || 0);
    if (!Number.isFinite(bundleUnitPrice) || bundleUnitPrice <= 0) {
      return { success: false, error: 'Bundle price is unavailable.' };
    }
    const rawQty = Math.max(1, Math.floor(Number(options.quantity) || 1));
    const qty = Number.isFinite(bundleStock) && bundleStock > 0 ? Math.min(rawQty, bundleStock) : rawQty;
    const includedProducts = Array.isArray(options.includedProducts)
      ? options.includedProducts
      : (Array.isArray(collection.items) ? collection.items : []);
    const bundleProducts = includedProducts.map((p) => ({
      poster_id: p.id || p.poster_id,
      title: p.title,
      bengali_title: p.bengaliTitle || p.bengali_title || '',
      image_url: p.image || p.image_url || '',
    }));
    const newItem = {
      cartItemId: `bundle-${colId}-${sizeId}-${isFramed ? 'framed' : 'unframed'}`,
      isBundle: true,
      bundleCollectionId: colId,
      collectionId: colId,
      collectionName: collection.name || collection.name_en || 'Collection Bundle',
      collectionSlug: collection.slug || String(colId),
      id: `bundle-${colId}`,
      title: `${collection.name || collection.name_en} (Bundle)`,
      bengaliTitle: collection.bengaliName || collection.name_bn || '',
      image: collection.heroImage || collection.thumbnail_url || bundleProducts[0]?.image_url || '',
      previewImages: Array.isArray(collection.preview_images) && collection.preview_images.length > 0
        ? collection.preview_images
        : bundleProducts.map((p) => p.image_url).filter(Boolean).slice(0, 4),
      bundleProducts,
      bundleItemCount: bundleProducts.length,
      materials: Array.isArray(collection.bundle_materials) ? collection.bundle_materials : [],
      stock: bundleStock,
      selectedSize: {
        id: sizeId,
        name: sizeId,
        dimensions: options.dimensions || '',
      },
      selectedFrame: isFramed
        ? { id: 'Standard Frame', name: 'Standard Frame', price: 0 }
        : { id: 'unframed', name: 'Unframed Print', price: 0 },
      selectedMat: { id: 'none', name: 'Full Bleed', price: 0 },
      isFramed,
      pricingMode: 'BUNDLE',
      lockedUnitPrice: bundleUnitPrice,
      unitPrice: bundleUnitPrice,
      regularUnitPrice: Number(collection.original_total_price || bundleUnitPrice),
      appliedTierLabel: `Bundle (${bundleProducts.length} posters)`,
      lineTotal: Number((bundleUnitPrice * qty).toFixed(2)),
      quantity: qty,
    };
    return { success: true, item: newItem, sizeId, qty, bundleUnitPrice };
  };

  const addBundleToCart = (collection, options = {}) => {
    if (!cartReady) return { success: false, error: 'Cart is not ready.' };
    const built = buildNormalizedBundleItem(collection, options);
    if (!built.success) return built;
    const { item: newItem, sizeId, qty, bundleUnitPrice } = built;

    setItems((previousItems) => {
      const safeItems = Array.isArray(previousItems) ? previousItems : [];
      const key = getVariantKey(newItem);
      const index = safeItems.findIndex((item) => getVariantKey(item) === key);
      if (index < 0) return [newItem, ...safeItems];
      return safeItems.map((item, itemIndex) => {
        if (itemIndex !== index) return item;
        const requestedQty = (Number(item.quantity) || 0) + qty;
        const stockLimit = Number(newItem.stock);
        const clampedQty = Number.isFinite(stockLimit) && stockLimit > 0
          ? Math.min(requestedQty, stockLimit)
          : requestedQty;
        return { ...item, quantity: clampedQty };
      });
    });

    setSelectedCartItemIds((prev) => (prev.includes(newItem.cartItemId) ? prev : [newItem.cartItemId, ...prev]));

    if (options.openDrawer === true) {
      setIsCartOpen(true);
    } else if (options.showToast !== false) {
      showCartToast({
        title: newItem.title,
        size: sizeId,
        quantity: qty,
        image: newItem.image,
        unitPrice: bundleUnitPrice,
      });
    }
    triggerCelebration('add', 'Bundle added to your bag! 🎉');
    return { success: true };
  };

  const applyItemSizeUpdate = (safeItems, cartItemId, newSizeId) => {
    const currentIdx = safeItems.findIndex((item) => item.cartItemId === cartItemId);
    if (currentIdx < 0) return { success: false, error: 'Cart item not found.', nextItems: safeItems };
    const targetItem = safeItems[currentIdx];
    const availableSizes = getAvailableSizeOptions(targetItem);
    const validSize = availableSizes.find((s) => s.id === newSizeId);
    if (!validSize) {
      return { success: false, error: `Size ${newSizeId} is not available for "${targetItem.title}".`, nextItems: safeItems };
    }
    if (targetItem.selectedSize?.id === validSize.id) {
      return { success: true, nextItems: safeItems, nextCartItemId: cartItemId };
    }
    const updatedSize = {
      id: validSize.id,
      name: validSize.name || validSize.id,
      dimensions: validSize.dimensions || '',
      basePrice: validSize.basePrice,
      isPopular: Boolean(validSize.isPopular),
    };
    const minQty = getMinOrderQuantity(targetItem, updatedSize.id);
    const nextQty = Math.max(minQty, Math.floor(Number(targetItem.quantity) || 1));
    const newCartItemId = makeCartItemId(
      targetItem.id,
      updatedSize.id,
      Boolean(targetItem.isFramed),
      targetItem.selectedFrame,
      targetItem.selectedMat,
      targetItem.customOptionId,
      targetItem.collectionId
    );
    const updatedPricing = evaluatePosterPricing(targetItem, updatedSize.id, nextQty);
    const updatedItem = {
      ...targetItem,
      cartItemId: newCartItemId,
      selectedSize: updatedSize,
      lockedUnitPrice: null,
      price: Number(updatedPricing.regularUnitPrice || targetItem.price) || 0,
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
      const mergedTarget = safeItems[mergeIdx];
      const mergedQty = (Number(mergedTarget.quantity) || 0) + nextQty;
      const stockLimit = Number(updatedItem.stock);
      const finalQty = Number.isFinite(stockLimit) && stockLimit > 0
        ? Math.min(mergedQty, stockLimit)
        : mergedQty;
      const nextItems = safeItems
        .filter((_, idx) => idx !== currentIdx)
        .map((item) => (
          getVariantKey(item) === updatedKey
            ? { ...item, ...updatedItem, cartItemId: mergedTarget.cartItemId, quantity: finalQty }
            : item
        ));
      return { success: true, nextItems, nextCartItemId: mergedTarget.cartItemId };
    }

    const nextItems = safeItems.map((item, idx) => (idx === currentIdx ? updatedItem : item));
    return { success: true, nextItems, nextCartItemId: newCartItemId };
  };

  const updateSize = (cartItemId, newSizeId) => {
    if (!cartReady) return { success: false, error: 'Cart is not ready.' };
    const currentItems = Array.isArray(items) ? items : [];
    const result = applyItemSizeUpdate(currentItems, cartItemId, newSizeId);
    if (!result.success) return { success: false, error: result.error };
    setItems(result.nextItems);
    if (result.nextCartItemId && result.nextCartItemId !== cartItemId) {
      setSelectedCartItemIds((prev) => {
        if (!prev.includes(cartItemId)) return prev;
        const mapped = prev.map((id) => (id === cartItemId ? result.nextCartItemId : id));
        return [...new Set(mapped)];
      });
    }
    return { success: true };
  };

  const updateItemFrame = (cartItemId, { isFramed, frameName = 'Standard Frame', framePrice = 0, unitPriceOverride = null, imageOverride = null }) => {
    if (!cartReady) return { success: false, error: 'Cart is not ready.' };
    setItems((previousItems) => {
      const safeItems = Array.isArray(previousItems) ? previousItems : [];
      return safeItems.map((item) => {
        if (item.cartItemId !== cartItemId) return item;
        const nextIsFramed = Boolean(isFramed);
        const nextFrame = nextIsFramed
          ? { id: frameName, name: frameName, price: Number(framePrice || 0) }
          : { id: 'unframed', name: 'Unframed Print', price: 0 };
        const nextImage = nextIsFramed && (imageOverride || item.framedImage)
          ? (imageOverride || item.framedImage)
          : (item.baseImage || item.image);
        return {
          ...item,
          baseImage: item.baseImage || item.image,
          isFramed: nextIsFramed,
          selectedFrame: nextFrame,
          framePrice: nextIsFramed ? Number(framePrice || 0) : 0,
          lockedUnitPrice: unitPriceOverride !== null && Number(unitPriceOverride) > 0 ? Number(unitPriceOverride) : null,
          unitPrice: unitPriceOverride !== null && Number(unitPriceOverride) > 0 ? Number(unitPriceOverride) : item.unitPrice,
          image: nextImage,
        };
      });
    });
    return { success: true };
  };

  const removeFromCart = (cartItemId) => {
    if (!cartReady) return;
    setItems((previous) => (Array.isArray(previous)
      ? previous.filter((item) => item.cartItemId !== cartItemId)
      : []));
    setSelectedCartItemIds((prev) => prev.filter((id) => id !== cartItemId));
  };

  const updateQuantity = (cartItemId, newQuantity) => {
    if (!cartReady) return;
    if (newQuantity <= 0) {
      removeFromCart(cartItemId);
      return;
    }
    setItems((previous) => (
      Array.isArray(previous)
        ? previous.map((item) => {
          if (item.cartItemId !== cartItemId) return item;
          const stockLimit = Number(item.stock);
          const safeQty = Number.isFinite(stockLimit) && stockLimit > 0
            ? Math.min(Math.floor(Number(newQuantity) || 1), stockLimit)
            : Math.min(500, Math.floor(Number(newQuantity) || 1));
          return { ...item, quantity: Math.max(1, safeQty) };
        })
        : []
    ));
  };

  const clearCart = () => {
    if (!cartReady) return;
    setItems([]);
    setSelectedCartItemIds([]);
  };

  // --- Selective Cart Item Selection helpers ---
  const isItemSelected = useCallback((cartItemId) => selectedIdSet.has(cartItemId), [selectedIdSet]);

  const toggleSelectItem = useCallback((cartItemId) => {
    if (!cartReady) return;
    setSelectedCartItemIds((prev) => (
      prev.includes(cartItemId) ? prev.filter((id) => id !== cartItemId) : [...prev, cartItemId]
    ));
  }, [cartReady]);

  const selectAllItems = useCallback(() => {
    if (!cartReady) return;
    setSelectedCartItemIds((Array.isArray(items) ? items : []).map((it) => it.cartItemId));
  }, [cartReady, items]);

  const deselectAllItems = useCallback(() => {
    if (!cartReady) return;
    setSelectedCartItemIds([]);
  }, [cartReady]);

  // --- Buy Now & Checkout Session helpers (isolated from main cart!) ---
  const commitBuyNowSession = (item, label = '') => {
    const nextSession = { mode: 'buy_now', items: [item] };
    // Write synchronously so an immediate navigate('/login?redirect=/checkout') never loses it
    const storageKey = getCheckoutSessionStorageKey(identity);
    writeStoredJson(getSessionStorage(), storageKey, nextSession);
    setCheckoutSession(nextSession);
    trackMonitoringEvent('buy_now_click', label || item.title);
    return { success: true, item };
  };

  const startBuyNow = (product, options = {}) => {
    if (!cartReady) return { success: false, error: 'Storefront is still loading. Please try again.' };
    const built = buildNormalizedCartItem(product, options, { extraCartQty: 0 });
    if (!built.success) return built;
    return commitBuyNowSession(built.item, product.title);
  };

  const buildNormalizedMerchandiseItem = (product, options = {}) => {
    if (!product) return { success: false, error: 'Merchandise details are unavailable.' };
    const variant = options.variant || null;
    if (product.hasVariants && !variant) {
      return { success: false, error: 'Please select a variation before adding to bag.' };
    }
    const availableStock = variant ? Number(variant.stock_quantity ?? 0) : Number(product.effectiveStock ?? product.stockQuantity ?? 0);
    if (availableStock <= 0) {
      return { success: false, error: `"${product.title}" is currently out of stock.` };
    }
    const qty = Math.min(availableStock, Math.max(1, Math.floor(Number(options.quantity) || 1)));
    const unitPrice = Number(variant ? (variant.effective_price ?? variant.price ?? product.sellingPrice) : product.sellingPrice) || 0;
    const origPrice = Number(variant ? (variant.effective_original_price ?? variant.original_price ?? product.originalPrice ?? unitPrice) : (product.originalPrice ?? unitPrice)) || unitPrice;
    const variantLabel = variant ? (variant.label || Object.entries(variant.options || {}).map(([k, v]) => `${k}: ${v}`).join(' / ')) : '';
    const cartItemId = `merch-${product.id}-${variant ? variant.id : 'base'}`;
    const imgUrl = (variant && variant.image_url) || product.image || '';
    const newItem = {
      cartItemId,
      productType: 'MERCHANDISE',
      merchandiseProductId: Number(product.id),
      merchandiseVariantId: variant ? Number(variant.id) : null,
      variantOptions: variant?.options || {},
      variantLabel,
      sku: variant?.sku || product.sku || '',
      id: `merch-${product.id}`,
      slug: product.slug || String(product.id),
      title: product.title,
      bengaliTitle: '',
      image: imgUrl,
      stock: availableStock,
      sellingPrice: unitPrice,
      originalPrice: origPrice > unitPrice ? origPrice : unitPrice,
      price: unitPrice,
      unitPrice,
      regularUnitPrice: origPrice > unitPrice ? origPrice : unitPrice,
      pricingMode: 'MERCHANDISE',
      selectedSize: { id: variantLabel || 'Standard', name: variantLabel || 'Standard', dimensions: '' },
      selectedFrame: { id: 'unframed', name: 'N/A', price: 0 },
      selectedMat: { id: 'none', name: 'N/A', price: 0 },
      isFramed: false,
      appliedTierLabel: variantLabel || 'Fixed Price',
      lineTotal: Number((unitPrice * qty).toFixed(2)),
      quantity: qty,
    };
    return { success: true, item: newItem, qty, unitPrice };
  };

  const addMerchandiseToCart = (product, options = {}) => {
    if (!cartReady) return { success: false, error: 'Cart is not ready.' };
    const built = buildNormalizedMerchandiseItem(product, options);
    if (!built.success) return built;
    const { item: newItem, qty, unitPrice } = built;

    setItems((previousItems) => {
      const safeItems = Array.isArray(previousItems) ? previousItems : [];
      const key = getVariantKey(newItem);
      const index = safeItems.findIndex((it) => getVariantKey(it) === key);
      if (index < 0) return [newItem, ...safeItems];
      return safeItems.map((it, idx) => {
        if (idx !== index) return it;
        const clampedQty = Math.min(Number(newItem.stock) || 999, (Number(it.quantity) || 0) + qty);
        return { ...it, quantity: clampedQty, stock: newItem.stock, unitPrice, price: unitPrice };
      });
    });

    setSelectedCartItemIds((prev) => (prev.includes(newItem.cartItemId) ? prev : [newItem.cartItemId, ...prev]));
    if (options.openDrawer === true) {
      setIsCartOpen(true);
    } else if (options.showToast !== false) {
      showCartToast({
        title: newItem.title,
        size: newItem.variantLabel || 'Merchandise',
        quantity: qty,
        image: newItem.image,
        unitPrice,
      });
    }
    triggerCelebration('add', 'Added merchandise to your bag! ✨');
    return { success: true };
  };

  const startMerchandiseBuyNow = (product, options = {}) => {
    if (!cartReady) return { success: false, error: 'Storefront is still loading. Please try again.' };
    const built = buildNormalizedMerchandiseItem(product, options);
    if (!built.success) return built;
    return commitBuyNowSession(built.item, built.item.title);
  };

  const startBundleBuyNow = (collection, options = {}) => {
    if (!cartReady) return { success: false, error: 'Storefront is still loading. Please try again.' };
    const built = buildNormalizedBundleItem(collection, options);
    if (!built.success) return built;
    return commitBuyNowSession(built.item, built.item.title);
  };

  const startSelectedCheckout = useCallback(() => {
    if (!cartReady) return { success: false, error: 'Cart is not ready.' };
    const nextSession = { mode: 'cart', items: [] };
    removeStoredValue(getSessionStorage(), getCheckoutSessionStorageKey(identity));
    setCheckoutSession(nextSession);
    return { success: true };
  }, [cartReady, identity]);

  const clearBuyNowSession = useCallback(() => {
    removeStoredValue(getSessionStorage(), getCheckoutSessionStorageKey(identity));
    setCheckoutSession({ mode: 'cart', items: [] });
  }, [identity]);

  const updateBuyNowQuantity = (cartItemId, newQuantity) => {
    if (!cartReady) return;
    if (newQuantity <= 0) {
      clearBuyNowSession();
      return;
    }
    setCheckoutSession((prev) => {
      if (prev?.mode !== 'buy_now') return prev;
      return {
        ...prev,
        items: prev.items.map((it) => {
          if (it.cartItemId !== cartItemId) return it;
          const stockLimit = Number(it.stock);
          const safeQty = Number.isFinite(stockLimit) && stockLimit > 0
            ? Math.min(Math.floor(Number(newQuantity) || 1), stockLimit)
            : Math.min(500, Math.floor(Number(newQuantity) || 1));
          return { ...it, quantity: Math.max(1, safeQty) };
        }),
      };
    });
  };

  const updateBuyNowSize = (cartItemId, newSizeId) => {
    if (!cartReady || checkoutSession?.mode !== 'buy_now') return { success: false, error: 'No active Buy Now session.' };
    const result = applyItemSizeUpdate(checkoutSession.items, cartItemId, newSizeId);
    if (!result.success) return { success: false, error: result.error };
    setCheckoutSession({ mode: 'buy_now', items: result.nextItems });
    return { success: true };
  };

  const updateBuyNowFrame = (cartItemId, { isFramed, frameName = 'Standard Frame', framePrice = 0, unitPriceOverride = null, imageOverride = null }) => {
    if (!cartReady) return { success: false, error: 'Cart is not ready.' };
    setCheckoutSession((prev) => {
      if (prev?.mode !== 'buy_now') return prev;
      return {
        ...prev,
        items: prev.items.map((item) => {
          if (item.cartItemId !== cartItemId) return item;
          const nextIsFramed = Boolean(isFramed);
          const nextFrame = nextIsFramed
            ? { id: frameName, name: frameName, price: Number(framePrice || 0) }
            : { id: 'unframed', name: 'Unframed Print', price: 0 };
          const nextImage = nextIsFramed && (imageOverride || item.framedImage)
            ? (imageOverride || item.framedImage)
            : (item.baseImage || item.image);
          return {
            ...item,
            baseImage: item.baseImage || item.image,
            isFramed: nextIsFramed,
            selectedFrame: nextFrame,
            framePrice: nextIsFramed ? Number(framePrice || 0) : 0,
            lockedUnitPrice: unitPriceOverride !== null && Number(unitPriceOverride) > 0 ? Number(unitPriceOverride) : null,
            unitPrice: unitPriceOverride !== null && Number(unitPriceOverride) > 0 ? Number(unitPriceOverride) : item.unitPrice,
            image: nextImage,
          };
        }),
      };
    });
    return { success: true };
  };

  const removeBuyNowItem = () => {
    clearBuyNowSession();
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
    const remainingIdSet = new Set(remaining.map((it) => it.cartItemId));
    setSelectedCartItemIds((prev) => prev.filter((id) => remainingIdSet.has(id)));
    setItems(remaining);
  };

  const [couponQuote, setCouponQuote] = useState(null);
  const [couponApplying, setCouponApplying] = useState(false);

  const buildPreviewItemsPayload = (list = []) => (
    (list || []).map((item) => {
      if (item.productType === 'MERCHANDISE' || item.merchandiseProductId) {
        return {
          product_type: 'MERCHANDISE',
          merchandise_product_id: Number(item.merchandiseProductId || item.id),
          merchandise_variant_id: item.merchandiseVariantId ? Number(item.merchandiseVariantId) : null,
          quantity: Number(item.quantity) || 1,
        };
      }
      if (item.isBundle && item.bundleCollectionId) {
        return {
          product_type: 'COLLECTION',
          bundle_collection_id: Number(item.bundleCollectionId),
          size: item.size?.id || item.size || 'A4',
          is_framed: Boolean(item.isFramed),
          frame_type: item.frame?.id || 'None',
          quantity: Number(item.quantity) || 1,
        };
      }
      return {
        product_type: 'POSTER',
        poster_id: Number(item.id),
        size: item.size?.id || item.size || 'A4',
        is_framed: Boolean(item.isFramed),
        frame_type: item.frame?.id || 'None',
        custom_option_id: item.customOptionId || null,
        collection_id: item.collectionId || null,
        quantity: Number(item.quantity) || 1,
      };
    })
  );

  const applyCoupon = async (code = '') => {
    if (!cartReady) return false;
    const clean = normalizeCoupon(code);
    if (!clean) {
      setCouponError('Enter a valid coupon code (3–32 letters/numbers).');
      setCouponSuccess('');
      return false;
    }

    const activeItems = selectedItems.length > 0 ? selectedItems : dynamicItems;
    // Guests cannot call authenticated previewCheckout yet — NEVER fake 10% off!
    if (!isAuthenticated || activeItems.length === 0) {
      setCoupon(clean);
      setCouponQuote(null);
      setCouponError('');
      setCouponSuccess(
        activeItems.length === 0
          ? `Coupon ${clean} saved — add items and proceed to checkout to apply.`
          : `Coupon ${clean} saved — sign in at checkout to verify your discount.`
      );
      return true;
    }

    setCouponApplying(true);
    setCouponError('');
    try {
      const preview = await ordersApi.previewCheckout({
        items: buildPreviewItemsPayload(activeItems),
        coupon_code: clean,
      });
      setCoupon(clean);
      setCouponQuote(preview);
      const disc = Number(preview?.discount || 0);
      const isFreeShip = Boolean(preview?.is_free_shipping);
      const msg = isFreeShip
        ? `Coupon ${clean} applied! Free shipping unlocked! 🎉`
        : disc > 0
          ? `Coupon ${clean} applied! You saved ₹${disc.toFixed(0)}! 🎉`
          : `Coupon ${clean} applied!`;
      setCouponSuccess(msg);
      triggerCelebration('coupon', msg);
      return true;
    } catch (err) {
      setCouponQuote(null);
      setCouponError(getApiErrorMessage(err, 'This coupon cannot be applied to your cart.'));
      setCouponSuccess('');
      return false;
    } finally {
      setCouponApplying(false);
    }
  };

  const removeCoupon = () => {
    if (!cartReady) return;
    setCoupon('');
    setCouponQuote(null);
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
    setCouponQuote(null);
    setCouponError('');
    setCouponSuccess('');
    memoryCoupons.current.set(identity, '');
    writeStoredValue(storage, key, '');
  };

  // Re-validate coupon against Django whenever selected items or quantities change (NEVER hardcode 10%!)
  const selectedFingerprint = selectedItems
    .map((it) => `${it.cartItemId}:${it.quantity}:${it.size?.id || it.size || ''}:${it.isFramed ? 1 : 0}`)
    .join('|');
  useEffect(() => {
    if (!cartReady || !coupon || !isAuthenticated || selectedItems.length === 0) {
      if (!coupon || selectedItems.length === 0) setCouponQuote(null);
      return undefined;
    }
    let active = true;
    ordersApi.previewCheckout({
      items: buildPreviewItemsPayload(selectedItems),
      coupon_code: coupon,
    })
      .then((res) => {
        if (!active) return;
        setCouponQuote(res);
        setCouponError('');
      })
      .catch((err) => {
        if (!active) return;
        setCouponQuote(null);
        setCouponError(getApiErrorMessage(err, `Coupon ${coupon} is no longer eligible.`));
      });
    return () => { active = false; };
  }, [cartReady, coupon, isAuthenticated, selectedFingerprint]); // eslint-disable-line react-hooks/exhaustive-deps

  // Compute genuine MRP totals from backend product metadata (NEVER invent MRP)
  const computeMrpTotals = (list = []) => {
    let totalMrp = 0;
    let sellSubtotal = 0;
    (list || []).forEach((it) => {
      const qty = Number(it.quantity) || 1;
      const unitSell = Number(it.unitPrice ?? it.price) || 0;
      const lineSell = Number(it.lineSubtotal ?? unitSell * qty) || 0;
      const rawMrp = Number(
        it.productType === 'MERCHANDISE' ? it.originalPrice : (it.isFramed ? 0 : it.mrp)
      ) || 0;
      const regUnit = Number(it.regularUnitPrice) || unitSell;
      const unitMrp = rawMrp > unitSell && rawMrp >= regUnit
        ? rawMrp
        : (regUnit > unitSell ? regUnit : unitSell);
      totalMrp += unitMrp * qty;
      sellSubtotal += lineSell;
    });
    totalMrp = Number(totalMrp.toFixed(2));
    sellSubtotal = Number(sellSubtotal.toFixed(2));
    const productDiscount = Number(Math.max(0, totalMrp - sellSubtotal).toFixed(2));
    return { totalMrp, productDiscount };
  };

  // Authoritative server coupon discount — NEVER hardcoded to 10%!
  const serverCouponValid = Boolean(coupon && couponQuote && String(couponQuote.coupon_code || '').toUpperCase() === coupon);
  const couponDiscountPercent = 0;
  const { itemsCount, subtotal, bulkSavings, shipping: baseShipping } = computeCartTotals(
    dynamicItems,
    { couponDiscountPercent: 0, freeShippingThreshold, freeShippingEnabled, shippingIsActive, shippingCharge }
  );
  const {
    itemsCount: selectedItemsCount,
    subtotal: selectedSubtotalRaw,
    bulkSavings: selectedBulkSavingsRaw,
    shipping: selectedShippingRaw,
  } = computeCartTotals(
    selectedItems,
    { couponDiscountPercent: 0, freeShippingThreshold, freeShippingEnabled, shippingIsActive, shippingCharge }
  );

  const clientSelectedMrp = computeMrpTotals(selectedItems);
  const selectedMrpTotal = serverCouponValid ? Number(couponQuote.total_mrp ?? clientSelectedMrp.totalMrp) : clientSelectedMrp.totalMrp;
  const selectedSubtotal = serverCouponValid ? Number(couponQuote.subtotal ?? selectedSubtotalRaw) : selectedSubtotalRaw;
  const selectedProductDiscount = serverCouponValid
    ? Number(couponQuote.product_discount ?? Math.max(0, selectedMrpTotal - selectedSubtotal))
    : clientSelectedMrp.productDiscount;
  const selectedBulkSavings = serverCouponValid ? Number(couponQuote.bulk_savings ?? selectedBulkSavingsRaw) : selectedBulkSavingsRaw;
  const selectedDiscount = serverCouponValid ? Number(couponQuote.discount || 0) : 0;
  const selectedShipping = serverCouponValid ? Number(couponQuote.shipping_charge ?? selectedShippingRaw) : selectedShippingRaw;
  const selectedTotal = serverCouponValid
    ? Number(couponQuote.total_amount ?? Math.max(0, selectedSubtotal - selectedDiscount) + (selectedShipping ?? 0))
    : Number((selectedSubtotal + (selectedShipping ?? 0)).toFixed(2));
  const selectedTotalSavings = Number((selectedProductDiscount + selectedDiscount).toFixed(2));
  const discount = selectedDiscount;
  const shipping = baseShipping;
  const total = Number((Math.max(0, subtotal - selectedDiscount) + (baseShipping ?? 0)).toFixed(2));
  const allCartItemsSelected = dynamicItems.length > 0 && selectedItems.length === dynamicItems.length;
  const someCartItemsSelected = selectedItems.length > 0 && selectedItems.length < dynamicItems.length;

  // Trigger celebration ONLY when crossing into a strictly better bulk discount tier (never on initial hydration/refresh)
  useEffect(() => {
    if (!cartReady) return;
    if (!hydratedTiersRef.current) {
      const initial = {};
      Object.values(sizeGroups || {}).forEach((g) => {
        initial[g.size] = Number(g.unitPrice) || 0;
      });
      prevUnlockedTiersRef.current = initial;
      hydratedTiersRef.current = true;
      return;
    }
    const prev = prevUnlockedTiersRef.current || {};
    const next = {};
    let unlockedMsg = '';
    Object.values(sizeGroups || {}).forEach((g) => {
      const currPrice = Number(g.unitPrice) || 0;
      const regPrice = Number(g.regularUnitPrice) || 0;
      next[g.size] = currPrice;
      const prevPrice = prev[g.size];
      if (currPrice < regPrice && ((prevPrice === undefined) || currPrice < prevPrice)) {
        unlockedMsg = `${g.size} bulk discount unlocked! ${g.appliedTierLabel} 🎉`;
      }
    });
    prevUnlockedTiersRef.current = next;
    if (unlockedMsg) {
      triggerCelebration('bulk', unlockedMsg);
    }
  }, [cartReady, sizeGroups, triggerCelebration]);

  return (
    <CartContext.Provider
      value={{
        items: dynamicItems,
        sizeGroups,
        selectedCartItemIds: Array.from(selectedIdSet),
        selectedItems,
        selectedSizeGroups,
        selectedItemsCount,
        selectedSubtotal,
        selectedBulkSavings,
        selectedDiscount,
        selectedShipping,
        selectedTotal,
        allCartItemsSelected,
        someCartItemsSelected,
        isItemSelected,
        toggleSelectItem,
        selectAllItems,
        deselectAllItems,
        checkoutSession: cartReady ? checkoutSession : { mode: 'cart', items: [] },
        buyNowItems,
        buyNowSizeGroups,
        startBuyNow,
        startMerchandiseBuyNow,
        startBundleBuyNow,
        startSelectedCheckout,
        clearBuyNowSession,
        updateBuyNowQuantity,
        updateBuyNowSize,
        updateBuyNowFrame,
        removeBuyNowItem,
        globalPricingTable,
        pricingVersion,
        priceRevision,
        pricingSyncing,
        lastSyncedAt,
        pricingUpdatedNotice,
        dismissPricingNotice: () => setPricingUpdatedNotice(''),
        refreshPricing,
        cartToast,
        dismissToast,
        celebration,
        triggerCelebration,
        getStandardCartQtyForSize,
        isCartOpen: cartReady && isCartOpen,
        openCart,
        closeCart,
        toggleCart,
        addToCart,
        addMerchandiseToCart,
        addBundleToCart,
        removeFromCart,
        updateQuantity,
        updateSize,
        updateItemFrame,
        clearCart,
        removeOrderedItems,
        coupon: cartReady ? coupon : '',
        couponQuote: cartReady ? couponQuote : null,
        couponApplying: cartReady ? couponApplying : false,
        couponDiscountPercent: cartReady ? couponDiscountPercent : 0,
        couponError: cartReady ? couponError : '',
        couponSuccess: cartReady ? couponSuccess : '',
        selectedMrpTotal: cartReady ? selectedMrpTotal : 0,
        selectedProductDiscount: cartReady ? selectedProductDiscount : 0,
        selectedTotalSavings: cartReady ? selectedTotalSavings : 0,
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
