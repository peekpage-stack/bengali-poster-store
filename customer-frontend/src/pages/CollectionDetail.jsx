import { useState, useEffect } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, BookOpen, Check, Layers, Minus, Palette, Plus, ShoppingBag, Zap } from 'lucide-react';
import QuickViewModal from '../components/QuickViewModal';
import SeoHead from '../components/SeoHead';
import { PromotionalBannerStrip } from '../components/DynamicPromotionsAndNotices';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useShipping } from '../context/ShippingContext';
import { productsApi, FRAME_FINISHES, MAT_OPTIONS } from '../services/api';
import { formatINRPrice } from '../utils/posterPricing';

function CollectionPurchaseCard({ product, collection, onQuickView }) {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { addToCart, startBuyNow } = useCart();
  const cp = product.collectionPricing || {};
  const po = cp.purchase_options || {};
  const sizeOptions = Array.isArray(po.sizes) && po.sizes.length > 0 ? po.sizes : [];

  const [selectedSizeCode, setSelectedSizeCode] = useState(() => (
    (sizeOptions.find((s) => s.size === 'A4') || sizeOptions[0])?.size || 'A4'
  ));
  const activeSize = sizeOptions.find((s) => s.size === selectedSizeCode) || sizeOptions[0] || null;
  const allowUnframed = activeSize ? activeSize.allow_unframed : (product.allowUnframed !== false);
  const allowFramed = activeSize ? activeSize.allow_framed : (product.allowFramed !== false);
  const [isFramed, setIsFramed] = useState(() => (!allowUnframed && allowFramed));
  const [quantity, setQuantity] = useState(1);
  const [added, setAdded] = useState(false);
  const [buyingNow, setBuyingNow] = useState(false);
  const [actionError, setActionError] = useState('');

  const isOutOfStock = product.stock !== undefined && product.stock !== null && Number(product.stock) <= 0;
  const maxQty = product.stock !== undefined && product.stock !== null && Number(product.stock) > 0
    ? Math.min(500, Number(product.stock))
    : 500;
  const safeQty = Math.max(1, Math.min(maxQty, quantity));

  const effectiveDescription = cp.custom_description || product.description || '';
  const effectiveMaterials = Array.isArray(cp.custom_materials) && cp.custom_materials.length > 0
    ? cp.custom_materials
    : (Array.isArray(product.materials) ? product.materials : []);
  const unitPrice = activeSize
    ? Number(isFramed ? activeSize.framed_price : activeSize.unframed_price)
    : Number(product.price || 0);
  const displayImg = isFramed && product.framedImage ? product.framedImage : product.image;

  const buildOptions = () => {
    const frameName = activeSize?.frame_type_name || po.default_frame_type || 'Standard Frame';
    return {
      size: {
        id: activeSize?.size || 'A4',
        name: activeSize?.name || activeSize?.size || 'A4',
        dimensions: activeSize?.dimensions || '',
      },
      frame: isFramed
        ? { id: frameName, name: frameName, price: Number(activeSize?.frame_price || 0) }
        : FRAME_FINISHES[0],
      mat: MAT_OPTIONS[0],
      isFramed,
      framePrice: isFramed ? Number(activeSize?.frame_price || 0) : 0,
      collectionId: collection.numericId || null,
      collectionName: collection.name || '',
      pricingSource: 'COLLECTION',
      unitPriceOverride: unitPrice,
      appliedTierLabel: `Collection: ${collection.name}`,
      imageOverride: displayImg,
      quantity: safeQty,
    };
  };

  const handleAdd = () => {
    if (isOutOfStock) return;
    setActionError('');
    const res = addToCart(product, {
      ...buildOptions(),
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
    if (isOutOfStock || buyingNow) return;
    setBuyingNow(true);
    setActionError('');
    const res = startBuyNow(product, buildOptions());
    if (!res?.success) {
      setBuyingNow(false);
      setActionError(res?.error || 'Could not start Buy Now checkout.');
      return;
    }
    if (!isAuthenticated) {
      navigate('/login?redirect=/checkout', { state: { from: '/checkout', buyNow: true } });
    } else {
      navigate('/checkout');
    }
  };

  return (
    <article className="atelier-card flex h-full flex-col overflow-hidden rounded-2xl">
      <Link
        to={`/product/${product.id}?collection=${encodeURIComponent(collection.slug || collection.id)}`}
        className="relative block bg-surface-container-low p-3 sm:p-4"
      >
        <div className="relative aspect-[3/4] w-full overflow-hidden rounded-xl bg-surface-container ring-1 ring-black/5">
          {displayImg ? (
            <img
              src={displayImg}
              alt={`${product.title}${isFramed ? ' (Framed)' : ''}`}
              loading="lazy"
              className="h-full w-full object-cover transition-transform duration-500 hover:scale-[1.04]"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center text-xs text-on-surface-variant">
              Artwork unavailable
            </div>
          )}
          <span className="absolute left-2 top-2 rounded-full bg-surface-container-lowest/92 px-2 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider text-primary shadow-sm">
            {isFramed ? 'With Frame' : 'Without Frame'}
          </span>
        </div>
      </Link>

      <div className="flex flex-1 flex-col justify-between gap-3 p-4">
        <div className="space-y-1.5">
          <Link to={`/product/${product.id}?collection=${encodeURIComponent(collection.slug || collection.id)}`}>
            <h3 className="font-headline text-base font-medium leading-snug text-on-surface hover:text-primary sm:text-lg">
              {product.title}
            </h3>
          </Link>
          {product.bengaliTitle && (
            <p className="font-bengali text-xs text-on-surface-variant">{product.bengaliTitle}</p>
          )}
          {effectiveDescription && (
            <p className="line-clamp-2 text-[11px] leading-relaxed text-on-surface-variant">
              {effectiveDescription}
            </p>
          )}
          {effectiveMaterials.length > 0 && (
            <p className="text-[10px] font-label text-on-surface-variant">
              <strong className="text-on-surface">Materials:</strong>{' '}
              {effectiveMaterials.map((m) => m.name).join(', ')}
            </p>
          )}
        </div>

        <div className="space-y-2.5 border-t border-surface-container pt-3">
          {/* Size Selection */}
          {sizeOptions.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {sizeOptions.map((sz) => {
                const active = sz.size === (activeSize?.size);
                return (
                  <button
                    key={sz.size}
                    type="button"
                    onClick={() => {
                      setSelectedSizeCode(sz.size);
                      if (isFramed && !sz.allow_framed && sz.allow_unframed) setIsFramed(false);
                      if (!isFramed && !sz.allow_unframed && sz.allow_framed) setIsFramed(true);
                    }}
                    className={`rounded-lg border px-2 py-1 font-label text-[10px] font-bold transition-colors ${
                      active
                        ? 'border-primary bg-primary text-on-primary'
                        : 'border-surface-container bg-surface text-on-surface hover:border-primary/50'
                    }`}
                  >
                    {sz.size}
                  </button>
                );
              })}
            </div>
          )}

          {/* Frame Selection */}
          {(allowUnframed || allowFramed) && (
            <div className="grid grid-cols-2 gap-1.5 text-[10px] font-label font-semibold">
              {allowUnframed && (
                <button
                  type="button"
                  onClick={() => setIsFramed(false)}
                  className={`rounded-lg border px-2 py-1.5 transition-colors ${
                    !isFramed
                      ? 'border-primary bg-primary/10 text-primary'
                      : 'border-surface-container bg-surface text-on-surface-variant'
                  }`}
                >
                  Unframed
                </button>
              )}
              {allowFramed && (
                <button
                  type="button"
                  onClick={() => setIsFramed(true)}
                  className={`rounded-lg border px-2 py-1.5 transition-colors ${
                    isFramed
                      ? 'border-primary bg-primary/10 text-primary'
                      : 'border-surface-container bg-surface text-on-surface-variant'
                  }`}
                >
                  With Frame
                </button>
              )}
            </div>
          )}

          <div className="flex items-center justify-between gap-2">
            <div>
              <span className="font-headline text-xl font-semibold text-on-surface">
                {formatINRPrice(unitPrice * safeQty)}
              </span>
              {activeSize?.dimensions && (
                <span className="block text-[9px] font-label text-on-surface-variant">
                  {activeSize.dimensions}
                </span>
              )}
            </div>
            <div className="inline-flex items-center rounded-lg border border-surface-container bg-surface-container-low p-0.5">
              <button
                type="button"
                onClick={() => setQuantity(Math.max(1, safeQty - 1))}
                disabled={safeQty <= 1 || isOutOfStock}
                aria-label="Decrease quantity"
                className="flex h-6 w-6 items-center justify-center rounded text-on-surface hover:bg-surface disabled:opacity-40"
              >
                <Minus className="h-3 w-3" />
              </button>
              <span className="w-6 text-center font-label text-[11px] font-bold text-on-surface">
                {safeQty}
              </span>
              <button
                type="button"
                onClick={() => setQuantity(Math.min(maxQty, safeQty + 1))}
                disabled={safeQty >= maxQty || isOutOfStock}
                aria-label="Increase quantity"
                className="flex h-6 w-6 items-center justify-center rounded text-on-surface hover:bg-surface disabled:opacity-40"
              >
                <Plus className="h-3 w-3" />
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-1.5">
            <button
              type="button"
              onClick={handleAdd}
              disabled={isOutOfStock}
              className={`btn-atelier-cta inline-flex items-center justify-center gap-1 rounded-xl px-2.5 py-2 font-label text-[10px] font-semibold sm:text-[11px] disabled:opacity-45 ${
                added ? 'btn-atelier-success' : ''
              }`}
            >
              {added ? <><Check className="h-3.5 w-3.5" /> Added</> : <><ShoppingBag className="h-3.5 w-3.5" /> {isOutOfStock ? 'Sold Out' : 'Add to Cart'}</>}
            </button>
            <button
              type="button"
              onClick={handleBuyNow}
              disabled={isOutOfStock || buyingNow}
              aria-label={`Buy ${product.title} now`}
              className="inline-flex items-center justify-center gap-1 rounded-xl border border-ink/80 bg-ink px-2.5 py-2 font-label text-[10px] font-semibold text-surface transition-all hover:bg-primary hover:border-primary active:scale-[0.98] disabled:opacity-45 disabled:cursor-not-allowed sm:text-[11px]"
            >
              <Zap className="h-3 w-3" />
              <span>{buyingNow ? 'Opening…' : 'Buy Now'}</span>
            </button>
          </div>

          {actionError && (
            <p className="font-label text-[10px] text-error" role="alert">{actionError}</p>
          )}
          {onQuickView && (
            <button
              type="button"
              onClick={() => onQuickView(product)}
              className="text-[10px] font-label font-semibold text-primary hover:underline"
            >
              Quick View
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

function BundlePurchaseBox({ collection }) {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { addBundleToCart, startBundleBuyNow } = useCart();
  const rawSizes = collection?.bundle_size_prices && typeof collection.bundle_size_prices === 'object'
    ? Object.entries(collection.bundle_size_prices)
        .filter(([, cfg]) => cfg && typeof cfg === 'object' && cfg.is_enabled !== false)
        .map(([code, cfg]) => ({ code: code.toUpperCase(), ...cfg }))
    : [];
  const sizeChoices = rawSizes.length > 0
    ? rawSizes
    : [{ code: 'A4', unframed: collection.bundle_price, framed: collection.bundle_price, allow_unframed: collection.allow_unframed !== false, allow_framed: collection.allow_framed !== false }];

  const [selectedCode, setSelectedCode] = useState(() => (
    (sizeChoices.find((s) => s.code === 'A4') || sizeChoices[0])?.code || 'A4'
  ));
  const activeSize = sizeChoices.find((s) => s.code === selectedCode) || sizeChoices[0];
  const allowUnframed = collection.allow_unframed !== false && activeSize?.allow_unframed !== false;
  const allowFramed = collection.allow_framed !== false && activeSize?.allow_framed !== false;
  const [isFramed, setIsFramed] = useState(() => (!allowUnframed && allowFramed));
  const [quantity, setQuantity] = useState(1);
  const [added, setAdded] = useState(false);
  const [buyingNow, setBuyingNow] = useState(false);
  const [actionError, setActionError] = useState('');

  const fallbackPrice = Number(collection.bundle_price || collection.original_total_price || 0);
  const unitPrice = (() => {
    if (isFramed && Number(activeSize?.framed) > 0) return Number(activeSize.framed);
    if (!isFramed && Number(activeSize?.unframed) > 0) return Number(activeSize.unframed);
    return fallbackPrice;
  })();
  const origTotal = Number(collection.original_total_price || 0);
  const savings = origTotal > unitPrice ? origTotal - unitPrice : 0;
  const previewImgs = Array.isArray(collection.preview_images) && collection.preview_images.length > 0
    ? collection.preview_images.slice(0, 4)
    : (collection.items || []).map((i) => i.image).filter(Boolean).slice(0, 4);
  const maxStock = Math.max(0, Number(collection.bundle_stock ?? 0));
  const outOfStock = maxStock <= 0;
  const safeQty = outOfStock ? 1 : Math.max(1, Math.min(maxStock, quantity));

  if (!collection.is_bundle || unitPrice <= 0 || (collection.items || []).length === 0) {
    return null;
  }

  const buildBundleOptions = () => ({
    sizeId: activeSize?.code || 'A4',
    dimensions: activeSize?.dimensions || '',
    isFramed,
    unitPrice,
    includedProducts: collection.items || [],
    quantity: safeQty,
  });

  const handleAddBundle = () => {
    if (outOfStock) return;
    setActionError('');
    const res = addBundleToCart(collection, {
      ...buildBundleOptions(),
      openDrawer: true,
    });
    if (res?.success) {
      setAdded(true);
      setTimeout(() => setAdded(false), 1800);
    } else if (res?.error) {
      setActionError(res.error);
    }
  };

  const handleBuyBundleNow = () => {
    if (outOfStock || buyingNow) return;
    setBuyingNow(true);
    setActionError('');
    const res = startBundleBuyNow(collection, buildBundleOptions());
    if (!res?.success) {
      setBuyingNow(false);
      setActionError(res?.error || 'Could not start checkout for this bundle.');
      return;
    }
    if (!isAuthenticated) {
      navigate('/login?redirect=/checkout', { state: { from: '/checkout', buyNow: true } });
    } else {
      navigate('/checkout');
    }
  };

  return (
    <section className="mb-10 rounded-3xl border border-primary/30 bg-surface-container-lowest p-5 shadow-atelier sm:p-8">
      <div className="grid gap-6 md:grid-cols-[260px_1fr] items-center">
        <div className={`grid gap-1.5 overflow-hidden rounded-2xl bg-surface-container p-1.5 ${previewImgs.length >= 2 ? 'grid-cols-2' : 'grid-cols-1'} aspect-[4/3]`}>
          {previewImgs.map((src, i) => (
            <img key={`${src}-${i}`} src={src} alt={`Included poster ${i + 1}`} className="h-full w-full rounded-lg object-cover" />
          ))}
        </div>

        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 font-label text-[10px] font-bold uppercase tracking-wider text-emerald-800">
              <Layers className="h-3 w-3" /> Complete Bundle · {collection.items.length} Posters
            </span>
            {savings > 0 && (
              <span className="rounded-full bg-primary/10 px-3 py-1 font-label text-[10px] font-bold text-primary">
                Save {formatINRPrice(savings)} vs buying separately
              </span>
            )}
          </div>

          <div>
            <h2 className="font-headline text-2xl font-medium text-on-surface sm:text-3xl">
              Buy {collection.name} Bundle
            </h2>
            {(collection.bundle_description || collection.description) && (
              <p className="mt-1 font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
                {collection.bundle_description || collection.description}
              </p>
            )}
          </div>

          {Array.isArray(collection.bundle_materials) && collection.bundle_materials.length > 0 && (
            <p className="font-label text-xs text-on-surface-variant">
              <strong className="text-on-surface">Bundle Materials:</strong>{' '}
              {collection.bundle_materials.map((m) => m.name).join(', ')}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-3">
            {sizeChoices.length > 1 && (
              <div className="flex flex-wrap gap-1.5" role="group" aria-label="Select bundle size">
                {sizeChoices.map((sz) => (
                  <button
                    key={sz.code}
                    type="button"
                    onClick={() => {
                      setSelectedCode(sz.code);
                      if (isFramed && sz.allow_framed === false && sz.allow_unframed !== false) setIsFramed(false);
                      if (!isFramed && sz.allow_unframed === false && sz.allow_framed !== false) setIsFramed(true);
                    }}
                    className={`rounded-lg border px-3 py-1.5 font-label text-xs font-bold transition-colors ${
                      sz.code === activeSize?.code
                        ? 'border-primary bg-primary text-on-primary'
                        : 'border-surface-container bg-surface text-on-surface hover:border-primary/50'
                    }`}
                  >
                    {sz.code}
                  </button>
                ))}
              </div>
            )}

            {(allowUnframed || allowFramed) && (
              <div className="inline-flex rounded-xl border border-surface-container bg-surface p-0.5 font-label text-xs font-semibold">
                {allowUnframed && (
                  <button
                    type="button"
                    onClick={() => setIsFramed(false)}
                    className={`rounded-lg px-3 py-1.5 transition-colors ${
                      !isFramed ? 'bg-primary text-on-primary' : 'text-on-surface-variant hover:text-on-surface'
                    }`}
                  >
                    Without Frame
                  </button>
                )}
                {allowFramed && (
                  <button
                    type="button"
                    onClick={() => setIsFramed(true)}
                    className={`rounded-lg px-3 py-1.5 transition-colors ${
                      isFramed ? 'bg-primary text-on-primary' : 'text-on-surface-variant hover:text-on-surface'
                    }`}
                  >
                    With Frame
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-surface-container pt-4">
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-baseline gap-2.5">
                <span className="font-headline text-3xl font-semibold text-on-surface">
                  {formatINRPrice(unitPrice * safeQty)}
                </span>
                {origTotal > unitPrice && (
                  <span className="text-sm line-through text-on-surface-variant">
                    {formatINRPrice(origTotal * safeQty)}
                  </span>
                )}
                <span className="font-label text-[11px] text-on-surface-variant">
                  for {safeQty} × {collection.items.length} posters
                </span>
              </div>

              {!outOfStock && (
                <div className="inline-flex items-center rounded-xl border border-surface-container bg-surface p-0.5">
                  <button
                    type="button"
                    onClick={() => setQuantity(Math.max(1, safeQty - 1))}
                    disabled={safeQty <= 1}
                    aria-label="Decrease bundle quantity"
                    className="flex h-8 w-8 items-center justify-center rounded-lg text-on-surface hover:bg-surface-container disabled:opacity-40"
                  >
                    <Minus className="h-3.5 w-3.5" />
                  </button>
                  <span className="w-8 text-center font-label text-xs font-bold text-on-surface">{safeQty}</span>
                  <button
                    type="button"
                    onClick={() => setQuantity(Math.min(maxStock, safeQty + 1))}
                    disabled={safeQty >= maxStock}
                    aria-label="Increase bundle quantity"
                    className="flex h-8 w-8 items-center justify-center rounded-lg text-on-surface hover:bg-surface-container disabled:opacity-40"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={outOfStock}
                onClick={handleAddBundle}
                className={`btn-atelier-cta inline-flex items-center gap-2 rounded-xl px-5 py-3 font-label text-xs font-bold tracking-wider disabled:opacity-50 ${
                  added ? 'btn-atelier-success' : ''
                }`}
              >
                {outOfStock ? (
                  'Currently Out of Stock'
                ) : added ? (
                  <><Check className="h-4 w-4" /> Bundle Added</>
                ) : (
                  <><ShoppingBag className="h-4 w-4" /> Add Bundle to Bag</>
                )}
              </button>

              <button
                type="button"
                disabled={outOfStock || buyingNow}
                onClick={handleBuyBundleNow}
                className="inline-flex items-center gap-2 rounded-xl border border-ink bg-ink px-5 py-3 font-label text-xs font-bold tracking-wider text-surface transition-all hover:bg-primary hover:border-primary active:scale-[0.99] disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <Zap className="h-4 w-4" />
                <span>{outOfStock ? 'Out of Stock' : buyingNow ? 'Opening Checkout…' : `Buy Now · ${formatINRPrice(unitPrice * safeQty)}`}</span>
              </button>
            </div>
          </div>
          {actionError && (
            <p className="font-label text-xs text-error" role="alert">{actionError}</p>
          )}
        </div>
      </div>
    </section>
  );
}

export default function CollectionDetail() {
  const { id } = useParams();
  const { priceRevision } = useCart();
  const { shippingInformation } = useShipping();
  const [quickViewProduct, setQuickViewProduct] = useState(null);
  const [requestState, setRequestState] = useState({
    id: null,
    collection: null,
    error: '',
  });

  useEffect(() => {
    let active = true;
    window.scrollTo(0, 0);
    productsApi.getCollectionById(id)
      .then((data) => {
        if (active) setRequestState({ id, collection: data, error: '' });
      })
      .catch(() => {
        if (active) {
          setRequestState({
            id,
            collection: null,
            error: 'Unable to load this collection.',
          });
        }
      });
    return () => { active = false; };
  }, [id, priceRevision]);

  const loading = requestState.id !== id;
  const collection = requestState.collection;
  const error = requestState.error;

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center bg-surface py-20">
        <div className="space-y-3 text-center">
          <div className="mx-auto h-10 w-10 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          <p className="font-headline text-lg text-on-surface">Opening Collection...</p>
        </div>
      </div>
    );
  }

  if (error || !collection) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center bg-surface py-20">
        <div className="space-y-4 text-center">
          <p className="font-headline text-2xl text-on-surface" role="alert">
            {error || 'Collection not found.'}
          </p>
          <Link to="/collections" className="btn-atelier-secondary inline-flex rounded-xl px-5 py-2.5 text-xs font-semibold">
            Browse all collections
          </Link>
        </div>
      </div>
    );
  }

  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const colTitle = collection.name || 'Collection';
  const colDesc = collection.description
    ? collection.description.slice(0, 155)
    : `Explore ${colTitle} Bengali posters at PeekPage. ${shippingInformation || 'India-wide shipping.'}`;
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: 'Collections', item: `${origin}/collections` },
      { '@type': 'ListItem', position: 3, name: colTitle, item: `${origin}/collections/${collection.slug || id}` },
    ],
  };
  const bundlePriceNum = Number(collection.bundle_price || collection.original_total_price || 0);
  const productSchema = bundlePriceNum > 0
    ? {
        '@context': 'https://schema.org',
        '@type': 'Product',
        name: colTitle,
        description: colDesc,
        image: collection.heroImage || (Array.isArray(collection.preview_images) ? collection.preview_images[0] : undefined),
        category: 'Poster Collection Bundle',
        offers: {
          '@type': 'Offer',
          url: `${origin}/collections/${collection.slug || id}`,
          priceCurrency: 'INR',
          price: bundlePriceNum.toFixed(2),
          availability: (collection.bundle_stock ?? 0) > 0
            ? 'https://schema.org/InStock'
            : 'https://schema.org/OutOfStock',
        },
      }
    : null;

  return (
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-surface pb-16 sm:pb-24">
      <SeoHead
        title={`${colTitle} Posters | PeekPage`}
        description={colDesc}
        canonicalPath={`/collections/${collection.slug || id}`}
        image={collection.heroImage}
        schemas={productSchema ? [breadcrumbSchema, productSchema] : [breadcrumbSchema]}
      />
      <div className="atelier-container">
        <PromotionalBannerStrip location="COLLECTION_BANNER" className="mt-4" />

        <Link
          to="/collections"
          className="my-5 inline-flex items-center gap-2 font-label text-xs uppercase tracking-widest text-on-surface-variant transition-colors hover:text-primary sm:my-6"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>All Collections</span>
        </Link>

        {/* Hero Banner */}
        <div className="relative mb-8 overflow-hidden rounded-3xl border border-surface-container shadow-atelier animate-hero-rise sm:mb-12">
          <div className="relative aspect-[21/9] min-h-[240px] w-full bg-surface-container sm:min-h-[300px]">
            {collection.heroImage ? (
              <img src={collection.heroImage} alt={collection.name} className="h-full w-full object-cover" />
            ) : (
              <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-primary-fixed via-surface-container-low to-surface-container">
                <Palette className="h-14 w-14 text-primary/40" />
              </div>
            )}
            <div className="absolute inset-0 bg-gradient-to-t from-ink/85 via-ink/40 to-ink/15" />

            <div className="absolute bottom-6 left-5 right-5 max-w-3xl space-y-1.5 text-white sm:bottom-9 sm:left-10 sm:right-10 sm:space-y-2">
              {collection.bengaliName && (
                <span className="block font-bengali text-sm text-primary-fixed sm:text-lg">
                  {collection.bengaliName}
                </span>
              )}
              <h1 className="font-headline text-3xl font-medium leading-tight sm:text-4xl lg:text-5xl">
                {collection.name}
              </h1>
              {collection.tagline && (
                <p className="font-label text-xs tracking-wide text-white/90 sm:text-sm">
                  {collection.tagline}
                </p>
              )}
            </div>
          </div>
        </div>

        {/* Independent Purchasable Collection Bundle Card */}
        <BundlePurchaseBox collection={collection} />

        {/* Description */}
        {collection.description && (
          <div className="mb-8 max-w-4xl rounded-3xl border border-surface-container bg-surface-container-low p-6 sm:mb-12 sm:p-8">
            <div className="mb-2 flex items-center gap-2 font-label text-xs font-bold uppercase tracking-widest text-primary">
              <BookOpen className="h-4 w-4" />
              <span>About This Collection</span>
            </div>
            <p className="font-body text-xs leading-relaxed text-on-surface sm:text-sm">
              {collection.description}
            </p>
          </div>
        )}

        {/* Purchasable Collection Products */}
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-surface-container pb-4">
            <h2 className="font-headline text-2xl font-normal text-on-surface sm:text-3xl">
              {collection.is_bundle ? `Included Posters — Buy Individually (${collection.items?.length || 0})` : `Shop This Collection (${collection.items?.length || 0})`}
            </h2>
            {collection.discount_percent && Number(collection.discount_percent) > 0 && (
              <span className="atelier-badge bg-emerald-100 px-3 py-1 text-emerald-800">
                {Number(collection.discount_percent)}% Collection Offer
              </span>
            )}
          </div>

          {collection.items && collection.items.length > 0 ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5">
              {collection.items.map((product) => (
                <CollectionPurchaseCard
                  key={product.id}
                  product={product}
                  collection={collection}
                  onQuickView={setQuickViewProduct}
                />
              ))}
            </div>
          ) : (
            <div className="space-y-3 rounded-3xl border border-surface-container bg-surface-container-low p-10 text-center">
              <h3 className="font-headline text-xl text-on-surface">
                No Posters Currently in This Collection
              </h3>
              <Link
                to="/shop"
                className="btn-atelier-cta inline-flex rounded-xl px-5 py-2.5 font-label text-xs font-semibold"
              >
                Browse Full Catalog
              </Link>
            </div>
          )}
        </div>
      </div>

      <QuickViewModal
        product={quickViewProduct}
        collectionId={collection?.numericId || null}
        collectionName={collection?.name || ''}
        onClose={() => setQuickViewProduct(null)}
      />
    </div>
  );
}
