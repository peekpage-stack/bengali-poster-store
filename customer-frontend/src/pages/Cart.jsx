import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  CheckSquare,
  ChevronDown,
  ChevronUp,
  Layers,
  Lock,
  Minus,
  Plus,
  RefreshCw,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Tag,
  Trash2,
} from 'lucide-react';
import { useCart } from '../context/CartContext';
import { useAuth } from '../context/AuthContext';
import { computeMrpDiscount, formatINRPrice, getAvailableSizeOptions } from '../utils/posterPricing';
import BulkDiscountProgress from '../components/BulkDiscountProgress';
import CelebrationOverlay from '../components/CelebrationOverlay';

const SIZE_ORDER = ['A5', 'A4', 'A3'];

export default function Cart() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const {
    items,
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
    startSelectedCheckout,
    itemsCount,
    subtotal,
    total,
    coupon,
    couponQuote,
    couponApplying,
    couponError,
    couponSuccess,
    selectedMrpTotal,
    selectedProductDiscount,
    selectedTotalSavings,
    applyCoupon,
    removeCoupon,
    updateQuantity,
    updateSize,
    removeFromCart,
    clearCart,
    pricingSyncing,
    pricingUpdatedNotice,
    dismissPricingNotice,
    refreshPricing,
    celebration,
  } = useCart();

  const [inputCoupon, setInputCoupon] = useState('');
  const [sizeError, setSizeError] = useState('');
  const [selectionNotice, setSelectionNotice] = useState('');
  const [removingIds, setRemovingIds] = useState(() => new Set());
  const [expandedBundles, setExpandedBundles] = useState(() => new Set());
  const [proceeding, setProceeding] = useState(false);
  const selectAllRef = useRef(null);

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = someCartItemsSelected;
    }
  }, [someCartItemsSelected]);

  const toggleBundleExpand = (cartItemId) => {
    setExpandedBundles((prev) => {
      const next = new Set(prev);
      if (next.has(cartItemId)) next.delete(cartItemId);
      else next.add(cartItemId);
      return next;
    });
  };

  // Always refresh pricing when customer visits the Cart page
  useEffect(() => {
    refreshPricing({ includeCartItems: true, force: true });
  }, [refreshPricing]);

  const handleApplyCoupon = async (e) => {
    e.preventDefault();
    if (inputCoupon.trim()) {
      const ok = await applyCoupon(inputCoupon.trim());
      if (ok) setInputCoupon('');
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

  const handleCheckout = () => {
    if (proceeding) return;
    if (selectedItems.length === 0) {
      setSelectionNotice('Please select at least one product to continue.');
      return;
    }
    setProceeding(true);
    setSelectionNotice('');
    startSelectedCheckout();
    if (!isAuthenticated) {
      navigate('/login?redirect=/checkout', { state: { from: '/checkout' } });
    } else {
      navigate('/checkout', { state: { expandSummary: true } });
    }
  };

  const specialItems = selectedItems.filter((it) => it.pricingMode === 'SPECIAL');
  const unselectedCount = Math.max(0, items.length - selectedItems.length);
  const orderedGroups = Object.values(selectedSizeGroups || {}).sort((a, b) => {
    const ia = SIZE_ORDER.indexOf(a.size);
    const ib = SIZE_ORDER.indexOf(b.size);
    if (ia >= 0 && ib >= 0) return ia - ib;
    if (ia >= 0) return -1;
    if (ib >= 0) return 1;
    return String(a.size).localeCompare(String(b.size));
  });

  if (items.length === 0) {
    return (
      <section className="min-h-[68vh] px-4 sm:px-8 py-16 sm:py-24 flex items-center justify-center bg-surface">
        <div className="max-w-md w-full text-center space-y-6 rounded-3xl border border-surface-container bg-surface-container-low p-8 sm:p-12 shadow-subtle">
          <div className="relative mx-auto flex h-32 w-32 items-center justify-center animate-float-slow" aria-hidden="true">
            <div className="absolute -left-2 top-3 h-24 w-18 -rotate-12 rounded-xl border border-primary/25 bg-gradient-to-br from-amber-100 to-surface-container shadow-sm" />
            <div className="absolute -right-2 top-4 h-24 w-18 rotate-12 rounded-xl border border-primary/20 bg-gradient-to-br from-orange-100 to-surface-container shadow-sm" />
            <div className="relative flex h-24 w-20 items-center justify-center rounded-2xl border-2 border-primary/35 bg-surface-container-lowest shadow-md">
              <ShoppingBag className="h-9 w-9 text-primary/75" />
            </div>
          </div>
          <div className="space-y-2">
            <h1 className="font-headline text-3xl sm:text-4xl text-on-surface">
              Your bag is waiting for some art!
            </h1>
            <p className="text-xs sm:text-sm text-on-surface-variant leading-relaxed">
              Mix and match standard Bengali posters of the same size to unlock global bulk discounts, or pick a special collector edition.
            </p>
          </div>
          <Link
            to="/shop"
            className="btn-atelier-cta inline-flex items-center justify-center gap-2 rounded-xl px-7 py-3.5 font-label text-xs sm:text-sm font-semibold tracking-wider focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
          >
            <span>Continue Shopping</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </section>
    );
  }

  return (
    <div className="relative min-h-screen bg-surface pb-16 sm:pb-24">
      <CelebrationOverlay
        triggerKey={celebration?.key}
        type={celebration?.type || 'add'}
        message={celebration?.message || ''}
      />
      <div className="atelier-container">
        {/* Page Header */}
        <header className="py-6 sm:py-10 border-b border-surface-container flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="font-label text-xs font-bold uppercase tracking-widest text-primary">
              Shopping Cart
            </p>
            <h1 className="mt-1 flex flex-wrap items-baseline gap-3 font-headline text-3xl sm:text-5xl text-on-surface font-normal">
              <span>Your Art Collection</span>
              <span className="font-bengali text-xl sm:text-2xl text-primary font-medium">
                আপনার শিল্প সংগ্রহ
              </span>
            </h1>
            <p className="mt-1.5 text-xs sm:text-sm text-on-surface-variant">
              {itemsCount} {itemsCount === 1 ? 'poster' : 'posters'} in cart ·{' '}
              <strong className="text-primary">{selectedItemsCount} selected for checkout</strong> · Prices synced live.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => refreshPricing({ includeCartItems: true, force: true })}
              className="inline-flex items-center gap-1.5 rounded-xl border border-surface-container bg-surface-container-low px-3.5 py-2 font-label text-xs font-semibold text-on-surface hover:border-primary/40 hover:text-primary transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${pricingSyncing ? 'animate-spin' : ''}`} />
              <span>{pricingSyncing ? 'Syncing prices…' : 'Sync prices'}</span>
            </button>
            <button
              type="button"
              onClick={clearCart}
              className="font-label text-xs font-semibold text-on-surface-variant underline hover:text-error transition-colors"
            >
              Empty bag
            </button>
          </div>
        </header>

        {pricingUpdatedNotice && (
          <div className="mt-5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs font-label text-amber-900" role="status">
            <span>{pricingUpdatedNotice}</span>
            <button type="button" onClick={dismissPricingNotice} className="font-bold underline">
              Dismiss
            </button>
          </div>
        )}

        {sizeError && (
          <div className="mt-5 flex items-center gap-2 rounded-xl border border-error/20 bg-error/10 px-4 py-3 text-xs font-label text-error" role="alert">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{sizeError}</span>
          </div>
        )}

        <div className="mt-8 grid gap-6 lg:gap-8 lg:grid-cols-[1fr_390px] xl:grid-cols-[1fr_430px] items-start">
          {/* LEFT: Cart Items */}
          <div className="space-y-4">
            {/* Select All / Deselect All Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-surface-container bg-surface-container-low px-4 py-3">
              <label className="inline-flex cursor-pointer items-center gap-2.5 select-none">
                <input
                  ref={selectAllRef}
                  type="checkbox"
                  checked={allCartItemsSelected}
                  onChange={() => {
                    setSelectionNotice('');
                    if (allCartItemsSelected) deselectAllItems();
                    else selectAllItems();
                  }}
                  aria-label={allCartItemsSelected ? 'Deselect all cart items' : 'Select all cart items'}
                  className="h-4 w-4 rounded accent-[#c2652a] cursor-pointer"
                />
                <span className="font-label text-xs sm:text-sm font-semibold text-on-surface">
                  {allCartItemsSelected ? 'Deselect All' : 'Select All'}
                </span>
              </label>

              <div className="flex items-center gap-3 font-label text-xs">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-primary/10 px-2.5 py-1 font-bold text-primary">
                  <CheckSquare className="h-3.5 w-3.5" />
                  <span>{selectedItems.length} of {items.length} line{items.length === 1 ? '' : 's'} selected</span>
                </span>
                {selectedItemsCount > 0 && (
                  <span className="hidden sm:inline font-semibold text-on-surface-variant">
                    Selected: <strong className="text-on-surface">{formatINRPrice(selectedSubtotal)}</strong>
                  </span>
                )}
              </div>
            </div>

            {selectedItems.length > 0 && <BulkDiscountProgress sizeGroups={selectedSizeGroups} />}
            {items.map((item, idx) => {
              const isRemoving = removingIds.has(item.cartItemId);
              const isSelected = isItemSelected(item.cartItemId);
              const isBundle = Boolean(item.isBundle);
              const isBundleOpen = expandedBundles.has(item.cartItemId);
              const bundleThumbList = isBundle && Array.isArray(item.previewImages) ? item.previewImages.slice(0, 4) : [];
              const sizeOptions = isBundle ? [] : getAvailableSizeOptions(item);
              const currentSizeId = item.selectedSize?.id || 'A4';
              const isSpecial = !isBundle && item.pricingMode === 'SPECIAL';
              const rawMrpUnit = Number(
                item.productType === 'MERCHANDISE' ? item.originalPrice : (item.isFramed ? 0 : item.mrp)
              ) || 0;
              const mrpInfo = computeMrpDiscount(rawMrpUnit, item.unitPrice, { allowFree: false });
              const mrpLineSavings = mrpInfo.hasDiscount
                ? Number((mrpInfo.discountAmount * item.quantity).toFixed(2))
                : 0;

              return (
                <article
                  key={item.cartItemId}
                  style={{ animationDelay: `${Math.min(idx * 45, 280)}ms` }}
                  className={`flex flex-col sm:flex-row gap-4 sm:gap-5 rounded-2xl border p-4 sm:p-5 shadow-subtle hover:shadow-atelier transition-all ${
                    isSelected
                      ? (isBundle ? 'border-emerald-400 bg-surface-container-lowest ring-1 ring-emerald-200/70' : 'border-primary/45 bg-surface-container-lowest ring-1 ring-primary/15')
                      : 'border-surface-container bg-surface-container-low/55 opacity-75'
                  } ${
                    isRemoving ? 'animate-cart-item-out' : 'animate-cart-item-in'
                  }`}
                >
                  {/* Selection Checkbox */}
                  <div className="flex sm:items-center shrink-0">
                    <label className="inline-flex cursor-pointer items-center gap-2 select-none" aria-label={`Select ${item.title} for checkout`}>
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => {
                          setSelectionNotice('');
                          toggleSelectItem(item.cartItemId);
                        }}
                        className="h-4 w-4 sm:h-5 sm:w-5 rounded accent-[#c2652a] cursor-pointer"
                      />
                      <span className="font-label text-[11px] font-semibold text-on-surface-variant sm:hidden">
                        {isSelected ? 'Selected for checkout' : 'Excluded (stays in cart)'}
                      </span>
                    </label>
                  </div>

                  {/* Thumbnail / Bundle Collage */}
                  <Link
                    to={
                      item.productType === 'MERCHANDISE'
                        ? `/merchandise/${encodeURIComponent(item.slug || item.merchandiseProductId)}`
                        : (isBundle ? `/collections/${item.collectionSlug || item.bundleCollectionId}` : `/product/${item.id}`)
                    }
                    className="relative w-24 h-32 sm:w-28 sm:h-36 shrink-0 overflow-hidden rounded-xl border border-surface-container bg-surface-container self-start"
                  >
                    {isBundle && bundleThumbList.length >= 2 ? (
                      <div className="grid h-full w-full grid-cols-2 gap-0.5 p-0.5">
                        {bundleThumbList.map((src, ti) => (
                          <img key={`${src}-${ti}`} src={src} alt={`${item.title} ${ti + 1}`} className="h-full w-full object-cover rounded" />
                        ))}
                      </div>
                    ) : (
                      <img
                        src={item.image}
                        alt={item.title}
                        className="h-full w-full object-cover transition-transform duration-500 hover:scale-105"
                      />
                    )}
                    <span className={`absolute bottom-1.5 left-1.5 rounded px-1.5 py-0.5 font-label text-[9px] font-bold uppercase text-white ${
                      item.productType === 'MERCHANDISE'
                        ? 'bg-ink/88'
                        : isBundle ? 'bg-emerald-700/90' : 'bg-black/75'
                    }`}>
                      {item.productType === 'MERCHANDISE' ? 'Merch' : (isBundle ? 'Bundle' : currentSizeId)}
                    </span>
                  </Link>

                  {/* Item Details */}
                  <div className="flex-1 min-w-0 flex flex-col justify-between gap-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        {item.bengaliTitle && (
                          <p className="font-bengali text-xs sm:text-sm text-primary font-medium truncate">
                            {item.bengaliTitle}
                          </p>
                        )}
                        <Link
                          to={
                            item.productType === 'MERCHANDISE'
                              ? `/merchandise/${encodeURIComponent(item.slug || item.merchandiseProductId)}`
                              : (isBundle ? `/collections/${item.collectionSlug || item.bundleCollectionId}` : `/product/${item.id}`)
                          }
                          className="font-headline text-lg sm:text-2xl text-on-surface hover:text-primary transition-colors leading-tight block truncate"
                        >
                          {item.title}
                        </Link>
                        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                          {item.productType === 'MERCHANDISE' ? (
                            <span className="inline-flex items-center gap-1 rounded-md bg-ink/10 px-2 py-0.5 font-label text-[10px] font-bold text-ink">
                              MERCHANDISE{item.variantLabel ? ` · ${item.variantLabel}` : ''}{item.sku ? ` · ${item.sku}` : ''}
                            </span>
                          ) : isBundle ? (
                            <span className="inline-flex items-center gap-1 rounded-md bg-emerald-100 px-2 py-0.5 font-label text-[10px] font-bold text-emerald-900">
                              <Layers className="w-3 h-3" /> Collection Bundle · {item.bundleProducts?.length || item.bundleItemCount || 0} Posters
                            </span>
                          ) : isSpecial ? (
                            <span className="inline-flex items-center gap-1 rounded-md bg-amber-100 px-2 py-0.5 font-label text-[10px] font-bold text-amber-900">
                              <Sparkles className="w-3 h-3" /> Special Fixed Price
                            </span>
                          ) : (
                            <span className="rounded-md bg-primary/10 px-2 py-0.5 font-label text-[10px] font-semibold text-primary">
                              Standard Global{item.globalGroupQuantity ? ` · ${item.globalGroupQuantity} mixed ${currentSizeId}` : ''}
                            </span>
                          )}
                          {!isSpecial && !isBundle && item.bulkDiscountApplied && item.appliedTierLabel && (
                            <span className="rounded-md bg-emerald-100 px-2 py-0.5 font-label text-[10px] font-bold text-emerald-800">
                              {item.appliedTierLabel}
                            </span>
                          )}
                        </div>
                        {isBundle && Array.isArray(item.bundleProducts) && item.bundleProducts.length > 0 && (
                          <div className="mt-2">
                            <button
                              type="button"
                              onClick={() => toggleBundleExpand(item.cartItemId)}
                              className="inline-flex items-center gap-1 font-label text-[11px] font-bold text-primary hover:underline"
                            >
                              {isBundleOpen ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                              {isBundleOpen ? 'Hide included posters' : 'Show included posters'}
                            </button>
                            {isBundleOpen && (
                              <ul className="mt-1.5 rounded-xl border border-surface-container bg-surface-container-low px-3 py-2 text-xs text-on-surface space-y-1">
                                {item.bundleProducts.map((bp, bi) => (
                                  <li key={`${bp.poster_id || bi}`} className="flex items-center gap-2">
                                    {bp.image_url && <img src={bp.image_url} alt={bp.title} className="h-7 w-5 rounded object-cover" />}
                                    <span className="font-medium truncate">{bp.title}</span>
                                    {bp.bengali_title && <span className="font-bengali text-[11px] text-on-surface-variant truncate">({bp.bengali_title})</span>}
                                  </li>
                                ))}
                              </ul>
                            )}
                          </div>
                        )}
                      </div>

                      <div className="text-right shrink-0">
                        <p
                          key={`cline-${item.cartItemId}-${item.lineTotal}`}
                          className="font-headline text-xl sm:text-2xl font-semibold text-on-surface animate-price-pop"
                        >
                          {formatINRPrice(item.lineTotal ?? item.unitPrice * item.quantity)}
                        </p>
                        <p className="font-label text-[11px] text-on-surface-variant">
                          {mrpInfo.hasDiscount && (
                            <span className="inline-flex items-center gap-1 mr-1.5">
                              <span className="line-through opacity-75">MRP {formatINRPrice(mrpInfo.mrp)}</span>
                              <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[9px] font-bold text-emerald-800">
                                {mrpInfo.discountPercent}% OFF
                              </span>
                            </span>
                          )}
                          <span className={mrpInfo.hasDiscount ? 'font-semibold text-on-surface' : ''}>
                            {formatINRPrice(item.unitPrice)} each
                          </span>
                          {!mrpInfo.hasDiscount && !isSpecial && item.bulkDiscountApplied && item.regularUnitPrice > item.unitPrice && (
                            <span className="ml-1 line-through opacity-70">{formatINRPrice(item.regularUnitPrice)}</span>
                          )}
                        </p>
                        {mrpLineSavings > 0 ? (
                          <p className="font-label text-[10px] font-bold text-emerald-700 mt-0.5">
                            You Save {formatINRPrice(mrpLineSavings)}
                            {item.bulkSavings > 0 ? ` (incl. ${formatINRPrice(item.bulkSavings)} bulk)` : ''}
                          </p>
                        ) : item.bulkSavings > 0 ? (
                          <p className="font-label text-[10px] font-bold text-emerald-700 mt-0.5">
                            Saved {formatINRPrice(item.bulkSavings)}
                          </p>
                        ) : null}
                      </div>
                    </div>

                    {/* Controls row */}
                    <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-surface-container">
                      <div className="flex flex-wrap items-center gap-3">
                        {/* Edit Size (Posters only — Merchandise uses fixed selected variation) */}
                        {item.productType === 'MERCHANDISE' ? (
                          <span className="font-label text-[11px] text-on-surface-variant">
                            {item.variantLabel || 'Standard Merchandise'}
                          </span>
                        ) : sizeOptions.length > 1 ? (
                          <div className="inline-flex items-center gap-1.5" role="group" aria-label={`Select size for ${item.title}`}>
                            <span className="font-label text-[11px] text-on-surface-variant">Size:</span>
                            {sizeOptions.map((opt) => {
                              const active = opt.id === currentSizeId;
                              return (
                                <button
                                  key={opt.id}
                                  type="button"
                                  aria-pressed={active}
                                  onClick={() => {
                                    setSizeError('');
                                    const res = updateSize(item.cartItemId, opt.id);
                                    if (res && !res.success && res.error) setSizeError(res.error);
                                  }}
                                  className={`rounded-lg border px-2.5 py-1 font-label text-[11px] font-bold transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                                    active
                                      ? 'border-primary bg-primary text-on-primary shadow-xs'
                                      : 'border-surface-container bg-surface text-on-surface hover:border-primary/60'
                                  }`}
                                >
                                  {opt.name}
                                </button>
                              );
                            })}
                          </div>
                        ) : (
                          <span className="font-label text-xs text-on-surface-variant">
                            Size: <strong className="text-on-surface">{currentSizeId}</strong>
                          </span>
                        )}

                        {/* Quantity stepper */}
                        <div className="flex items-center rounded-xl border border-surface-container bg-surface-container-low p-0.5">
                          <button
                            type="button"
                            onClick={() => updateQuantity(item.cartItemId, item.quantity - 1)}
                            className="flex h-8 w-8 items-center justify-center rounded-lg text-on-surface hover:bg-surface active:scale-90 transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            aria-label="Decrease quantity"
                          >
                            <Minus className="w-3.5 h-3.5" />
                          </button>
                          <span
                            key={`cq-${item.cartItemId}-${item.quantity}`}
                            className="w-8 text-center font-label text-xs font-bold text-on-surface animate-price-pop"
                          >
                            {item.quantity}
                          </span>
                          <button
                            type="button"
                            onClick={() => updateQuantity(item.cartItemId, item.quantity + 1)}
                            className="flex h-8 w-8 items-center justify-center rounded-lg text-on-surface hover:bg-surface active:scale-90 transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            aria-label="Increase quantity"
                          >
                            <Plus className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>

                      <button
                        type="button"
                        onClick={() => handleRemoveWithAnimation(item.cartItemId)}
                        className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 font-label text-xs font-semibold text-on-surface-variant hover:bg-error/10 hover:text-error transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-error"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        <span>Remove</span>
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>

          {/* RIGHT: Sticky Order Summary */}
          <aside className="rounded-3xl border border-surface-container bg-surface-container-low p-6 shadow-subtle lg:sticky lg:top-[132px] space-y-5">
            <div>
              <h2 className="font-headline text-2xl text-on-surface">Order Summary</h2>
              <p className="font-label text-[11px] text-on-surface-variant mt-0.5">
                Standard posters combine per size. Special editions stay separate.
              </p>
            </div>

            {/* Per-Size Standard Global Breakdown */}
            {orderedGroups.length > 0 && (
              <div className="space-y-2 border-t border-surface-container pt-4">
                <p className="font-label text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">
                  Standard Global Pricing Pools
                </p>
                {orderedGroups.map((group) => {
                  const groupSubtotal = Number((group.unitPrice * group.totalQuantity).toFixed(2));
                  return (
                    <div
                      key={group.size}
                      className="rounded-xl border border-surface-container bg-surface-container-lowest p-3 space-y-1 text-xs font-label"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-on-surface">
                          {group.size} · {group.totalQuantity} poster{group.totalQuantity === 1 ? '' : 's'}
                        </span>
                        <span className="font-bold text-primary">{formatINRPrice(groupSubtotal)}</span>
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-on-surface-variant">
                        <span>{formatINRPrice(group.unitPrice)} each ({group.appliedTierLabel})</span>
                        {group.regularUnitPrice > group.unitPrice && (
                          <span className="text-emerald-700 font-semibold">
                            Save {formatINRPrice((group.regularUnitPrice - group.unitPrice) * group.totalQuantity)}
                          </span>
                        )}
                      </div>
                      {group.nextTier && (
                        <p className="text-[10px] text-primary">
                          Only {group.nextTier.quantity_needed} more {group.size} poster{group.nextTier.quantity_needed === 1 ? '' : 's'} to unlock {formatINRPrice(group.nextTier.tier_price)}/each!
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {/* Special Admin-Controlled Items Breakdown */}
            {specialItems.length > 0 && (
              <div className="space-y-2 border-t border-surface-container pt-4">
                <p className="font-label text-[10px] font-bold uppercase tracking-widest text-amber-800">
                  Special Fixed-Price Editions
                </p>
                {specialItems.map((sp) => (
                  <div
                    key={sp.cartItemId}
                    className="flex items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs font-label"
                  >
                    <span className="truncate text-amber-950">
                      {sp.title} ({sp.selectedSize?.id} × {sp.quantity})
                    </span>
                    <span className="font-bold text-amber-900 shrink-0">
                      {formatINRPrice(sp.lineTotal ?? sp.unitPrice * sp.quantity)}
                    </span>
                  </div>
                ))}
              </div>
            )}

            {/* Promo Code (Server-Validated) */}
            <div className="border-t border-surface-container pt-4">
              {coupon ? (
                <div className="flex items-center justify-between rounded-xl border border-primary/20 bg-primary/10 px-3 py-2 text-xs font-label">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-primary min-w-0">
                    <Tag className="w-3.5 h-3.5 shrink-0" />
                    <span className="truncate">
                      {coupon}
                      {couponQuote?.is_free_shipping
                        ? ' (FREE SHIPPING)'
                        : selectedDiscount > 0
                          ? ` (-${formatINRPrice(selectedDiscount)})`
                          : ''}
                    </span>
                  </span>
                  <button type="button" onClick={removeCoupon} className="text-on-surface-variant underline hover:text-error shrink-0 ml-2">
                    Remove
                  </button>
                </div>
              ) : (
                <form onSubmit={handleApplyCoupon} className="flex gap-2">
                  <input
                    type="text"
                    value={inputCoupon}
                    onChange={(e) => setInputCoupon(e.target.value)}
                    placeholder="Enter coupon code"
                    className="flex-1 rounded-xl border border-outline-variant bg-surface px-3 py-2 text-xs uppercase text-on-surface outline-none focus:border-primary"
                  />
                  <button
                    type="submit"
                    disabled={couponApplying}
                    className="rounded-xl bg-surface-container-high px-4 py-2 font-label text-xs font-semibold text-on-surface hover:bg-surface-container-highest transition-colors disabled:opacity-50"
                  >
                    {couponApplying ? 'Checking…' : 'Apply'}
                  </button>
                </form>
              )}
              {couponSuccess && !couponError && (
                <p className="mt-1.5 text-[11px] font-semibold text-emerald-700" role="status">{couponSuccess}</p>
              )}
              {couponError && (
                <p className="mt-1.5 text-[11px] text-error flex items-center gap-1" role="alert">
                  <AlertCircle className="w-3 h-3 shrink-0" /> {couponError}
                </p>
              )}
            </div>

            {/* Totals Breakdown (Total MRP -> Product Discount -> Subtotal -> Coupon -> Shipping -> Final) */}
            <dl className="space-y-2 border-t border-surface-container pt-4 text-sm font-label">
              <div className="flex justify-between text-xs text-on-surface-variant">
                <dt>Selected Items</dt>
                <dd className="font-semibold text-on-surface">{selectedItemsCount} item{selectedItemsCount === 1 ? '' : 's'}</dd>
              </div>
              {selectedMrpTotal > selectedSubtotal + 0.009 && (
                <>
                  <div className="flex justify-between text-xs text-on-surface-variant">
                    <dt>Total MRP</dt>
                    <dd>{formatINRPrice(selectedMrpTotal)}</dd>
                  </div>
                  <div className="flex justify-between text-xs text-emerald-700 font-semibold">
                    <dt>Product Discount</dt>
                    <dd>-{formatINRPrice(selectedProductDiscount)}</dd>
                  </div>
                </>
              )}
              {selectedBulkSavings > 0 && (
                <div className="flex justify-between text-xs text-emerald-700">
                  <dt>Bulk Discount (included)</dt>
                  <dd className="font-semibold">-{formatINRPrice(selectedBulkSavings)}</dd>
                </div>
              )}
              <div className="flex justify-between pt-1 border-t border-surface-container/60">
                <dt className="text-on-surface-variant">Subtotal</dt>
                <dd className="font-semibold text-on-surface">{formatINRPrice(selectedSubtotal)}</dd>
              </div>
              {selectedDiscount > 0 && (
                <div className="flex justify-between text-emerald-700 font-semibold">
                  <dt>Coupon Discount ({coupon})</dt>
                  <dd>-{formatINRPrice(selectedDiscount)}</dd>
                </div>
              )}
              <div className="flex justify-between">
                <dt className="text-on-surface-variant">Shipping</dt>
                <dd className="font-semibold text-on-surface">
                  {selectedItems.length === 0
                    ? formatINRPrice(0)
                    : selectedShipping === null
                      ? <span className="text-on-surface-variant">Calculated at checkout</span>
                      : selectedShipping === 0 ? <span className="text-secondary font-bold">FREE</span> : formatINRPrice(selectedShipping)}
                </dd>
              </div>
              <div className="flex items-baseline justify-between border-t border-surface-container pt-3">
                <dt className="font-headline text-xl font-semibold text-on-surface">Final Payable</dt>
                <dd key={`ctot-${selectedTotal}`} className="font-headline text-3xl font-bold text-primary animate-price-pop">
                  {formatINRPrice(selectedTotal)}
                </dd>
              </div>
              {selectedTotalSavings > 0 && (
                <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-center text-xs font-bold text-emerald-800">
                  You Save {formatINRPrice(selectedTotalSavings)} on this order!
                </div>
              )}
            </dl>

            {selectedItems.length === 0 && (
              <div className="rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-xs font-label text-amber-900 flex items-start gap-2" role="status">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{selectionNotice || 'Please select at least one product to continue.'}</span>
              </div>
            )}

            {unselectedCount > 0 && selectedItems.length > 0 && (
              <p className="rounded-xl border border-surface-container bg-surface-container-lowest px-3 py-2 text-[11px] font-label text-on-surface-variant text-center">
                {unselectedCount} unselected item{unselectedCount === 1 ? '' : 's'} will remain safely in your cart ({formatINRPrice(total - selectedTotal)} deferred).
              </p>
            )}

            <button
              type="button"
              onClick={handleCheckout}
              disabled={selectedItems.length === 0 || proceeding}
              className="btn-atelier-cta w-full py-3.5 px-6 rounded-xl font-label text-xs sm:text-sm font-semibold tracking-wider flex items-center justify-center gap-2 disabled:opacity-45 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
            >
              {!isAuthenticated && <Lock className="w-3.5 h-3.5 opacity-80" />}
              <span>
                {selectedItems.length === 0
                  ? 'Select Items to Checkout'
                  : proceeding
                    ? 'Opening Order Summary…'
                    : isAuthenticated
                      ? `Proceed to Checkout (${selectedItemsCount} ${selectedItemsCount === 1 ? 'Item' : 'Items'})`
                      : `Sign In & Checkout (${selectedItemsCount} ${selectedItemsCount === 1 ? 'Item' : 'Items'})`}
              </span>
              <ArrowRight className="w-4 h-4" />
            </button>

            <Link
              to="/shop"
              className="block text-center font-label text-xs font-semibold text-on-surface-variant underline hover:text-primary"
            >
              Continue Shopping
            </Link>

            <p className="flex items-center justify-center gap-1.5 font-label text-[10px] text-on-surface-variant">
              <ShieldCheck className="w-3.5 h-3.5 text-primary" />
              <span>Final total is recalculated securely by our server at checkout</span>
            </p>
          </aside>
        </div>
      </div>
    </div>
  );
}
