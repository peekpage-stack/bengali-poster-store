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
        framePrice: 0,
        framedPrice: Number(product?.price) || 0,
        framePricingMode: product?.framePricingMode || 'ADDITIONAL',
        pricingProfileId: product?.pricingProfileId ?? null,
        pricingProfileName: product?.pricingProfileName || '',
        allowFramed: product?.allowFramed !== false,
        allowUnframed: product?.allowUnframed !== false,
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
    framePrice: Number(sp.frame_price) || 0,
    framedPrice: Number(sp.framed_price) || Number(sp.base_price) || 0,
    framePricingMode: sp.frame_pricing_mode || product?.framePricingMode || 'ADDITIONAL',
    pricingProfileId: sp.pricing_profile_id ?? product?.pricingProfileId ?? null,
    pricingProfileName: sp.pricing_profile_name || product?.pricingProfileName || '',
    allowFramed: sp.allow_framed !== false,
    allowUnframed: sp.allow_unframed !== false,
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
  { globalPricingTable = null, extraCartQty = 0, isFramed = false } = {}
) {
  const quantity = Math.max(1, Math.floor(Number(rawQuantity) || 1));
  const extraQty = Math.max(0, Math.floor(Number(extraCartQty) || 0));
  const pricingMode = isStandardGlobalProduct(productOrItem) ? 'STANDARD' : 'SPECIAL';
  const options = getAvailableSizeOptions(productOrItem);
  const chosen = options.find((opt) => opt.id === sizeId) || options[0];
  const resolvedSize = chosen?.id || 'A4';
  const frameMode = String(chosen?.framePricingMode || productOrItem?.framePricingMode || 'ADDITIONAL').toUpperCase();
  const framePaise = isFramed ? toPaise(chosen?.framePrice || 0) : 0;

  const applyFrame = (posterPaise) => {
    if (!isFramed) return posterPaise;
    return frameMode === 'TOTAL' ? framePaise : posterPaise + framePaise;
  };

  // SPECIAL posters: strictly fixed admin-configured price, never discounted globally
  if (pricingMode === 'SPECIAL') {
    const posterFixedPaise = toPaise(chosen?.basePrice ?? productOrItem?.price ?? 0);
    const unitPaise = applyFrame(posterFixedPaise);
    const totalPaise = unitPaise * quantity;
    return {
      size: resolvedSize,
      quantity,
      isFramed: Boolean(isFramed),
      framePrice: isFramed ? fromPaise(framePaise) : 0,
      framePricingMode: frameMode,
      pricingMode: 'SPECIAL',
      globalGroupQuantity: null,
      regularPosterUnitPrice: fromPaise(posterFixedPaise),
      posterUnitPrice: fromPaise(posterFixedPaise),
      regularUnitPrice: fromPaise(unitPaise),
      unitPrice: fromPaise(unitPaise),
      regularTotal: fromPaise(totalPaise),
      posterSubtotal: fromPaise((isFramed && frameMode === 'TOTAL' ? unitPaise : posterFixedPaise) * quantity),
      frameSubtotal: fromPaise((isFramed && frameMode === 'ADDITIONAL' ? framePaise : 0) * quantity),
      totalPrice: fromPaise(totalPaise),
      savings: 0,
      bulkDiscountApplied: false,
      appliedTierLabel: isFramed ? 'Framed Special Edition' : 'Special Fixed Price',
      appliedTierMinQty: null,
      appliedTierMaxQty: null,
      nextTier: null,
      tiers: [],
    };
  }

  // STANDARD posters: prefer the poster's own profile tiers (serialized from backend)
  // before falling back to the default globalPricingTable so custom pricing profiles stay isolated!
  const hasOwnProfileTiers = Array.isArray(chosen?.tiers) && chosen.tiers.length > 0;
  const globalEntry = getGlobalEntry(globalPricingTable, resolvedSize);
  const activeTiers = (hasOwnProfileTiers ? chosen.tiers : (globalEntry?.tiers || []))
    .filter((t) => t.is_active !== false);

  const regularPosterPaise = toPaise(
    hasOwnProfileTiers
      ? (chosen?.basePrice ?? globalEntry?.base_price ?? productOrItem?.price ?? 0)
      : (globalEntry?.base_price ?? chosen?.basePrice ?? productOrItem?.price ?? 0)
  );
  const eligible = isEligibleForGlobalPool(productOrItem, chosen);
  const groupQty = eligible ? quantity + extraQty : quantity;

  const { unitPaise: posterUnitPaise, appliedTier, nextTier } = eligible && activeTiers.length > 0
    ? matchTierForQuantity(activeTiers, groupQty, regularPosterPaise)
    : { unitPaise: regularPosterPaise, appliedTier: null, nextTier: null };

  const regularUnitPaise = applyFrame(regularPosterPaise);
  const unitPaise = applyFrame(posterUnitPaise);
  const regularTotalPaise = regularUnitPaise * quantity;
  const totalPaise = unitPaise * quantity;
  const savingsPaise = Math.max(0, regularTotalPaise - totalPaise);

  const isTotalFrameMode = isFramed && frameMode === 'TOTAL';

  return {
    size: resolvedSize,
    quantity,
    isFramed: Boolean(isFramed),
    framePrice: isFramed ? fromPaise(framePaise) : 0,
    framePricingMode: frameMode,
    pricingMode: 'STANDARD',
    globalGroupQuantity: eligible ? groupQty : null,
    regularPosterUnitPrice: fromPaise(regularPosterPaise),
    posterUnitPrice: fromPaise(posterUnitPaise),
    regularUnitPrice: fromPaise(regularUnitPaise),
    unitPrice: fromPaise(unitPaise),
    regularTotal: fromPaise(regularTotalPaise),
    posterSubtotal: fromPaise((isTotalFrameMode ? unitPaise : posterUnitPaise) * quantity),
    frameSubtotal: fromPaise((isFramed && frameMode === 'ADDITIONAL' ? framePaise : 0) * quantity),
    totalPrice: fromPaise(totalPaise),
    savings: fromPaise(savingsPaise),
    bulkDiscountApplied: Boolean(!isTotalFrameMode && appliedTier && unitPaise < regularUnitPaise),
    appliedTierLabel: isTotalFrameMode
      ? 'Framed package price'
      : (appliedTier ? formatTierLabel(appliedTier) : 'Regular price'),
    appliedTierMinQty: isTotalFrameMode ? null : (appliedTier ? Number(appliedTier.min_quantity) : null),
    appliedTierMaxQty: isTotalFrameMode ? null : (appliedTier && appliedTier.max_quantity != null ? Number(appliedTier.max_quantity) : null),
    nextTier: isTotalFrameMode ? null : nextTier,
    tiers: eligible ? activeTiers : [],
  };
}

/**
 * Evaluates an entire cart using profile-aware mixed-design quantity pooling per (profile, size).
 * - MERCHANDISE and BUNDLE items are NEVER added to poster pools or given poster tier discounts.
 * - STANDARD eligible posters sharing the same pricing profile & size are summed across designs.
 * - SPECIAL posters keep fixed individual prices and NEVER contribute to global totals.
 */
export function evaluateCartPricing(items, globalPricingTable = null) {
  const safeItems = Array.isArray(items) ? items : [];
  const standardQtyByPool = {};
  const poolSampleMeta = {};

  const getPoolKey = (item, sizeId, chosenOpt) => {
    const profId = chosenOpt?.pricingProfileId ?? item?.pricingProfileId ?? 'default';
    return `${profId}:${sizeId}`;
  };

  safeItems.forEach((item) => {
    if (item?.isBundle || item?.productType === 'MERCHANDISE') return;
    const sizeId = item?.selectedSize?.id || 'A4';
    const qty = Math.max(1, Math.floor(Number(item?.quantity) || 1));
    const options = getAvailableSizeOptions(item);
    const chosen = options.find((opt) => opt.id === sizeId) || options[0];
    if (isEligibleForGlobalPool(item, chosen)) {
      const pKey = getPoolKey(item, sizeId, chosen);
      standardQtyByPool[pKey] = (standardQtyByPool[pKey] || 0) + qty;
      if (!poolSampleMeta[pKey]) {
        poolSampleMeta[pKey] = { sizeId, chosen, item };
      }
    }
  });

  const pricedItems = safeItems.map((item) => {
    if (item?.productType === 'MERCHANDISE') {
      const qty = Math.max(1, Math.floor(Number(item?.quantity) || 1));
      const merchUnit = Number(item.unitPrice ?? item.sellingPrice ?? item.price ?? 0);
      const origUnit = Number(item.originalPrice ?? item.regularUnitPrice ?? merchUnit);
      const regUnit = origUnit > merchUnit ? origUnit : merchUnit;
      return {
        ...item,
        pricingMode: 'MERCHANDISE',
        globalGroupQuantity: null,
        unitPrice: merchUnit,
        regularUnitPrice: regUnit,
        lineTotal: Number((merchUnit * qty).toFixed(2)),
        bulkSavings: regUnit > merchUnit ? Number(((regUnit - merchUnit) * qty).toFixed(2)) : 0,
        bulkDiscountApplied: false,
        appliedTierLabel: item.variantLabel || 'Fixed Price',
        nextTier: null,
      };
    }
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
    const pKey = getPoolKey(item, sizeId, chosen);
    const extraCartQty = eligible ? Math.max(0, (standardQtyByPool[pKey] || qty) - qty) : 0;

    const pricing = evaluatePosterPricing(item, sizeId, qty, {
      globalPricingTable,
      extraCartQty,
      isFramed: Boolean(item?.isFramed),
    });

    return {
      ...item,
      pricingMode: pricing.pricingMode,
      globalGroupQuantity: pricing.globalGroupQuantity,
      unitPrice: pricing.unitPrice,
      posterUnitPrice: pricing.posterUnitPrice,
      regularUnitPrice: pricing.regularUnitPrice,
      framePrice: pricing.framePrice,
      lineTotal: pricing.totalPrice,
      bulkSavings: pricing.savings,
      bulkDiscountApplied: pricing.bulkDiscountApplied,
      appliedTierLabel: pricing.appliedTierLabel,
      nextTier: pricing.nextTier,
    };
  });

  const sizeGroups = {};
  Object.entries(standardQtyByPool).forEach(([pKey, totalQty]) => {
    const meta = poolSampleMeta[pKey];
    const sizeId = meta.sizeId;
    const sampleOpt = meta.chosen;
    const hasOwnTiers = Array.isArray(sampleOpt?.tiers) && sampleOpt.tiers.length > 0;
    const globalEntry = getGlobalEntry(globalPricingTable, sizeId);
    const tiers = (hasOwnTiers ? sampleOpt.tiers : (globalEntry?.tiers || []))
      .filter((t) => t.is_active !== false);
    const regularUnitPaise = toPaise(
      hasOwnTiers ? (sampleOpt?.basePrice ?? 0) : (globalEntry?.base_price ?? sampleOpt?.basePrice ?? 0)
    );
    const { unitPaise, appliedTier, nextTier } = matchTierForQuantity(tiers, totalQty, regularUnitPaise);
    const summaryKey = sizeGroups[sizeId] ? pKey : sizeId;
    sizeGroups[summaryKey] = {
      size: sizeId,
      pricingProfileName: sampleOpt?.pricingProfileName || '',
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

/**
 * Shared exact MRP discount calculation mirroring backend `utils.discount.calculate_mrp_discount`.
 * Uses integer paise arithmetic + ROUND_HALF_UP whole-number percentage rounding.
 *
 * Rules:
 * - MRP null/0/invalid -> hasDiscount: false
 * - sellingPrice == MRP -> hasDiscount: false
 * - sellingPrice == 0 -> 100% OFF only if allowFree is true
 * - sellingPrice > MRP -> isInvalidPricing: true, hasDiscount: false (never negative!)
 */
export function computeMrpDiscount(mrp, sellingPrice, { allowFree = true } = {}) {
  const mrpNum = Number(mrp);
  const sellNum = Number(sellingPrice);
  const validMrp = mrp !== null && mrp !== undefined && mrp !== '' && Number.isFinite(mrpNum) && mrpNum > 0;
  const validSell = sellingPrice !== null && sellingPrice !== undefined && sellingPrice !== '' && Number.isFinite(sellNum) && sellNum >= 0;

  if (!validMrp || !validSell) {
    return {
      mrp: validMrp ? mrpNum : null,
      sellingPrice: validSell ? sellNum : null,
      discountAmount: 0,
      discountPercentageExact: 0,
      discountPercentage: 0,
      hasDiscount: false,
      isInvalidPricing: false,
    };
  }

  if (sellNum === 0 && !allowFree) {
    return {
      mrp: mrpNum,
      sellingPrice: 0,
      discountAmount: 0,
      discountPercentageExact: 0,
      discountPercentage: 0,
      hasDiscount: false,
      isInvalidPricing: false,
    };
  }

  const mrpPaise = Math.round(mrpNum * 100);
  const sellPaise = Math.round(sellNum * 100);

  if (sellPaise > mrpPaise) {
    return {
      mrp: mrpPaise / 100,
      sellingPrice: sellPaise / 100,
      discountAmount: 0,
      discountPercentageExact: 0,
      discountPercentage: 0,
      hasDiscount: false,
      isInvalidPricing: true,
    };
  }

  if (sellPaise === mrpPaise) {
    return {
      mrp: mrpPaise / 100,
      sellingPrice: sellPaise / 100,
      discountAmount: 0,
      discountPercentageExact: 0,
      discountPercentage: 0,
      hasDiscount: false,
      isInvalidPricing: false,
    };
  }

  const diffPaise = mrpPaise - sellPaise;
  const exactPct = (diffPaise / mrpPaise) * 100;
  // ROUND_HALF_UP matching Django Decimal.quantize(Decimal('1'), ROUND_HALF_UP)
  const displayPct = Math.floor(exactPct + 0.5);

  return {
    mrp: mrpPaise / 100,
    sellingPrice: sellPaise / 100,
    discountAmount: diffPaise / 100,
    discountPercentageExact: Number(exactPct.toFixed(4)),
    discountPercentage: displayPct,
    hasDiscount: diffPaise > 0 && displayPct > 0,
    isInvalidPricing: false,
  };
}
