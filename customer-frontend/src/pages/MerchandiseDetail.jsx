import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  AlertCircle,
  Check,
  Heart,
  Loader2,
  Minus,
  Package,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Truck,
  Zap,
} from 'lucide-react';
import MerchandiseCard from '../components/MerchandiseCard';
import SeoHead from '../components/SeoHead';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useWishlist } from '../context/WishlistContext';
import { merchandiseApi } from '../services/api';
import { formatINRPrice } from '../utils/posterPricing';

export default function MerchandiseDetail() {
  const { slug } = useParams();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { addMerchandiseToCart, startMerchandiseBuyNow } = useCart();
  const { toggleWishlist, isInWishlist } = useWishlist();
  const [heartKey, setHeartKey] = useState(0);

  const [product, setProduct] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activeImage, setActiveImage] = useState('');
  const [selectedOptions, setSelectedOptions] = useState({});
  const [quantity, setQuantity] = useState(1);
  const [serverQuote, setServerQuote] = useState(null);
  const [addState, setAddState] = useState('idle');
  const [actionError, setActionError] = useState('');

  useEffect(() => {
    let active = true;
    window.scrollTo(0, 0);
    setLoading(true);
    setError('');
    merchandiseApi.getBySlug(slug)
      .then((data) => {
        if (!active) return;
        setProduct(data);
        setActiveImage(data.image || data.images?.[0]?.image_url || '');
        if (data.hasVariants && Array.isArray(data.variants) && data.variants.length > 0) {
          const firstInStock = data.variants.find((v) => v.in_stock) || data.variants[0];
          setSelectedOptions({ ...(firstInStock.options || {}) });
          if (firstInStock.image_url) setActiveImage(firstInStock.image_url);
        } else {
          setSelectedOptions({});
        }
        setQuantity(1);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.response?.status === 404 ? 'Merchandise item not found.' : 'Could not load merchandise details.');
        setProduct(null);
        setLoading(false);
      });
    return () => { active = false; };
  }, [slug]);

  const optionKeys = useMemo(() => {
    if (!product?.hasVariants) return [];
    if (Array.isArray(product.variantOptionsSchema) && product.variantOptionsSchema.length > 0) {
      return product.variantOptionsSchema;
    }
    const keys = new Set();
    (product.variants || []).forEach((v) => {
      Object.keys(v.options || {}).forEach((k) => keys.add(k));
    });
    return Array.from(keys);
  }, [product]);

  const optionValuesMap = useMemo(() => {
    const map = {};
    optionKeys.forEach((k) => {
      const vals = [];
      (product?.variants || []).forEach((v) => {
        const val = v.options?.[k];
        if (val !== undefined && val !== '' && !vals.includes(val)) vals.push(val);
      });
      map[k] = vals;
    });
    return map;
  }, [optionKeys, product]);

  const matchedVariant = useMemo(() => {
    if (!product?.hasVariants) return null;
    const vars = product.variants || [];
    return vars.find((v) => optionKeys.every((k) => String(v.options?.[k] ?? '') === String(selectedOptions[k] ?? ''))) || null;
  }, [product, optionKeys, selectedOptions]);

  // Verify price & stock with backend whenever variation or quantity changes
  useEffect(() => {
    if (!product) return undefined;
    if (product.hasVariants && !matchedVariant) {
      setServerQuote(null);
      return undefined;
    }
    let active = true;
    const timer = setTimeout(() => {
      merchandiseApi.calculatePrice({
        merchandiseProductId: product.id,
        merchandiseVariantId: matchedVariant?.id || null,
        quantity,
      })
        .then((q) => { if (active) setServerQuote(q); })
        .catch(() => { if (active) setServerQuote(null); });
    }, 100);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [product, matchedVariant, quantity]);

  if (loading) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    );
  }

  if (error || !product) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center p-6">
        <div className="max-w-md w-full rounded-3xl border border-surface-container bg-surface-container-low p-8 text-center space-y-4">
          <AlertCircle className="mx-auto h-8 w-8 text-error" />
          <h2 className="font-headline text-2xl text-on-surface">{error || 'Product Not Found'}</h2>
          <Link to="/merchandise" className="inline-flex rounded-xl bg-primary px-6 py-2.5 text-xs font-semibold text-on-primary">
            Back to Merchandise
          </Link>
        </div>
      </div>
    );
  }

  const availableStock = product.hasVariants
    ? (matchedVariant ? Number(matchedVariant.stock_quantity) : 0)
    : Number(product.effectiveStock ?? product.stockQuantity ?? 0);
  const isOutOfStock = product.hasVariants
    ? (!matchedVariant || !matchedVariant.in_stock || availableStock <= 0)
    : availableStock <= 0;
  const unitPrice = serverQuote
    ? Number(serverQuote.unit_price)
    : Number(matchedVariant ? matchedVariant.effective_price : product.sellingPrice) || 0;
  const regularPrice = serverQuote
    ? Number(serverQuote.regular_unit_price)
    : Number(matchedVariant ? (matchedVariant.effective_original_price || matchedVariant.effective_price) : (product.originalPrice || product.sellingPrice)) || unitPrice;
  const hasDiscount = regularPrice > unitPrice;
  const discountPct = hasDiscount && regularPrice > 0 ? Math.round(((regularPrice - unitPrice) / regularPrice) * 100) : 0;
  const totalPrice = Number((unitPrice * quantity).toFixed(2));
  const gallery = Array.isArray(product.images) ? product.images : [];
  const primaryCat = product.categoryDetails?.[0] || null;

  const handleSelectOption = (key, val) => {
    const next = { ...selectedOptions, [key]: val };
    setSelectedOptions(next);
    setActionError('');
    const candidate = (product.variants || []).find((v) => optionKeys.every((k) => String(v.options?.[k] ?? '') === String(next[k] ?? '')));
    if (candidate?.image_url) setActiveImage(candidate.image_url);
    if (candidate && candidate.stock_quantity > 0) {
      setQuantity((q) => Math.min(q, candidate.stock_quantity));
    }
  };

  const handleAdd = () => {
    if (isOutOfStock) return;
    setActionError('');
    setAddState('loading');
    const res = addMerchandiseToCart(product, { variant: matchedVariant, quantity });
    if (res?.success) {
      setAddState('success');
      setTimeout(() => setAddState('idle'), 1600);
    } else {
      setAddState('idle');
      setActionError(res?.error || 'Could not add item to bag.');
    }
  };

  const handleBuyNow = () => {
    if (isOutOfStock) return;
    setActionError('');
    const res = startMerchandiseBuyNow(product, { variant: matchedVariant, quantity });
    if (!res?.success) {
      setActionError(res?.error || 'Could not start checkout.');
      return;
    }
    if (!isAuthenticated) {
      navigate('/login?redirect=/checkout', { state: { from: '/checkout', buyNow: true } });
    } else {
      navigate('/checkout');
    }
  };

  return (
    <div className="min-h-screen bg-surface pb-16 sm:pb-24">
      <SeoHead
        title={product.seoTitle || `${product.title} | PeekPage Merchandise`}
        description={(product.seoDescription || product.description || product.title).slice(0, 160)}
        canonicalPath={`/merchandise/${product.slug}`}
        image={product.image}
      />

      <div className="atelier-container pt-6">
        {/* Breadcrumbs */}
        <nav className="mb-6 flex items-center gap-2 font-label text-xs uppercase tracking-wider text-on-surface-variant truncate">
          <Link to="/" className="hover:text-primary">Home</Link>
          <span>/</span>
          <Link to="/merchandise" className="hover:text-primary">Merchandise</Link>
          {primaryCat && (
            <>
              <span>/</span>
              <Link to={`/merchandise/category/${primaryCat.slug}`} className="hover:text-primary">{primaryCat.name}</Link>
            </>
          )}
          <span>/</span>
          <span className="truncate font-semibold text-primary">{product.title}</span>
        </nav>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 items-start">
          {/* Left Image Gallery */}
          <div className="lg:col-span-6 space-y-3">
            <div className="relative aspect-square w-full overflow-hidden rounded-3xl border border-surface-container bg-surface-container-low shadow-subtle">
              {activeImage ? (
                <img src={activeImage} alt={product.title} className="h-full w-full object-cover" />
              ) : (
                <div className="flex h-full w-full flex-col items-center justify-center text-on-surface-variant gap-2">
                  <Package className="h-12 w-12 opacity-40" />
                  <span className="text-xs">No image available</span>
                </div>
              )}
              <span className="absolute left-3 top-3 rounded-full bg-ink/88 px-3 py-1 font-label text-[10px] font-bold uppercase tracking-wider text-surface">
                MERCHANDISE
              </span>
            </div>

            {gallery.length > 1 && (
              <div className="flex gap-2 overflow-x-auto pb-1">
                {gallery.map((img) => (
                  <button
                    key={img.id}
                    type="button"
                    onClick={() => setActiveImage(img.image_url)}
                    className={`h-16 w-16 sm:h-20 sm:w-20 shrink-0 overflow-hidden rounded-xl border-2 transition-all ${
                      activeImage === img.image_url ? 'border-primary shadow-sm' : 'border-surface-container opacity-75 hover:opacity-100'
                    }`}
                  >
                    <img src={img.image_url} alt={img.alt_text || product.title} className="h-full w-full object-cover" />
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Right Product Info & Variant Selector */}
          <div className="lg:col-span-6 space-y-5">
            <div className="space-y-2 border-b border-surface-container pb-5">
              <div className="flex flex-wrap items-center gap-2">
                {primaryCat && (
                  <span className="rounded-full bg-secondary-container px-3 py-1 font-label text-[10px] font-bold uppercase tracking-wider text-on-surface">
                    {primaryCat.name}
                  </span>
                )}
                {(product.badges || []).map((b) => (
                  <span key={b} className="rounded-full bg-primary/12 px-2.5 py-1 font-label text-[10px] font-bold uppercase tracking-wider text-primary">
                    {b}
                  </span>
                ))}
              </div>
              <h1 className="font-headline text-3xl sm:text-4xl text-on-surface leading-tight">{product.title}</h1>
              <p className="font-label text-xs text-on-surface-variant">
                SKU: <strong className="text-on-surface">{matchedVariant?.sku || product.sku}</strong>
              </p>
            </div>

            {/* Price Card */}
            <div className="rounded-2xl border border-surface-container bg-surface-container-low p-4 space-y-1.5">
              <div className="flex items-baseline flex-wrap gap-2.5">
                <span key={`mp-${unitPrice}-${quantity}`} className="font-headline text-3xl sm:text-4xl font-semibold text-on-surface animate-price-pop">
                  {formatINRPrice(unitPrice)}
                </span>
                {hasDiscount && (
                  <>
                    <span className="font-label text-sm text-on-surface-variant line-through">
                      {formatINRPrice(regularPrice)}
                    </span>
                    <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 font-label text-[11px] font-bold text-emerald-800">
                      Save {discountPct}%
                    </span>
                  </>
                )}
              </div>
              <p className="font-label text-xs text-on-surface-variant">
                {isOutOfStock ? (
                  <span className="font-bold text-error">Currently out of stock</span>
                ) : availableStock <= 5 ? (
                  <span className="font-bold text-amber-700">Hurry! Only {availableStock} left in stock</span>
                ) : (
                  <span className="font-semibold text-emerald-700">In Stock ({availableStock} available)</span>
                )}
              </p>
            </div>

            {/* Dynamic Variations */}
            {optionKeys.length > 0 && (
              <div className="space-y-4">
                {optionKeys.map((key) => (
                  <div key={key} className="space-y-2">
                    <span className="block font-label text-xs font-bold uppercase tracking-wider text-on-surface">
                      {key}: <span className="text-primary">{selectedOptions[key] || 'Select'}</span>
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {(optionValuesMap[key] || []).map((val) => {
                        const isSelected = selectedOptions[key] === val;
                        const hasMatchingStock = (product.variants || []).some(
                          (v) => v.options?.[key] === val && v.is_active && v.stock_quantity > 0
                        );
                        return (
                          <button
                            key={val}
                            type="button"
                            onClick={() => handleSelectOption(key, val)}
                            className={`rounded-xl border px-4 py-2 font-label text-xs font-semibold transition-all ${
                              isSelected
                                ? 'border-primary bg-primary text-on-primary shadow-sm'
                                : hasMatchingStock
                                  ? 'border-surface-container bg-surface-container-lowest text-on-surface hover:border-primary/60'
                                  : 'border-surface-container bg-surface-container/50 text-on-surface-variant line-through opacity-70'
                            }`}
                          >
                            {val}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Quantity & CTA Buttons */}
            <div className="space-y-3 pt-2">
              <div className="flex items-center gap-3">
                <div className="flex items-center rounded-xl border border-surface-container bg-surface-container-low p-1">
                  <button
                    type="button"
                    disabled={quantity <= 1 || isOutOfStock}
                    onClick={() => setQuantity((q) => Math.max(1, q - 1))}
                    className="flex h-9 w-9 items-center justify-center rounded-lg hover:bg-surface disabled:opacity-35"
                    aria-label="Decrease quantity"
                  >
                    <Minus className="h-4 w-4" />
                  </button>
                  <span className="w-10 text-center font-label text-sm font-bold">{quantity}</span>
                  <button
                    type="button"
                    disabled={isOutOfStock || quantity >= availableStock}
                    onClick={() => setQuantity((q) => Math.min(availableStock, q + 1))}
                    className="flex h-9 w-9 items-center justify-center rounded-lg hover:bg-surface disabled:opacity-35"
                    aria-label="Increase quantity"
                  >
                    <Plus className="h-4 w-4" />
                  </button>
                </div>

                <button
                  type="button"
                  disabled={isOutOfStock || addState === 'loading'}
                  onClick={handleAdd}
                  className="btn-atelier-cta flex-1 inline-flex items-center justify-center gap-2 rounded-xl px-6 py-3 font-label text-xs sm:text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {addState === 'loading' ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : addState === 'success' ? (
                    <>
                      <Check className="h-4 w-4" />
                      <span>Added to Bag!</span>
                    </>
                  ) : (
                    <>
                      <ShoppingBag className="h-4 w-4" />
                      <span>{isOutOfStock ? 'Out of Stock' : `Add to Bag • ${formatINRPrice(totalPrice)}`}</span>
                    </>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setHeartKey((k) => k + 1);
                    toggleWishlist(product, 'merchandise');
                  }}
                  aria-pressed={isInWishlist(product.id, 'merchandise')}
                  aria-label={isInWishlist(product.id, 'merchandise') ? `Remove ${product.title} from wishlist` : `Save ${product.title} to wishlist`}
                  className={`flex h-11 w-11 sm:h-12 sm:w-12 shrink-0 items-center justify-center rounded-xl border transition-all ${
                    isInWishlist(product.id, 'merchandise')
                      ? 'border-tertiary bg-tertiary text-white'
                      : 'border-surface-container bg-surface-container-low text-on-surface hover:border-tertiary/50 hover:text-tertiary'
                  }`}
                >
                  <Heart
                    key={heartKey}
                    className={`h-5 w-5 ${isInWishlist(product.id, 'merchandise') ? 'fill-current animate-heart-pop' : ''}`}
                  />
                </button>
              </div>

              <button
                type="button"
                disabled={isOutOfStock}
                onClick={handleBuyNow}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-ink bg-ink py-3 font-label text-xs sm:text-sm font-semibold text-surface transition-colors hover:bg-primary hover:border-primary disabled:opacity-45 disabled:cursor-not-allowed"
              >
                <Zap className="h-4 w-4" />
                <span>{isOutOfStock ? 'Unavailable' : `Buy Now • ${formatINRPrice(totalPrice)}`}</span>
              </button>

              {actionError && (
                <p className="flex items-center gap-1.5 text-xs font-label text-error" role="alert">
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" /> {actionError}
                </p>
              )}
            </div>

            {product.description && (
              <div className="border-t border-surface-container pt-5 space-y-2">
                <h2 className="font-headline text-lg text-on-surface">Product Details</h2>
                <p className="whitespace-pre-line font-body text-xs sm:text-sm leading-relaxed text-on-surface-variant">
                  {product.description}
                </p>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3 pt-2 text-[11px] font-label text-on-surface-variant">
              <div className="flex items-center gap-2 rounded-xl bg-surface-container-low px-3 py-2">
                <Truck className="h-4 w-4 text-primary shrink-0" />
                <span>Pan-India Shipping</span>
              </div>
              <div className="flex items-center gap-2 rounded-xl bg-surface-container-low px-3 py-2">
                <ShieldCheck className="h-4 w-4 text-primary shrink-0" />
                <span>Server-Verified Pricing</span>
              </div>
            </div>
          </div>
        </div>

        {/* Related Merchandise */}
        {Array.isArray(product.relatedProducts) && product.relatedProducts.length > 0 && (
          <section className="mt-16 border-t border-surface-container pt-10 space-y-5">
            <h2 className="font-headline text-2xl sm:text-3xl text-on-surface">Related Merchandise</h2>
            <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
              {product.relatedProducts.map((rel) => (
                <MerchandiseCard key={rel.id} product={rel} />
              ))}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}
