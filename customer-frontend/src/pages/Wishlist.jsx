import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Heart, Trash2, ShoppingBag, ArrowRight, Eye, Check, AlertCircle, Package } from 'lucide-react';
import { useWishlist, normalizeWishlistType, getWishlistKey } from '../context/WishlistContext';
import { useCart } from '../context/CartContext';
import QuickViewModal from '../components/QuickViewModal';
import { computeMrpDiscount, evaluatePosterPricing, formatINRPrice, getAvailableSizeOptions } from '../utils/posterPricing';

export default function Wishlist() {
  const navigate = useNavigate();
  const { wishlist, removeFromWishlist, count, syncError } = useWishlist();
  const { addToCart, addMerchandiseToCart, globalPricingTable } = useCart();
  const [quickViewProduct, setQuickViewProduct] = useState(null);
  const [movedKey, setMovedKey] = useState(null);

  const handleMoveToBag = (product) => {
    const pType = normalizeWishlistType(product);
    const itemKey = getWishlistKey(product.id, pType);

    if (pType === 'merchandise') {
      const hasVariants = Boolean(product.hasVariants && Array.isArray(product.variants) && product.variants.length > 0);
      if (hasVariants) {
        navigate(`/merchandise/${encodeURIComponent(product.slug || product.id)}`);
        return;
      }
      const res = addMerchandiseToCart(product, { quantity: 1 });
      if (res?.success) {
        setMovedKey(itemKey);
        setTimeout(() => {
          removeFromWishlist(product.id, 'merchandise');
          setMovedKey(null);
        }, 350);
      }
      return;
    }

    const options = getAvailableSizeOptions(product);
    const chosen = options.find((opt) => opt.id === 'A4') || options[0];
    if (!chosen) return;
    const res = addToCart(product, {
      size: {
        id: chosen.id,
        name: chosen.name || chosen.id,
        dimensions: chosen.dimensions || '',
      },
      quantity: 1,
    });
    if (res?.success) {
      setMovedKey(itemKey);
      setTimeout(() => {
        removeFromWishlist(product.id, 'poster');
        setMovedKey(null);
      }, 350);
    }
  };

  return (
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-surface pb-16 sm:pb-24">
      <section className="relative border-b border-surface-container bg-gradient-to-b from-surface-container-low/80 to-surface py-7 sm:py-10">
        <div className="pointer-events-none absolute inset-0 paper-grain opacity-60" aria-hidden="true" />
        <div className="relative atelier-container flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div className="space-y-1.5">
            <div className="atelier-badge bg-tertiary/10 px-3 py-1 text-tertiary">
              <Heart className="h-3 w-3 fill-current" />
              <span>Saved Collection</span>
            </div>
            <h1 className="font-headline text-3xl font-normal text-on-surface sm:text-4xl lg:text-5xl">
              Your Wishlist
            </h1>
            <p className="font-body text-xs text-on-surface-variant sm:text-sm">
              Keep your favourite posters and merchandise together and move them to your bag whenever you are ready.
            </p>
          </div>
          <span className="inline-flex shrink-0 items-center self-start rounded-2xl border border-surface-container bg-surface-container-lowest px-4 py-2 font-label text-xs font-bold uppercase tracking-wider text-primary shadow-xs sm:self-auto">
            {count} {count === 1 ? 'Item' : 'Items'} Saved
          </span>
        </div>
      </section>

      <div className="atelier-container py-8 sm:py-10">
        {syncError && (
          <div className="mb-6 flex items-center gap-2 rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 font-label text-xs text-amber-900">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{syncError}</span>
          </div>
        )}

        {wishlist.length === 0 ? (
          <div className="mx-auto max-w-md space-y-5 rounded-3xl border border-surface-container bg-surface-container-low p-10 text-center shadow-subtle sm:p-14">
            <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl border border-tertiary/20 bg-tertiary/10 text-tertiary animate-float-slow">
              <Heart className="h-8 w-8 opacity-75" />
            </div>
            <div className="space-y-1.5">
              <h2 className="font-headline text-2xl text-on-surface sm:text-3xl">Your Wishlist is Empty</h2>
              <p className="font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
                Tap the heart icon on any poster or merchandise item to save it here across sessions.
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-center gap-2.5">
              <Link
                to="/shop"
                className="btn-atelier-cta inline-flex items-center gap-2 rounded-xl px-5 py-3 font-label text-xs font-semibold tracking-wider sm:text-sm"
              >
                <span>Browse Posters</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/merchandise"
                className="inline-flex items-center gap-2 rounded-xl border border-surface-container bg-surface-container-lowest px-5 py-3 font-label text-xs font-semibold text-on-surface hover:border-primary/40 hover:text-primary sm:text-sm"
              >
                <span>Merchandise</span>
              </Link>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5">
            {wishlist.map((product, idx) => {
              const pType = normalizeWishlistType(product);
              const isMerch = pType === 'merchandise';
              const itemKey = getWishlistKey(product.id, pType);
              const isMoved = movedKey === itemKey;
              const detailLink = isMerch
                ? `/merchandise/${encodeURIComponent(product.slug || product.id)}`
                : `/product/${product.id}`;

              let displayPrice = Number(product.price) || 0;
              let hasMultipleOptions = false;
              let ctaLabel = 'Move to Bag';
              let isOutOfStock = false;

              if (isMerch) {
                const minP = Number(product.priceRange?.min ?? product.sellingPrice ?? product.price) || 0;
                const maxP = Number(product.priceRange?.max ?? product.sellingPrice ?? product.price) || minP;
                displayPrice = minP;
                hasMultipleOptions = maxP > minP + 0.01;
                const hasVariants = Boolean(product.hasVariants && Array.isArray(product.variants) && product.variants.length > 0);
                isOutOfStock = product.inStock === false || Number(product.effectiveStock ?? 1) <= 0;
                ctaLabel = isOutOfStock ? 'Sold Out' : hasVariants ? 'Select Options' : 'Move to Bag';
              } else {
                const options = getAvailableSizeOptions(product);
                const livePrices = options.map((opt) => (
                  evaluatePosterPricing(product, opt.id, 1, { globalPricingTable }).regularUnitPrice
                ));
                displayPrice = livePrices.length > 0 ? Math.min(...livePrices) : (Number(product.price) || 0);
                const defaultOpt = options.find((opt) => opt.id === 'A4') || options[0];
                hasMultipleOptions = options.length > 1;
                isOutOfStock = product.stock !== undefined && product.stock !== null && Number(product.stock) <= 0;
                ctaLabel = isOutOfStock ? 'Sold Out' : `Move ${defaultOpt?.id || ''}`;
              }

              return (
                <article
                  key={itemKey}
                  style={{ animationDelay: `${Math.min(idx * 45, 280)}ms` }}
                  className={`atelier-card group flex h-full min-w-0 flex-col overflow-hidden rounded-2xl hover:-translate-y-1 ${
                    isMoved ? 'animate-cart-item-out' : 'animate-cart-item-in'
                  }`}
                >
                  <Link
                    to={detailLink}
                    className="relative block overflow-hidden bg-surface-container-low p-2.5 sm:p-4"
                  >
                    <div className={`relative ${isMerch ? 'aspect-square' : 'aspect-[3/4]'} w-full overflow-hidden rounded-xl bg-surface-container shadow-[0_8px_22px_-12px_rgba(58,48,42,0.3)] ring-1 ring-black/5`}>
                      {product.image ? (
                        <img
                          src={product.image}
                          alt={product.title}
                          width={300}
                          height={isMerch ? 300 : 400}
                          loading="lazy"
                          decoding="async"
                          className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.06]"
                        />
                      ) : (
                        <div className="flex h-full w-full flex-col items-center justify-center gap-1 text-on-surface-variant">
                          <Package className="h-7 w-7 opacity-40" />
                          <span className="text-[10px]">No image</span>
                        </div>
                      )}

                      <span className="absolute left-2 top-2 rounded-full bg-ink/82 px-2 py-0.5 font-label text-[8px] font-bold uppercase tracking-wider text-surface shadow-sm backdrop-blur-sm">
                        {isMerch ? 'MERCHANDISE' : 'POSTER'}
                      </span>

                      <button
                        type="button"
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          removeFromWishlist(product.id, pType);
                        }}
                        aria-label={`Remove ${product.title} from wishlist`}
                        title="Remove from Wishlist"
                        className="absolute right-2 top-2 flex h-8 w-8 items-center justify-center rounded-full bg-ink/65 text-white backdrop-blur-sm transition-colors hover:bg-error focus:outline-none focus-visible:ring-2 focus-visible:ring-white sm:right-2.5 sm:top-2.5"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>

                      {!isMerch && (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.preventDefault();
                            e.stopPropagation();
                            setQuickViewProduct(product);
                          }}
                          aria-label={`Quick view ${product.title}`}
                          className="absolute bottom-2.5 left-1/2 hidden -translate-x-1/2 translate-y-2 items-center gap-1.5 rounded-full bg-surface-container-lowest/95 px-3.5 py-1.5 font-label text-[11px] font-semibold text-on-surface opacity-0 shadow-md backdrop-blur-md transition-all duration-300 hover:bg-primary hover:text-on-primary group-hover:translate-y-0 group-hover:opacity-100 sm:inline-flex"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          <span>Quick View</span>
                        </button>
                      )}
                    </div>
                  </Link>

                  <div className="flex flex-1 flex-col justify-between bg-surface-container-lowest p-3 sm:p-4 lg:p-5">
                    <div className="min-w-0 space-y-1">
                      <span className="block truncate font-label text-[10px] font-bold uppercase tracking-widest text-primary">
                        {isMerch
                          ? (product.categoryDetails?.[0]?.name || 'Merchandise')
                          : (product.categoryDisplay || product.collection || 'Posters')}
                      </span>
                      <Link to={detailLink} className="block">
                        <h2 className="line-clamp-2 font-headline text-[15px] font-medium leading-snug text-on-surface transition-colors group-hover:text-primary sm:text-lg">
                          {product.title}
                        </h2>
                      </Link>
                      {product.bengaliTitle && (
                        <p className="line-clamp-1 font-bengali text-[11px] text-on-surface-variant sm:text-xs">
                          {product.bengaliTitle}
                        </p>
                      )}
                    </div>

                    {(() => {
                      const mrpInfo = !hasMultipleOptions
                        ? computeMrpDiscount(isMerch ? product.originalPrice : product.mrp, displayPrice, { allowFree: true })
                        : { hasDiscount: false, mrp: null, discountAmount: 0, discountPercentage: 0 };
                      const showMrp = mrpInfo.hasDiscount;
                      const rawMrp = mrpInfo.mrp || 0;
                      const discPct = mrpInfo.discountPercentage;
                      const saveAmt = mrpInfo.discountAmount;
                      return (
                        <div className="mt-3 space-y-2 border-t border-surface-container pt-3 sm:mt-4">
                          <div className="space-y-0.5">
                            {showMrp && (
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="font-label text-[10px] sm:text-[11px] text-on-surface-variant line-through">
                                  MRP: {formatINRPrice(rawMrp)}
                                </span>
                                {discPct > 0 && (
                                  <span className="rounded-full bg-emerald-100 px-1.5 py-0.5 font-label text-[9px] font-bold uppercase text-emerald-800">
                                    {discPct}% OFF
                                  </span>
                                )}
                              </div>
                            )}
                            <span className="block font-headline text-lg font-semibold text-on-surface sm:text-2xl">
                              {hasMultipleOptions ? 'From ' : ''}{formatINRPrice(displayPrice)}
                            </span>
                            {showMrp && saveAmt > 0 && (
                              <span className="block font-label text-[10px] font-semibold text-emerald-700">
                                You Save {formatINRPrice(saveAmt)}
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-1.5">
                            <Link
                              to={detailLink}
                              className="flex-1 inline-flex h-8 sm:h-9 items-center justify-center rounded-xl border border-surface-container bg-surface-container-low px-2.5 font-label text-[11px] font-semibold text-on-surface hover:border-primary/40 hover:text-primary"
                            >
                              View Details
                            </Link>
                            <button
                              type="button"
                              disabled={isOutOfStock}
                              onClick={() => handleMoveToBag(product)}
                              className={`btn-atelier-cta flex-1 inline-flex h-8 sm:h-9 items-center justify-center gap-1 rounded-xl px-2.5 font-label text-[11px] font-semibold disabled:opacity-45 disabled:cursor-not-allowed ${
                                isMoved ? 'btn-atelier-success' : ''
                              }`}
                            >
                              {isMoved ? (
                                <>
                                  <Check className="h-3.5 w-3.5" />
                                  <span>Added</span>
                                </>
                              ) : (
                                <>
                                  <ShoppingBag className="h-3.5 w-3.5 shrink-0" />
                                  <span>{ctaLabel}</span>
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      );
                    })()}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      <QuickViewModal
        product={quickViewProduct}
        onClose={() => setQuickViewProduct(null)}
      />
    </div>
  );
}
