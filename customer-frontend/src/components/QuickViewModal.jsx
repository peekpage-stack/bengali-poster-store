import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Check, Heart, Minus, Plus, ShoppingBag, Sparkles, X, Zap } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useWishlist } from '../context/WishlistContext';
import { FRAME_FINISHES, MAT_OPTIONS, productsApi, resolveMediaUrl } from '../services/api';
import {
  computeMrpDiscount,
  evaluatePosterPricing,
  formatINRPrice,
  formatTierLabel,
  getAvailableSizeOptions,
  getMinOrderQuantity,
} from '../utils/posterPricing';

function QuickViewContent({ product, collectionId = null, collectionName = '', onClose }) {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { addToCart, startBuyNow, globalPricingTable, getStandardCartQtyForSize } = useCart();
  const { toggleWishlist, isInWishlist } = useWishlist();

  const effectiveCollectionId = collectionId || product.collectionPricing?.collection_id || null;
  const effectiveCollectionName = collectionName || product.collectionPricing?.collection_name || '';

  const fallbackSizes = getAvailableSizeOptions(product);
  const initialSizeId = (fallbackSizes.find((s) => s.id === 'A4') || fallbackSizes[0])?.id || 'A4';

  const [purchaseOptions, setPurchaseOptions] = useState(null);
  const [selectedSizeId, setSelectedSizeId] = useState(initialSizeId);
  const [isFramed, setIsFramed] = useState(false);
  const [quantity, setQuantity] = useState(() => getMinOrderQuantity(product, initialSizeId));
  const [serverQuote, setServerQuote] = useState(null);
  const [added, setAdded] = useState(false);
  const [buyingNow, setBuyingNow] = useState(false);
  const [actionError, setActionError] = useState('');
  const [failedImageSrc, setFailedImageSrc] = useState(null);
  const [loadingImageSrc, setLoadingImageSrc] = useState(null);

  // Fetch authoritative size & frame pricing options from Django backend
  useEffect(() => {
    let active = true;
    productsApi.getPurchaseOptions(product.id, effectiveCollectionId)
      .then((opts) => {
        if (!active || !opts) return;
        setPurchaseOptions(opts);
        const sizes = Array.isArray(opts.sizes) ? opts.sizes : [];
        const matched = sizes.find((s) => s.size === initialSizeId) || sizes[0];
        if (matched && !matched.allow_unframed && matched.allow_framed) {
          setIsFramed(true);
        }
      })
      .catch(() => {
        // Fallback to product payload fields if purchase-options endpoint fails
      });
    return () => { active = false; };
  }, [product.id, initialSizeId, effectiveCollectionId]);

  useEffect(() => {
    const handleKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', handleKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', handleKey);
    };
  }, [onClose]);

  const isFavorited = isInWishlist(product.id, 'poster');
  const isSpecialPricing = product.pricingMode === 'SPECIAL';
  const backendSizes = Array.isArray(purchaseOptions?.sizes) && purchaseOptions.sizes.length > 0
    ? purchaseOptions.sizes
    : null;
  const availableSizes = backendSizes
    ? backendSizes.map((s) => ({
        id: s.size,
        name: s.name || s.size,
        dimensions: s.dimensions || '',
        basePrice: Number(s.unframed_price) || 0,
        framedPrice: Number(s.framed_price) || 0,
        framePrice: Number(s.frame_price) || 0,
        allowUnframed: s.allow_unframed !== false,
        allowFramed: s.allow_framed !== false,
        frameTypeName: s.frame_type_name || purchaseOptions?.default_frame_type || 'Standard Frame',
        isPopular: Boolean(s.is_popular),
      }))
    : fallbackSizes.map((s) => ({
        ...s,
        allowUnframed: product.allowUnframed !== false,
        allowFramed: product.allowFramed !== false,
        framedPrice: Number(s.basePrice) || 0,
        framePrice: 0,
        frameTypeName: 'Standard Frame',
      }));

  const selectedSize = availableSizes.find((s) => s.id === selectedSizeId) || availableSizes[0];
  const allowUnframed = selectedSize?.allowUnframed !== false;
  const allowFramed = selectedSize?.allowFramed !== false;
  const effectiveIsFramed = isFramed && allowFramed ? true : (!allowUnframed && allowFramed);
  const minQty = getMinOrderQuantity(product, selectedSize?.id || 'A4');
  const activeProfileId = product?.pricingProfileId ?? null;
  const extraCartQty = isSpecialPricing ? 0 : getStandardCartQtyForSize(selectedSize?.id || 'A4', null, activeProfileId);

  // Fetch authoritative live quote from backend for QuickView (supports both unframed & framed + quantity tiers!)
  useEffect(() => {
    if (!product?.id || !selectedSize?.id) return undefined;
    let active = true;
    const timer = setTimeout(() => {
      productsApi.calculatePrice({
        posterId: product.id,
        size: selectedSize.id,
        quantity,
        cartSizeQuantity: extraCartQty,
        isFramed: effectiveIsFramed,
        frameType: effectiveIsFramed ? (selectedSize.frameTypeName || 'Standard Frame') : 'None',
        collectionId: effectiveCollectionId || null,
      })
        .then((q) => {
          if (active) setServerQuote(q);
        })
        .catch(() => {
          if (active) setServerQuote(null);
        });
    }, 100);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [product?.id, selectedSize?.id, selectedSize?.frameTypeName, quantity, extraCartQty, effectiveIsFramed, effectiveCollectionId]);

  const unframedPricing = evaluatePosterPricing(product, selectedSize?.id || 'A4', quantity, {
    globalPricingTable,
    extraCartQty,
    isFramed: false,
  });
  const framedPricing = evaluatePosterPricing(product, selectedSize?.id || 'A4', quantity, {
    globalPricingTable,
    extraCartQty,
    isFramed: true,
  });
  const unframedUnitPrice = backendSizes && Number(selectedSize?.basePrice) > 0 && unframedPricing.bulkDiscountApplied === false
    ? Number(selectedSize.basePrice)
    : unframedPricing.unitPrice;
  const framedUnitPrice = framedPricing.unitPrice > 0
    ? framedPricing.unitPrice
    : (backendSizes && Number(selectedSize?.framedPrice) > 0
      ? Number(selectedSize.framedPrice)
      : Number(unframedUnitPrice) + Number(selectedSize?.framePrice || 0));
  const quoteMatches = (
    serverQuote
    && Number(serverQuote.poster_id) === Number(product.id)
    && serverQuote.size === selectedSize?.id
    && Number(serverQuote.quantity) === Number(quantity)
    && Boolean(serverQuote.is_framed) === Boolean(effectiveIsFramed)
  );
  const displayUnitPrice = quoteMatches
    ? Number(serverQuote.unit_price)
    : (effectiveIsFramed ? framedUnitPrice : unframedUnitPrice);
  const displayRegularUnitPrice = quoteMatches
    ? Number(serverQuote.regular_unit_price)
    : (effectiveIsFramed ? framedPricing.regularUnitPrice : unframedPricing.regularUnitPrice);
  const displayDiscountApplied = quoteMatches
    ? Boolean(serverQuote.bulk_discount_applied)
    : (effectiveIsFramed ? framedPricing.bulkDiscountApplied : unframedPricing.bulkDiscountApplied);
  const displaySavings = quoteMatches
    ? Number(serverQuote.savings)
    : (effectiveIsFramed ? framedPricing.savings : unframedPricing.savings);

  const unframedImg = resolveMediaUrl(purchaseOptions?.image_url || product.image || '');
  const framedImg = resolveMediaUrl(purchaseOptions?.framed_image_url || product.framedImage || '');
  const hasFramedPreview = Boolean(framedImg);
  const activeDisplayImage = effectiveIsFramed ? framedImg : unframedImg;
  const imageFailed = Boolean(activeDisplayImage && failedImageSrc === activeDisplayImage);
  const imageLoading = Boolean(activeDisplayImage && !imageFailed && loadingImageSrc !== activeDisplayImage);

  const handleSizeSelect = (size) => {
    setSelectedSizeId(size.id);
    if (isFramed && !size.allowFramed && size.allowUnframed) setIsFramed(false);
    if (!isFramed && !size.allowUnframed && size.allowFramed) setIsFramed(true);
    const nextMin = getMinOrderQuantity(product, size.id);
    setQuantity((prev) => Math.max(nextMin, prev));
    setActionError('');
  };

  const isOutOfStock = product.stock !== undefined && product.stock !== null && Number(product.stock) <= 0;
  const maxQty = product.stock !== undefined && product.stock !== null && Number(product.stock) > 0
    ? Math.min(500, Number(product.stock))
    : 500;
  const safeQuantity = Math.max(minQty, Math.min(maxQty, quantity));

  const buildSelectionOptions = () => {
    const frameName = selectedSize.frameTypeName || 'Standard Frame';
    return {
      size: selectedSize,
      frame: effectiveIsFramed
        ? { id: frameName, name: frameName, price: Number(selectedSize.framePrice || 0) }
        : FRAME_FINISHES[0],
      mat: MAT_OPTIONS[0],
      isFramed: effectiveIsFramed,
      framePrice: effectiveIsFramed ? Number(selectedSize.framePrice || 0) : 0,
      collectionId: effectiveCollectionId,
      collectionName: effectiveCollectionName,
      pricingSource: effectiveCollectionId ? 'COLLECTION' : undefined,
      unitPriceOverride: effectiveCollectionId ? displayUnitPrice : undefined,
      appliedTierLabel: effectiveCollectionName ? `Collection: ${effectiveCollectionName}` : undefined,
      imageOverride: effectiveIsFramed ? (framedImg || unframedImg) : unframedImg,
      quantity: safeQuantity,
    };
  };

  const handleAdd = () => {
    if (!selectedSize || isOutOfStock) return;
    setActionError('');
    const res = addToCart(product, {
      ...buildSelectionOptions(),
      openDrawer: false,
      showToast: true,
    });
    if (res?.success) {
      setAdded(true);
      setTimeout(() => setAdded(false), 1600);
    } else if (res?.error) {
      setActionError(res.error);
    }
  };

  const handleBuyNow = () => {
    if (!selectedSize || buyingNow || isOutOfStock) return;
    setActionError('');
    setBuyingNow(true);
    const res = startBuyNow(product, buildSelectionOptions());
    if (!res?.success) {
      setBuyingNow(false);
      setActionError(res?.error || 'Could not start Buy Now checkout.');
      return;
    }
    onClose?.();
    if (!isAuthenticated) {
      navigate('/login?redirect=/checkout', { state: { from: '/checkout', buyNow: true } });
    } else {
      navigate('/checkout');
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby="quick-view-title"
    >
      <div
        className="fixed inset-0 bg-ink/55 backdrop-blur-sm animate-backdrop-in"
        onClick={onClose}
        aria-hidden="true"
      />

      <div className="relative z-10 max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-3xl border border-outline-variant/70 bg-surface shadow-2xl animate-in zoom-in-95">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close quick view"
          className="absolute right-3 top-3 z-20 flex h-9 w-9 items-center justify-center rounded-full border border-surface-container bg-surface/90 text-on-surface-variant backdrop-blur-sm transition-colors hover:bg-surface hover:text-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="grid grid-cols-1 md:grid-cols-12">
          {/* Left Artwork Preview (exact admin-uploaded Unframed or Framed image; ZERO artificial borders) */}
          <div className="flex items-center justify-center bg-surface-container-low p-5 paper-grain sm:p-7 md:col-span-5">
            <div className="relative aspect-[3/4] w-full max-w-[280px] overflow-hidden rounded-xl bg-surface-container shadow-gallery">
              {effectiveIsFramed && !hasFramedPreview ? (
                <div className="flex h-full w-full flex-col items-center justify-center gap-2 px-5 text-center">
                  <p className="font-label text-xs font-semibold text-on-surface">
                    Framed product preview is currently unavailable.
                  </p>
                  <p className="font-label text-[10px] text-on-surface-variant">
                    Your selected framed price still applies.
                  </p>
                </div>
              ) : activeDisplayImage && !imageFailed ? (
                <>
                  {imageLoading && (
                    <div className="absolute inset-0 flex items-center justify-center bg-surface-container animate-pulse" aria-hidden="true">
                      <span className="font-label text-[11px] text-on-surface-variant">Loading preview…</span>
                    </div>
                  )}
                  <img
                    key={activeDisplayImage}
                    src={activeDisplayImage}
                    alt={`${product.imageAlt || product.title}${effectiveIsFramed ? ' (Framed)' : ' (Unframed)'}`}
                    className={`h-full w-full object-contain transition-opacity duration-300 ${imageLoading ? 'opacity-0' : 'opacity-100'}`}
                    onLoad={() => setLoadingImageSrc(activeDisplayImage)}
                    onError={() => {
                      setFailedImageSrc(activeDisplayImage);
                      setLoadingImageSrc(activeDisplayImage);
                    }}
                  />
                </>
              ) : (
                <div className="flex h-full w-full items-center justify-center px-4 text-center text-xs text-on-surface-variant">
                  {effectiveIsFramed ? 'Framed product preview is currently unavailable.' : 'Artwork unavailable'}
                </div>
              )}
              <span className="absolute bottom-2.5 right-2.5 rounded-full bg-ink/80 px-2.5 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider text-white backdrop-blur-sm">
                {effectiveIsFramed ? 'Framed' : 'Unframed'}
              </span>
              {Array.isArray(product.badges) && product.badges.length > 0 ? (
                <span className="absolute left-2.5 top-2.5 inline-flex items-center gap-1 rounded-full bg-gold-dark/90 px-2.5 py-1 font-label text-[10px] font-bold uppercase tracking-wider text-white shadow-sm">
                  <Sparkles className="h-3 w-3" /> {product.badges[0]}
                </span>
              ) : isSpecialPricing && (
                <span className="absolute left-2.5 top-2.5 inline-flex items-center gap-1 rounded-full bg-gold-dark/90 px-2.5 py-1 font-label text-[10px] font-bold uppercase tracking-wider text-white shadow-sm">
                  <Sparkles className="h-3 w-3" /> Special Edition
                </span>
              )}
            </div>
          </div>

          {/* Right Info & Actions */}
          <div className="flex flex-col justify-between gap-4 p-5 sm:p-7 md:col-span-7">
            <div className="space-y-3">
              {product.categoryDisplay && (
                <span className="atelier-badge bg-secondary-container/80 px-2.5 py-1 text-on-surface">
                  {product.categoryDisplay}
                </span>
              )}

              <div>
                <h2
                  id="quick-view-title"
                  className="pr-8 font-headline text-2xl font-normal leading-tight text-on-surface sm:text-3xl"
                >
                  {product.title}
                </h2>
                {product.bengaliTitle && (
                  <p className="mt-1 font-bengali text-sm text-primary sm:text-base">
                    {product.bengaliTitle}
                  </p>
                )}
              </div>

              {(product.synopsis || product.description) && (
                <p className="line-clamp-2 font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
                  {product.synopsis || product.description}
                </p>
              )}

              {/* Live Price Display */}
              <div className="rounded-2xl border border-surface-container bg-surface-container-low/80 p-3.5">
                <div className="flex items-baseline justify-between gap-2">
                  <div>
                    <span
                      key={`qv-price-${selectedSize?.id}-${effectiveIsFramed}-${displayUnitPrice}`}
                      className="inline-block font-headline text-3xl font-semibold text-on-surface animate-price-pop"
                    >
                      {formatINRPrice(displayUnitPrice)}
                    </span>
                    <span className="ml-1.5 font-label text-xs text-on-surface-variant">
                      / {selectedSize?.name || 'A4'} · {effectiveIsFramed ? 'Framed' : 'Unframed'}
                    </span>
                  </div>
                  {(() => {
                    const mrpInfo = !effectiveIsFramed
                      ? computeMrpDiscount(product.mrp, displayUnitPrice, { allowFree: true })
                      : { hasDiscount: false, mrp: null, discountPercentage: 0 };
                    const showMrp = mrpInfo.hasDiscount;
                    const strikeVal = showMrp ? mrpInfo.mrp : (displayDiscountApplied && displayRegularUnitPrice > displayUnitPrice ? displayRegularUnitPrice : 0);
                    const discPct = mrpInfo.discountPercentage;
                    if (!strikeVal) return null;
                    return (
                      <div className="flex items-center gap-1.5 shrink-0">
                        <span className="font-label text-xs text-on-surface-variant line-through">
                          {showMrp ? `MRP: ${formatINRPrice(strikeVal)}` : formatINRPrice(strikeVal)}
                        </span>
                        {showMrp && discPct > 0 && (
                          <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 font-label text-[9px] font-bold uppercase text-emerald-800">
                            {discPct}% OFF
                          </span>
                        )}
                      </div>
                    );
                  })()}
                </div>
                <p className="mt-1 font-label text-[11px] text-on-surface-variant">
                  {displaySavings > 0 ? (
                    <span className="font-bold text-emerald-700">
                      Total {formatINRPrice(displayUnitPrice * quantity)} · You save {formatINRPrice(displaySavings)}
                    </span>
                  ) : effectiveIsFramed
                    ? `${selectedSize?.frameTypeName || 'Standard Frame'} included · Validated at checkout`
                    : isSpecialPricing
                      ? 'Fixed edition price · Unframed print'
                      : unframedPricing.bulkDiscountApplied
                        ? `${unframedPricing.appliedTierLabel} applied across standard ${selectedSize?.id} posters`
                        : 'Mix & match standard designs of the same size for bulk discounts'}
                </p>
                {!isSpecialPricing && unframedPricing.tiers?.length > 0 && (
                  <div className="mt-2 pt-2 border-t border-surface-container/70 space-y-1.5">
                    <div className="flex flex-wrap gap-1.5">
                      {unframedPricing.tiers.map((tier, idx) => {
                        const min = Number(tier.min_quantity);
                        const max = tier.max_quantity == null ? null : Number(tier.max_quantity);
                        const combined = quantity + extraCartQty;
                        const active = combined >= min && (max === null || combined <= max);
                        return (
                          <button
                            key={`qv-tier-${idx}`}
                            type="button"
                            onClick={() => setQuantity(Math.max(minQty, min - extraCartQty))}
                            className={`rounded-lg border px-2 py-1 text-[10px] font-label transition-colors ${
                              active
                                ? 'border-primary bg-primary/10 text-primary font-bold'
                                : 'border-surface-container bg-surface text-on-surface-variant hover:border-primary/40'
                            }`}
                          >
                            {formatTierLabel(tier)}: {formatINRPrice(tier.tier_price ?? tier.price_per_poster)}
                          </button>
                        );
                      })}
                    </div>
                    {unframedPricing.nextTier ? (
                      <p className="font-label text-[10px] font-semibold text-primary">
                        Add {unframedPricing.nextTier.quantity_needed} more to unlock {formatINRPrice(unframedPricing.nextTier.tier_price)}/poster!
                      </p>
                    ) : displayDiscountApplied ? (
                      <p className="font-label text-[10px] font-bold text-emerald-700">
                        Congratulations! You&rsquo;ve unlocked our best bulk price!
                      </p>
                    ) : null}
                  </div>
                )}
              </div>

              {/* Frame Selection (Unframed / Framed) */}
              {(allowUnframed || allowFramed) && (
                <div className="space-y-1.5">
                  <span className="block font-label text-[11px] font-bold uppercase tracking-wider text-on-surface">
                    Frame Option
                  </span>
                  <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Select frame option">
                    {allowUnframed && (
                      <button
                        type="button"
                        role="radio"
                        aria-checked={!effectiveIsFramed}
                        onClick={() => setIsFramed(false)}
                        className={`rounded-xl border px-3 py-2.5 text-left transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                          !effectiveIsFramed
                            ? 'border-primary bg-primary/10 text-on-surface ring-1 ring-primary'
                            : 'border-surface-container bg-surface-container-lowest text-on-surface-variant hover:border-primary/40'
                        }`}
                      >
                        <span className="block font-label text-xs font-bold text-on-surface">Unframed</span>
                        <span className="block font-label text-[11px] font-semibold text-primary">
                          {formatINRPrice(unframedUnitPrice)}
                        </span>
                      </button>
                    )}
                    {allowFramed && (
                      <button
                        type="button"
                        role="radio"
                        aria-checked={effectiveIsFramed}
                        onClick={() => setIsFramed(true)}
                        className={`rounded-xl border px-3 py-2.5 text-left transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                          effectiveIsFramed
                            ? 'border-primary bg-primary/10 text-on-surface ring-1 ring-primary'
                            : 'border-surface-container bg-surface-container-lowest text-on-surface-variant hover:border-primary/40'
                        }`}
                      >
                        <span className="block font-label text-xs font-bold text-on-surface">Framed</span>
                        <span className="block font-label text-[11px] font-semibold text-primary">
                          {formatINRPrice(framedUnitPrice)}
                        </span>
                      </button>
                    )}
                  </div>
                </div>
              )}

              {/* Size Picker */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between font-label text-[11px]">
                  <span className="font-bold uppercase tracking-wider text-on-surface">
                    Select Size
                  </span>
                  {selectedSize?.dimensions && (
                    <span className="text-on-surface-variant">{selectedSize.dimensions}</span>
                  )}
                </div>
                <div
                  className="grid grid-cols-3 gap-2"
                  role="radiogroup"
                  aria-label="Select poster size"
                >
                  {availableSizes.map((size) => {
                    const active = size.id === selectedSize?.id;
                    const sPriceBase = evaluatePosterPricing(product, size.id, 1, {
                      globalPricingTable,
                      extraCartQty: isSpecialPricing ? 0 : getStandardCartQtyForSize(size.id),
                    });
                    const sizeDisplay = effectiveIsFramed && size.allowFramed
                      ? (Number(size.framedPrice) > 0 ? Number(size.framedPrice) : sPriceBase.unitPrice + Number(size.framePrice || 0))
                      : (backendSizes && Number(size.basePrice) > 0 && !sPriceBase.bulkDiscountApplied ? Number(size.basePrice) : sPriceBase.unitPrice);
                    return (
                      <button
                        key={size.id}
                        type="button"
                        role="radio"
                        aria-checked={active}
                        onClick={() => handleSizeSelect(size)}
                        className={`size-card-atelier rounded-xl border px-2 py-2 text-center focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                          active
                            ? 'border-primary text-on-primary'
                            : 'border-surface-container bg-surface-container-lowest text-on-surface hover:border-primary/50'
                        }`}
                      >
                        <span className="block font-headline text-sm font-bold leading-none">
                          {size.name}
                        </span>
                        <span
                          className={`mt-1 block font-label text-[11px] font-semibold ${
                            active ? 'text-on-primary/90' : 'text-on-surface-variant'
                          }`}
                        >
                          {formatINRPrice(sizeDisplay)}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Quantity & Action Buttons */}
            <div className="space-y-2.5 pt-2">
              {actionError && (
                <p className="rounded-lg border border-error/20 bg-error/10 px-3 py-1.5 font-label text-xs text-error" role="alert">
                  {actionError}
                </p>
              )}
              <div className="flex items-center justify-between gap-3">
                <span className="font-label text-[11px] font-bold uppercase tracking-wider text-on-surface">
                  Quantity
                </span>
                <div className="flex items-center rounded-xl border border-surface-container bg-surface-container-low p-0.5">
                  <button
                    type="button"
                    onClick={() => setQuantity(Math.max(minQty, safeQuantity - 1))}
                    disabled={safeQuantity <= minQty || isOutOfStock}
                    aria-label="Decrease quantity"
                    className="flex h-8 w-8 items-center justify-center rounded-lg text-on-surface hover:bg-surface disabled:opacity-40"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                  <span className="w-9 text-center font-label text-xs font-bold text-on-surface">
                    {safeQuantity}
                  </span>
                  <button
                    type="button"
                    onClick={() => setQuantity(Math.min(maxQty, safeQuantity + 1))}
                    disabled={safeQuantity >= maxQty || isOutOfStock}
                    aria-label="Increase quantity"
                    className="flex h-8 w-8 items-center justify-center rounded-lg text-on-surface hover:bg-surface disabled:opacity-40"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleAdd}
                  disabled={!selectedSize || isOutOfStock}
                  className={`btn-atelier-cta flex flex-1 items-center justify-center gap-2 rounded-xl px-5 py-3 font-label text-xs font-semibold tracking-wider disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 sm:text-sm ${
                    added ? 'btn-atelier-success' : ''
                  }`}
                >
                  {added ? (
                    <>
                      <Check className="h-4 w-4 animate-price-pop" />
                      <span>Added to Bag!</span>
                    </>
                  ) : (
                    <>
                      <ShoppingBag className="h-4 w-4" />
                      <span>{isOutOfStock ? 'Out of Stock' : `Add ${selectedSize?.name || ''} (${effectiveIsFramed ? 'Framed' : 'Unframed'})`}</span>
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => toggleWishlist(product, 'poster')}
                  aria-pressed={isFavorited}
                  aria-label={isFavorited ? `Remove ${product.title} from wishlist` : `Save ${product.title} to wishlist`}
                  className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                    isFavorited
                      ? 'border-tertiary bg-tertiary text-white'
                      : 'border-outline-variant bg-surface-container-lowest text-on-surface hover:border-tertiary hover:text-tertiary'
                  }`}
                >
                  <Heart className={`h-4 w-4 ${isFavorited ? 'fill-current animate-heart-pop' : ''}`} />
                </button>
              </div>

              <button
                type="button"
                onClick={handleBuyNow}
                disabled={!selectedSize || isOutOfStock || buyingNow}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-ink bg-ink px-5 py-3 font-label text-xs font-semibold tracking-wider text-surface transition-all hover:bg-primary hover:border-primary active:scale-[0.99] disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 sm:text-sm"
              >
                <Zap className="h-4 w-4" />
                <span>
                  {isOutOfStock
                    ? 'Out of Stock'
                    : buyingNow
                      ? 'Redirecting to Checkout…'
                      : `Buy Now · ${formatINRPrice(displayUnitPrice * safeQuantity)}`}
                </span>
              </button>

              <Link
                to={`/product/${product.id}`}
                onClick={onClose}
                className="btn-atelier-secondary flex w-full items-center justify-center gap-2 rounded-xl px-4 py-2.5 font-label text-xs font-semibold"
              >
                <span>Open Full Gallery Page</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

/**
 * Gallery-style Quick View dialog allowing customers to preview a poster,
 * select Unframed or Framed with live pricing & image preview, compare sizes,
 * save to wishlist, or add to bag without leaving the listing.
 */
export default function QuickViewModal({ product, collectionId = null, collectionName = '', onClose }) {
  if (!product) return null;
  return (
    <QuickViewContent
      key={`${product.id}-${collectionId || 'std'}`}
      product={product}
      collectionId={collectionId}
      collectionName={collectionName}
      onClose={onClose}
    />
  );
}
