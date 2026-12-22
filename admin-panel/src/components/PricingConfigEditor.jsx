import { useMemo } from 'react';
import { AlertTriangle, Globe, Tag } from 'lucide-react';

const SIZE_ORDER = ['A5', 'A4', 'A3'];

export function validatePricingClient(
  sizePricings,
  { allowIndividualPurchase, allowBulkPurchase, bulkDiscountEnabled, pricingMode = 'STANDARD' }
) {
  const errors = [];
  const warnings = [];

  if (!allowIndividualPurchase && !allowBulkPurchase) {
    errors.push('Enable at least one purchase mode: Individual purchase or Bulk purchase.');
  }
  if (!Array.isArray(sizePricings) || sizePricings.length === 0) {
    errors.push('Configure at least one poster size.');
    return { errors, warnings };
  }

  const enabledSizes = sizePricings.filter((entry) => entry.is_enabled);
  if (enabledSizes.length === 0) {
    errors.push('Enable at least one poster size (A5, A4, or A3).');
  }

  if (pricingMode === 'STANDARD') {
    // Standard Global Pricing uses the shared global table for prices & bulk tiers.
    // Only validate that at least one size is enabled and any provided base_price is non-negative.
    sizePricings.forEach((entry) => {
      if (entry.base_price !== '' && entry.base_price !== null && entry.base_price !== undefined) {
        const bp = Number(entry.base_price);
        if (!Number.isFinite(bp) || bp < 0) {
          errors.push(`${entry.size}: Price must be a non-negative number.`);
        }
      }
    });
    return { errors, warnings };
  }

  // SPECIAL mode: fixed admin-controlled per-size prices, no global bulk tiers
  sizePricings.forEach((entry) => {
    const label = entry.size;
    const basePrice = Number(entry.base_price);
    if (entry.base_price === '' || !Number.isFinite(basePrice) || basePrice < 0) {
      errors.push(`${label}: Fixed price must be a non-negative number.`);
    } else if (entry.is_enabled && basePrice <= 0) {
      errors.push(`${label}: Fixed price must be greater than zero for an enabled size.`);
    }
  });

  return { errors, warnings };
}

export function normalizePricingPayloadForSubmit(sizePricings, pricingMode = 'STANDARD') {
  return sizePricings.map((entry) => ({
    size: entry.size,
    base_price: String(entry.base_price || '0.00'),
    is_enabled: Boolean(entry.is_enabled),
    bulk_discount_enabled: pricingMode === 'STANDARD' ? Boolean(entry.bulk_discount_enabled) : false,
    tiers: pricingMode === 'STANDARD'
      ? (entry.tiers || []).map((tier) => ({
        min_quantity: Number(tier.min_quantity),
        max_quantity: tier.max_quantity === '' || tier.max_quantity === null || tier.max_quantity === undefined
          ? null
          : Number(tier.max_quantity),
        tier_price: String(tier.tier_price),
        is_active: tier.is_active !== false,
      }))
      : [],
  }));
}

function formatTierRange(tier) {
  const min = Number(tier.min_quantity);
  const max = tier.max_quantity === null || tier.max_quantity === undefined ? null : Number(tier.max_quantity);
  if (max === null) return `${min}+ posters`;
  if (min === max) return `${min} poster${min === 1 ? '' : 's'}`;
  return `${min}–${max} posters`;
}

export default function PricingConfigEditor({
  pricingMode = 'STANDARD',
  onChangePricingMode,
  globalPricingTable = [],
  sizePricings,
  onChangeSizePricings,
  bulkDiscountEnabled,
  onToggleBulkDiscount,
  allowIndividualPurchase,
  onToggleIndividualPurchase,
  allowBulkPurchase,
  onToggleBulkPurchase,
  confirmUnusualPricing,
  onToggleConfirmUnusual,
  loading = false,
  errorText = '',
  serverWarnings = [],
  onResetDefaults,
}) {
  const isStandard = pricingMode !== 'SPECIAL';

  const orderedEntries = useMemo(() => (
    [...(sizePricings || [])].sort(
      (a, b) => SIZE_ORDER.indexOf(a.size) - SIZE_ORDER.indexOf(b.size)
    )
  ), [sizePricings]);

  const orderedGlobal = useMemo(() => (
    [...(globalPricingTable || [])].sort(
      (a, b) => SIZE_ORDER.indexOf(a.size) - SIZE_ORDER.indexOf(b.size)
    )
  ), [globalPricingTable]);

  const { errors: localErrors, warnings: localWarnings } = useMemo(
    () => validatePricingClient(orderedEntries, {
      allowIndividualPurchase,
      allowBulkPurchase,
      bulkDiscountEnabled,
      pricingMode,
    }),
    [orderedEntries, allowIndividualPurchase, allowBulkPurchase, bulkDiscountEnabled, pricingMode]
  );

  const allWarnings = serverWarnings.length ? serverWarnings : localWarnings;

  const updateSize = (size, updater) => {
    onChangeSizePricings((current) =>
      current.map((entry) => (entry.size === size ? updater(entry) : entry))
    );
  };

  if (loading) {
    return (
      <div className="rounded-lg border border-line bg-white p-4 text-xs text-muted">
        Loading pricing configuration from server…
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Pricing Mode Selection */}
      {onChangePricingMode && (
        <div className="rounded-lg border border-line bg-white p-3.5 space-y-2.5">
          <p className="text-xs font-bold uppercase tracking-wider text-muted">Pricing Mode</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <label className={`flex items-start gap-2.5 rounded-lg border p-3 cursor-pointer transition-colors ${isStandard ? 'border-terracotta bg-terracotta-tint/20' : 'border-line bg-linen/40 hover:bg-linen'}`}>
              <input
                type="radio"
                name="pricingMode"
                checked={isStandard}
                onChange={() => onChangePricingMode('STANDARD')}
                className="mt-0.5 accent-terracotta"
              />
              <div>
                <span className="text-xs font-bold text-ink inline-flex items-center gap-1.5">
                  <Globe size={13} className="text-terracotta" /> Standard Global Pricing
                </span>
                <p className="text-[11px] text-muted mt-0.5">
                  Uses the shared global A5/A4/A3 table and joins mixed-design bulk discounts.
                </p>
              </div>
            </label>
            <label className={`flex items-start gap-2.5 rounded-lg border p-3 cursor-pointer transition-colors ${!isStandard ? 'border-terracotta bg-terracotta-tint/20' : 'border-line bg-linen/40 hover:bg-linen'}`}>
              <input
                type="radio"
                name="pricingMode"
                checked={!isStandard}
                onChange={() => onChangePricingMode('SPECIAL')}
                className="mt-0.5 accent-terracotta"
              />
              <div>
                <span className="text-xs font-bold text-ink inline-flex items-center gap-1.5">
                  <Tag size={13} className="text-terracotta" /> Special Admin-Controlled Pricing
                </span>
                <p className="text-[11px] text-muted mt-0.5">
                  Fixed individual prices per size. Excluded from global bulk discounts and totals.
                </p>
              </div>
            </label>
          </div>
        </div>
      )}

      {/* Master Purchase & Bulk Discount Toggles */}
      <div className="rounded-lg border border-line bg-white p-3.5 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-bold uppercase tracking-wider text-muted">
            {isStandard ? 'Purchase Modes & Enabled Sizes' : 'Purchase Modes & Special Fixed Pricing'}
          </p>
          {onResetDefaults && !isStandard && (
            <button
              type="button"
              onClick={onResetDefaults}
              className="text-[11px] font-semibold text-terracotta hover:underline"
            >
              Load server defaults
            </button>
          )}
        </div>
        <div className="flex flex-wrap gap-x-5 gap-y-2 text-xs text-ink">
          {isStandard && (
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                checked={Boolean(bulkDiscountEnabled)}
                onChange={(e) => onToggleBulkDiscount(e.target.checked)}
              />
              <span className="font-medium">Participate in Global Bulk Discounts</span>
            </label>
          )}
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
              checked={Boolean(allowIndividualPurchase)}
              onChange={(e) => onToggleIndividualPurchase(e.target.checked)}
            />
            <span className="font-medium">Individual Purchase (1+)</span>
          </label>
          {isStandard && (
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                checked={Boolean(allowBulkPurchase)}
                onChange={(e) => onToggleBulkPurchase(e.target.checked)}
              />
              <span className="font-medium">Bulk Purchase Tiers</span>
            </label>
          )}
        </div>
      </div>

      {/* Size Cards */}
      <div className="space-y-3">
        {orderedEntries.map((entry) => {
          const globalEntry = orderedGlobal.find((g) => g.size === entry.size);
          const displayTiers = isStandard && globalEntry?.tiers?.length ? globalEntry.tiers : (entry.tiers || []);
          return (
            <div
              key={entry.size}
              className={`rounded-lg border p-3.5 transition-colors ${
                entry.is_enabled ? 'border-line bg-white' : 'border-line/60 bg-sand/30 opacity-80'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <input
                    type="checkbox"
                    id={`size-enabled-${entry.size}`}
                    className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                    checked={Boolean(entry.is_enabled)}
                    onChange={(e) => updateSize(entry.size, (cur) => ({ ...cur, is_enabled: e.target.checked }))}
                  />
                  <label htmlFor={`size-enabled-${entry.size}`} className="cursor-pointer">
                    <span className="font-serif text-base font-semibold text-ink">{entry.size}</span>
                    {entry.dimensions && (
                      <span className="ml-2 text-[11px] text-muted">{entry.dimensions}</span>
                    )}
                  </label>
                </div>

                {!isStandard ? (
                  <div className="flex items-center gap-1.5">
                    <label className="text-[11px] font-semibold text-muted" htmlFor={`base-price-${entry.size}`}>
                      Fixed Special Price (₹)
                    </label>
                    <input
                      id={`base-price-${entry.size}`}
                      type="number"
                      min="0"
                      step="0.01"
                      className="field !h-8 !w-28 text-xs font-semibold"
                      value={entry.base_price}
                      onChange={(e) => updateSize(entry.size, (cur) => ({ ...cur, base_price: e.target.value }))}
                    />
                  </div>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-terracotta-tint/60 px-2.5 py-0.5 text-[10px] font-semibold text-terracotta-dark">
                    <Globe size={11} /> Uses Global {entry.size} Table
                  </span>
                )}
              </div>

              {isStandard ? (
                <div className="mt-3 border-t border-line/60 pt-2.5">
                  {displayTiers.length > 0 ? (
                    <div className="flex flex-wrap gap-2">
                      {displayTiers
                        .filter((t) => t.is_active !== false)
                        .map((tier, idx) => (
                          <span
                            key={`${entry.size}-gpreview-${idx}`}
                            className="inline-flex items-center gap-1.5 rounded border border-line bg-linen/80 px-2.5 py-1 text-[11px] text-ink"
                          >
                            <span className="text-muted">{formatTierRange(tier)}:</span>
                            <span className="font-semibold">₹{Number(tier.tier_price ?? tier.price_per_poster).toLocaleString('en-IN')}</span>
                          </span>
                        ))}
                    </div>
                  ) : (
                    <p className="text-[11px] text-muted italic">
                      Global {entry.size} tiers apply automatically from the Global Pricing Table.
                    </p>
                  )}
                </div>
              ) : (
                <p className="mt-2.5 border-t border-line/60 pt-2 text-[11px] text-muted">
                  Customers always pay <strong>₹{entry.base_price || '0.00'}</strong> each for {entry.size} regardless of cart quantity.
                  This poster does not count toward global mixed-design bulk totals.
                </p>
              )}
            </div>
          );
        })}
      </div>

      {/* Inline Validation Errors */}
      {(errorText || localErrors.length > 0) && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700 space-y-1" role="alert">
          {errorText && <p className="font-semibold">{errorText}</p>}
          {localErrors.map((msg) => (
            <p key={msg}>• {msg}</p>
          ))}
        </div>
      )}

      {/* Unusual Pricing Confirmation Warning */}
      {allWarnings.length > 0 && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 space-y-2">
          <div className="flex items-start gap-2">
            <AlertTriangle size={15} className="shrink-0 mt-0.5 text-amber-600" />
            <div className="space-y-1">
              <p className="font-semibold">Unusual Tier Pricing Detected</p>
              {allWarnings.map((w) => (
                <p key={w}>• {w}</p>
              ))}
            </div>
          </div>
          <label className="inline-flex items-center gap-2 font-semibold cursor-pointer">
            <input
              type="checkbox"
              className="h-4 w-4 rounded border-amber-400 text-terracotta"
              checked={Boolean(confirmUnusualPricing)}
              onChange={(e) => onToggleConfirmUnusual(e.target.checked)}
            />
            <span>I confirm this higher-quantity pricing is intentional</span>
          </label>
        </div>
      )}
    </div>
  );
}
