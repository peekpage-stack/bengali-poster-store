import { CheckCircle2, Sparkles } from 'lucide-react';
import { formatINRPrice } from '../utils/posterPricing';

/**
 * Dynamic Bulk Order Discount Progress Bars.
 * Covers ALL eligible poster sizes present in the cart/config (never hardcoded to A4).
 * Automatically hides when no eligible bulk discount tiers exist.
 */
export default function BulkDiscountProgress({ sizeGroups = {}, compact = false, className = '' }) {
  const entries = Object.values(sizeGroups || {}).filter((group) => {
    if (!group) return false;
    const hasNext = Boolean(group.nextTier && Number(group.nextTier.min_quantity) > 0);
    const hasUnlocked = Boolean(group.unitPrice < group.regularUnitPrice);
    return hasNext || hasUnlocked;
  });

  if (entries.length === 0) return null;

  return (
    <div className={`space-y-2 ${className}`}>
      {entries.map((group) => {
        const qty = Number(group.totalQuantity) || 0;
        const nextTier = group.nextTier;
        const unlocked = Number(group.unitPrice) < Number(group.regularUnitPrice);
        const targetQty = nextTier ? Number(nextTier.min_quantity) : qty;
        const pct = nextTier && targetQty > 0
          ? Math.min(100, Math.max(8, Math.round((qty / targetQty) * 100)))
          : 100;
        const savingsPerPoster = unlocked
          ? Number((Number(group.regularUnitPrice) - Number(group.unitPrice)).toFixed(2))
          : 0;

        return (
          <div
            key={`${group.pricingProfileName || 'default'}-${group.size}`}
            className={`rounded-xl border transition-all ${
              unlocked && !nextTier
                ? 'border-emerald-300 bg-emerald-50/85 text-emerald-950'
                : 'border-primary/25 bg-gradient-to-r from-primary/8 via-surface-container-low to-amber-50/60 text-on-surface'
            } ${compact ? 'px-3 py-2 text-[11px]' : 'px-3.5 py-2.5 text-xs'}`}
            role="status"
          >
            <div className="flex items-center justify-between gap-2 font-label">
              <span className="inline-flex items-center gap-1.5 font-semibold min-w-0">
                {unlocked && !nextTier ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                ) : (
                  <Sparkles className="h-3.5 w-3.5 text-primary shrink-0" />
                )}
                <span className="truncate">
                  {nextTier ? (
                    <>
                      Add <strong>{nextTier.quantity_needed}</strong> more {group.size} poster{nextTier.quantity_needed === 1 ? '' : 's'} to unlock{' '}
                      <strong className="text-primary">{formatINRPrice(nextTier.tier_price)} per poster!</strong>
                    </>
                  ) : (
                    <>
                      Congratulations! Best {group.size} bulk price unlocked — saving <strong>{formatINRPrice(savingsPerPoster)}/poster</strong>
                    </>
                  )}
                </span>
              </span>
              <span className="shrink-0 font-bold text-primary">
                {qty}{nextTier ? `/${targetQty}` : ''}
              </span>
            </div>

            <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-surface-container">
              <div
                className={`h-full rounded-full transition-all duration-500 ease-out ${
                  unlocked && !nextTier ? 'bg-emerald-500' : 'bg-gradient-to-r from-primary via-amber-500 to-emerald-500'
                }`}
                style={{ width: `${pct}%` }}
              />
            </div>

            {unlocked && nextTier && (
              <p className="mt-1 font-label text-[10px] font-semibold text-emerald-700">
                Current tier active ({group.appliedTierLabel}{group.pricingProfileName ? ` · ${group.pricingProfileName}` : ''}): {formatINRPrice(group.unitPrice)}/ea · saving {formatINRPrice(savingsPerPoster)}/ea
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
}
