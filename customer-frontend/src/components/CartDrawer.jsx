import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useCart } from '../context/CartContext';
import { formatINRPrice, getAvailableSizeOptions } from '../utils/posterPricing';
import BulkDiscountProgress from './BulkDiscountProgress';
import CelebrationOverlay from './CelebrationOverlay';
import {
  X,
  Trash2,
  Plus,
  Minus,
  ShoppingBag,
  ArrowRight,
  ShieldCheck,
  Tag,
  AlertCircle,
  RefreshCw,
  ChevronDown,
  ChevronUp,
  Layers,
  ExternalLink,
} from 'lucide-react';

function EmptyPosterArt({ onBrowse }) {
  return (
    <div className="py-14 sm:py-16 text-center space-y-5 px-4">
      <div className="relative mx-auto flex h-28 w-28 items-center justify-center animate-float-slow" aria-hidden="true">
        <div className="absolute -left-2 top-3 h-20 w-16 -rotate-12 rounded-lg border border-primary/25 bg-gradient-to-br from-amber-100 to-surface-container shadow-sm" />
        <div className="absolute -right-2 top-4 h-20 w-16 rotate-12 rounded-lg border border-primary/20 bg-gradient-to-br from-orange-100 to-surface-container shadow-sm" />
        <div className="relative flex h-22 w-18 items-center justify-center rounded-xl border-2 border-primary/35 bg-surface-container-lowest shadow-md">
          <ShoppingBag className="h-8 w-8 text-primary/70" />
        </div>
      </div>
      <div className="space-y-1.5">
        <h3 className="font-headline text-2xl text-on-surface">
          Your bag is waiting for some art!
        </h3>
        <p className="text-xs sm:text-sm text-on-surface-variant max-w-xs mx-auto leading-relaxed">
          Explore curated Bengali cinema, literature &amp; cultural posters in A5, A4, and A3 sizes.
        </p>
      </div>
      <button
        type="button"
        onClick={onBrowse}
        className="btn-atelier-cta inline-flex items-center gap-2 px-6 py-3 rounded-xl font-label text-xs sm:text-sm font-semibold tracking-wider focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
      >
        <span>Continue Shopping</span>
        <ArrowRight className="w-4 h-4" />
      </button>
    </div>
  );
}

export default function CartDrawer() {
  const navigate = useNavigate();
  const {
    items,
    selectedItems,
    selectedItemsCount,
    sizeGroups,
    isCartOpen,
    closeCart,
    removeFromCart,
    updateQuantity,
    updateSize,
    itemsCount,
    subtotal,
    bulkSavings,
    discount,
    shipping,
    total,
    coupon,
    couponDiscountPercent,
    couponError,
    applyCoupon,
    removeCoupon,
    pricingSyncing,
    pricingUpdatedNotice,
    dismissPricingNotice,
    refreshPricing,
    celebration,
  } = useCart();

  const [inputCoupon, setInputCoupon] = useState('');
  const [sizeError, setSizeError] = useState('');
  const [removingIds, setRemovingIds] = useState(() => new Set());
  const [expandedBundles, setExpandedBundles] = useState(() => new Set());

  const toggleBundleExpand = (cartItemId) => {
    setExpandedBundles((prev) => {
      const next = new Set(prev);
      if (next.has(cartItemId)) next.delete(cartItemId);
      else next.add(cartItemId);
      return next;
    });
  };

  useEffect(() => {
    if (!isCartOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') closeCart();
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKey);
    };
  }, [isCartOpen, closeCart]);

  if (!isCartOpen) return null;

  const handleApplyCoupon = (e) => {
    e.preventDefault();
    if (inputCoupon.trim()) {
      applyCoupon(inputCoupon.trim());
      setInputCoupon('');
    }
  };

  const handleRemoveWithAnimation = (cartItemId) => {
    setRemovingIds((prev) => new Set(prev).add(cartItemId));
    setTimeout(() => {
      removeFromCart(cartItemId);
      setRemovingIds((prev) => {
        const next = new Set(prev);
        next.delete(cartItemId);
        return next;
      });
    }, 240);
  };

  const handleCheckoutClick = () => {
    if (!items.length || selectedItems.length === 0) {
      return;
    }
    closeCart();
    navigate('/cart');
  };

  return (
    <div className="fixed inset-0 z-50 overflow-hidden" role="dialog" aria-modal="true" aria-label="Shopping Bag">
      {/* Dimmed backdrop */}
      <div
        className="fixed inset-0 bg-black/50 backdrop-blur-sm animate-backdrop-in"
        onClick={closeCart}
      />

      {/* Sliding Drawer Container */}
      <div className="fixed inset-y-0 right-0 max-w-full flex pl-0 sm:pl-10">
        <div className="relative w-screen max-w-full sm:max-w-md lg:max-w-lg bg-surface/98 backdrop-blur-2xl shadow-2xl border-l border-surface-container flex flex-col justify-between animate-drawer-in">
          <CelebrationOverlay
            triggerKey={celebration?.key}
            type={celebration?.type || 'add'}
            message={celebration?.message || ''}
          />
          {/* Header */}
          <div className="p-4 sm:p-6 border-b border-surface-container bg-gradient-to-r from-surface-container-low via-surface to-surface-container-low">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-9 h-9 rounded-full bg-primary/12 flex items-center justify-center text-primary flex-shrink-0">
                  <ShoppingBag className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <h2 className="font-headline text-lg sm:text-xl font-semibold text-on-surface leading-tight">
                    Your Art Bag
                  </h2>
                  <p className="font-label text-[11px] text-on-surface-variant flex items-center gap-1.5">
                    <span>{itemsCount} {itemsCount === 1 ? 'Poster' : 'Posters'}</span>
                    <span className="opacity-40">•</span>
                    <span className="inline-flex items-center gap-1 text-emerald-700 font-medium">
                      {pricingSyncing ? 'Syncing…' : 'Live prices'}
                    </span>
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => refreshPricing({ includeCartItems: true, force: true })}
                  className="p-2 rounded-full hover:bg-surface-container text-on-surface-variant hover:text-primary transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  title="Refresh latest prices"
                  aria-label="Refresh latest prices"
                >
                  <RefreshCw className={`w-4 h-4 ${pricingSyncing ? 'animate-spin' : ''}`} />
                </button>
                <Link
                  to="/cart"
                  onClick={closeCart}
                  className="hidden xs:inline-flex items-center gap-1 rounded-full border border-surface-container bg-surface px-2.5 py-1.5 font-label text-[10px] font-semibold text-on-surface hover:border-primary/40 hover:text-primary transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span>Full Bag</span>
                  <ExternalLink className="w-3 h-3" />
                </Link>
                <button
                  type="button"
                  onClick={closeCart}
                  className="p-2 rounded-full hover:bg-surface-container text-on-surface-variant hover:text-on-surface transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  aria-label="Close Cart"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            {pricingUpdatedNotice && (
              <div className="mt-3 flex items-center justify-between gap-2 rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-[11px] font-label text-amber-900" role="status">
                <span>{pricingUpdatedNotice}</span>
                <button
                  type="button"
                  onClick={dismissPricingNotice}
                  className="font-bold underline shrink-0"
                >
                  OK
                </button>
              </div>
            )}
          </div>

          {/* Cart Item List */}
          <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-3 sm:space-y-4">
            {items.length === 0 ? (
              <EmptyPosterArt onBrowse={() => { closeCart(); navigate('/shop'); }} />
            ) : (
              <>
                {sizeError && (
                  <div className="rounded-xl border border-error/20 bg-error/10 p-2.5 text-[11px] font-label text-error flex items-center gap-2" role="alert">
                    <AlertCircle className="w-3.5 h-3.5 flex-shrink-0" />
                    <span>{sizeError}</span>
                  </div>
                )}

                {/* Per-size mixed-design bulk discount progress bars (all eligible sizes) */}
                <BulkDiscountProgress sizeGroups={sizeGroups} compact />

                {items.map((item, idx) => {
                  const isRemoving = removingIds.has(item.cartItemId);
                  const isBundle = Boolean(item.isBundle);
                  const isBundleOpen = expandedBundles.has(item.cartItemId);
                  const bundleThumbList = isBundle && Array.isArray(item.previewImages) ? item.previewImages.slice(0, 4) : [];
                  return (
                    <div
                      key={item.cartItemId}
                      style={{ animationDelay: `${Math.min(idx * 40, 240)}ms` }}
                      className={`flex gap-3 sm:gap-4 p-3 sm:p-4 rounded-xl bg-surface-container-lowest border shadow-sm hover:shadow transition-all ${
                        isBundle ? 'border-emerald-300/80' : 'border-surface-container'
                      } ${
                        isRemoving ? 'animate-cart-item-out' : 'animate-cart-item-in'
                      }`}
                    >
                      {/* Thumbnail / Bundle Collage */}
                      <Link
                        to={isBundle ? `/collections/${item.collectionSlug || item.bundleCollectionId}` : `/product/${item.id}`}
                        onClick={closeCart}
                        className="w-16 h-22 sm:w-20 sm:h-26 rounded-lg bg-surface-container flex-shrink-0 overflow-hidden relative shadow-inner block"
                      >
                        {isBundle && bundleThumbList.length >= 2 ? (
                          <div className="grid h-full w-full grid-cols-2 gap-0.5 p-0.5">
                            {bundleThumbList.map((src, ti) => (
                              <img key={`${src}-${ti}`} src={src} alt={`${item.title} ${ti + 1}`} className="h-full w-full object-cover rounded-[2px]" />
                            ))}
                          </div>
                        ) : (
                          <img
                            src={item.image}
                            alt={item.title}
                            className="w-full h-full object-cover hover:scale-105 transition-transform duration-500"
                          />
                        )}
                        <span className={`absolute bottom-1 left-1 text-white text-[8px] font-label px-1.5 py-0.5 rounded uppercase font-bold ${isBundle ? 'bg-emerald-700/90' : 'bg-black/75'}`}>
                          {isBundle ? 'Bundle' : (item.selectedSize?.id || 'A4')}
                        </span>
                      </Link>

                      {/* Details */}
                      <div className="flex-1 flex flex-col justify-between min-w-0">
                        <div>
                          <div className="flex items-start justify-between gap-1.5">
                            <Link
                              to={
                                item.productType === 'MERCHANDISE'
                                  ? `/merchandise/${encodeURIComponent(item.slug || item.merchandiseProductId)}`
                                  : (isBundle ? `/collections/${item.collectionSlug || item.bundleCollectionId}` : `/product/${item.id}`)
                              }
                              onClick={closeCart}
                              className="font-headline text-sm sm:text-base font-medium text-on-surface hover:text-primary transition-colors truncate leading-tight"
                            >
                              {item.title}
                            </Link>
                            <button
                              type="button"
                              onClick={() => handleRemoveWithAnimation(item.cartItemId)}
                              className="text-on-surface-variant/60 hover:text-error transition-colors p-1 flex-shrink-0 rounded-full hover:bg-error/10 focus:outline-none focus-visible:ring-2 focus-visible:ring-error"
                              title="Remove item"
                              aria-label={`Remove ${item.title}`}
                            >
                              <Trash2 className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
                            </button>
                          </div>

                          {/* Specs & Size Selector */}
                          <div className="mt-1 space-y-1 text-[10px] sm:text-[11px] font-label text-on-surface-variant">
                            {item.productType === 'MERCHANDISE' ? (
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="rounded bg-ink/10 text-ink px-1.5 py-0.5 text-[9px] font-bold">
                                  MERCHANDISE
                                </span>
                                {item.variantLabel && <span>{item.variantLabel}</span>}
                              </div>
                            ) : isBundle ? (
                              <div className="space-y-1">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="inline-flex items-center gap-1 rounded bg-emerald-100 text-emerald-800 px-1.5 py-0.5 text-[9px] font-bold">
                                    <Layers className="w-2.5 h-2.5" /> {item.bundleProducts?.length || item.bundleItemCount || 0} Posters Included
                                  </span>
                                  <span>{item.selectedSize?.id || 'A4'} · {item.isFramed ? 'With Frame' : 'Without Frame'}</span>
                                </div>
                                {Array.isArray(item.bundleProducts) && item.bundleProducts.length > 0 && (
                                  <>
                                    <button
                                      type="button"
                                      onClick={() => toggleBundleExpand(item.cartItemId)}
                                      className="inline-flex items-center gap-1 text-[10px] font-bold text-primary hover:underline"
                                    >
                                      {isBundleOpen ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                                      {isBundleOpen ? 'Hide included posters' : 'Show included posters'}
                                    </button>
                                    {isBundleOpen && (
                                      <ul className="rounded-lg border border-surface-container bg-surface-container-low px-2.5 py-1.5 text-[10px] text-on-surface space-y-0.5">
                                        {item.bundleProducts.map((bp, bi) => (
                                          <li key={`${bp.poster_id || bi}`} className="truncate">
                                            • {bp.title}
                                          </li>
                                        ))}
                                      </ul>
                                    )}
                                  </>
                                )}
                              </div>
                            ) : (() => {
                              const sizeOptions = getAvailableSizeOptions(item);
                              const currentSizeId = item.selectedSize?.id || 'A4';
                              if (sizeOptions.length > 1) {
                                return (
                                  <div className="flex items-center flex-wrap gap-1.5">
                                    <span>Size:</span>
                                    <div className="inline-flex items-center gap-1" role="group" aria-label={`Change size for ${item.title}`}>
                                      {sizeOptions.map((opt) => {
                                        const active = opt.id === currentSizeId;
                                        return (
                                          <button
                                            key={opt.id}
                                            type="button"
                                            onClick={() => {
                                              setSizeError('');
                                              const res = updateSize(item.cartItemId, opt.id);
                                              if (res && !res.success && res.error) {
                                                setSizeError(res.error);
                                              }
                                            }}
                                            className={`px-2 py-0.5 rounded-md text-[10px] font-bold border transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                                              active
                                                ? 'border-primary bg-primary text-on-primary shadow-xs'
                                                : 'border-surface-container bg-surface text-on-surface hover:border-primary/60'
                                            }`}
                                            aria-pressed={active}
                                          >
                                            {opt.name}
                                          </button>
                                        );
                                      })}
                                    </div>
                                  </div>
                                );
                              }
                              return (
                                <p className="truncate">
                                  Size: <span className="text-on-surface font-medium">{item.selectedSize?.name}{item.selectedSize?.dimensions ? ` (${item.selectedSize.dimensions})` : ''}</span>
                                </p>
                              );
                            })()}
                            <p className="truncate flex items-center flex-wrap gap-1.5">
                              <span>{item.isFramed ? `With Frame (${item.selectedFrame?.name || 'Standard Frame'})` : 'Without Frame'}</span>
                              {item.collectionName && (
                                <span className="rounded bg-purple-100 text-purple-900 px-1.5 py-0.2 text-[9px] font-bold">
                                  Collection: {item.collectionName}
                                </span>
                              )}
                              {item.customOptionName && (
                                <span className="rounded bg-blue-100 text-blue-900 px-1.5 py-0.2 text-[9px] font-bold">
                                  {item.customOptionName}
                                </span>
                              )}
                            </p>
                            <p className="truncate font-medium flex items-center flex-wrap gap-1.5">
                              <span className="text-amber-700 font-semibold">{formatINRPrice(item.unitPrice)}/poster</span>
                              {item.pricingMode === 'SPECIAL' ? (
                                <span className="rounded bg-amber-100 text-amber-900 px-1.5 py-0.5 text-[9px] font-bold">
                                  Special Price
                                </span>
                              ) : (
                                <>
                                  {item.bulkDiscountApplied && item.regularUnitPrice > item.unitPrice && (
                                    <span className="line-through text-on-surface-variant/70 text-[10px]">
                                      {formatINRPrice(item.regularUnitPrice)}
                                    </span>
                                  )}
                                  {item.bulkDiscountApplied && item.appliedTierLabel && (
                                    <span className="rounded bg-emerald-100 text-emerald-800 px-1.5 py-0.5 text-[9px] font-bold">
                                      {item.appliedTierLabel}
                                    </span>
                                  )}
                                </>
                              )}
                            </p>
                            {item.bulkSavings > 0 && (
                              <p className="text-[10px] font-bold text-emerald-700">
                                Saved {formatINRPrice(item.bulkSavings)}
                              </p>
                            )}
                          </div>
                        </div>

                        {/* Quantity & Line Total */}
                        <div className="flex items-center justify-between pt-2 mt-2 border-t border-surface-container">
                          <div className="flex items-center bg-surface-container rounded-lg p-0.5">
                            <button
                              type="button"
                              onClick={() => updateQuantity(item.cartItemId, item.quantity - 1)}
                              className="w-6 h-6 sm:w-7 sm:h-7 flex items-center justify-center text-on-surface hover:bg-surface rounded active:scale-90 transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                              aria-label="Decrease quantity"
                            >
                              <Minus className="w-3 h-3" />
                            </button>
                            <span
                              key={`q-${item.cartItemId}-${item.quantity}`}
                              className="w-7 text-center font-label text-xs font-bold text-on-surface animate-price-pop"
                            >
                              {item.quantity}
                            </span>
                            <button
                              type="button"
                              onClick={() => updateQuantity(item.cartItemId, item.quantity + 1)}
                              className="w-6 h-6 sm:w-7 sm:h-7 flex items-center justify-center text-on-surface hover:bg-surface rounded active:scale-90 transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                              aria-label="Increase quantity"
                            >
                              <Plus className="w-3 h-3" />
                            </button>
                          </div>

                          <div className="text-right">
                            <span
                              key={`lt-${item.cartItemId}-${item.lineTotal}`}
                              className="font-headline text-base font-semibold text-on-surface animate-price-pop inline-block"
                            >
                              {formatINRPrice(item.lineTotal ?? item.unitPrice * item.quantity)}
                            </span>
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </>
            )}
          </div>

          {/* Bottom Checkout & Voucher Area */}
          {items.length > 0 && (
            <div className="p-4 sm:p-6 bg-surface-container-low border-t border-surface-container space-y-3 sm:space-y-4">
              {/* Voucher Code Box */}
              <div>
                {coupon ? (
                  <div className="flex items-center justify-between p-2 rounded-lg bg-primary/10 border border-primary/20 text-xs font-label">
                    <div className="flex items-center gap-1.5 text-primary font-semibold text-[11px] sm:text-xs truncate">
                      <Tag className="w-3.5 h-3.5 flex-shrink-0" />
                      <span className="truncate">{coupon} ({couponDiscountPercent}% OFF applied)</span>
                    </div>
                    <button
                      type="button"
                      onClick={removeCoupon}
                      className="text-on-surface-variant hover:text-error text-xs underline font-medium ml-2 flex-shrink-0"
                    >
                      Remove
                    </button>
                  </div>
                ) : (
                  <form onSubmit={handleApplyCoupon} className="flex gap-2">
                    <input
                      type="text"
                      value={inputCoupon}
                      onChange={(e) => setInputCoupon(e.target.value)}
                      placeholder="Promo code (e.g. BENGAL10)"
                      className="flex-1 bg-surface text-on-surface text-xs px-3 py-2 rounded-lg border border-outline-variant outline-none focus:border-primary placeholder:text-outline uppercase"
                    />
                    <button
                      type="submit"
                      className="px-3.5 sm:px-4 py-2 rounded-lg bg-surface-container-high hover:bg-surface-container-highest text-on-surface text-xs font-label font-semibold transition-colors flex-shrink-0"
                    >
                      Apply
                    </button>
                  </form>
                )}
                {couponError && (
                  <p className="text-[11px] text-error mt-1 flex items-center gap-1">
                    <AlertCircle className="w-3 h-3 flex-shrink-0" />
                    <span>{couponError}</span>
                  </p>
                )}
              </div>

              {/* Price Calculations */}
              <div className="space-y-1 text-xs font-label text-on-surface-variant">
                <div className="flex justify-between">
                  <span>Subtotal ({itemsCount} posters)</span>
                  <span className="text-on-surface font-medium">{formatINRPrice(subtotal)}</span>
                </div>
                {bulkSavings > 0 && (
                  <div className="flex justify-between text-emerald-700 font-semibold">
                    <span>Bulk Discount Savings</span>
                    <span>-{formatINRPrice(bulkSavings)}</span>
                  </div>
                )}
                {discount > 0 && (
                  <div className="flex justify-between text-tertiary">
                    <span>Promo Discount</span>
                    <span>-{formatINRPrice(discount)}</span>
                  </div>
                )}
                <div className="flex justify-between">
                  <span>Shipping</span>
                  <span className="text-on-surface font-medium">
                    {shipping === null
                      ? <span className="text-on-surface-variant">Calculated at checkout</span>
                      : shipping === 0 ? <span className="text-secondary font-bold">FREE</span> : formatINRPrice(shipping)}
                  </span>
                </div>
                <div className="pt-2 border-t border-surface-container flex justify-between items-baseline">
                  <span className="font-headline text-base sm:text-lg font-semibold text-on-surface">Total</span>
                  <span key={`tot-${total}`} className="font-headline text-xl sm:text-2xl font-bold text-primary animate-price-pop">
                    {formatINRPrice(total)}
                  </span>
                </div>
              </div>

              {selectedItems.length === 0 && (
                <div className="rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-[11px] font-label text-amber-900 flex items-center gap-1.5" role="status">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>Please select at least one product to continue.</span>
                </div>
              )}

              <div className="flex flex-col gap-2">
                <button
                  type="button"
                  onClick={handleCheckoutClick}
                  disabled={selectedItems.length === 0}
                  className="btn-atelier-cta w-full py-3.5 px-6 rounded-xl font-label text-xs sm:text-sm font-semibold tracking-wider flex items-center justify-center gap-2 disabled:opacity-45 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
                >
                  <span>
                    {selectedItems.length === 0
                      ? 'Proceed to Checkout'
                      : `Proceed to Checkout (${selectedItemsCount} ${selectedItemsCount === 1 ? 'Item' : 'Items'})`}
                  </span>
                  <ArrowRight className="w-4 h-4" />
                </button>
                <Link
                  to="/cart"
                  onClick={closeCart}
                  className="text-center font-label text-[11px] font-semibold text-on-surface-variant hover:text-primary underline transition-colors"
                >
                  {selectedItems.length === 0 ? 'Review & Select Items in Full Cart' : 'Open full Shopping Cart page'}
                </Link>
              </div>

              <p className="text-[9px] sm:text-[10px] text-center font-label text-on-surface-variant flex items-center justify-center gap-1">
                <ShieldCheck className="w-3 h-3 text-primary flex-shrink-0" />
                <span>Live backend quote verified at checkout</span>
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
