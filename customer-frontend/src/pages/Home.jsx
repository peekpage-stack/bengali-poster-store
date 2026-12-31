import { useState, useEffect, useCallback, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Layers,
  ChevronRight,
  Palette,
  CheckCircle2,
  Truck,
  MessageCircle,
  Sparkles,
  Loader2,
} from 'lucide-react';
import ProductCard from '../components/ProductCard';
import MerchandiseCard from '../components/MerchandiseCard';
import CollectionBundleCard from '../components/CollectionBundleCard';
import { ProductGridSkeleton } from '../components/ProductCardSkeleton';
import QuickViewModal from '../components/QuickViewModal';
import FrameVisualizer from '../components/FrameVisualizer';
import RevealOnScroll from '../components/RevealOnScroll';
import SeoHead from '../components/SeoHead';
import { AnnouncementSection, PromotionalBannerStrip } from '../components/DynamicPromotionsAndNotices';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { useCart } from '../context/CartContext';
import { useShipping } from '../context/ShippingContext';
import {
  homepageApi,
  unifiedProductsApi,
  PRODUCT_SIZES,
  FRAME_FINISHES,
  MAT_OPTIONS,
} from '../services/api';
import { getAvailableSizeOptions } from '../utils/posterPricing';

export default function Home() {
  const { priceRevision } = useCart();
  const { deliveryChargeLabel, shippingSummary, ready } = useShipping();
  const [selectedFilter, setSelectedFilter] = useState('All');
  const [unifiedHome, setUnifiedHome] = useState(null);
  const [loading, setLoading] = useState(true);
  const [quickViewProduct, setQuickViewProduct] = useState(null);
  const [parallax, setParallax] = useState({ x: 0, y: 0 });

  // Progressive "Explore All Products" unified pagination state
  const [exploreTab, setExploreTab] = useState('all'); // 'all' | 'poster' | 'merchandise'
  const [exploreItems, setExploreItems] = useState([]);
  const [explorePage, setExplorePage] = useState(1);
  const [exploreHasMore, setExploreHasMore] = useState(false);
  const [exploreCount, setExploreCount] = useState(0);
  const [exploreLoading, setExploreLoading] = useState(false);
  const [exploreLoadedOnce, setExploreLoadedOnce] = useState(false);
  const exploreSectionRef = useRef(null);
  const exploreAbortRef = useRef(null);

  // Interactive Poster Showcase preview on homepage (unframed only)
  const [demoSize, setDemoSize] = useState(PRODUCT_SIZES[1]);
  const [demoFrame] = useState(FRAME_FINISHES[0]);
  const [demoMat] = useState(MAT_OPTIONS[0]);

  // SINGLE cached homepage API call (replaces 4 duplicate mount calls)
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    homepageApi.getUnifiedProducts(8, { signal: controller.signal })
      .then((unified) => {
        if (controller.signal.aborted) return;
        setUnifiedHome(unified);
        const firstPoster = unified?.featuredPosters?.[0] || unified?.latestPosters?.[0];
        if (firstPoster) {
          const opts = getAvailableSizeOptions(firstPoster);
          const preferred = opts.find((o) => o.id === 'A4') || opts[0];
          if (preferred) setDemoSize(preferred);
        }
        setLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'CanceledError' || err?.name === 'AbortError' || controller.signal.aborted) return;
        setUnifiedHome(null);
        setLoading(false);
      });
    return () => controller.abort();
  }, [priceRevision]);

  const fetchExplorePage = useCallback((targetTab, targetPage, append = false) => {
    if (exploreAbortRef.current) exploreAbortRef.current.abort();
    const controller = new AbortController();
    exploreAbortRef.current = controller;
    setExploreLoading(true);

    unifiedProductsApi.list(
      { productType: targetTab, page: targetPage, pageSize: 8, inStock: true, ordering: 'newest' },
      { signal: controller.signal },
    )
      .then((res) => {
        if (controller.signal.aborted) return;
        const incoming = Array.isArray(res?.results) ? res.results : [];
        setExploreItems((prev) => {
          if (!append) return incoming;
          const seen = new Set(prev.map((x) => `${x.product_type}:${x.id}`));
          const merged = [...prev];
          incoming.forEach((item) => {
            const key = `${item.product_type}:${item.id}`;
            if (!seen.has(key)) {
              seen.add(key);
              merged.push(item);
            }
          });
          return merged;
        });
        setExplorePage(res.page || targetPage);
        setExploreCount(res.count || 0);
        setExploreHasMore(Boolean(res.next));
        setExploreLoadedOnce(true);
        setExploreLoading(false);
      })
      .catch((err) => {
        if (err?.name === 'CanceledError' || err?.name === 'AbortError' || controller.signal.aborted) return;
        setExploreLoading(false);
      });
  }, []);

  // Progressively fetch Explore All Products ONLY when scrolled near the section
  useEffect(() => {
    if (exploreLoadedOnce || typeof IntersectionObserver === 'undefined') return undefined;
    const node = exploreSectionRef.current;
    if (!node) return undefined;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          io.disconnect();
          fetchExplorePage(exploreTab, 1, false);
        }
      },
      { rootMargin: '240px 0px' },
    );
    io.observe(node);
    return () => io.disconnect();
  }, [exploreLoadedOnce, exploreTab, fetchExplorePage]);

  useEffect(() => () => {
    if (exploreAbortRef.current) exploreAbortRef.current.abort();
  }, []);

  const handleExploreTabChange = (tab) => {
    setExploreTab(tab);
    fetchExplorePage(tab, 1, false);
  };

  const handleHeroMouseMove = useCallback((e) => {
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
    if (window.innerWidth < 1024) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
    const y = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
    setParallax({ x, y });
  }, []);

  const handleHeroMouseLeave = useCallback(() => {
    setParallax({ x: 0, y: 0 });
  }, []);

  const products = unifiedHome?.latestPosters?.length > 0
    ? unifiedHome.latestPosters
    : (unifiedHome?.featuredPosters || []);
  const dynamicCategories = unifiedHome?.posterCategories || [];
  const featuredBundles = (unifiedHome?.featuredCollections || []).filter((c) => c.is_bundle || c.is_featured);
  const featuredMixed = unifiedHome?.featuredProducts || [];

  const categories = [
    'All',
    ...new Set(
      dynamicCategories.length > 0
        ? dynamicCategories.map((c) => c.name_en || c.name)
        : products.map((item) => item.categoryDisplay || item.category).filter(Boolean),
    ),
  ];

  const filteredArtworks = selectedFilter === 'All'
    ? products
    : products.filter((item) => {
        const matchesPrimary = item.category === selectedFilter || item.categoryDisplay === selectedFilter;
        const matchesM2M =
          Array.isArray(item.categoryDetails) &&
          item.categoryDetails.some((c) => c.name_en === selectedFilter);
        return matchesPrimary || matchesM2M;
      });

  const visualizerProduct = products[0] || null;
  const visualizerSizes = visualizerProduct
    ? getAvailableSizeOptions(visualizerProduct)
    : PRODUCT_SIZES;

  const heroItems = (unifiedHome?.featuredPosters || products).slice(0, 3);
  const collectionCards = dynamicCategories;

  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const organizationSchema = {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    name: OFFICIAL_BUSINESS.brandName,
    url: `${origin}/`,
    logo: `${origin}/logo.png`,
    description:
      'PeekPage is an independently operated Bengali poster e-commerce store selling Bengali art, typography, culture, and cinema posters across India.',
    email: OFFICIAL_BUSINESS.email,
    address: {
      '@type': 'PostalAddress',
      streetAddress: 'Grand Trunk Road',
      addressLocality: 'Rishra',
      addressRegion: 'West Bengal',
      postalCode: '712248',
      addressCountry: 'IN',
    },
    contactPoint: [
      {
        '@type': 'ContactPoint',
        contactType: 'customer support',
        email: OFFICIAL_BUSINESS.email,
        telephone: OFFICIAL_BUSINESS.whatsappDisplay,
        availableLanguage: ['English', 'Bengali'],
        areaServed: 'IN',
      },
    ],
    sameAs: [OFFICIAL_BUSINESS.instagramUrl, OFFICIAL_BUSINESS.whatsappUrl],
  };

  const heroCardPlacement = [
    {
      wrapper: 'absolute left-0 top-6 z-10 w-36 sm:left-4 sm:top-10 sm:w-48 lg:w-56 xl:w-64 2xl:w-72 3xl:w-80',
      motion: 'animate-poster-float-a',
      depth: -14,
    },
    {
      wrapper: 'absolute bottom-4 right-0 z-10 w-36 sm:bottom-8 sm:right-4 sm:w-48 lg:w-56 xl:w-64 2xl:w-72 3xl:w-80',
      motion: 'animate-poster-float-b',
      depth: 16,
    },
    {
      wrapper: 'relative z-20 w-44 sm:w-56 lg:w-68 xl:w-76 2xl:w-[22rem] 3xl:w-[25rem]',
      motion: 'animate-hero-rise',
      depth: 8,
    },
  ];

  return (
    <div className="flex min-h-screen w-full max-w-full flex-col overflow-x-hidden">
      <SeoHead
        title="PeekPage – Bengali Posters Online | Shop Beautiful Bengali Art"
        description="Discover beautiful Bengali posters at PeekPage. Explore unique Bengali artwork, typography, cultural designs, and decorative posters for your home."
        canonicalPath="/"
        schemas={[organizationSchema]}
      />

      {/* Dynamic Homepage Promotional Banners & Announcements */}
      <div className="atelier-container pt-4 space-y-2">
        <PromotionalBannerStrip location="HOME_BANNER" />
        <AnnouncementSection location="HOME_SECTION" />
      </div>

      {/* 1. EDITORIAL HERO SECTION: Layered Bengali Poster Triptych + Archival Texture */}
      <section
        onMouseMove={handleHeroMouseMove}
        onMouseLeave={handleHeroMouseLeave}
        className="relative w-full overflow-hidden border-b border-outline-variant/45 bg-gradient-to-b from-surface via-surface-container-low/80 to-surface py-8 sm:py-12 lg:py-14 xl:py-16"
      >
        {/* Archival paper texture & soft ambient radial glow */}
        <div className="pointer-events-none absolute inset-0 paper-grain opacity-80" aria-hidden="true" />
        <div
          className="pointer-events-none absolute -top-24 right-0 h-96 w-96 rounded-full bg-gold/15 blur-3xl"
          aria-hidden="true"
        />
        <div
          className="pointer-events-none absolute -bottom-24 left-0 h-80 w-80 rounded-full bg-primary/10 blur-3xl"
          aria-hidden="true"
        />

        {/* Decorative Bengali Calligraphy Watermark */}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute -left-8 top-6 select-none font-bengali text-[120px] leading-none text-primary/[0.045] sm:text-[180px] lg:text-[230px]"
          style={{
            transform: `translate3d(${parallax.x * -10}px, ${parallax.y * -6}px, 0)`,
            transition: 'transform 0.5s cubic-bezier(0.22, 1, 0.36, 1)',
          }}
        >
          বাংলা
        </span>

        <div className="relative atelier-container">
          <div className="grid grid-cols-1 items-center gap-8 lg:grid-cols-12 lg:gap-10 xl:gap-14">
            {/* Left Editorial Copy */}
            <div className="space-y-5 text-left lg:col-span-6 xl:col-span-5 2xl:col-span-6 sm:space-y-6 animate-hero-rise">
              <div className="atelier-badge border border-gold/55 bg-surface/95 px-4 py-1.5 text-on-surface shadow-xs backdrop-blur-sm">
                <span className="h-2 w-2 rounded-full bg-primary" />
                <span>Bengali Poster Atelier • West Bengal</span>
              </div>

              <div className="space-y-2.5 sm:space-y-3">
                <span className="block font-bengali text-[clamp(1.125rem,1.45vw,1.65rem)] font-semibold text-primary">
                  বাংলার সাহিত্য, চলচ্চিত্র ও ঐতিহ্যের দুর্লভ চারুলিপি
                </span>
                <h1 className="font-headline text-[clamp(2.35rem,4.1vw,4.65rem)] font-normal leading-[1.08] tracking-tight text-on-surface">
                  Bengal’s Poetics, Cinema &amp; Heritage on Your Walls
                </h1>
              </div>

              <p className="max-w-2xl font-body text-[clamp(0.92rem,1.05vw,1.12rem)] leading-relaxed text-on-surface-variant">
                Expressive Bengali typography, classic cinema nostalgia, and cultural poster prints curated in <strong className="text-on-surface">A5, A4 &amp; A3</strong> sizes. Mix and match standard designs to unlock automatic bulk pricing across India.
              </p>

              {/* Prominent Primary & Secondary CTAs */}
              <div className="flex flex-wrap items-center gap-3 pt-1 sm:gap-4">
                <Link
                  to="/shop"
                  className="btn-atelier-cta flex w-full items-center justify-center gap-2 rounded-xl px-8 py-4 font-label text-xs font-bold tracking-wider focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 sm:w-auto sm:text-sm"
                >
                  <span>Explore the Collection</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  to="/collections"
                  className="btn-atelier-secondary flex w-full items-center justify-center gap-2 rounded-xl px-7 py-4 font-label text-xs font-semibold tracking-wide focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:w-auto sm:text-sm"
                >
                  <span>Discover Our Archives</span>
                </Link>
              </div>

              {/* Real Store Trust Highlights */}
              <div className="grid max-w-2xl grid-cols-3 gap-4 border-t border-outline-variant/60 pt-5 font-label text-on-surface-variant sm:gap-6">
                <div>
                  <span className="block text-sm font-bold text-on-surface sm:text-base">A5 · A4 · A3</span>
                  <span className="text-xs leading-tight">Mix &amp; Save Tiers</span>
                </div>
                <div>
                  <span className="block text-sm font-bold text-on-surface sm:text-base">
                    {ready && deliveryChargeLabel ? `${deliveryChargeLabel} Flat` : 'Flat Rate'}
                  </span>
                  <span className="text-xs leading-tight">India-Wide Shipping</span>
                </div>
                <div>
                  <span className="block text-sm font-bold text-on-surface sm:text-base">24/7 Care</span>
                  <span className="text-xs leading-tight">Email &amp; WhatsApp</span>
                </div>
              </div>
            </div>

            {/* Right Asymmetric Layered Poster Triptych */}
            <div className="relative mx-auto flex min-h-[370px] w-full max-w-[440px] items-center justify-center overflow-hidden py-6 sm:min-h-[470px] sm:max-w-none sm:overflow-visible lg:col-span-6 xl:col-span-7 2xl:col-span-6 lg:min-h-[520px] xl:min-h-[580px] 2xl:min-h-[640px]">
              {/* Subtle framed backdrop ring */}
              <div
                aria-hidden="true"
                className="pointer-events-none absolute h-64 w-64 rounded-full border border-gold/40 sm:h-80 sm:w-80 lg:h-[26rem] lg:w-[26rem] xl:h-[31rem] xl:w-[31rem]"
              />

              {loading ? (
                <div className="atelier-skeleton aspect-[3/4] w-48 rounded-2xl shadow-gallery sm:w-60 lg:w-64" />
              ) : (
                heroItems.map((product, index) => {
                  const cfg = heroCardPlacement[index];
                  return (
                    <div
                      key={product.id}
                      className={cfg.wrapper}
                      style={{
                        transform: `translate3d(${parallax.x * cfg.depth}px, ${parallax.y * (cfg.depth * 0.6)}px, 0)`,
                        transition: 'transform 0.45s cubic-bezier(0.22, 1, 0.36, 1)',
                      }}
                    >
                      <Link
                        to={`/product/${product.id}`}
                        className={`group block rounded-2xl border border-surface-container bg-surface-container-lowest p-2.5 shadow-gallery transition-all duration-500 hover:z-30 hover:scale-[1.05] hover:border-gold/50 sm:p-3 ${cfg.motion}`}
                      >
                        <div className="relative aspect-[3/4] overflow-hidden rounded-xl bg-surface-container ring-1 ring-black/5">
                          <img
                            src={product.image}
                            alt={product.bengaliTitle || product.title}
                            width={320}
                            height={426}
                            loading="eager"
                            fetchPriority={index === 2 || index === 0 ? 'high' : 'auto'}
                            decoding="async"
                            className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-105"
                          />
                          {product.categoryDisplay && (
                            <span className="absolute bottom-2 left-2 max-w-[85%] truncate rounded-full bg-ink/78 px-2 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider text-white backdrop-blur-sm">
                              {product.categoryDisplay}
                            </span>
                          )}
                        </div>
                        <div className="pt-2 text-center">
                          <p className="line-clamp-1 font-headline text-xs font-medium text-on-surface sm:text-sm">
                            {product.bengaliTitle || product.title}
                          </p>
                          <p className="line-clamp-1 font-label text-[10px] uppercase tracking-wider text-on-surface-variant">
                            {product.title}
                          </p>
                        </div>
                      </Link>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      </section>

      {/* 2. CURATED COLLECTIONS ARCHIVES */}
      <section className="w-full bg-surface py-12 sm:py-16 lg:py-20">
        <div className="atelier-container">
          <RevealOnScroll className="mb-9 flex flex-col justify-between gap-4 sm:mb-12 sm:flex-row sm:items-end">
            <div className="space-y-1.5">
              <span className="atelier-badge bg-primary/10 px-3 py-1 text-primary">
                <Sparkles className="h-3 w-3" />
                <span>Exhibition Rooms</span>
              </span>
              <h2 className="font-headline text-3xl font-normal text-on-surface sm:text-4xl lg:text-5xl">
                Curated Collections
              </h2>
              <p className="max-w-xl font-body text-xs text-on-surface-variant sm:text-sm">
                Step inside each thematic archive — organized across Bengali cinema, literature, typography, and cultural memory.
              </p>
            </div>
            <Link
              to="/collections"
              className="group inline-flex shrink-0 items-center gap-1.5 font-label text-xs font-semibold uppercase tracking-wider text-primary hover:underline"
            >
              <span>View All {collectionCards.length} Archives</span>
              <ChevronRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </RevealOnScroll>

          {loading ? (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4 sm:gap-6">
              {[0, 1, 2, 3].map((i) => (
                <div key={i} className="overflow-hidden rounded-2xl border border-surface-container bg-surface-container-lowest">
                  <div className="atelier-skeleton aspect-[4/3] w-full" />
                  <div className="space-y-2.5 p-5">
                    <div className="atelier-skeleton h-3 w-3/4 rounded" />
                    <div className="atelier-skeleton h-3 w-1/2 rounded" />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 sm:gap-6 lg:grid-cols-4 2xl:grid-cols-5">
              {collectionCards.map((item, idx) => {
                const isDynamic = Boolean(item.slug && item.name_en);
                const linkTo = isDynamic
                  ? `/shop?category=${encodeURIComponent(item.slug)}`
                  : `/collections/${item.id}`;
                const title = isDynamic ? item.name_en : item.name;
                const bnTitle = isDynamic ? item.name_bn : item.bengaliName;
                const desc = isDynamic
                  ? item.description || 'Explore curated Bengali posters in this category.'
                  : item.description;
                const count = isDynamic ? (item.product_count ?? 0) : item.count;
                const imgUrl = isDynamic ? item.thumbnail_url : item.heroImage;

                return (
                  <RevealOnScroll key={item.id} delay={Math.min(idx * 65, 260)}>
                    <Link
                      to={linkTo}
                      className="atelier-card group flex h-full flex-col overflow-hidden rounded-2xl hover:-translate-y-1.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <div className="relative aspect-[4/3] w-full overflow-hidden bg-surface-container">
                        {imgUrl ? (
                          <img
                            src={imgUrl}
                            alt={title}
                            width={400}
                            height={300}
                            loading="lazy"
                            decoding="async"
                            className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.08]"
                          />
                        ) : (
                          <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-primary-fixed via-surface-container-low to-surface-container">
                            <Palette className="h-10 w-10 text-primary/45" />
                          </div>
                        )}
                        <div className="absolute inset-0 bg-gradient-to-t from-ink/85 via-ink/25 to-transparent transition-opacity duration-500 group-hover:opacity-95" />

                        <span className="absolute right-3 top-3 rounded-full bg-surface-container-lowest/90 px-2.5 py-0.5 font-label text-[10px] font-bold text-on-surface shadow-sm backdrop-blur-sm">
                          {count} {count === 1 ? 'Plate' : 'Plates'}
                        </span>

                        <div className="absolute bottom-3.5 left-4 right-4 text-white transition-transform duration-300 group-hover:-translate-y-0.5">
                          {bnTitle && (
                            <span className="block font-bengali text-xs text-primary-fixed">
                              {bnTitle}
                            </span>
                          )}
                          <h3 className="font-headline text-xl font-medium leading-tight">
                            {title}
                          </h3>
                        </div>
                      </div>

                      <div className="flex flex-1 flex-col justify-between p-4 sm:p-5">
                        <p className="line-clamp-2 text-xs leading-relaxed text-on-surface-variant">
                          {desc}
                        </p>
                        <div className="mt-4 flex items-center justify-between border-t border-surface-container pt-3 font-label text-xs">
                          <span className="font-medium text-on-surface-variant">
                            Exhibition Room
                          </span>
                          <span className="inline-flex items-center gap-1 font-semibold text-primary transition-transform duration-300 group-hover:translate-x-1">
                            <span>Explore</span>
                            <ArrowRight className="h-3.5 w-3.5" />
                          </span>
                        </div>
                      </div>
                    </Link>
                  </RevealOnScroll>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* 2B. FEATURED COLLECTIONS (ADMIN-CURATED BUNDLES) */}
      <section className="w-full border-t border-outline-variant/40 bg-surface py-10 sm:py-14 lg:py-16">
        <div className="atelier-container">
          <RevealOnScroll className="mb-8 flex flex-col justify-between gap-4 sm:mb-10 sm:flex-row sm:items-end">
            <div className="space-y-1.5">
              <span className="atelier-badge bg-emerald-100 px-3 py-1 text-emerald-800">
                <Layers className="h-3 w-3" />
                <span>Curated Bundles</span>
              </span>
              <h2 className="font-headline text-3xl font-normal text-on-surface sm:text-4xl lg:text-5xl">
                Featured Collections
              </h2>
              <p className="max-w-xl font-body text-xs text-on-surface-variant sm:text-sm">
                Save more with admin-curated poster bundles sold together at a special independent bundle price.
              </p>
            </div>
            <Link
              to="/shop?type=bundles"
              className="group inline-flex shrink-0 items-center gap-1.5 font-label text-xs font-semibold uppercase tracking-wider text-primary hover:underline"
            >
              <span>Shop All Bundles</span>
              <ChevronRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </RevealOnScroll>

          {loading ? (
            <ProductGridSkeleton count={4} />
          ) : featuredBundles.length > 0 ? (
            <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5 3xl:grid-cols-6">
              {featuredBundles.slice(0, 12).map((col, idx) => (
                <RevealOnScroll key={col.id} delay={Math.min(idx * 60, 240)}>
                  <CollectionBundleCard collection={col} compact />
                </RevealOnScroll>
              ))}
            </div>
          ) : (
            <div className="rounded-3xl border border-surface-container bg-surface-container-low px-6 py-10 text-center space-y-3">
              <p className="font-headline text-xl text-on-surface">
                No Featured Collections Yet
              </p>
              <p className="text-xs sm:text-sm text-on-surface-variant max-w-md mx-auto">
                Browse all curated exhibitions and poster bundles in our collections archive.
              </p>
              <Link
                to="/collections"
                className="btn-atelier-secondary inline-flex items-center gap-1.5 rounded-xl px-5 py-2.5 font-label text-xs font-semibold"
              >
                <span>Explore Collections</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          )}
        </div>
      </section>

      {/* 3. LATEST POSTERS WITH ANIMATED FILTER TABS */}
      <section className="w-full border-y border-outline-variant/45 bg-surface-container-low/75 py-12 sm:py-16 lg:py-20">
        <div className="atelier-container">
          <RevealOnScroll className="mb-8 flex flex-col justify-between gap-5 md:flex-row md:items-end">
            <div className="space-y-1">
              <span className="font-label text-xs font-bold uppercase tracking-widest text-primary">
                Bengal Canvas Exhibition
              </span>
              <h2 className="font-headline text-3xl font-normal text-on-surface sm:text-4xl lg:text-5xl">
                Latest Posters
              </h2>
            </div>

            {/* Filter Pills */}
            <div className="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-none md:flex-wrap md:overflow-visible">
              {categories.map((cat) => {
                const active = selectedFilter === cat;
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setSelectedFilter(cat)}
                    aria-pressed={active}
                    className={`shrink-0 rounded-full px-4 py-1.5 font-label text-xs transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                      active
                        ? 'bg-primary font-semibold text-on-primary shadow-subtle -translate-y-0.5'
                        : 'border border-outline-variant/60 bg-surface text-on-surface hover:border-primary/40 hover:text-primary'
                    }`}
                  >
                    {cat}
                  </button>
                );
              })}
            </div>
          </RevealOnScroll>

          {/* Artwork Cards Grid (consistent 2-col mobile grid) */}
          {loading ? (
            <ProductGridSkeleton count={8} />
          ) : filteredArtworks.length > 0 ? (
            <div
              key={selectedFilter}
              className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5 3xl:grid-cols-6"
            >
              {filteredArtworks.slice(0, 12).map((product, idx) => (
                <div
                  key={product.id}
                  style={{ animationDelay: `${Math.min(idx * 45, 280)}ms` }}
                  className="animate-cart-item-in"
                >
                  <ProductCard
                    product={product}
                    onQuickView={setQuickViewProduct}
                  />
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-3xl border border-surface-container bg-surface p-10 text-center space-y-2">
              <h3 className="font-headline text-2xl text-on-surface">
                No Posters in This Selection Yet
              </h3>
              <p className="mx-auto max-w-md font-body text-xs text-on-surface-variant sm:text-sm">
                Try choosing another category filter or browse the complete catalog.
              </p>
            </div>
          )}

          <div className="mt-10 text-center sm:mt-14">
            <Link
              to="/shop"
              className="btn-atelier-secondary inline-flex items-center gap-2 rounded-xl px-7 py-3.5 font-label text-xs font-semibold tracking-wider sm:px-9 sm:text-sm"
            >
              <span>Explore All Bengali Posters</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        </div>
      </section>

      {/* 4. INTERACTIVE POSTER SHOWCASE (Strictly Unframed Scale Preview) */}
      <section className="w-full bg-surface py-12 sm:py-16 lg:py-20">
        <div className="atelier-container">
          <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12 lg:gap-14">
            <RevealOnScroll className="space-y-5 lg:col-span-5">
              <span className="atelier-badge bg-secondary-container/80 px-3 py-1 text-on-surface">
                In-Situ Scale Preview
              </span>
              <h2 className="font-headline text-3xl font-normal leading-tight text-on-surface sm:text-4xl lg:text-[2.75rem]">
                Preview Poster Proportions on Your Wall Before Ordering
              </h2>
              <p className="font-body text-sm leading-relaxed text-on-surface-variant">
                Every wall carries its own light and scale. Compare how our unframed <strong className="text-on-surface">A5, A4, and A3</strong> poster prints sit against a sunlit gallery wall, above a living room sofa, or over a quiet study desk.
              </p>

              <div className="space-y-3 pt-1">
                <div className="flex items-start gap-3">
                  <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  </span>
                  <div>
                    <h4 className="font-label text-xs font-bold text-on-surface">Compare True Size Proportions</h4>
                    <p className="text-xs text-on-surface-variant">Switch between A5, A4, and A3 with smooth room-scale transitions.</p>
                  </div>
                </div>
                <div className="flex items-start gap-3">
                  <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  </span>
                  <div>
                    <h4 className="font-label text-xs font-bold text-on-surface">Interactive Close-Up Inspection</h4>
                    <p className="text-xs text-on-surface-variant">Open the zoom viewer to inspect Bengali lettering and print details.</p>
                  </div>
                </div>
              </div>

              <div className="pt-2">
                <Link
                  to={visualizerProduct ? `/product/${visualizerProduct.id}` : '/shop'}
                  className="btn-atelier-cta inline-flex items-center gap-2 rounded-xl px-6 py-3.5 font-label text-xs font-semibold tracking-wider sm:text-sm"
                >
                  <span>
                    {visualizerProduct
                      ? `Explore ${visualizerProduct.title}`
                      : 'Browse Posters'}
                  </span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </div>
            </RevealOnScroll>

            <RevealOnScroll delay={120} className="w-full max-w-full lg:col-span-7">
              {visualizerProduct ? (
                <FrameVisualizer
                  product={visualizerProduct}
                  selectedSize={demoSize}
                  setSelectedSize={setDemoSize}
                  availableSizes={visualizerSizes}
                  selectedFrame={demoFrame}
                  selectedMat={demoMat}
                />
              ) : (
                <div className="rounded-3xl border border-surface-container bg-surface-container-low p-10 text-center text-sm text-on-surface-variant">
                  The interactive preview will appear once active posters are listed.
                </div>
              )}
            </RevealOnScroll>
          </div>
        </div>
      </section>

      {/* Unified Marketplace Showcase: Featured Products, Merchandise, Best Sellers, New Arrivals & Explore All */}
      {unifiedHome && (
        (featuredMixed.length > 0)
        || (unifiedHome.featuredMerchandise?.length > 0)
        || (unifiedHome.newArrivals?.length > 0)
        || (unifiedHome.bestSellers?.length > 0)
        || (unifiedHome.recommendedProducts?.length > 0)
      ) && (
        <section className="w-full border-t border-surface-container bg-surface-container-low/40 py-14 sm:py-20">
          <div className="atelier-container space-y-14">
            {featuredMixed.length > 0 && (
              <RevealOnScroll className="space-y-5">
                <div className="flex flex-wrap items-end justify-between gap-3">
                  <div>
                    <span className="font-label text-xs font-bold uppercase tracking-widest text-primary">
                      Posters &amp; Merchandise
                    </span>
                    <h2 className="font-headline text-3xl sm:text-4xl font-normal text-on-surface mt-1">
                      Featured Products
                    </h2>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
                  {featuredMixed.slice(0, 8).map((item) => (
                    item.productType === 'MERCHANDISE'
                      ? <MerchandiseCard key={`fp-m-${item.id}`} product={item} />
                      : <ProductCard key={`fp-p-${item.id}`} product={item} onQuickView={setQuickViewProduct} />
                  ))}
                </div>
              </RevealOnScroll>
            )}

            {unifiedHome.featuredMerchandise?.length > 0 && (
              <RevealOnScroll className="space-y-5">
                <div className="flex flex-wrap items-end justify-between gap-3">
                  <div>
                    <span className="font-label text-xs font-bold uppercase tracking-widest text-primary">
                      Merchandise Marketplace
                    </span>
                    <h2 className="font-headline text-3xl sm:text-4xl font-normal text-on-surface mt-1">
                      Featured Merchandise
                    </h2>
                  </div>
                  <Link
                    to="/merchandise"
                    className="inline-flex items-center gap-1 font-label text-xs font-semibold uppercase tracking-wider text-primary hover:underline"
                  >
                    <span>Explore Merchandise</span>
                    <ChevronRight className="w-4 h-4" />
                  </Link>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
                  {unifiedHome.featuredMerchandise.slice(0, 4).map((m) => (
                    <MerchandiseCard key={`fm-${m.id}`} product={m} />
                  ))}
                </div>
              </RevealOnScroll>
            )}

            {unifiedHome.bestSellers?.length > 0 && (
              <RevealOnScroll className="space-y-5">
                <div className="flex flex-wrap items-end justify-between gap-3">
                  <div>
                    <span className="font-label text-xs font-bold uppercase tracking-widest text-primary">
                      Loved by Customers
                    </span>
                    <h2 className="font-headline text-3xl sm:text-4xl font-normal text-on-surface mt-1">
                      Best Sellers
                    </h2>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
                  {unifiedHome.bestSellers.slice(0, 4).map((item) => (
                    item.productType === 'MERCHANDISE'
                      ? <MerchandiseCard key={`bs-m-${item.id}`} product={item} />
                      : <ProductCard key={`bs-p-${item.id}`} product={item} onQuickView={setQuickViewProduct} />
                  ))}
                </div>
              </RevealOnScroll>
            )}

            {unifiedHome.newArrivals?.length > 0 && (
              <RevealOnScroll className="space-y-5">
                <div className="flex flex-wrap items-end justify-between gap-3">
                  <div>
                    <span className="font-label text-xs font-bold uppercase tracking-widest text-primary">
                      Fresh Releases
                    </span>
                    <h2 className="font-headline text-3xl sm:text-4xl font-normal text-on-surface mt-1">
                      New Arrivals
                    </h2>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
                  {unifiedHome.newArrivals.slice(0, 4).map((item) => (
                    item.productType === 'MERCHANDISE'
                      ? <MerchandiseCard key={`na-m-${item.id}`} product={item} />
                      : <ProductCard key={`na-p-${item.id}`} product={item} onQuickView={setQuickViewProduct} />
                  ))}
                </div>
              </RevealOnScroll>
            )}

            {unifiedHome.recommendedProducts?.length > 0 && (
              <RevealOnScroll className="space-y-5">
                <div>
                  <span className="font-label text-xs font-bold uppercase tracking-widest text-primary">
                    Curated For You
                  </span>
                  <h2 className="font-headline text-3xl sm:text-4xl font-normal text-on-surface mt-1">
                    Recommended Products
                  </h2>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
                  {unifiedHome.recommendedProducts.slice(0, 4).map((item) => (
                    item.productType === 'MERCHANDISE'
                      ? <MerchandiseCard key={`rec-m-${item.id}`} product={item} />
                      : <ProductCard key={`rec-p-${item.id}`} product={item} onQuickView={setQuickViewProduct} />
                  ))}
                </div>
              </RevealOnScroll>
            )}
          </div>
        </section>
      )}

      {/* Progressive Unified Catalog Explorer with Load More Pagination */}
      <section ref={exploreSectionRef} className="w-full border-t border-surface-container bg-surface py-14 sm:py-20">
        <div className="atelier-container space-y-7">
          <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
            <div>
              <span className="font-label text-xs font-bold uppercase tracking-widest text-primary">
                Unified Catalogue
              </span>
              <h2 className="font-headline text-3xl sm:text-4xl font-normal text-on-surface mt-1">
                Explore All Products
              </h2>
              {exploreLoadedOnce && (
                <p className="font-label text-xs text-on-surface-variant mt-1">
                  Showing {exploreItems.length} of {exploreCount} active products
                </p>
              )}
            </div>
            <div className="flex items-center gap-2 overflow-x-auto pb-1">
              {[
                { key: 'all', label: 'All Products' },
                { key: 'poster', label: 'Posters' },
                { key: 'merchandise', label: 'Merchandise' },
              ].map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => handleExploreTabChange(tab.key)}
                  aria-pressed={exploreTab === tab.key}
                  className={`shrink-0 rounded-full px-4 py-1.5 font-label text-xs transition-all ${
                    exploreTab === tab.key
                      ? 'bg-primary font-semibold text-on-primary shadow-subtle'
                      : 'border border-outline-variant/60 bg-surface-container-low text-on-surface hover:border-primary/40 hover:text-primary'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          {!exploreLoadedOnce && exploreLoading ? (
            <ProductGridSkeleton count={8} />
          ) : exploreItems.length > 0 ? (
            <>
              <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
                {exploreItems.map((item) => (
                  item.productType === 'MERCHANDISE'
                    ? <MerchandiseCard key={`ex-m-${item.id}`} product={item} />
                    : <ProductCard key={`ex-p-${item.id}`} product={item} onQuickView={setQuickViewProduct} />
                ))}
              </div>
              {exploreHasMore && (
                <div className="pt-4 text-center">
                  <button
                    type="button"
                    disabled={exploreLoading}
                    onClick={() => fetchExplorePage(exploreTab, explorePage + 1, true)}
                    className="btn-atelier-secondary inline-flex items-center gap-2 rounded-xl px-8 py-3 font-label text-xs sm:text-sm font-semibold disabled:opacity-50"
                  >
                    {exploreLoading && <Loader2 className="h-4 w-4 animate-spin" />}
                    <span>{exploreLoading ? 'Loading More…' : 'Load More Products'}</span>
                  </button>
                </div>
              )}
            </>
          ) : exploreLoadedOnce ? (
            <div className="rounded-3xl border border-surface-container bg-surface-container-low p-10 text-center text-sm text-on-surface-variant">
              No active products found in this view yet.
            </div>
          ) : (
            <div className="text-center">
              <button
                type="button"
                onClick={() => fetchExplorePage(exploreTab, 1, false)}
                className="btn-atelier-secondary inline-flex items-center gap-2 rounded-xl px-7 py-3 font-label text-xs font-semibold"
              >
                <span>Load All Products</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          )}
        </div>
      </section>

      {/* 5. THE PEEKPAGE STANDARD (Honest Store Commitments) */}
      <section className="relative w-full overflow-hidden border-t border-surface-container-high bg-surface-container py-14 text-on-surface sm:py-20">
        <div className="pointer-events-none absolute inset-0 paper-grain opacity-60" aria-hidden="true" />
        <div className="relative atelier-container text-center">
          <RevealOnScroll className="mx-auto mb-10 max-w-2xl space-y-2 sm:mb-14">
            <span className="font-label text-xs font-bold uppercase tracking-widest text-primary">
              Thoughtful Bengali Design
            </span>
            <h2 className="font-headline text-3xl font-normal sm:text-4xl lg:text-5xl">
              The PeekPage Promise
            </h2>
            <p className="font-body text-xs text-on-surface-variant sm:text-sm">
              Transparent pricing, simple shipping, and personal support from our independently run store in West Bengal.
            </p>
          </RevealOnScroll>

          <div className="grid grid-cols-1 gap-5 text-left sm:grid-cols-2 lg:grid-cols-4 sm:gap-6">
            {[
              {
                icon: Palette,
                title: 'Curated Bengali Art',
                text: 'Designs celebrating Bengali literature, cinema, typography, and cultural nostalgia — organized clearly by collection.',
              },
              {
                icon: Layers,
                title: 'Mix & Match Bulk Tiers',
                text: 'Combine different standard poster designs of the same size to unlock automatic quantity-based discounts.',
              },
              {
                icon: Truck,
                title: shippingSummary,
                text: 'Simple flat shipping across India in INR. Your expected delivery date is shared clearly after order confirmation.',
              },
              {
                icon: MessageCircle,
                title: '24/7 Direct Support',
                text: 'Questions about sizes, pre-dispatch cancellations, or replacements? Reach us anytime on email, WhatsApp, or Instagram.',
              },
            ].map((item, idx) => {
              const Icon = item.icon;
              return (
                <RevealOnScroll key={item.title} delay={idx * 70}>
                  <div className="atelier-card h-full rounded-2xl p-6 hover:-translate-y-1">
                    <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h3 className="font-headline text-xl font-medium text-on-surface">
                      {item.title}
                    </h3>
                    <p className="mt-2 font-body text-xs leading-relaxed text-on-surface-variant">
                      {item.text}
                    </p>
                  </div>
                </RevealOnScroll>
              );
            })}
          </div>
        </div>
      </section>

      {/* Quick View Modal */}
      <QuickViewModal
        product={quickViewProduct}
        onClose={() => setQuickViewProduct(null)}
      />
    </div>
  );
}
