import { useState, useEffect } from 'react';
import { useParams, Link, useNavigate, useSearchParams } from 'react-router-dom';
import {
  Heart,
  ShoppingBag,
  ShieldCheck,
  Award,
  Truck,
  RotateCcw,
  Share2,
  Star,
  ChevronRight,
  AlertCircle,
  Check,
  Loader2,
  Sparkles,
  Minus,
  Plus,
  Zap,
} from 'lucide-react';
import FrameVisualizer from '../components/FrameVisualizer';
import ProductCard from '../components/ProductCard';
import QuickViewModal from '../components/QuickViewModal';
import RevealOnScroll from '../components/RevealOnScroll';
import SeoHead from '../components/SeoHead';
import { PromotionalBannerStrip } from '../components/DynamicPromotionsAndNotices';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useShipping } from '../context/ShippingContext';
import { useWishlist } from '../context/WishlistContext';
import {
  productsApi,
  FRAME_FINISHES,
  MAT_OPTIONS
} from '../services/api';
import {
  computeMrpDiscount,
  evaluatePosterPricing,
  formatINRPrice,
  formatTierLabel,
  getAvailableSizeOptions,
  getMinOrderQuantity,
} from '../utils/posterPricing';

export default function ProductDetail() {
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const collectionContextSlug = searchParams.get('collection') || '';
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const { addToCart, startBuyNow, globalPricingTable, getStandardCartQtyForSize, priceRevision } = useCart();
  const { deliveryChargeLabel, shippingSummary, shippingInformation, ready: shippingReady } = useShipping();
  const { toggleWishlist, isInWishlist } = useWishlist();

  const [product, setProduct] = useState(null);
  const [purchaseOptions, setPurchaseOptions] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [relatedProducts, setRelatedProducts] = useState([]);

  // Customization state
  const [selectedSizeId, setSelectedSizeId] = useState('A4');
  const [isFramed, setIsFramed] = useState(false);
  const [selectedCustomOption, setSelectedCustomOption] = useState(null);
  const [selectedFrame] = useState(FRAME_FINISHES[0]); // Unframed
  const [selectedMat] = useState(MAT_OPTIONS[0]); // Full bleed
  const [quantity, setQuantity] = useState(1);
  const [serverQuote, setServerQuote] = useState(null);
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [quoteError, setQuoteError] = useState('');
  const [activeTab, setActiveTab] = useState('provenance');
  const [copiedNotice, setCopiedNotice] = useState(false);
  const [addState, setAddState] = useState('idle'); // idle | loading | success
  const [buyNowBusy, setBuyNowBusy] = useState(false);
  const [buyNowError, setBuyNowError] = useState('');
  const [rippleKey, setRippleKey] = useState(0);
  const [pricePulseKey, setPricePulseKey] = useState(0);
  const [heartKey, setHeartKey] = useState(0);
  const [quickViewProduct, setQuickViewProduct] = useState(null);

  useEffect(() => {
    let active = true;
    if (priceRevision === 0) {
      window.scrollTo(0, 0);
      setLoading(true);
      setError(null);
      setServerQuote(null);
    }
    Promise.all([
      productsApi.getById(id),
      productsApi.getPurchaseOptions(id, collectionContextSlug || null).catch(() => null),
    ])
      .then(([data, pOpts]) => {
        if (!active) return;
        if (!data) {
          setError('Artwork not found in the atelier archives.');
          setProduct(null);
        } else {
          setProduct(data);
          setPurchaseOptions(pOpts);
          if (priceRevision === 0) {
            const optSizes = Array.isArray(pOpts?.sizes) && pOpts.sizes.length > 0 ? pOpts.sizes : null;
            const options = getAvailableSizeOptions(data);
            const defaultOpt = (optSizes && (optSizes.find((o) => o.size === 'A4') || optSizes[0]))
              || (options.find((opt) => opt.id === 'A4') || options[0]);
            if (defaultOpt) {
              const sid = defaultOpt.size || defaultOpt.id;
              setSelectedSizeId(sid);
              setQuantity(getMinOrderQuantity(data, sid));
              if (defaultOpt.allow_unframed === false && defaultOpt.allow_framed === true) {
                setIsFramed(true);
              } else {
                setIsFramed(false);
              }
            }
          }
        }
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        const notFound = err?.response?.status === 404;
        setError(notFound ? 'Artwork not found in the atelier archives.' : (err.message || 'Unable to consult archival folio.'));
        setProduct(null);
        setLoading(false);
      });
    return () => { active = false; };
  }, [id, collectionContextSlug, priceRevision]);

  const isSpecialPricing = product?.pricingMode === 'SPECIAL';
  const activeProfileIdForSize = (() => {
    if (!product) return null;
    const opts = getAvailableSizeOptions(product);
    const cur = opts.find((o) => o.id === selectedSizeId) || opts[0];
    return cur?.pricingProfileId ?? product.pricingProfileId ?? null;
  })();
  const existingCartSizeQty = product && !isSpecialPricing
    ? getStandardCartQtyForSize(selectedSizeId, null, activeProfileIdForSize)
    : 0;

  // Verify live quote with backend whenever product, size, frame, custom option, collection, quantity, cart qty, or priceRevision changes
  useEffect(() => {
    if (!product?.id || !selectedSizeId) return undefined;
    let active = true;
    const reqId = Date.now() + Math.random();
    const effFramed = selectedCustomOption ? Boolean(selectedCustomOption.is_framed) : isFramed;
    const customOptId = selectedCustomOption && selectedCustomOption.source === 'CUSTOM_OPTION' ? selectedCustomOption.id : null;
    const colId = purchaseOptions?.collection?.id || null;
    const colOptName = selectedCustomOption && selectedCustomOption.source === 'COLLECTION' ? selectedCustomOption.name : '';
    const timer = setTimeout(() => {
      if (active) {
        setQuoteLoading(true);
        setQuoteError('');
      }
      productsApi.calculatePrice({
        posterId: product.id,
        size: selectedSizeId,
        quantity,
        cartSizeQuantity: existingCartSizeQty,
        isFramed: effFramed,
        frameType: effFramed ? (purchaseOptions?.default_frame_type || 'Standard Frame') : 'None',
        customOptionId: customOptId,
        collectionId: colId,
        collectionOptionName: colOptName,
      })
        .then((quote) => {
          if (active) {
            setServerQuote({ ...quote, _reqId: reqId });
            setQuoteError('');
          }
        })
        .catch((err) => {
          if (active) {
            setServerQuote(null);
            const msg = err?.response?.data?.error;
            if (msg) setQuoteError(msg);
          }
        })
        .finally(() => {
          if (active) setQuoteLoading(false);
        });
    }, 120);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [
    product?.id,
    selectedSizeId,
    isFramed,
    selectedCustomOption,
    purchaseOptions?.collection?.id,
    purchaseOptions?.default_frame_type,
    quantity,
    existingCartSizeQty,
    priceRevision,
  ]);

  useEffect(() => {
    if (product) {
      productsApi
        .getAll()
        .then((data) => {
          const list = (data.results || []).filter((p) => p.id !== product.id);
          const sameCat = list.filter((p) => p.category === product.category);
          const otherCat = list.filter((p) => p.category !== product.category);
          setRelatedProducts([...sameCat, ...otherCat].slice(0, 4));
        })
        .catch(() => {
          setRelatedProducts([]);
        });
    }
  }, [product]);

  if (loading) {
    return (
      <div className="min-h-screen py-20 flex items-center justify-center">
        <div className="text-center space-y-3">
          <div className="w-10 h-10 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="font-headline text-lg text-on-surface">Consulting Archival Folio...</p>
        </div>
      </div>
    );
  }

  if (error || !product) {
    return (
      <div className="min-h-screen py-20 bg-surface flex items-center justify-center">
        <div className="max-w-md w-full mx-auto p-6 sm:p-8 text-center space-y-4 bg-surface-container-low rounded-3xl border border-surface-container">
          <div className="w-12 h-12 rounded-full bg-error/10 text-error flex items-center justify-center mx-auto">
            <AlertCircle className="w-6 h-6" />
          </div>
          <h2 className="font-headline text-2xl text-on-surface">Artwork Not Found</h2>
          <p className="text-xs sm:text-sm font-body text-on-surface-variant leading-relaxed">
            {error || 'This plate does not exist or has been retired from the active atelier catalog.'}
          </p>
          <div className="pt-2">
            <Link
              to="/shop"
              className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-primary text-on-primary font-label text-xs font-semibold hover:bg-primary-hover transition-colors"
            >
              <span>Explore Complete Catalog</span>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const isFavorited = isInWishlist(product.id);
  const availableSizes = getAvailableSizeOptions(product);
  const hasEnabledSizes = Array.isArray(product.sizePricings)
    ? product.sizePricings.some((sp) => sp.is_enabled !== false)
    : availableSizes.length > 0;
  const selectedSize = availableSizes.find((size) => size.id === selectedSizeId) || availableSizes[0];
  const isSelectedSizeValid = Boolean(hasEnabledSizes && selectedSize && availableSizes.some((s) => s.id === selectedSize.id));
  const minOrderQty = getMinOrderQuantity(product, selectedSize.id);
  const effIsFramedNow = selectedCustomOption ? Boolean(selectedCustomOption.is_framed) : isFramed;
  const localPricing = evaluatePosterPricing(product, selectedSize.id, quantity, {
    globalPricingTable,
    extraCartQty: existingCartSizeQty,
    isFramed: effIsFramedNow,
  });
  const activeQuoteMatches = (
    serverQuote
    && Number(serverQuote.poster_id) === Number(product.id)
    && serverQuote.size === selectedSize.id
    && Number(serverQuote.quantity) === Number(quantity)
    && Boolean(serverQuote.is_framed) === Boolean(effIsFramedNow)
    && (
      isSpecialPricing
      || selectedCustomOption
      || (purchaseOptions?.collection?.id && serverQuote.pricing_source === 'COLLECTION')
      || (effIsFramedNow && serverQuote.frame_pricing_mode === 'TOTAL')
      || Number(serverQuote.global_group_quantity ?? quantity) === Number(quantity + existingCartSizeQty)
    )
  );
  const backendSizeEntry = Array.isArray(purchaseOptions?.sizes)
    ? purchaseOptions.sizes.find((s) => s.size === selectedSize.id)
    : null;
  const allowUnframedOption = backendSizeEntry ? backendSizeEntry.allow_unframed : (product.allowUnframed !== false);
  const allowFramedOption = backendSizeEntry ? backendSizeEntry.allow_framed : (product.allowFramed !== false);
  const activeCollectionCtx = purchaseOptions?.collection || null;
  const customOptList = [
    ...(Array.isArray(purchaseOptions?.custom_options) ? purchaseOptions.custom_options : []),
    ...(Array.isArray(purchaseOptions?.collection_options) ? purchaseOptions.collection_options : []),
  ];

  const hasHardOverride = Boolean(
    selectedCustomOption
    || (activeCollectionCtx && backendSizeEntry?.pricing_source === 'COLLECTION')
  );

  // Authoritative server quote takes priority for BOTH unframed AND framed posters!
  const unitPrice = activeQuoteMatches
    ? Number(serverQuote.unit_price)
    : selectedCustomOption
      ? Number(selectedCustomOption.price)
      : hasHardOverride && backendSizeEntry
        ? Number(isFramed ? backendSizeEntry.framed_price : backendSizeEntry.unframed_price)
        : localPricing.unitPrice;
  const regularUnitPrice = activeQuoteMatches
    ? Number(serverQuote.regular_unit_price)
    : (hasHardOverride ? unitPrice : localPricing.regularUnitPrice);
  const posterUnitPrice = activeQuoteMatches
    ? Number(serverQuote.poster_unit_price ?? serverQuote.unit_price)
    : (hasHardOverride ? unitPrice : localPricing.posterUnitPrice);
  const frameUnitCharge = activeQuoteMatches
    ? Number(serverQuote.frame_price || 0)
    : (effIsFramedNow ? Number(backendSizeEntry?.frame_price ?? localPricing.framePrice ?? 0) : 0);
  const posterSubtotal = activeQuoteMatches
    ? Number(serverQuote.poster_subtotal ?? (posterUnitPrice * quantity))
    : Number((posterUnitPrice * quantity).toFixed(2));
  const frameSubtotal = activeQuoteMatches
    ? Number(serverQuote.frame_subtotal ?? (effIsFramedNow && serverQuote.frame_pricing_mode === 'ADDITIONAL' ? frameUnitCharge * quantity : 0))
    : Number((effIsFramedNow && localPricing.framePricingMode === 'ADDITIONAL' ? frameUnitCharge * quantity : 0).toFixed(2));
  const totalPrice = activeQuoteMatches
    ? Number(serverQuote.total_price)
    : Number((unitPrice * quantity).toFixed(2));
  const savings = activeQuoteMatches
    ? Number(serverQuote.savings)
    : (hasHardOverride ? 0 : localPricing.savings);
  const bulkDiscountApplied = activeQuoteMatches
    ? Boolean(serverQuote.bulk_discount_applied)
    : (hasHardOverride ? false : localPricing.bulkDiscountApplied);
  const appliedTierLabel = activeQuoteMatches
    ? serverQuote.applied_tier_label
    : (selectedCustomOption
      ? selectedCustomOption.name
      : activeCollectionCtx && backendSizeEntry?.pricing_source === 'COLLECTION'
        ? `Collection: ${activeCollectionCtx.name}`
        : localPricing.appliedTierLabel);
  const nextTier = activeQuoteMatches
    ? serverQuote.next_tier
    : (hasHardOverride ? null : localPricing.nextTier);

  const handleSelectSize = (sizeObj) => {
    setSelectedSizeId(sizeObj.id);
    setSelectedCustomOption(null);
    const nextBackendSize = Array.isArray(purchaseOptions?.sizes)
      ? purchaseOptions.sizes.find((s) => s.size === sizeObj.id)
      : null;
    if (nextBackendSize) {
      if (isFramed && !nextBackendSize.allow_framed && nextBackendSize.allow_unframed) setIsFramed(false);
      if (!isFramed && !nextBackendSize.allow_unframed && nextBackendSize.allow_framed) setIsFramed(true);
    }
    const nextMin = getMinOrderQuantity(product, sizeObj.id);
    setQuantity((prev) => Math.max(nextMin, prev));
    setPricePulseKey((k) => k + 1);
  };

  const handleQuantityChange = (nextVal) => {
    const clamped = Math.min(500, Math.max(minOrderQty, nextVal));
    setQuantity(clamped);
    setPricePulseKey((k) => k + 1);
  };

  const isOutOfStock = product.stock !== undefined && product.stock !== null && Number(product.stock) <= 0;

  const buildPurchaseOptions = () => {
    const effFramed = selectedCustomOption ? Boolean(selectedCustomOption.is_framed) : isFramed;
    const frameName = backendSizeEntry?.frame_type_name || purchaseOptions?.default_frame_type || 'Standard Frame';
    return {
      size: {
        ...selectedSize,
        dimensions: backendSizeEntry?.dimensions || selectedSize.dimensions || '',
      },
      frame: effFramed
        ? { id: frameName, name: frameName, price: Number(backendSizeEntry?.frame_price || 0) }
        : selectedFrame,
      mat: selectedMat,
      isFramed: effFramed,
      framePrice: effFramed ? Number(backendSizeEntry?.frame_price || 0) : 0,
      customOptionId: selectedCustomOption && selectedCustomOption.source === 'CUSTOM_OPTION' ? selectedCustomOption.id : null,
      customOptionName: selectedCustomOption ? selectedCustomOption.name : '',
      collectionId: activeCollectionCtx ? activeCollectionCtx.id : null,
      collectionName: activeCollectionCtx ? activeCollectionCtx.name : '',
      collectionOptionName: selectedCustomOption && selectedCustomOption.source === 'COLLECTION' ? selectedCustomOption.name : '',
      pricingSource: selectedCustomOption?.source || backendSizeEntry?.pricing_source || '',
      unitPriceOverride: hasHardOverride ? unitPrice : null,
      appliedTierLabel,
      quantity,
    };
  };

  const handleAddToCart = () => {
    if (!isSelectedSizeValid || isOutOfStock || addState === 'loading') return;
    setBuyNowError('');
    setRippleKey((k) => k + 1);
    setAddState('loading');
    setTimeout(() => {
      const result = addToCart(product, {
        ...buildPurchaseOptions(),
        openDrawer: false,
        showToast: true,
      });
      if (result?.success) {
        setAddState('success');
        setTimeout(() => setAddState('idle'), 1700);
      } else {
        setAddState('idle');
        if (result?.error) setBuyNowError(result.error);
      }
    }, 220);
  };

  const handleBuyNow = () => {
    if (!isSelectedSizeValid || isOutOfStock || buyNowBusy) return;
    setBuyNowError('');
    setBuyNowBusy(true);
    const result = startBuyNow(product, buildPurchaseOptions());
    if (!result?.success) {
      setBuyNowBusy(false);
      setBuyNowError(result?.error || 'Could not start Buy Now checkout.');
      return;
    }
    if (!isAuthenticated) {
      navigate('/login?redirect=/checkout', { state: { from: '/checkout', buyNow: true } });
    } else {
      navigate('/checkout');
    }
  };

  const handleShare = () => {
    navigator.clipboard.writeText(window.location.href);
    setCopiedNotice(true);
    setTimeout(() => setCopiedNotice(false), 2500);
  };

  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const seoPrice = Number(unitPrice || product.price || 0).toFixed(2);
  const seoDescription = (
    product.description ||
    `Shop ${product.title} at PeekPage. Explore Bengali poster art and culture designs. ${shippingInformation || ''}`.trim()
  ).slice(0, 160);
  const productSchema = {
    '@context': 'https://schema.org',
    '@type': 'Product',
    name: product.title,
    description: seoDescription,
    url: `${origin}/product/${product.id}`,
    brand: { '@type': 'Brand', name: 'PeekPage' },
    offers: {
      '@type': 'Offer',
      url: `${origin}/product/${product.id}`,
      priceCurrency: 'INR',
      price: seoPrice,
      availability: Number(product.stock) > 0
        ? 'https://schema.org/InStock'
        : 'https://schema.org/OutOfStock',
      itemCondition: 'https://schema.org/NewCondition',
    },
    ...(product.image ? { image: [product.image] } : {}),
    ...(product.sku ? { sku: product.sku } : {}),
  };
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: 'Shop Posters', item: `${origin}/shop` },
      { '@type': 'ListItem', position: 3, name: product.title, item: `${origin}/product/${product.id}` },
    ],
  };

  return (
    <div className="min-h-screen pb-16 sm:pb-20 bg-surface w-full max-w-full overflow-x-hidden">
      <SeoHead
        title={`${product.title} | Bengali Poster Online – PeekPage`}
        description={seoDescription}
        canonicalPath={`/product/${product.id}`}
        image={product.image}
        ogType="product"
        schemas={[productSchema, breadcrumbSchema]}
      />
      <div className="atelier-container">
        
        {/* Product Page Promotional Ribbon */}
        <PromotionalBannerStrip location="PRODUCT_RIBBON" className="my-3" />

        {/* Curatorial Breadcrumbs */}
        <nav className="flex items-center gap-2 text-xs font-label text-on-surface-variant uppercase tracking-wider my-4 sm:my-6 truncate">
          <Link to="/" className="hover:text-primary transition-colors flex-shrink-0">Home</Link>
          <span>/</span>
          <Link to="/shop" className="hover:text-primary transition-colors flex-shrink-0">Catalog</Link>
          <span>/</span>
          <span className="text-primary font-semibold truncate max-w-[150px] sm:max-w-xs">{product.title}</span>
        </nav>

        {/* 2-Column Art Layout: Left Visualizer & Right Purchase Architecture */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-14 items-start w-full">
          
          {/* Left Column: Interactive Poster Preview (sticky on desktop) */}
          <div className="w-full max-w-full lg:col-span-7 lg:sticky lg:top-[132px]">
            <FrameVisualizer
              product={product}
              selectedSize={selectedSize}
              setSelectedSize={handleSelectSize}
              availableSizes={availableSizes}
              isFramed={selectedCustomOption ? Boolean(selectedCustomOption.is_framed) : isFramed}
              selectedFrame={selectedFrame}
              selectedMat={selectedMat}
            />
          </div>

          {/* Right Column: Title, Provenance, Specs, Pricing & Add to Bag */}
          <div className="lg:col-span-5 flex flex-col gap-5 sm:gap-6 w-full max-w-full">
            
            {/* Header / Badges */}
            <div className="space-y-2.5 pb-5 sm:pb-6 border-b border-surface-container">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="px-2.5 sm:px-3 py-1 rounded-full bg-secondary-container text-on-surface text-[10px] sm:text-xs font-label uppercase font-bold tracking-widest truncate">
                    {product.collection}
                  </span>
                  {activeCollectionCtx && (
                    <span className="px-2.5 py-1 rounded-full bg-purple-100 text-purple-900 text-[10px] font-label uppercase font-bold tracking-wider">
                      Collection: {activeCollectionCtx.name}
                    </span>
                  )}
                  {(product.badges || []).map((badge) => (
                    <span
                      key={badge}
                      className="px-2.5 py-1 rounded-full bg-primary/12 text-primary text-[10px] font-label uppercase font-bold tracking-wider"
                    >
                      {badge}
                    </span>
                  ))}
                </div>
                <span className="text-[10px] sm:text-[11px] font-label uppercase tracking-widest text-primary font-semibold flex-shrink-0">
                  {product.edition || 'Curatorial Proof'}
                </span>
              </div>

              <h1 className="font-headline text-2xl sm:text-4xl text-on-surface font-normal leading-tight">
                {product.title}
              </h1>

              <p className="font-bengali text-sm sm:text-lg text-primary font-medium">
                {product.bengaliTitle}
              </p>

              {/* Rating & Reviews (Displayed strictly when provided by backend) */}
              {product.rating ? (
                <div className="flex items-center gap-2 sm:gap-3 pt-1">
                  <div className="flex items-center text-gold-dark" aria-label={`Rated ${product.rating} out of 5`}>
                    {[...Array(5)].map((_, i) => (
                      <Star
                        key={i}
                        className={`w-3.5 h-3.5 ${
                          i < Math.round(Number(product.rating))
                            ? 'fill-current'
                            : 'text-outline-variant'
                        }`}
                      />
                    ))}
                  </div>
                  <span className="text-xs font-label font-bold text-on-surface">{product.rating}</span>
                  {product.reviewsCount ? (
                    <span className="text-xs font-label text-on-surface-variant">
                      ({product.reviewsCount} Review{Number(product.reviewsCount) === 1 ? '' : 's'})
                    </span>
                  ) : null}
                </div>
              ) : (
                <div className="pt-1">
                  <span className="text-xs font-label text-on-surface-variant italic">
                    Unframed poster print • {shippingInformation || 'Ships across India'}
                  </span>
                </div>
              )}
            </div>

            {/* Dynamic Pricing Summary */}
            <div className="p-4 sm:p-5 rounded-2xl bg-gradient-to-br from-surface-container-low via-surface-container-lowest to-surface-container-low border border-surface-container shadow-subtle space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <span className="text-[10px] uppercase font-label tracking-widest text-on-surface-variant block">
                    {selectedSize.name} Poster • Qty {quantity}
                  </span>
                  <div className="flex items-baseline flex-wrap gap-2 mt-1">
                    <span
                      key={`total-${pricePulseKey}-${totalPrice}`}
                      className="font-headline text-3xl sm:text-4xl font-semibold text-on-surface animate-price-pop inline-block"
                    >
                      {formatINRPrice(totalPrice)}
                    </span>
                    {(() => {
                      const mrpInfo = !effIsFramedNow
                        ? computeMrpDiscount(product.mrp, unitPrice, { allowFree: true })
                        : { hasDiscount: false, mrp: null, discountPercentage: 0 };
                      const showConfiguredMrp = mrpInfo.hasDiscount;
                      const refTotal = showConfiguredMrp ? (mrpInfo.mrp * quantity) : (bulkDiscountApplied ? regularUnitPrice * quantity : 0);
                      const discPct = mrpInfo.discountPercentage;
                      if (!refTotal) return null;
                      return (
                        <>
                          <span className="text-xs sm:text-sm line-through text-on-surface-variant">
                            {showConfiguredMrp ? `MRP: ${formatINRPrice(refTotal)}` : formatINRPrice(refTotal)}
                          </span>
                          {showConfiguredMrp && discPct > 0 && (
                            <span className="rounded-full bg-emerald-100 px-2 py-0.5 font-label text-[10px] font-bold uppercase text-emerald-800">
                              {discPct}% OFF
                            </span>
                          )}
                        </>
                      );
                    })()}
                  </div>
                  <p className="text-xs font-label text-on-surface-variant mt-0.5">
                    {quantity} × <strong className="text-on-surface">{formatINRPrice(unitPrice)}</strong> each
                    {appliedTierLabel && appliedTierLabel !== 'Regular price' && (
                      <span className="ml-1.5 text-primary font-semibold">({appliedTierLabel})</span>
                    )}
                  </p>
                </div>

                <div className="text-right shrink-0">
                  <span className="inline-block px-2 sm:px-2.5 py-1 rounded-md bg-tertiary/10 text-tertiary font-label text-[10px] sm:text-xs font-bold uppercase tracking-wider">
                    {quoteLoading ? 'Calculating…' : (activeQuoteMatches ? 'Server Verified' : 'Live Quote')}
                  </span>
                  {savings > 0 ? (
                    <p
                      key={`sav-${pricePulseKey}-${savings}`}
                      className="text-[11px] font-label font-bold text-emerald-700 mt-1 animate-price-pop"
                    >
                      You save {formatINRPrice(savings)}
                    </p>
                  ) : (
                    <p className="text-[10px] text-on-surface-variant mt-0.5">Confirmed at checkout</p>
                  )}
                </div>
              </div>

              {quoteError && (
                <div className="rounded-xl border border-error/25 bg-error/10 px-3 py-2 text-[11px] font-label text-error flex items-center gap-1.5" role="alert">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>{quoteError}</span>
                </div>
              )}

              {/* Detailed Transparent Breakdown (Poster + Frame Charges + Genuine Savings) */}
              {(effIsFramedNow || bulkDiscountApplied) && (
                <div className="rounded-xl bg-surface-container-low/70 border border-surface-container/80 px-3.5 py-2.5 text-[11px] font-label space-y-1">
                  <div className="flex items-center justify-between text-on-surface-variant">
                    <span>Poster ({quantity} × {formatINRPrice(posterUnitPrice)})</span>
                    <span className="font-semibold text-on-surface">{formatINRPrice(posterSubtotal)}</span>
                  </div>
                  {effIsFramedNow && frameSubtotal > 0 && (
                    <div className="flex items-center justify-between text-on-surface-variant">
                      <span>{backendSizeEntry?.frame_type_name || 'Frame'} ({quantity} × {formatINRPrice(frameUnitCharge)})</span>
                      <span className="font-semibold text-on-surface">{formatINRPrice(frameSubtotal)}</span>
                    </div>
                  )}
                  {bulkDiscountApplied && savings > 0 && (
                    <div className="flex items-center justify-between text-emerald-700 font-semibold">
                      <span>Quantity Savings ({appliedTierLabel})</span>
                      <span>−{formatINRPrice(savings)}</span>
                    </div>
                  )}
                  <div className="flex items-center justify-between border-t border-surface-container pt-1 text-on-surface font-bold">
                    <span>Final Calculated Total</span>
                    <span>{formatINRPrice(totalPrice)}</span>
                  </div>
                </div>
              )}

              {/* Next Bulk Tier Progress Bar (Standard Global posters only) */}
              {!isSpecialPricing && nextTier && (() => {
                const combinedNow = quantity + existingCartSizeQty;
                const progressPct = Math.min(100, Math.round((combinedNow / Number(nextTier.min_quantity)) * 100));
                return (
                  <div className="rounded-xl bg-primary/8 border border-primary/20 px-3.5 py-2.5 space-y-2 animate-unlock-flash">
                    <div className="flex items-center justify-between gap-2 text-[11px] font-label text-on-surface">
                      <span className="flex items-center gap-1.5">
                        <Sparkles className="w-3.5 h-3.5 text-primary shrink-0" />
                        <span>
                          You are only <strong>{nextTier.quantity_needed}</strong> {selectedSize.name} {nextTier.quantity_needed === 1 ? 'poster' : 'posters'} away from unlocking <strong>{formatINRPrice(nextTier.tier_price)}/each</strong>!
                        </span>
                      </span>
                      <button
                        type="button"
                        onClick={() => handleQuantityChange(Number(nextTier.min_quantity) - existingCartSizeQty)}
                        className="shrink-0 rounded-full bg-primary px-2.5 py-1 text-[10px] font-bold text-on-primary hover:bg-primary-hover transition-colors"
                      >
                        Unlock
                      </button>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-container">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-primary to-amber-500 transition-all duration-500 ease-out"
                        style={{ width: `${progressPct}%` }}
                      />
                    </div>
                  </div>
                );
              })()}

              {!isSpecialPricing && !nextTier && bulkDiscountApplied && (
                <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-[11px] font-label font-semibold text-emerald-800 flex items-center gap-1.5">
                  <Check className="w-3.5 h-3.5 shrink-0" />
                  <span>Congratulations! You&rsquo;ve unlocked our best {selectedSize.name} bulk price — saving {formatINRPrice(regularUnitPrice - unitPrice)} on every poster!</span>
                </div>
              )}

              {isSpecialPricing ? (
                <div className="pt-2 border-t border-surface-container flex flex-wrap items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1 rounded-md bg-amber-100 px-2.5 py-1 text-[10px] font-label font-bold uppercase tracking-wider text-amber-900">
                    <Sparkles className="w-3 h-3" /> Special Edition Price
                  </span>
                  <span className="text-[11px] font-label text-on-surface-variant">
                    Fixed price per poster · Excluded from global bulk discounts
                  </span>
                </div>
              ) : (
                localPricing.tiers.length > 0 && (
                  <div className="pt-2 border-t border-surface-container">
                    <div className="flex flex-wrap items-center justify-between gap-1 mb-2">
                      <p className="text-[10px] uppercase font-label font-bold tracking-wider text-on-surface-variant">
                        Global {selectedSize.name} Mixed-Design Tiers
                      </p>
                      {existingCartSizeQty > 0 && (
                        <span className="text-[10px] font-label font-semibold text-primary">
                          +{existingCartSizeQty} {selectedSize.name} already in bag
                        </span>
                      )}
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                      {localPricing.tiers.map((tier, idx) => {
                        const min = Number(tier.min_quantity);
                        const max = tier.max_quantity === null || tier.max_quantity === undefined ? null : Number(tier.max_quantity);
                        const combinedQty = quantity + existingCartSizeQty;
                        const isActive = combinedQty >= min && (max === null || combinedQty <= max);
                        return (
                          <button
                            key={`${selectedSize.id}-tier-${idx}`}
                            type="button"
                            onClick={() => handleQuantityChange(min - existingCartSizeQty)}
                            className={`rounded-xl border px-2.5 py-2 text-left transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                              isActive
                                ? 'border-primary bg-surface-container-lowest ring-1 ring-primary shadow-sm -translate-y-0.5'
                                : 'border-surface-container bg-surface hover:bg-surface-container'
                            }`}
                          >
                            <span className="block text-[10px] font-label text-on-surface-variant">
                              {formatTierLabel(tier)}
                            </span>
                            <span className={`block text-xs sm:text-sm font-label font-bold mt-0.5 ${isActive ? 'text-primary' : 'text-on-surface'}`}>
                              {formatINRPrice(tier.tier_price ?? tier.price_per_poster)} each
                            </span>
                            {Number(localPricing.regularPosterUnitPrice || localPricing.regularUnitPrice) > Number(tier.tier_price ?? tier.price_per_poster) && (
                              <span className="block text-[9px] font-label font-bold text-emerald-700 mt-0.5">
                                SAVE {formatINRPrice(Number(localPricing.regularPosterUnitPrice || localPricing.regularUnitPrice) - Number(tier.tier_price ?? tier.price_per_poster))}/poster
                              </span>
                            )}
                          </button>
                        );
                      })}
                    </div>
                    <p className="mt-2 text-[10px] font-label text-on-surface-variant">
                      Mix &amp; match different standard {selectedSize.name} poster designs to unlock bulk pricing.
                    </p>
                  </div>
                )
              )}
            </div>

            {/* Synopsis Brief (prioritizes collection-specific description inside collection context) */}
            <p className="text-xs sm:text-sm font-body text-on-surface-variant leading-relaxed">
              {(activeCollectionCtx && purchaseOptions?.collection_description) || product.synopsis}
            </p>
            {minOrderQty > 1 && (
              <p className="text-[11px] font-label text-primary font-semibold">
                This poster is available for bulk purchase only (minimum quantity: {minOrderQty}).
              </p>
            )}

            {/* Size Selector, Quantity Stepper & Add to Bag CTA */}
            <div className="space-y-3 pt-1 sm:pt-2">
              {/* Inline Poster Size Selection inside Add to Bag Section */}
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] uppercase font-label font-bold tracking-wider text-on-surface">
                    Select Poster Size
                  </span>
                  {selectedSize?.dimensions && (
                    <span className="text-[10px] sm:text-[11px] font-label text-on-surface-variant truncate">
                      {selectedSize.dimensions}
                    </span>
                  )}
                </div>

                {hasEnabledSizes ? (
                  <div
                    className={`grid gap-2 ${
                      availableSizes.length === 1
                        ? 'grid-cols-1 sm:grid-cols-2'
                        : availableSizes.length === 2
                          ? 'grid-cols-2'
                          : 'grid-cols-3'
                    }`}
                    role="radiogroup"
                    aria-label="Select poster size"
                  >
                    {availableSizes.map((sizeOpt) => {
                      const isSelected = selectedSize.id === sizeOpt.id;
                      const sizePricingForQty = evaluatePosterPricing(product, sizeOpt.id, quantity, {
                        globalPricingTable,
                        extraCartQty: isSpecialPricing ? 0 : getStandardCartQtyForSize(sizeOpt.id),
                      });
                      return (
                        <button
                          key={sizeOpt.id}
                          type="button"
                          role="radio"
                          aria-checked={isSelected}
                          onClick={() => handleSelectSize(sizeOpt)}
                          className={`size-card-atelier rounded-xl border px-3 py-3 text-center focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-1 ${
                            isSelected
                              ? 'border-primary text-on-primary'
                              : 'border-surface-container bg-surface-container-low text-on-surface hover:border-primary/50 hover:bg-surface-container'
                          }`}
                        >
                          {isSelected && (
                            <span className="absolute top-1.5 right-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-white/25 text-white">
                              <Check className="w-2.5 h-2.5" />
                            </span>
                          )}
                          <div className="flex items-center justify-center gap-1">
                            <span className="font-headline text-sm sm:text-base font-bold leading-none">
                              {sizeOpt.name}
                            </span>
                            {sizeOpt.isPopular && (
                              <span
                                className={`text-[8px] font-label font-bold uppercase px-1 py-0.5 rounded leading-none ${
                                  isSelected
                                    ? 'bg-white/20 text-on-primary'
                                    : 'bg-primary/10 text-primary'
                                }`}
                              >
                                Popular
                              </span>
                            )}
                          </div>
                          <div className="mt-1 flex items-baseline justify-center gap-1 font-label text-[11px] sm:text-xs font-semibold">
                            <span>{formatINRPrice(sizePricingForQty.unitPrice)}</span>
                            <span className={`text-[9px] font-normal ${isSelected ? 'text-on-primary/80' : 'text-on-surface-variant'}`}>
                              /ea
                            </span>
                          </div>
                          {sizePricingForQty.bulkDiscountApplied && (
                            <span className={`block text-[9px] font-label line-through leading-tight ${isSelected ? 'text-on-primary/70' : 'text-on-surface-variant/70'}`}>
                              {formatINRPrice(sizePricingForQty.regularUnitPrice)}
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <div className="rounded-xl border border-error/20 bg-error/10 p-3 text-xs font-label text-error" role="alert">
                    No poster sizes are currently available for this artwork.
                  </div>
                )}
                {/* Inline Step 2: Frame Option (Without Frame / With Frame) */}
                {(allowUnframedOption || allowFramedOption) && (
                  <div className="space-y-2 pt-2">
                    <span className="block text-[11px] uppercase font-label font-bold tracking-wider text-on-surface">
                      Step 2: Choose Framing Option
                    </span>
                    <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Choose framing option">
                      {allowUnframedOption && (
                        <button
                          type="button"
                          role="radio"
                          aria-checked={!selectedCustomOption && !isFramed}
                          onClick={() => { setSelectedCustomOption(null); setIsFramed(false); setPricePulseKey((k) => k + 1); }}
                          className={`rounded-xl border px-3 py-2.5 text-left transition-all ${
                            !selectedCustomOption && !isFramed
                              ? 'border-primary bg-primary text-on-primary shadow-sm'
                              : 'border-surface-container bg-surface-container-low text-on-surface hover:border-primary/50'
                          }`}
                        >
                          <span className="block text-xs font-bold">Without Frame</span>
                          <span className={`block text-[11px] mt-0.5 ${!selectedCustomOption && !isFramed ? 'text-on-primary/85' : 'text-on-surface-variant'}`}>
                            {backendSizeEntry ? formatINRPrice(backendSizeEntry.unframed_price) : formatINRPrice(localPricing.unitPrice)}
                          </span>
                        </button>
                      )}
                      {allowFramedOption && (
                        <button
                          type="button"
                          role="radio"
                          aria-checked={!selectedCustomOption && isFramed}
                          onClick={() => { setSelectedCustomOption(null); setIsFramed(true); setPricePulseKey((k) => k + 1); }}
                          className={`rounded-xl border px-3 py-2.5 text-left transition-all ${
                            !selectedCustomOption && isFramed
                              ? 'border-primary bg-primary text-on-primary shadow-sm'
                              : 'border-surface-container bg-surface-container-low text-on-surface hover:border-primary/50'
                          }`}
                        >
                          <span className="block text-xs font-bold">With Frame</span>
                          <span className={`block text-[11px] mt-0.5 ${!selectedCustomOption && isFramed ? 'text-on-primary/85' : 'text-on-surface-variant'}`}>
                            {backendSizeEntry ? formatINRPrice(backendSizeEntry.framed_price) : 'Configured'}
                          </span>
                        </button>
                      )}
                    </div>
                  </div>
                )}

                {/* Custom / Collection Special Pricing Options */}
                {customOptList.length > 0 && (
                  <div className="space-y-2 pt-2">
                    <span className="block text-[11px] uppercase font-label font-bold tracking-wider text-on-surface">
                      Special Purchasing Options
                    </span>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {customOptList.map((opt) => {
                        const active = selectedCustomOption?.id === opt.id;
                        return (
                          <button
                            key={opt.id}
                            type="button"
                            onClick={() => {
                              setSelectedCustomOption(active ? null : opt);
                              setPricePulseKey((k) => k + 1);
                            }}
                            className={`rounded-xl border px-3 py-2 text-left text-xs transition-all ${
                              active
                                ? 'border-primary bg-primary text-on-primary'
                                : 'border-surface-container bg-surface-container-low text-on-surface hover:border-primary/50'
                            }`}
                          >
                            <span className="block font-bold">{opt.name}</span>
                            <span className={`block text-[11px] ${active ? 'text-on-primary/85' : 'text-on-surface-variant'}`}>
                              {opt.size} · {opt.is_framed ? 'Framed' : 'Unframed'} · {formatINRPrice(opt.price)}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap xs:flex-nowrap items-center gap-2 sm:gap-3">
                {/* Tactile Quantity Stepper */}
                <div className="flex items-center bg-surface-container-low border border-surface-container rounded-xl p-1 flex-shrink-0 shadow-xs">
                  <button
                    type="button"
                    onClick={() => handleQuantityChange(quantity - 1)}
                    disabled={quantity <= minOrderQty}
                    className="w-9 h-9 sm:w-10 sm:h-10 rounded-lg flex items-center justify-center text-on-surface hover:bg-surface hover:text-primary active:scale-90 transition-all disabled:opacity-35 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    aria-label="Decrease quantity"
                  >
                    <Minus className="w-4 h-4" />
                  </button>
                  <input
                    key={`qty-${pricePulseKey}`}
                    type="number"
                    min={minOrderQty}
                    max={500}
                    value={quantity}
                    onChange={(e) => {
                      const val = parseInt(e.target.value, 10);
                      if (Number.isFinite(val)) handleQuantityChange(val);
                    }}
                    aria-label="Quantity"
                    className="w-10 sm:w-12 text-center bg-transparent font-label text-sm sm:text-base font-bold text-on-surface outline-none animate-price-pop"
                  />
                  <button
                    type="button"
                    onClick={() => handleQuantityChange(quantity + 1)}
                    disabled={quantity >= 500}
                    className="w-9 h-9 sm:w-10 sm:h-10 rounded-lg flex items-center justify-center text-on-surface hover:bg-surface hover:text-primary active:scale-90 transition-all disabled:opacity-35 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    aria-label="Increase quantity"
                  >
                    <Plus className="w-4 h-4" />
                  </button>
                </div>

                {/* Premium Animated Add to Bag Button */}
                <button
                  type="button"
                  onClick={handleAddToCart}
                  disabled={!isSelectedSizeValid || addState === 'loading'}
                  aria-live="polite"
                  className={`btn-atelier-cta flex-1 py-3 sm:py-3.5 px-4 sm:px-6 rounded-xl font-label text-xs sm:text-sm font-semibold tracking-wider flex items-center justify-center gap-2 whitespace-nowrap min-w-[160px] disabled:opacity-55 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 ${
                    addState === 'success' ? 'btn-atelier-success' : ''
                  }`}
                >
                  {rippleKey > 0 && (
                    <span
                      key={rippleKey}
                      className="pointer-events-none absolute left-1/2 top-1/2 h-8 w-8 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white/40 animate-ripple"
                      aria-hidden="true"
                    />
                  )}
                  {addState === 'loading' ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin flex-shrink-0" />
                      <span>Adding to bag…</span>
                    </>
                  ) : addState === 'success' ? (
                    <>
                      <Check className="w-4 h-4 animate-price-pop flex-shrink-0" />
                      <span>Added {selectedSize.name} to Bag!</span>
                    </>
                  ) : (
                    <>
                      <ShoppingBag className="w-4 h-4 flex-shrink-0" />
                      <span>
                        {isSelectedSizeValid
                          ? `Add ${selectedSize.name} to Bag • ${formatINRPrice(totalPrice)}`
                          : 'Select Available Size'}
                      </span>
                    </>
                  )}
                </button>

                {/* Wishlist Button */}
                <button
                  type="button"
                  onClick={() => {
                    setHeartKey((k) => k + 1);
                    toggleWishlist(product);
                  }}
                  aria-pressed={isFavorited}
                  className={`w-11 h-11 sm:w-12 sm:h-12 rounded-xl border flex items-center justify-center transition-all flex-shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                    isFavorited
                      ? 'bg-tertiary text-white border-tertiary'
                      : 'bg-surface border-surface-container text-on-surface hover:border-tertiary hover:text-tertiary'
                  }`}
                  aria-label={isFavorited ? `Remove ${product.title} from wishlist` : `Save ${product.title} to wishlist`}
                  title={isFavorited ? 'Saved in Wishlist' : 'Save to Wishlist'}
                >
                  <Heart
                    key={heartKey}
                    className={`w-4 h-4 sm:w-5 sm:h-5 ${isFavorited ? 'fill-current animate-heart-pop' : ''}`}
                  />
                </button>

                {/* Share Button */}
                <button
                  type="button"
                  onClick={handleShare}
                  aria-label="Copy link to share poster"
                  className="w-11 h-11 sm:w-12 sm:h-12 rounded-xl bg-surface border border-surface-container flex items-center justify-center text-on-surface hover:border-primary/40 hover:text-primary transition-colors flex-shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  title="Share Artwork Link"
                >
                  <Share2 className="w-4 h-4 sm:w-5 sm:h-5" />
                </button>
              </div>

              {/* Direct Buy Now Button */}
              <button
                type="button"
                onClick={handleBuyNow}
                disabled={!isSelectedSizeValid || isOutOfStock || buyNowBusy}
                className="w-full py-3 sm:py-3.5 px-5 rounded-xl border border-ink bg-ink text-surface font-label text-xs sm:text-sm font-semibold tracking-wider flex items-center justify-center gap-2 transition-all hover:bg-primary hover:border-primary active:scale-[0.99] disabled:opacity-50 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
              >
                {buyNowBusy ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin flex-shrink-0" />
                    <span>Redirecting to Checkout…</span>
                  </>
                ) : (
                  <>
                    <Zap className="w-4 h-4 flex-shrink-0" />
                    <span>
                      {isOutOfStock
                        ? 'Currently Out of Stock'
                        : isSelectedSizeValid
                          ? `Buy Now • ${formatINRPrice(totalPrice)}`
                          : 'Select Available Size'}
                    </span>
                  </>
                )}
              </button>

              {buyNowError && (
                <p className="text-xs text-error font-label flex items-center gap-1.5" role="alert">
                  <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>{buyNowError}</span>
                </p>
              )}

              {copiedNotice && (
                <p className="text-xs text-secondary font-label text-center">
                  Artwork link copied to clipboard!
                </p>
              )}
            </div>

            {/* Store Guarantees Strip */}
            <div className="grid grid-cols-2 gap-2.5 sm:gap-3 pt-4 border-t border-surface-container text-[11px] sm:text-xs font-label text-on-surface-variant">
              <div className="flex items-center gap-2 rounded-xl bg-surface-container-low/80 px-3 py-2">
                <Truck className="w-4 h-4 text-primary flex-shrink-0" />
                <span className="truncate">{shippingReady && deliveryChargeLabel ? `${deliveryChargeLabel} Flat Shipping` : shippingSummary}</span>
              </div>
              <div className="flex items-center gap-2 rounded-xl bg-surface-container-low/80 px-3 py-2">
                <Award className="w-4 h-4 text-primary flex-shrink-0" />
                <span className="truncate">Unframed Poster Print</span>
              </div>
              <div className="flex items-center gap-2 rounded-xl bg-surface-container-low/80 px-3 py-2">
                <ShieldCheck className="w-4 h-4 text-primary flex-shrink-0" />
                <span className="truncate">Mix &amp; Match Bulk Tiers</span>
              </div>
              <div className="flex items-center gap-2 rounded-xl bg-surface-container-low/80 px-3 py-2">
                <RotateCcw className="w-4 h-4 text-primary flex-shrink-0" />
                <span className="truncate">5-Day Damage Support</span>
              </div>
            </div>

            {/* Curatorial Tabs */}
            <div className="mt-2 pt-4 border-t border-surface-container">
              <div className="flex border-b border-surface-container text-xs font-label overflow-x-auto scrollbar-none">
                <button
                  onClick={() => setActiveTab('provenance')}
                  className={`pb-2.5 px-3 sm:px-4 font-semibold whitespace-nowrap transition-colors relative ${
                    activeTab === 'provenance'
                      ? 'text-primary'
                      : 'text-on-surface-variant hover:text-on-surface'
                  }`}
                >
                  Provenance & Heritage
                  {activeTab === 'provenance' && (
                    <span className="absolute bottom-0 inset-x-0 h-0.5 bg-primary" />
                  )}
                </button>
                <button
                  onClick={() => setActiveTab('specs')}
                  className={`pb-2.5 px-3 sm:px-4 font-semibold whitespace-nowrap transition-colors relative ${
                    activeTab === 'specs'
                      ? 'text-primary'
                      : 'text-on-surface-variant hover:text-on-surface'
                  }`}
                >
                  Material Specs
                  {activeTab === 'specs' && (
                    <span className="absolute bottom-0 inset-x-0 h-0.5 bg-primary" />
                  )}
                </button>
                <button
                  onClick={() => setActiveTab('transit')}
                  className={`pb-2.5 px-3 sm:px-4 font-semibold whitespace-nowrap transition-colors relative ${
                    activeTab === 'transit'
                      ? 'text-primary'
                      : 'text-on-surface-variant hover:text-on-surface'
                  }`}
                >
                  Transit & Dispatch
                  {activeTab === 'transit' && (
                    <span className="absolute bottom-0 inset-x-0 h-0.5 bg-primary" />
                  )}
                </button>
              </div>

              <div
                key={activeTab}
                className="py-4 text-xs font-body text-on-surface-variant leading-relaxed space-y-2 animate-in fade-in"
              >
                {activeTab === 'provenance' && (
                  <div>
                    <p>{product.curatorNotes}</p>
                    <p className="mt-2 text-on-surface font-medium">
                      Archival Catalog SKU: {product.sku}
                    </p>
                  </div>
                )}
                {activeTab === 'specs' && (
                  <ul className="space-y-1.5">
                    {(() => {
                      const colMats = activeCollectionCtx && Array.isArray(purchaseOptions?.collection_materials) && purchaseOptions.collection_materials.length > 0
                        ? purchaseOptions.collection_materials
                        : null;
                      const matsToShow = colMats || (Array.isArray(product.materials) ? product.materials : []);
                      return matsToShow.length > 0 ? (
                        <li>
                          • <strong>{colMats ? 'Collection Materials:' : 'Materials:'}</strong>{' '}
                          {matsToShow.map((m) => m.name).join(', ')}
                        </li>
                      ) : null;
                    })()}
                    {product.materialNotes && (
                      <li>• <strong>Material Notes:</strong> {product.materialNotes}</li>
                    )}
                    <li>• Available Sizes: Configured per poster ({availableSizes.map((s) => s.name).join(', ')})</li>
                    <li>• Framing: {allowFramedOption && allowUnframedOption ? 'Available With Frame or Without Frame' : allowFramedOption ? 'Framed Only' : 'Unframed Print'}</li>
                    <li>• Pricing: Transparent INR pricing{!isSpecialPricing ? ' with automatic mixed-design bulk discounts for standard unframed posters' : ''}</li>
                    <li>• Colour Note: Slight colour differences may occur between screens and printed output</li>
                    <li>• Tax Status: GST is not currently registered or charged separately</li>
                  </ul>
                )}
                {activeTab === 'transit' && (
                  <div>
                    <p>
                      {shippingInformation || 'Standard shipping is calculated dynamically by our server at checkout.'} Please retain the original packaging until any delivery or damage review is complete.
                    </p>
                    <p className="mt-2 text-primary font-semibold">
                      The expected delivery date will be confirmed and communicated after order confirmation.
                    </p>
                  </div>
                )}
              </div>
            </div>

          </div>

        </div>

        {/* Related Curated Artworks */}
        {relatedProducts.length > 0 && (
          <RevealOnScroll className="mt-16 sm:mt-24 pt-8 sm:pt-12 border-t border-surface-container">
            <div className="flex items-center justify-between mb-6 sm:mb-8">
              <div>
                <span className="font-label text-xs uppercase tracking-widest text-primary font-bold">
                  From Our Catalog
                </span>
                <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal mt-1">
                  You May Also Like
                </h2>
              </div>
              <Link
                to="/shop"
                className="text-xs font-label uppercase tracking-wider font-semibold text-primary hover:underline flex items-center gap-1"
              >
                <span>View All</span>
                <ChevronRight className="w-4 h-4" />
              </Link>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5">
              {relatedProducts.map((p) => (
                <ProductCard key={p.id} product={p} onQuickView={setQuickViewProduct} />
              ))}
            </div>
          </RevealOnScroll>
        )}

      </div>

      <QuickViewModal
        product={quickViewProduct}
        onClose={() => setQuickViewProduct(null)}
      />
    </div>
  );
}
