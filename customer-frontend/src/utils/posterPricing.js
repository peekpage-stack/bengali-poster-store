/**
 * Pure dynamic poster pricing helpers for instant UI previews.
 * Zero prices are hardcoded here — all amounts come strictly from backend
 * `globalPricingTable` (for STANDARD posters) and `product.sizePricings` (for SPECIAL posters).
 * Uses integer paise arithmetic to avoid floating-point rounding drift.
 * Final authoritative pricing is always computed on the backend.
 */

const toPaise = (value) => {
  const num = Number(value);
  if (!Number.isFinite(num)) return 0;
  return Math.round(num * 100);
};

const fromPaise = (paise) => Number((paise / 100).toFixed(2));

export function formatINRPrice(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return '₹0';
  const hasDecimals = Math.abs(num - Math.round(num)) > 0.001;
  return `₹${num.toLocaleString('en-IN', {
    minimumFractionDigits: hasDecimals ? 2 : 0,
    maximumFractionDigits: hasDecimals ? 2 : 0,
  })}`;
}

export function getAvailableSizeOptions(product) {
  const sizePricings = Array.isArray(product?.sizePricings)
    ? product.sizePricings.filter((sp) => sp.is_enabled !== false)
    : [];

  if (sizePricings.length === 0) {
    return [
      {
        id: 'A4',
        name: 'A4',
        dimensions: '21 × 29.7 cm (8.3 × 11.7 in)',
        isPopular: true,
        basePrice: Number(product?.price) || 0,
        bulkDiscountEnabled: false,
        tiers: [],
      },
    ];
  }

  return sizePricings.map((sp) => ({
    id: sp.size,
    name: sp.name || sp.size,
    dimensions: sp.dimensions || '',
    isPopular: Boolean(sp.is_popular),
    basePrice: Number(sp.base_price) || 0,
    bulkDiscountEnabled: Boolean(sp.bulk_discount_enabled && sp.effective_bulk_discount !== false),
    tiers: Array.isArray(sp.tiers) ? sp.tiers.filter((t) => t.is_active !== false) : [],
  }));
}

export function formatTierLabel(tier) {
  if (!tier) return 'Regular price';
  if (tier.label) return tier.label;
  const min = Number(tier.min_quantity);
  const max = tier.max_quantity === null || tier.max_quantity === undefined ? null : Number(tier.max_quantity);
  if (max === null) return `${min}+ posters`;
  if (min === max) return `${min} ${min === 1 ? 'poster' : 'posters'}`;
  return `${min}–${max} posters`;
}

function getGlobalEntry(globalPricingTable, sizeId) {
  if (!Array.isArray(globalPricingTable)) return null;
  return globalPricingTable.find((entry) => entry.size === sizeId) || null;
}

function matchTierForQuantity(tiers, groupQuantity, regularUnitPaise) {
  let unitPaise = regularUnitPaise;
  let appliedTier = null;
  let nextTier = null;

  if (!Array.isArray(tiers) || tiers.length === 0) {
    return { unitPaise, appliedTier, nextTier };
  }

  const sortedTiers = [...tiers]
    .filter((t) => t.is_active !== false)
    .sort((a, b) => Number(a.min_quantity) - Number(b.min_quantity));

  for (const tier of sortedTiers) {
    const min = Number(tier.min_quantity);
    const max = tier.max_quantity === null || tier.max_quantity === undefined ? null : Number(tier.max_quantity);
    if (groupQuantity >= min && (max === null || groupQuantity <= max)) {
      appliedTier = tier;
      unitPaise = toPaise(tier.tier_price ?? tier.price_per_poster);
      break;
    }
  }

  for (const tier of sortedTiers) {
    const min = Number(tier.min_quantity);
    const tierPaise = toPaise(tier.tier_price ?? tier.price_per_poster);
    if (min > groupQuantity && tierPaise < unitPaise) {
      nextTier = {
        min_quantity: min,
        max_quantity: tier.max_quantity ?? null,
        label: formatTierLabel(tier),
        tier_price: fromPaise(tierPaise).toFixed(2),
        quantity_needed: min - groupQuantity,
        savings_per_poster: fromPaise(unitPaise - tierPaise).toFixed(2),
      };
      break;
    }
  }

  return { unitPaise, appliedTier, nextTier };
}

export function isStandardGlobalProduct(productOrItem) {
  return (productOrItem?.pricingMode || productOrItem?.pricing_mode || 'STANDARD') !== 'SPECIAL';
}

export function isEligibleForGlobalPool(productOrItem, sizeOption) {
  return Boolean(
    isStandardGlobalProduct(productOrItem)
    && Array.isArray(productOrItem?.sizePricings)
    && productOrItem.sizePricings.length > 0
    && productOrItem?.bulkDiscountEnabled !== false
    && productOrItem?.allowBulkPurchase !== false
    && sizeOption?.bulkDiscountEnabled !== false
  );
}

export function evaluatePosterPricing(
  productOrItem,
  sizeId = 'A4',
  rawQuantity = 1,
  { globalPricingTable = null, extraCartQty = 0 } = {}
) {
  const quantity = Math.max(1, Math.floor(Number(rawQuantity) || 1));
  const extraQty = Math.max(0, Math.floor(Number(extraCartQty) || 0));
  const pricingMode = isStandardGlobalProduct(productOrItem) ? 'STANDARD' : 'SPECIAL';
  const options = getAvailableSizeOptions(productOrItem);
  const chosen = options.find((opt) => opt.id === sizeId) || options[0];
  const resolvedSize = chosen?.id || 'A4';

  // SPECIAL posters: strictly fixed admin-configured price, never discounted globally
  if (pricingMode === 'SPECIAL') {
    const fixedPaise = toPaise(chosen?.basePrice ?? productOrItem?.price ?? 0);
    const totalPaise = fixedPaise * quantity;
    return {
      size: resolvedSize,
      quantity,
      pricingMode: 'SPECIAL',
      globalGroupQuantity: null,
      regularUnitPrice: fromPaise(fixedPaise),
      unitPrice: fromPaise(fixedPaise),
      regularTotal: fromPaise(totalPaise),
      totalPrice: fromPaise(totalPaise),
      savings: 0,
      bulkDiscountApplied: false,
      appliedTierLabel: 'Special Fixed Price',
      appliedTierMinQty: null,
      appliedTierMaxQty: null,
      nextTier: null,
      tiers: [],
    };
  }

  // STANDARD posters: use global table tiers when available, falling back to serialized product tiers
  const globalEntry = getGlobalEntry(globalPricingTable, resolvedSize);
  const activeTiers = (globalEntry?.tiers?.length ? globalEntry.tiers : (chosen?.tiers || []))
    .filter((t) => t.is_active !== false);

  const regularUnitPaise = toPaise(
    globalEntry?.base_price ?? chosen?.basePrice ?? productOrItem?.price ?? 0
  );
  const eligible = isEligibleForGlobalPool(productOrItem, chosen);
  const groupQty = eligible ? quantity + extraQty : quantity;

  const { unitPaise, appliedTier, nextTier } = eligible && activeTiers.length > 0
    ? matchTierForQuantity(activeTiers, groupQty, regularUnitPaise)
    : { unitPaise: regularUnitPaise, appliedTier: null, nextTier: null };

  const regularTotalPaise = regularUnitPaise * quantity;
  const totalPaise = unitPaise * quantity;
  const savingsPaise = Math.max(0, regularTotalPaise - totalPaise);

  return {
    size: resolvedSize,
    quantity,
    pricingMode: 'STANDARD',
    globalGroupQuantity: eligible ? groupQty : null,
    regularUnitPrice: fromPaise(regularUnitPaise),
    unitPrice: fromPaise(unitPaise),
    regularTotal: fromPaise(regularTotalPaise),
    totalPrice: fromPaise(totalPaise),
    savings: fromPaise(savingsPaise),
    bulkDiscountApplied: Boolean(appliedTier && unitPaise < regularUnitPaise),
    appliedTierLabel: appliedTier ? formatTierLabel(appliedTier) : 'Regular price',
    appliedTierMinQty: appliedTier ? Number(appliedTier.min_quantity) : null,
    appliedTierMaxQty: appliedTier && appliedTier.max_quantity != null ? Number(appliedTier.max_quantity) : null,
    nextTier,
    tiers: eligible ? activeTiers : [],
  };
}

/**
 * Evaluates an entire cart using global mixed-design quantity pooling per size.
 * - STANDARD eligible posters of the same size are summed across ALL designs independently.
 * - A5, A4, and A3 pools are NEVER mixed together.
 * - SPECIAL posters keep fixed individual prices and NEVER contribute to global totals.
 */
export function evaluateCartPricing(items, globalPricingTable = null) {
  const safeItems = Array.isArray(items) ? items : [];
  const standardQtyBySize = {};

  safeItems.forEach((item) => {
    if (item?.isBundle) return;
    const sizeId = item?.selectedSize?.id || 'A4';
    const qty = Math.max(1, Math.floor(Number(item?.quantity) || 1));
    const options = getAvailableSizeOptions(item);
    const chosen = options.find((opt) => opt.id === sizeId) || options[0];
    if (isEligibleForGlobalPool(item, chosen)) {
      standardQtyBySize[sizeId] = (standardQtyBySize[sizeId] || 0) + qty;
    }
  });

  const pricedItems = safeItems.map((item) => {
    if (item?.isBundle) {
      const qty = Math.max(1, Math.floor(Number(item?.quantity) || 1));
      const bundleUnit = Number(item.lockedUnitPrice ?? item.unitPrice ?? item.price ?? 0);
      const regUnit = Number(item.regularUnitPrice ?? bundleUnit);
      return {
        ...item,
        pricingMode: 'BUNDLE',
        globalGroupQuantity: null,
        unitPrice: bundleUnit,
        regularUnitPrice: regUnit > bundleUnit ? regUnit : bundleUnit,
        lineTotal: Number((bundleUnit * qty).toFixed(2)),
        bulkSavings: regUnit > bundleUnit ? Number(((regUnit - bundleUnit) * qty).toFixed(2)) : 0,
        bulkDiscountApplied: false,
        appliedTierLabel: item.appliedTierLabel || `Bundle (${item.bundleProducts?.length || item.bundleItemCount || 0} posters)`,
        nextTier: null,
      };
    }
    const sizeId = item?.selectedSize?.id || 'A4';
    const qty = Math.max(1, Math.floor(Number(item?.quantity) || 1));
    const options = getAvailableSizeOptions(item);
    const chosen = options.find((opt) => opt.id === sizeId) || options[0];
    const eligible = isEligibleForGlobalPool(item, chosen);
    const extraCartQty = eligible ? Math.max(0, (standardQtyBySize[sizeId] || qty) - qty) : 0;

    const pricing = evaluatePosterPricing(item, sizeId, qty, {
      globalPricingTable,
      extraCartQty,
    });

    return {
      ...item,
      pricingMode: pricing.pricingMode,
      globalGroupQuantity: pricing.globalGroupQuantity,
      unitPrice: pricing.unitPrice,
      regularUnitPrice: pricing.regularUnitPrice,
      lineTotal: pricing.totalPrice,
      bulkSavings: pricing.savings,
      bulkDiscountApplied: pricing.bulkDiscountApplied,
      appliedTierLabel: pricing.appliedTierLabel,
      nextTier: pricing.nextTier,
    };
  });

  const sizeGroups = {};
  Object.entries(standardQtyBySize).forEach(([sizeId, totalQty]) => {
    const globalEntry = getGlobalEntry(globalPricingTable, sizeId);
    const sampleItem = safeItems.find((item) => (
      (item?.selectedSize?.id || 'A4') === sizeId
      && isEligibleForGlobalPool(item, getAvailableSizeOptions(item).find((o) => o.id === sizeId))
    ));
    const sampleOpt = sampleItem ? getAvailableSizeOptions(sampleItem).find((o) => o.id === sizeId) : null;
    const tiers = (globalEntry?.tiers?.length ? globalEntry.tiers : (sampleOpt?.tiers || []))
      .filter((t) => t.is_active !== false);
    const regularUnitPaise = toPaise(globalEntry?.base_price ?? sampleOpt?.basePrice ?? 0);
    const { unitPaise, appliedTier, nextTier } = matchTierForQuantity(tiers, totalQty, regularUnitPaise);
    sizeGroups[sizeId] = {
      size: sizeId,
      totalQuantity: totalQty,
      regularUnitPrice: fromPaise(regularUnitPaise),
      unitPrice: fromPaise(unitPaise),
      appliedTierLabel: appliedTier ? formatTierLabel(appliedTier) : 'Regular price',
      nextTier,
    };
  });

  return { items: pricedItems, sizeGroups };
}

export function getMinOrderQuantity(product, sizeId = 'A4') {
  if (product?.allowIndividualPurchase !== false) return 1;
  if (!isStandardGlobalProduct(product)) return 1;
  const options = getAvailableSizeOptions(product);
  const chosen = options.find((opt) => opt.id === sizeId) || options[0];
  const bulkTiers = (chosen?.tiers || []).filter((t) => Number(t.min_quantity) > 1);
  if (bulkTiers.length > 0) {
    return Math.min(...bulkTiers.map((t) => Number(t.min_quantity)));
  }
  return 2;
}
