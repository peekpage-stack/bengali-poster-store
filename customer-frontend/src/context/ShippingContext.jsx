import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { siteContentApi } from '../services/api';

const ShippingContext = createContext(null);

const SHIPPING_CHANNEL_NAME = 'peekpage_shipping_config';
const SHIPPING_SYNC_KEY = 'peekpage_shipping_config_updated';
const FOCUS_REFRESH_COOLDOWN_MS = 10 * 1000;
const POLL_INTERVAL_MS = 60 * 1000; // Revalidate once per minute ONLY while tab is visible

const PLACEHOLDER_REGEX = /\{\{\s*(DELIVERY_CHARGE|FREE_SHIPPING_THRESHOLD|SHIPPING_INFORMATION)\s*\}\}/g;

export function formatShippingINR(amount, symbol = '₹') {
  if (amount === null || amount === undefined || !Number.isFinite(Number(amount))) return '';
  const num = Number(amount);
  if (num <= 0) return 'FREE';
  return Number.isInteger(num) ? `${symbol}${num}` : `${symbol}${num.toFixed(2)}`;
}

export function resolveShippingPlaceholders(text, shippingState) {
  if (!text || typeof text !== 'string' || !text.includes('{{')) return text;
  if (!shippingState?.ready) return text;

  const values = {
    DELIVERY_CHARGE: shippingState.deliveryChargeLabel,
    FREE_SHIPPING_THRESHOLD: shippingState.freeShippingThresholdLabel,
    SHIPPING_INFORMATION: shippingState.shippingInformation,
  };
  return text.replace(PLACEHOLDER_REGEX, (match, key) => (
    values[key] !== undefined ? values[key] : match
  ));
}

function normalizeShippingPayload(data) {
  if (!data || typeof data !== 'object') return null;
  const rawCharge = data.default_shipping_charge;
  const rawThreshold = data.free_shipping_threshold;
  const parsedCharge = rawCharge !== undefined && rawCharge !== null && rawCharge !== ''
    ? Number(rawCharge)
    : null;
  const parsedThreshold = rawThreshold !== undefined && rawThreshold !== null && rawThreshold !== ''
    ? Number(rawThreshold)
    : 0;
  if (parsedCharge === null || !Number.isFinite(parsedCharge) || parsedCharge < 0) {
    return null;
  }

  const symbol = data.currency_symbol || '₹';
  const freeShippingEnabled = data.free_shipping_enabled !== false;
  const shippingIsActive = data.shipping_is_active !== false;
  const effectiveCharge = shippingIsActive ? parsedCharge : 0;
  const threshold = Number.isFinite(parsedThreshold) && parsedThreshold > 0 ? parsedThreshold : 0;

  const deliveryChargeLabel = formatShippingINR(effectiveCharge, symbol);
  const freeShippingThresholdLabel = !shippingIsActive || effectiveCharge <= 0
    ? 'All orders'
    : (freeShippingEnabled && threshold > 0 ? formatShippingINR(threshold, symbol) : 'Disabled');

  const computedInfo = !shippingIsActive
    ? 'Shipping is currently FREE across India.'
    : effectiveCharge <= 0
      ? 'Free shipping across India on all orders.'
      : (freeShippingEnabled && threshold > 0
        ? `Flat ${deliveryChargeLabel} shipping across India (Free on orders of ${freeShippingThresholdLabel} or more).`
        : `Flat ${deliveryChargeLabel} shipping across India per order.`);

  return {
    shippingCharge: effectiveCharge,
    standardShippingCharge: parsedCharge,
    freeShippingThreshold: threshold,
    freeShippingEnabled,
    shippingIsActive,
    estimatedDeliveryDays: data.estimated_delivery_days || '3–5 business days',
    currencySymbol: symbol,
    updatedAt: data.shipping_config_updated_at || null,
    shippingVersion: String(data.shipping_version || ''),
    deliveryChargeLabel,
    freeShippingThresholdLabel,
    shippingInformation: data.shipping_information || computedInfo,
  };
}

export function ShippingProvider({ children }) {
  const [config, setConfig] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const lastFetchedRef = useRef(0);
  const inFlightRef = useRef(null);

  const fetchShipping = useCallback(async ({ force = false } = {}) => {
    if (!force && lastFetchedRef.current > 0 && Date.now() - lastFetchedRef.current < FOCUS_REFRESH_COOLDOWN_MS) {
      return config;
    }
    if (inFlightRef.current) return inFlightRef.current;

    const req = siteContentApi.getSettings()
      .then((data) => {
        const normalized = normalizeShippingPayload(data);
        if (!normalized) {
          throw new Error('Shipping configuration is currently unavailable.');
        }
        lastFetchedRef.current = Date.now();
        setConfig(normalized);
        setError('');
        return normalized;
      })
      .catch((err) => {
        setError(err?.message || 'Unable to load shipping configuration.');
        return null;
      })
      .finally(() => {
        setLoading(false);
        inFlightRef.current = null;
      });

    inFlightRef.current = req;
    return req;
  }, [config]);

  // Single initial fetch on app mount
  useEffect(() => {
    fetchShipping({ force: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Revalidate on window focus, tab visibility, sensible visible-only interval, and cross-tab broadcast
  useEffect(() => {
    const onFocus = () => {
      if (document.visibilityState === 'visible') {
        fetchShipping({ force: false });
      }
    };
    const onVisibility = () => {
      if (document.visibilityState === 'visible') {
        fetchShipping({ force: false });
      }
    };
    const onExternalUpdate = () => {
      fetchShipping({ force: true });
    };

    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('shipping:updated', onExternalUpdate);

    const intervalId = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        fetchShipping({ force: false });
      }
    }, POLL_INTERVAL_MS);

    let channel = null;
    if (typeof BroadcastChannel !== 'undefined') {
      try {
        channel = new BroadcastChannel(SHIPPING_CHANNEL_NAME);
        channel.onmessage = () => fetchShipping({ force: true });
      } catch {
        channel = null;
      }
    }

    const onStorage = (event) => {
      if (event.key === SHIPPING_SYNC_KEY) {
        fetchShipping({ force: true });
      }
    };
    window.addEventListener('storage', onStorage);

    return () => {
      window.removeEventListener('focus', onFocus);
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('shipping:updated', onExternalUpdate);
      window.removeEventListener('storage', onStorage);
      window.clearInterval(intervalId);
      try {
        channel?.close();
      } catch {
        // Ignore close errors.
      }
    };
  }, [fetchShipping]);

  const ready = config !== null;

  const getDisplayShipping = useCallback((subtotal, { isFreeShippingCoupon = false } = {}) => {
    if (!config) return null;
    if (!config.shippingIsActive || isFreeShippingCoupon || config.shippingCharge <= 0) {
      return 0;
    }
    if (
      config.freeShippingEnabled
      && config.freeShippingThreshold > 0
      && Number(subtotal || 0) >= config.freeShippingThreshold
    ) {
      return 0;
    }
    return config.shippingCharge;
  }, [config]);

  const value = useMemo(() => {
    const deliveryChargeLabel = config?.deliveryChargeLabel ?? '';
    const freeShippingThresholdLabel = config?.freeShippingThresholdLabel ?? '';
    const shippingInformation = config?.shippingInformation ?? '';
    const shippingSummary = !ready
      ? 'Standard India-wide shipping'
      : config.shippingCharge <= 0
        ? 'Free Shipping'
        : `Flat ${deliveryChargeLabel} Shipping`;

    const state = {
      ready,
      loading,
      error,
      shippingCharge: config?.shippingCharge ?? null,
      standardShippingCharge: config?.standardShippingCharge ?? null,
      freeShippingThreshold: config?.freeShippingThreshold ?? 0,
      freeShippingEnabled: config?.freeShippingEnabled ?? false,
      shippingIsActive: config?.shippingIsActive ?? true,
      estimatedDeliveryDays: config?.estimatedDeliveryDays ?? '3–5 business days',
      currencySymbol: config?.currencySymbol ?? '₹',
      updatedAt: config?.updatedAt ?? null,
      shippingVersion: config?.shippingVersion ?? '',
      deliveryChargeLabel,
      freeShippingThresholdLabel,
      shippingInformation,
      shippingSummary,
      getDisplayShipping,
      refreshShipping: () => fetchShipping({ force: true }),
    };

    return {
      ...state,
      replacePlaceholders: (text) => resolveShippingPlaceholders(text, state),
    };
  }, [config, loading, error, ready, getDisplayShipping, fetchShipping]);

  return (
    <ShippingContext.Provider value={value}>
      {children}
    </ShippingContext.Provider>
  );
}

export function useShipping() {
  const ctx = useContext(ShippingContext);
  if (!ctx) {
    throw new Error('useShipping must be used inside a ShippingProvider.');
  }
  return ctx;
}
