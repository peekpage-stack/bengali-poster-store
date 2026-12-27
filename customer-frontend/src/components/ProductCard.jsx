import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Heart, Eye, ShoppingBag, Check, Sparkles } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { useWishlist } from '../context/WishlistContext';
import { evaluatePosterPricing, formatINRPrice, getAvailableSizeOptions } from '../utils/posterPricing';

export default function ProductCard({ product, onQuickView = null, collectionSlug = null }) {
  const { addToCart, globalPricingTable } = useCart();
  const { toggleWishlist, isInWishlist } = useWishlist();
  const [addedNotice, setAddedNotice] = useState(false);
  const [heartKey, setHeartKey] = useState(0);
  const [imageFailed, setImageFailed] = useState(false);

  const productLink = collectionSlug
    ? `/product/${product.id}?collection=${encodeURIComponent(collectionSlug)}`
    : `/product/${product.id}`;
  const productBadges = Array.isArray(product.badges) ? product.badges : [];
  const primaryBadge = productBadges[0] || (product.pricingMode === 'SPECIAL' ? 'Special Edition' : 'Art Print');
  const colOptSizes = product.collectionPricing?.purchase_options?.sizes;
  const colMinPrice = Array.isArray(colOptSizes) && colOptSizes.length > 0
    ? Math.min(...colOptSizes.map((s) => Number(s.unframed_price || 0)).filter((n) => n > 0))
    : null;

  const isFavorited = isInWishlist(product.id);
  const isSpecialPricing = product.pricingMode === 'SPECIAL';
  const availableOptions = getAvailableSizeOptions(product);
  const livePrices = availableOptions.map((opt) => (
    evaluatePosterPricing(product, opt.id, 1, { globalPricingTable }).regularUnitPrice
  ));
  const minLivePrice = livePrices.length > 0
    ? Math.min(...livePrices)
    : (Number(product.startingPrice ?? product.price) || 0);
  const hasMultipleSizes = availableOptions.length > 1;
  const hasBulkDiscounts = !isSpecialPricing && Boolean(
    product.bulkDiscountEnabled
    && product.allowBulkPurchase
    && availableOptions.some((opt) => opt.bulkDiscountEnabled)
  );
  const defaultSizeOption = (() => {
    const preferred = availableOptions.find((sp) => sp.id === 'A4') || availableOptions[0];
    if (preferred) {
      return {
        id: preferred.id,
        name: preferred.name || preferred.id,
        dimensions: preferred.dimensions || '21 × 29.7 cm (8.3 × 11.7 in)',
      };
    }
    return { id: 'A4', name: 'A4', dimensions: '21 × 29.7 cm (8.3 × 11.7 in)' };
  })();

  const handleQuickAdd = (e) => {
    e.preventDefault();
    e.stopPropagation();
    const res = addToCart(product, {
      size: defaultSizeOption,
      quantity: 1,
    });
    if (res?.success !== false) {
      setAddedNotice(true);
      setTimeout(() => setAddedNotice(false), 1800);
    }
  };

  const handleWishlistClick = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setHeartKey((k) => k + 1);
    toggleWishlist(product);
  };

  const handleQuickViewClick = (e) => {
    if (!onQuickView) return;
    e.preventDefault();
    e.stopPropagation();
    onQuickView(product);
  };

  return (
    <article className="atelier-card group relative flex h-full min-w-0 flex-col overflow-hidden rounded-2xl hover:-translate-y-1">
      {/* Gallery-Mat Artwork Container */}
      <Link
        to={productLink}
        className="relative block overflow-hidden bg-surface-container-low p-2.5 sm:p-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
      >
        <div className="relative aspect-[3/4] w-full overflow-hidden rounded-xl bg-surface-container shadow-[0_8px_22px_-12px_rgba(58,48,42,0.3)] ring-1 ring-black/5">
          {product.image && !imageFailed ? (
            <img
              src={product.image}
              alt={product.imageAlt || `${product.title} – Bengali poster print by PeekPage`}
              width={300}
              height={400}
              decoding="async"
              className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.06]"
              loading="lazy"
              onError={() => setImageFailed(true)}
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center bg-surface-container px-4 text-center text-xs text-on-surface-variant">
              Artwork unavailable
            </div>
          )}

          {/* Subtle bottom vignette on hover to reveal quick-view CTA */}
          {onQuickView && (
            <div className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-ink/45 to-transparent opacity-0 transition-opacity duration-300 group-hover:opacity-100 hidden sm:block" />
          )}

          {/* Edition / Admin Product Badges */}
          <div className="absolute left-2 top-2 flex flex-col items-start gap-1 sm:left-2.5 sm:top-2.5 max-w-[72%]">
            <div
              className={`flex items-center gap-1 rounded-full px-2 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider shadow-sm backdrop-blur-md sm:px-2.5 sm:py-1 sm:text-[10px] ${
                isSpecialPricing || primaryBadge === 'Sale' || primaryBadge === 'Limited Edition'
                  ? 'bg-gold-dark/92 text-white'
                  : 'bg-surface-container-lowest/92 text-on-surface'
              }`}
            >
              {isSpecialPricing ? (
                <Sparkles className="h-2.5 w-2.5 sm:h-3 sm:w-3 text-gold-light" />
              ) : (
                <span className="h-1.5 w-1.5 rounded-full bg-gold" />
              )}
              <span className="truncate">{primaryBadge}</span>
            </div>
            {productBadges.length > 1 && (
              <span className="rounded-full bg-surface-container-lowest/90 px-2 py-0.5 font-label text-[8px] font-bold uppercase tracking-wider text-primary shadow-sm backdrop-blur-md">
                {productBadges[1]}
              </span>
            )}
          </div>

          {/* Floating Wishlist Action */}
          <button
            type="button"
            onClick={handleWishlistClick}
            aria-pressed={isFavorited}
            aria-label={isFavorited ? `Remove ${product.title} from wishlist` : `Save ${product.title} to wishlist`}
            className={`absolute right-2 top-2 flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full shadow-sm transition-all duration-200 sm:right-2.5 sm:top-2.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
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

          {/* Desktop hover Quick-View pill */}
          {onQuickView && (
            <button
              type="button"
              onClick={handleQuickViewClick}
              aria-label={`Quick view ${product.title}`}
              className="absolute bottom-2.5 left-1/2 hidden -translate-x-1/2 translate-y-2 items-center gap-1.5 rounded-full bg-surface-container-lowest/95 px-3.5 py-1.5 font-label text-[11px] font-semibold text-on-surface opacity-0 shadow-md backdrop-blur-md transition-all duration-300 hover:bg-primary hover:text-on-primary group-hover:translate-y-0 group-hover:opacity-100 focus:translate-y-0 focus:opacity-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:inline-flex"
            >
              <Eye className="h-3.5 w-3.5" />
              <span>Quick View</span>
            </button>
          )}
        </div>
      </Link>

      {/* Metadata & Pricing */}
      <div className="flex min-w-0 flex-1 flex-col justify-between bg-surface-container-lowest p-3 sm:p-4 lg:p-5">
        <div className="min-w-0 space-y-1">
          {product.categoryDisplay && (
            <p className="truncate font-label text-[10px] font-semibold uppercase tracking-widest text-primary/90">
              {product.categoryDisplay}
            </p>
          )}
          <Link
            to={productLink}
            className="block rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <h3 className="line-clamp-2 break-words font-headline text-[15px] font-medium leading-snug text-on-surface transition-colors group-hover:text-primary sm:text-lg lg:text-xl">
              {product.title}
            </h3>
            {product.bengaliTitle && (
              <p className="mt-0.5 line-clamp-1 break-words font-bengali text-[11px] text-on-surface-variant sm:text-xs">
                {product.bengaliTitle}
              </p>
            )}
          </Link>
        </div>

        {/* Pricing & Quick Add */}
        <div className="mt-3 flex flex-col gap-2.5 border-t border-surface-container pt-3 sm:mt-4 sm:flex-row sm:items-end sm:justify-between sm:gap-2">
          <div className="min-w-0">
            <div className="flex flex-wrap items-baseline gap-1.5">
              <span className="font-headline text-lg font-semibold leading-none text-on-surface sm:text-2xl">
                {hasMultipleSizes ? 'From ' : ''}{formatINRPrice(colMinPrice || minLivePrice)}
              </span>
              {product.mrp && product.mrp > (colMinPrice || minLivePrice) && (
                <span className="font-label text-[10px] line-through text-on-surface-variant">
                  {formatINRPrice(product.mrp)}
                </span>
              )}
              <span className="font-label text-[10px] font-medium text-on-surface-variant">
                {hasMultipleSizes ? availableOptions.map((o) => o.id).join(' · ') : defaultSizeOption.id}
              </span>
            </div>
            <span
              className={`mt-1 block break-words font-label text-[10px] font-semibold ${
                isSpecialPricing ? 'text-gold-dark' : 'text-primary'
              }`}
            >
              {isSpecialPricing
                ? 'Fixed edition price'
                : hasBulkDiscounts
                  ? 'Mix & match bulk tiers'
                  : 'Unframed print'}
            </span>
          </div>

          <div className="flex items-center justify-end gap-1.5 shrink-0">
            {onQuickView ? (
              <button
                type="button"
                onClick={handleQuickViewClick}
                aria-label={`Quick view ${product.title}`}
                title="Quick View"
                className="flex h-9 w-9 items-center justify-center rounded-xl border border-surface-container bg-surface-container-low text-on-surface transition-colors hover:border-primary/40 hover:bg-surface-container hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:hidden"
              >
                <Eye className="h-4 w-4" />
              </button>
            ) : (
              <Link
                to={productLink}
                aria-label={`View details for ${product.title}`}
                title="View Details & Sizes"
                className="flex h-9 w-9 items-center justify-center rounded-xl border border-surface-container bg-surface-container-low text-on-surface transition-colors hover:border-primary/40 hover:bg-surface-container hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <Eye className="h-4 w-4" />
              </Link>
            )}

            <button
              type="button"
              onClick={handleQuickAdd}
              aria-label={
                addedNotice
                  ? `Added ${product.title} to bag`
                  : `Add ${product.title} in ${defaultSizeOption.id} size to bag`
              }
              className={`btn-atelier-cta flex h-9 flex-1 items-center justify-center gap-1.5 rounded-xl px-3 font-label text-[11px] font-semibold tracking-wide focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-1 sm:flex-initial sm:px-3.5 sm:text-xs ${
                addedNotice ? 'btn-atelier-success' : ''
              }`}
            >
              {addedNotice ? (
                <>
                  <Check className="h-3.5 w-3.5 animate-price-pop" />
                  <span>Added</span>
                </>
              ) : (
                <>
                  <ShoppingBag className="h-3.5 w-3.5" />
                  <span>Add {defaultSizeOption.id}</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </article>
  );
}
