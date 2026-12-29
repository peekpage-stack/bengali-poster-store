import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Check, Layers, Palette, ShoppingBag, Zap } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { formatINRPrice } from '../utils/posterPricing';

/**
 * Reusable card for displaying a purchasable bundled Collection on the Home Page
 * and Shop Page alongside individual posters, strictly following PeekPage's
 * Warm Archival Museum Paper design language.
 */
export default function CollectionBundleCard({ collection, compact = false }) {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { addBundleToCart, startBundleBuyNow } = useCart();
  const [added, setAdded] = useState(false);
  const [buyingNow, setBuyingNow] = useState(false);
  const [buyNowError, setBuyNowError] = useState('');

  if (!collection) return null;

  const slugOrId = collection.slug || collection.id;
  const title = collection.name || collection.name_en || 'Collection Bundle';
  const bengaliTitle = collection.bengaliName || collection.name_bn || '';
  const description = collection.bundle_description || collection.description || '';
  const count = Number(collection.count ?? collection.items?.length ?? 0);
  const bundlePrice = Number(collection.bundle_price || 0);
  const origTotal = Number(collection.original_total_price || 0);
  const effectivePrice = bundlePrice > 0 ? bundlePrice : origTotal;
  const savings = origTotal > effectivePrice ? origTotal - effectivePrice : 0;
  const discountPct = Number(collection.discount_pct || (origTotal > 0 && savings > 0 ? Math.round((savings / origTotal) * 100) : 0));
  const inStock = count > 0 && (collection.bundle_stock ?? 1) > 0;
  const previewImgs = Array.isArray(collection.preview_images)
    ? collection.preview_images.filter(Boolean).slice(0, 4)
    : [];
  const coverImg = collection.thumbnail_url || collection.banner_url || collection.heroImage || previewImgs[0] || null;
  const canQuickAdd = Boolean(collection.is_bundle && effectivePrice > 0 && inStock);

  const buildDefaultBundleOptions = () => {
    const rawSizes = collection.bundle_size_prices && typeof collection.bundle_size_prices === 'object'
      ? Object.entries(collection.bundle_size_prices)
          .filter(([, cfg]) => cfg && typeof cfg === 'object' && cfg.is_enabled !== false)
      : [];
    const preferred = rawSizes.find(([code]) => code.toUpperCase() === 'A4') || rawSizes[0];
    const defaultSizeId = preferred ? preferred[0].toUpperCase() : 'A4';
    const allowUnframed = collection.allow_unframed !== false && preferred?.[1]?.allow_unframed !== false;
    const isFramed = !allowUnframed && collection.allow_framed !== false;
    const priceForDefault = isFramed && Number(preferred?.[1]?.framed) > 0
      ? Number(preferred[1].framed)
      : (Number(preferred?.[1]?.unframed) > 0 ? Number(preferred[1].unframed) : effectivePrice);

    const includedProducts = Array.isArray(collection.items) && collection.items.length > 0
      ? collection.items
      : (collection.included_titles || []).map((t, i) => ({
          poster_id: i,
          title: t,
          image_url: previewImgs[i] || '',
        }));

    return {
      sizeId: defaultSizeId,
      dimensions: preferred?.[1]?.dimensions || '',
      isFramed,
      unitPrice: priceForDefault,
      includedProducts,
      quantity: 1,
    };
  };

  const handleAdd = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!canQuickAdd) return;
    setBuyNowError('');
    const res = addBundleToCart(collection, {
      ...buildDefaultBundleOptions(),
      openDrawer: false,
      showToast: true,
    });
    if (res?.success) {
      setAdded(true);
      setTimeout(() => setAdded(false), 1600);
    } else if (res?.error) {
      setBuyNowError(res.error);
    }
  };

  const handleBuyNow = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!canQuickAdd || buyingNow) return;
    setBuyingNow(true);
    setBuyNowError('');
    const res = startBundleBuyNow(collection, buildDefaultBundleOptions());
    if (!res?.success) {
      setBuyingNow(false);
      setBuyNowError(res?.error || 'Could not start checkout for this bundle.');
      return;
    }
    if (!isAuthenticated) {
      navigate('/login?redirect=/checkout', { state: { from: '/checkout', buyNow: true } });
    } else {
      navigate('/checkout');
    }
  };

  return (
    <article className="atelier-card group flex h-full flex-col overflow-hidden rounded-2xl border-emerald-300/60 hover:-translate-y-1 transition-all duration-300">
      <Link
        to={`/collections/${encodeURIComponent(slugOrId)}`}
        className="relative block bg-surface-container-low p-2.5 sm:p-3"
      >
        <div className="relative aspect-[3/4] w-full overflow-hidden rounded-xl bg-surface-container ring-1 ring-black/5">
          {previewImgs.length >= 2 ? (
            <div className="grid h-full w-full grid-cols-2 gap-1 p-1">
              {previewImgs.slice(0, 4).map((src, i) => (
                <img
                  key={`${src}-${i}`}
                  src={src}
                  alt={`${title} poster ${i + 1}`}
                  loading="lazy"
                  className="h-full w-full rounded-md object-cover transition-transform duration-700 ease-out group-hover:scale-[1.05]"
                />
              ))}
            </div>
          ) : coverImg ? (
            <img
              src={coverImg}
              alt={title}
              loading="lazy"
              className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.06]"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-primary-fixed via-surface-container-low to-surface-container">
              <Palette className="h-10 w-10 text-primary/45" />
            </div>
          )}

          {/* Top badges */}
          <div className="absolute left-2 top-2 right-2 flex flex-wrap items-start justify-between gap-1">
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-700/95 px-2.5 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider text-white shadow-sm">
              <Layers className="h-2.5 w-2.5" /> Bundle
            </span>
            {discountPct > 0 && (
              <span className="rounded-full bg-primary px-2 py-0.5 font-label text-[9px] font-bold text-on-primary shadow-sm">
                {discountPct}% OFF
              </span>
            )}
          </div>

          <span className="absolute bottom-2 left-2 rounded-full bg-ink/80 px-2.5 py-0.5 font-label text-[9px] font-bold text-white backdrop-blur-sm">
            {count} {count === 1 ? 'Poster' : 'Posters'} Included
          </span>
        </div>
      </Link>

      <div className="flex flex-1 flex-col justify-between gap-2.5 p-3 sm:p-4">
        <div className="space-y-1">
          <div className="flex items-center justify-between gap-1">
            <span className="font-label text-[9px] font-bold uppercase tracking-wider text-emerald-700">
              Collection Bundle
            </span>
            <span className={`font-label text-[9px] font-semibold ${inStock ? 'text-emerald-700' : 'text-error'}`}>
              {inStock ? 'In Stock' : 'Out of Stock'}
            </span>
          </div>
          <Link to={`/collections/${encodeURIComponent(slugOrId)}`}>
            <h3 className={`font-headline font-medium leading-snug text-on-surface hover:text-primary transition-colors line-clamp-2 ${compact ? 'text-sm sm:text-base' : 'text-sm sm:text-lg'}`}>
              {title}
            </h3>
          </Link>
          {bengaliTitle && (
            <p className="font-bengali text-[11px] text-primary line-clamp-1">
              {bengaliTitle}
            </p>
          )}
          {!compact && description && (
            <p className="line-clamp-2 text-[11px] leading-relaxed text-on-surface-variant">
              {description}
            </p>
          )}
        </div>

        <div className="space-y-2 border-t border-surface-container pt-2.5">
          <div className="flex flex-wrap items-baseline justify-between gap-1">
            <div className="flex items-baseline gap-1.5">
              <span className="font-headline text-lg font-semibold text-on-surface sm:text-xl">
                {effectivePrice > 0 ? formatINRPrice(effectivePrice) : 'View Options'}
              </span>
              {origTotal > effectivePrice && effectivePrice > 0 && (
                <span className="text-[11px] line-through text-on-surface-variant">
                  {formatINRPrice(origTotal)}
                </span>
              )}
            </div>
            {savings > 0 && (
              <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-label text-[9px] font-bold text-emerald-800">
                Save {formatINRPrice(savings)}
              </span>
            )}
          </div>

          <div className="grid grid-cols-2 gap-1.5">
            <Link
              to={`/collections/${encodeURIComponent(slugOrId)}`}
              className="btn-atelier-secondary flex items-center justify-center rounded-xl px-2.5 py-2 font-label text-[10px] font-semibold sm:text-[11px]"
            >
              View Details
            </Link>
            <button
              type="button"
              disabled={!canQuickAdd}
              onClick={handleAdd}
              className={`btn-atelier-cta flex items-center justify-center gap-1 rounded-xl px-2.5 py-2 font-label text-[10px] font-semibold sm:text-[11px] disabled:opacity-45 ${
                added ? 'btn-atelier-success' : ''
              }`}
            >
              {added ? (
                <><Check className="h-3 w-3" /> Added</>
              ) : (
                <><ShoppingBag className="h-3 w-3" /> Add Bundle</>
              )}
            </button>
          </div>

          <button
            type="button"
            disabled={!canQuickAdd || buyingNow}
            onClick={handleBuyNow}
            aria-label={`Buy ${title} bundle now`}
            className="flex h-8 w-full items-center justify-center gap-1.5 rounded-xl border border-ink/80 bg-ink px-3 font-label text-[10px] font-semibold tracking-wide text-surface transition-all hover:bg-primary hover:border-primary active:scale-[0.98] disabled:opacity-45 disabled:cursor-not-allowed sm:text-[11px]"
          >
            <Zap className="h-3 w-3" />
            <span>{!inStock ? 'Out of Stock' : buyingNow ? 'Opening Checkout…' : 'Buy Now'}</span>
          </button>

          {buyNowError && (
            <p className="font-label text-[10px] text-error" role="alert">{buyNowError}</p>
          )}
        </div>
      </div>
    </article>
  );
}
