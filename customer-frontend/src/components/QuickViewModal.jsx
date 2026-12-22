import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Check, Heart, ShoppingBag, Sparkles, X } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { useWishlist } from '../context/WishlistContext';
import {
  evaluatePosterPricing,
  formatINRPrice,
  getAvailableSizeOptions,
  getMinOrderQuantity,
} from '../utils/posterPricing';

function QuickViewContent({ product, onClose }) {
  const { addToCart, globalPricingTable, getStandardCartQtyForSize } = useCart();
  const { toggleWishlist, isInWishlist } = useWishlist();

  const availableSizes = getAvailableSizeOptions(product);
  const initialSizeId = (availableSizes.find((s) => s.id === 'A4') || availableSizes[0])?.id || 'A4';

  const [selectedSizeId, setSelectedSizeId] = useState(initialSizeId);
  const [added, setAdded] = useState(false);
  const [imageFailed, setImageFailed] = useState(false);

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

  const isFavorited = isInWishlist(product.id);
  const isSpecialPricing = product.pricingMode === 'SPECIAL';
  const selectedSize = availableSizes.find((s) => s.id === selectedSizeId) || availableSizes[0];
  const minQty = getMinOrderQuantity(product, selectedSize?.id || 'A4');
  const pricing = evaluatePosterPricing(product, selectedSize?.id || 'A4', minQty, {
    globalPricingTable,
    extraCartQty: isSpecialPricing ? 0 : getStandardCartQtyForSize(selectedSize?.id || 'A4'),
  });

  const handleAdd = () => {
    if (!selectedSize) return;
    const res = addToCart(product, {
      size: selectedSize,
      quantity: minQty,
      openDrawer: false,
      showToast: true,
    });
    if (res?.success) {
      setAdded(true);
      setTimeout(() => setAdded(false), 1600);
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

      <div className="relative z-10 max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-3xl border border-surface-container bg-surface shadow-2xl animate-in zoom-in-95">
        <button
          type="button"
          onClick={onClose}
          aria-label="Close quick view"
          className="absolute right-3 top-3 z-20 flex h-9 w-9 items-center justify-center rounded-full border border-surface-container bg-surface/90 text-on-surface-variant backdrop-blur-sm transition-colors hover:bg-surface hover:text-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="grid grid-cols-1 md:grid-cols-12">
          {/* Left Artwork Frame */}
          <div className="flex items-center justify-center bg-surface-container-low p-5 paper-grain sm:p-7 md:col-span-5">
            <div className="relative aspect-[3/4] w-full max-w-[260px] overflow-hidden rounded-xl border border-white/80 bg-surface-container shadow-gallery">
              {product.image && !imageFailed ? (
                <img
                  src={product.image}
                  alt={product.imageAlt || product.title}
                  className="h-full w-full object-cover"
                  onError={() => setImageFailed(true)}
                />
              ) : (
                <div className="flex h-full w-full items-center justify-center px-4 text-center text-xs text-on-surface-variant">
                  Artwork unavailable
                </div>
              )}
              {isSpecialPricing && (
                <span className="absolute left-2.5 top-2.5 inline-flex items-center gap-1 rounded-full bg-gold-dark/90 px-2.5 py-1 font-label text-[10px] font-bold uppercase tracking-wider text-white shadow-sm">
                  <Sparkles className="h-3 w-3" /> Special Edition
                </span>
              )}
            </div>
          </div>

          {/* Right Info & Actions */}
          <div className="flex flex-col justify-between gap-5 p-5 sm:p-7 md:col-span-7">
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
                <p className="line-clamp-3 font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
                  {product.synopsis || product.description}
                </p>
              )}

              {/* Live Price Display */}
              <div className="rounded-2xl border border-surface-container bg-surface-container-low/80 p-3.5">
                <div className="flex items-baseline justify-between gap-2">
                  <div>
                    <span
                      key={`qv-price-${selectedSize?.id}-${pricing.unitPrice}`}
                      className="inline-block font-headline text-3xl font-semibold text-on-surface animate-price-pop"
                    >
                      {formatINRPrice(pricing.unitPrice)}
                    </span>
                    <span className="ml-1.5 font-label text-xs text-on-surface-variant">
                      / {selectedSize?.name || 'A4'}
                    </span>
                  </div>
                  {pricing.bulkDiscountApplied && pricing.regularUnitPrice > pricing.unitPrice && (
                    <span className="font-label text-xs text-on-surface-variant line-through">
                      {formatINRPrice(pricing.regularUnitPrice)}
                    </span>
                  )}
                </div>
                <p className="mt-1 font-label text-[11px] text-on-surface-variant">
                  {isSpecialPricing
                    ? 'Fixed edition price · Unframed print'
                    : pricing.bulkDiscountApplied
                      ? `${pricing.appliedTierLabel} applied across standard ${selectedSize?.id} posters`
                      : 'Mix & match standard designs of the same size for bulk discounts'}
                </p>
              </div>

              {/* Size Picker */}
              <div className="space-y-2">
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
                    const sPrice = evaluatePosterPricing(product, size.id, 1, {
                      globalPricingTable,
                      extraCartQty: isSpecialPricing ? 0 : getStandardCartQtyForSize(size.id),
                    });
                    return (
                      <button
                        key={size.id}
                        type="button"
                        role="radio"
                        aria-checked={active}
                        onClick={() => setSelectedSizeId(size.id)}
                        className={`size-card-atelier rounded-xl border px-2 py-2.5 text-center focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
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
                          {formatINRPrice(sPrice.unitPrice)}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Action Buttons */}
            <div className="space-y-2.5 pt-2">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleAdd}
                  disabled={!selectedSize}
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
                      <span>Add {selectedSize?.name || ''} to Bag</span>
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={() => toggleWishlist(product)}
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
 * compare sizes, save to wishlist, or add to bag without leaving the listing.
 */
export default function QuickViewModal({ product, onClose }) {
  if (!product) return null;
  return <QuickViewContent key={product.id} product={product} onClose={onClose} />;
}
