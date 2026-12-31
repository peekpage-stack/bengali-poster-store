import { memo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Heart, ShoppingBag, Check, Package, Zap } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useWishlist } from '../context/WishlistContext';
import { computeMrpDiscount, formatINRPrice } from '../utils/posterPricing';

const MerchandiseCard = memo(function MerchandiseCard({ product }) {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { addMerchandiseToCart, startMerchandiseBuyNow } = useCart();
  const { toggleWishlist, isInWishlist } = useWishlist();
  const [added, setAdded] = useState(false);
  const [heartKey, setHeartKey] = useState(0);
  const [imgFailed, setImgFailed] = useState(false);

  if (!product) return null;

  const isOutOfStock = !product.inStock || Number(product.effectiveStock) <= 0;
  const isFavorited = isInWishlist(product.id, 'merchandise');
  const hasVariants = Boolean(product.hasVariants && Array.isArray(product.variants) && product.variants.length > 0);
  const detailUrl = `/merchandise/${encodeURIComponent(product.slug || product.id)}`;
  const minPrice = Number(product.priceRange?.min ?? product.sellingPrice ?? product.price) || 0;
  const maxPrice = Number(product.priceRange?.max ?? product.sellingPrice ?? product.price) || minPrice;
  const showRange = maxPrice > minPrice + 0.01;
  const mrpInfo = !showRange
    ? computeMrpDiscount(product.originalPrice, minPrice, { allowFree: true })
    : { hasDiscount: false, mrp: null, discountAmount: 0, discountPercentage: 0, isInvalidPricing: false };
  const rawOriginal = mrpInfo.mrp || 0;
  const hasValidDiscount = mrpInfo.hasDiscount;
  const discountPct = mrpInfo.discountPercentage;
  const saveAmt = mrpInfo.discountAmount;
  const primaryCategory = product.categoryDetails?.[0]?.name || 'Merchandise';

  const handleQuickAdd = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (isOutOfStock) return;
    if (hasVariants) {
      navigate(detailUrl);
      return;
    }
    const res = addMerchandiseToCart(product, { quantity: 1 });
    if (res?.success) {
      setAdded(true);
      setTimeout(() => setAdded(false), 1600);
    }
  };

  const handleBuyNow = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (isOutOfStock) return;
    if (hasVariants) {
      navigate(detailUrl);
      return;
    }
    const res = startMerchandiseBuyNow(product, { quantity: 1 });
    if (!res?.success) return;
    if (!isAuthenticated) {
      navigate('/login?redirect=/checkout', { state: { from: '/checkout', buyNow: true } });
    } else {
      navigate('/checkout');
    }
  };

  const handleWishlistClick = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setHeartKey((k) => k + 1);
    toggleWishlist(product, 'merchandise');
  };

  return (
    <article className="atelier-card group relative flex h-full min-w-0 flex-col overflow-hidden rounded-2xl hover:-translate-y-1">
      <Link
        to={detailUrl}
        className="relative block overflow-hidden bg-surface-container-low p-2.5 sm:p-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
      >
        <div className="relative aspect-square w-full overflow-hidden rounded-xl bg-surface-container ring-1 ring-black/5">
          {product.image && !imgFailed ? (
            <img
              src={product.image}
              alt={product.title}
              width={300}
              height={300}
              loading="lazy"
              decoding="async"
              onError={() => setImgFailed(true)}
              className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.06]"
            />
          ) : (
            <div className="flex h-full w-full flex-col items-center justify-center gap-2 text-on-surface-variant">
              <Package className="h-8 w-8 opacity-40" />
              <span className="text-[11px] font-label">Image coming soon</span>
            </div>
          )}

          {/* Product Type & Merch Badges */}
          <div className="absolute left-2 top-2 flex flex-col items-start gap-1 max-w-[70%]">
            <span className="rounded-full bg-ink/88 px-2 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider text-surface shadow-sm backdrop-blur-sm">
              MERCHANDISE
            </span>
            {hasValidDiscount && discountPct > 0 && (
              <span className="rounded-full bg-emerald-700 px-2 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider text-white shadow-sm">
                {discountPct}% OFF
              </span>
            )}
            {Array.isArray(product.badges) && product.badges[0] && (
              <span className="rounded-full bg-gold-dark/90 px-2 py-0.5 font-label text-[8px] font-bold uppercase tracking-wider text-white shadow-sm">
                {product.badges[0]}
              </span>
            )}
          </div>

          {/* Floating Wishlist Button */}
          <button
            type="button"
            onClick={handleWishlistClick}
            aria-pressed={isFavorited}
            aria-label={isFavorited ? `Remove ${product.title} from wishlist` : `Save ${product.title} to wishlist`}
            className={`absolute right-2 top-2 flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full shadow-sm transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
              isFavorited
                ? 'bg-tertiary text-white'
                : 'bg-surface-container-lowest/90 text-on-surface backdrop-blur-md hover:bg-surface-container-lowest hover:text-tertiary'
            }`}
          >
            <Heart
              key={heartKey}
              className={`h-3.5 w-3.5 sm:h-4 sm:w-4 ${isFavorited ? 'fill-current animate-heart-pop' : ''}`}
            />
          </button>

          {isOutOfStock && (
            <div className="absolute inset-0 flex items-center justify-center bg-ink/45 backdrop-blur-[1px]">
              <span className="rounded-full bg-surface px-3 py-1 font-label text-[10px] font-bold uppercase tracking-widest text-error shadow">
                Out of Stock
              </span>
            </div>
          )}
        </div>
      </Link>

      <div className="flex min-w-0 flex-1 flex-col justify-between bg-surface-container-lowest p-3 sm:p-4 lg:p-5">
        <div className="min-w-0 space-y-1">
          <p className="truncate font-label text-[10px] font-semibold uppercase tracking-widest text-primary">
            {primaryCategory}
          </p>
          <Link to={detailUrl} className="block group-hover:text-primary transition-colors">
            <h3 className="line-clamp-2 font-headline text-sm sm:text-base font-medium leading-snug text-on-surface">
              {product.title}
            </h3>
          </Link>
        </div>

        <div className="mt-3 space-y-2.5 border-t border-surface-container pt-2.5">
          <div className="flex flex-col gap-0.5">
            {hasValidDiscount && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-label text-[10px] sm:text-[11px] text-on-surface-variant line-through">
                  MRP: {formatINRPrice(rawOriginal)}
                </span>
                {discountPct > 0 && (
                  <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider text-emerald-800">
                    {discountPct}% OFF
                  </span>
                )}
              </div>
            )}
            <div className="flex items-baseline flex-wrap gap-1.5">
              <span className="font-headline text-base sm:text-lg font-semibold text-on-surface">
                {showRange ? `${formatINRPrice(minPrice)} – ${formatINRPrice(maxPrice)}` : formatINRPrice(minPrice)}
              </span>
            </div>
            {hasValidDiscount && saveAmt > 0 && (
              <span className="font-label text-[10px] font-semibold text-emerald-700">
                You Save {formatINRPrice(saveAmt)}
              </span>
            )}
          </div>

          <div className="flex items-center gap-1.5">
            <Link
              to={detailUrl}
              onClick={(e) => e.stopPropagation()}
              className="flex-1 inline-flex h-8 sm:h-9 items-center justify-center rounded-xl border border-surface-container bg-surface-container-low px-2.5 font-label text-[11px] font-semibold text-on-surface transition-colors hover:border-primary/40 hover:bg-surface-container hover:text-primary"
            >
              <span>View Details</span>
            </Link>
            <button
              type="button"
              onClick={handleQuickAdd}
              disabled={isOutOfStock}
              className="flex-1 inline-flex h-8 sm:h-9 items-center justify-center gap-1 rounded-xl bg-primary px-2.5 font-label text-[11px] font-semibold text-on-primary transition-all hover:bg-primary-hover disabled:opacity-45 disabled:cursor-not-allowed"
            >
              {added ? (
                <>
                  <Check className="h-3.5 w-3.5" />
                  <span>Added</span>
                </>
              ) : hasVariants ? (
                <span>Options</span>
              ) : (
                <>
                  <ShoppingBag className="h-3.5 w-3.5 shrink-0" />
                  <span>{isOutOfStock ? 'Sold Out' : 'Add'}</span>
                </>
              )}
            </button>
            {!hasVariants && !isOutOfStock && (
              <button
                type="button"
                onClick={handleBuyNow}
                aria-label={`Buy ${product.title} now`}
                title="Buy Now"
                className="inline-flex h-8 w-8 sm:h-9 sm:w-9 shrink-0 items-center justify-center rounded-xl border border-ink bg-ink text-surface transition-colors hover:bg-primary hover:border-primary"
              >
                <Zap className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>
    </article>
  );
});

export default MerchandiseCard;
