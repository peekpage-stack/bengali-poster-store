import { useCallback, useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Package,
  Search,
  Sparkles,
  X,
} from 'lucide-react';
import MerchandiseCard from '../components/MerchandiseCard';
import { ProductGridSkeleton } from '../components/ProductCardSkeleton';
import SeoHead from '../components/SeoHead';
import { merchandiseApi } from '../services/api';

const PAGE_SIZE = 12;

export default function Merchandise() {
  const { slug: routeCategorySlug } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeCategorySlug = routeCategorySlug || searchParams.get('category') || 'all';
  const initialSort = searchParams.get('sort') || 'display_order';
  const initialSearch = searchParams.get('search') || '';
  const initialPage = Math.max(1, parseInt(searchParams.get('page') || '1', 10) || 1);

  const [categories, setCategories] = useState([]);
  const [activeCategoryInfo, setActiveCategoryInfo] = useState(null);
  const [products, setProducts] = useState([]);
  const [featured, setFeatured] = useState([]);
  const [newArrivals, setNewArrivals] = useState([]);
  const [bestSellers, setBestSellers] = useState([]);
  const [promoItems, setPromoItems] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrevious, setHasPrevious] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [searchInput, setSearchInput] = useState(initialSearch);
  const [searchQuery, setSearchQuery] = useState(initialSearch);
  const [sort, setSort] = useState(initialSort);
  const [page, setPage] = useState(initialPage);

  useEffect(() => {
    setPage(1);
  }, [activeCategorySlug]);

  useEffect(() => {
    merchandiseApi.getCategories()
      .then((list) => setCategories(Array.isArray(list) ? list : []))
      .catch(() => setCategories([]));
  }, []);

  useEffect(() => {
    if (activeCategorySlug && activeCategorySlug !== 'all') {
      merchandiseApi.getCategory(activeCategorySlug)
        .then((info) => setActiveCategoryInfo(info))
        .catch(() => setActiveCategoryInfo(null));
    } else {
      setActiveCategoryInfo(null);
    }
  }, [activeCategorySlug]);

  // Load curated landing sections only on main /merchandise landing page without active search/filter
  const isLandingDefault = activeCategorySlug === 'all' && !searchQuery.trim() && page === 1;
  useEffect(() => {
    if (!isLandingDefault) return;
    Promise.all([
      merchandiseApi.getProducts({ featured: true, pageSize: 4 }).catch(() => ({ results: [] })),
      merchandiseApi.getProducts({ newArrival: true, pageSize: 4 }).catch(() => ({ results: [] })),
      merchandiseApi.getProducts({ bestSeller: true, ordering: 'popular', pageSize: 4 }).catch(() => ({ results: [] })),
      merchandiseApi.getProducts({ promotional: true, pageSize: 4 }).catch(() => ({ results: [] })),
    ]).then(([f, n, b, pr]) => {
      setFeatured(f.results || []);
      setNewArrivals(n.results || []);
      setBestSellers(b.results || []);
      setPromoItems(pr.results || []);
    });
  }, [isLandingDefault]);

  const fetchList = useCallback(() => {
    let active = true;
    setLoading(true);
    setError('');
    merchandiseApi.getProducts({
      category: activeCategorySlug !== 'all' ? activeCategorySlug : undefined,
      search: searchQuery.trim() || undefined,
      ordering: sort,
      page,
      pageSize: PAGE_SIZE,
    })
      .then((data) => {
        if (!active) return;
        setProducts(data.results || []);
        setTotalCount(Number(data.count) || 0);
        setHasNext(Boolean(data.next));
        setHasPrevious(Boolean(data.previous));
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.response?.data?.error || 'Could not load merchandise catalog.');
        setLoading(false);
      });
    return () => { active = false; };
  }, [activeCategorySlug, searchQuery, sort, page]);

  useEffect(() => {
    return fetchList();
  }, [fetchList]);

  useEffect(() => {
    const timer = setTimeout(() => {
      if (searchInput !== searchQuery) {
        setSearchQuery(searchInput);
        setPage(1);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput, searchQuery]);

  const handleSortChange = (nextSort) => {
    setSort(nextSort);
    setPage(1);
    const next = new URLSearchParams(searchParams);
    next.set('sort', nextSort);
    setSearchParams(next, { replace: true });
  };

  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));
  const rootTitle = activeCategoryInfo?.seo_title
    || (activeCategoryInfo ? `${activeCategoryInfo.name} | PeekPage Merchandise` : 'Merchandise Marketplace | PeekPage');
  const rootDesc = activeCategoryInfo?.seo_description
    || activeCategoryInfo?.description
    || 'Shop curated PeekPage merchandise including apparel, mugs, tote bags, stationery, stickers, and gift items across India.';

  return (
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-surface pb-16 sm:pb-24">
      <SeoHead
        title={rootTitle}
        description={rootDesc}
        canonicalPath={activeCategorySlug !== 'all' ? `/merchandise/category/${activeCategorySlug}` : '/merchandise'}
      />

      {/* Hero Banner */}
      <section className="relative border-b border-surface-container bg-gradient-to-br from-surface-container-low via-surface to-secondary-container/25 py-8 sm:py-12">
        <div className="pointer-events-none absolute inset-0 paper-grain opacity-65" aria-hidden="true" />
        <div className="relative atelier-container">
          <nav aria-label="Breadcrumb" className="mb-4 flex items-center gap-2 font-label text-xs uppercase tracking-wider text-on-surface-variant">
            <Link to="/" className="hover:text-primary transition-colors">Home</Link>
            <span>/</span>
            <Link to="/merchandise" className={activeCategoryInfo ? 'hover:text-primary' : 'font-semibold text-primary'}>
              Merchandise
            </Link>
            {activeCategoryInfo && (
              <>
                <span>/</span>
                <span className="font-semibold text-primary">{activeCategoryInfo.name}</span>
              </>
            )}
          </nav>

          <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
            <div className="space-y-2 max-w-2xl">
              <div className="atelier-badge bg-ink text-surface px-3 py-1">
                <Sparkles className="h-3 w-3 text-gold" />
                <span>PeekPage Merchandise Marketplace</span>
              </div>
              <h1 className="font-headline text-3xl font-normal text-on-surface sm:text-4xl lg:text-5xl">
                {activeCategoryInfo ? activeCategoryInfo.name : 'Art You Can Wear & Carry'}
              </h1>
              <p className="font-body text-xs sm:text-sm leading-relaxed text-on-surface-variant">
                {activeCategoryInfo?.description || 'Explore curated apparel, tote bags, mugs, stationery, stickers, and cultural gift items designed by PeekPage.'}
              </p>
            </div>
            <div className="shrink-0 rounded-2xl border border-surface-container bg-surface-container-lowest/95 px-4 py-3 text-left shadow-xs md:text-right">
              <span className="block font-label text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">
                Items Available
              </span>
              <span className="font-headline text-2xl font-semibold text-primary">
                {loading ? '—' : totalCount}
              </span>
            </div>
          </div>
        </div>
      </section>

      <div className="atelier-container pt-8 space-y-12">
        {/* Category Cards Strip */}
        {categories.length > 0 && (
          <section className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-xl sm:text-2xl text-on-surface">Shop by Category</h2>
              {activeCategorySlug !== 'all' && (
                <Link to="/merchandise" className="text-xs font-label font-semibold text-primary hover:underline">
                  View All Categories
                </Link>
              )}
            </div>
            <div className="flex gap-3 overflow-x-auto pb-2 scrollbar-none">
              <Link
                to="/merchandise"
                className={`shrink-0 rounded-2xl border px-4 py-2.5 font-label text-xs font-semibold transition-all ${
                  activeCategorySlug === 'all'
                    ? 'border-primary bg-primary text-on-primary shadow-sm'
                    : 'border-surface-container bg-surface-container-lowest text-on-surface hover:border-primary/50'
                }`}
              >
                All Merchandise
              </Link>
              {categories.map((cat) => {
                const isActive = activeCategorySlug === cat.slug;
                return (
                  <Link
                    key={cat.id}
                    to={`/merchandise/category/${encodeURIComponent(cat.slug)}`}
                    className={`shrink-0 flex items-center gap-2 rounded-2xl border px-3.5 py-2 font-label text-xs font-semibold transition-all ${
                      isActive
                        ? 'border-primary bg-primary text-on-primary shadow-sm'
                        : 'border-surface-container bg-surface-container-lowest text-on-surface hover:border-primary/50'
                    }`}
                  >
                    {cat.image_url && (
                      <img src={cat.image_url} alt={cat.name} className="h-6 w-6 rounded-full object-cover" />
                    )}
                    <span>{cat.name}</span>
                    <span className={`rounded-full px-1.5 py-0.5 text-[10px] ${isActive ? 'bg-white/20' : 'bg-surface-container text-on-surface-variant'}`}>
                      {cat.product_count ?? 0}
                    </span>
                  </Link>
                );
              })}
            </div>
          </section>
        )}

        {/* Curated Showcase Sections on Default Landing Page */}
        {isLandingDefault && featured.length > 0 && (
          <section className="space-y-4">
            <div className="flex items-end justify-between">
              <div>
                <span className="font-label text-[10px] font-bold uppercase tracking-widest text-primary">Handpicked</span>
                <h2 className="font-headline text-2xl sm:text-3xl text-on-surface">Featured Merchandise</h2>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
              {featured.map((item) => <MerchandiseCard key={item.id} product={item} />)}
            </div>
          </section>
        )}

        {isLandingDefault && bestSellers.length > 0 && (
          <section className="space-y-4">
            <div>
              <span className="font-label text-[10px] font-bold uppercase tracking-widest text-primary">Customer Favorites</span>
              <h2 className="font-headline text-2xl sm:text-3xl text-on-surface">Best Sellers</h2>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
              {bestSellers.map((item) => <MerchandiseCard key={item.id} product={item} />)}
            </div>
          </section>
        )}

        {isLandingDefault && newArrivals.length > 0 && (
          <section className="space-y-4">
            <div>
              <span className="font-label text-[10px] font-bold uppercase tracking-widest text-primary">Just Dropped</span>
              <h2 className="font-headline text-2xl sm:text-3xl text-on-surface">New Arrivals</h2>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
              {newArrivals.map((item) => <MerchandiseCard key={item.id} product={item} />)}
            </div>
          </section>
        )}

        {isLandingDefault && promoItems.length > 0 && (
          <section className="space-y-4">
            <div>
              <span className="font-label text-[10px] font-bold uppercase tracking-widest text-emerald-700">Limited Deals</span>
              <h2 className="font-headline text-2xl sm:text-3xl text-on-surface">Promotional Picks</h2>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4">
              {promoItems.map((item) => <MerchandiseCard key={item.id} product={item} />)}
            </div>
          </section>
        )}

        {/* Filter, Search & Full Catalog */}
        <section className="space-y-5 pt-2">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border border-surface-container bg-surface-container-low p-3 sm:p-4">
            <div className="relative flex-1 max-w-md">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-on-surface-variant" />
              <input
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search merchandise, SKU, category…"
                className="w-full rounded-xl border border-surface-container bg-surface-container-lowest py-2 pl-9 pr-8 text-xs sm:text-sm outline-none focus:border-primary"
              />
              {searchInput && (
                <button
                  type="button"
                  onClick={() => { setSearchInput(''); setSearchQuery(''); setPage(1); }}
                  aria-label="Clear search"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-on-surface-variant hover:text-on-surface"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>

            <div className="flex items-center gap-2">
              <ArrowUpDown className="h-4 w-4 text-on-surface-variant shrink-0" />
              <select
                value={sort}
                onChange={(e) => handleSortChange(e.target.value)}
                aria-label="Sort merchandise"
                className="rounded-xl border border-surface-container bg-surface-container-lowest px-3 py-2 text-xs font-label font-semibold text-on-surface outline-none focus:border-primary"
              >
                <option value="display_order">Featured Order</option>
                <option value="newest">Newest Arrivals</option>
                <option value="popular">Popularity (Best Selling)</option>
                <option value="price_asc">Price: Low to High</option>
                <option value="price_desc">Price: High to Low</option>
              </select>
            </div>
          </div>

          {error && (
            <div className="flex items-center gap-2 rounded-2xl border border-error/25 bg-error/10 p-4 text-xs text-error">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {loading ? (
            <ProductGridSkeleton count={8} />
          ) : products.length === 0 ? (
            <div className="rounded-3xl border border-surface-container bg-surface-container-low py-16 text-center space-y-3">
              <Package className="mx-auto h-10 w-10 text-on-surface-variant/40" />
              <h3 className="font-headline text-2xl text-on-surface">No merchandise found</h3>
              <p className="text-xs sm:text-sm text-on-surface-variant">
                {searchQuery ? 'Try a different search term or clear your filters.' : 'New merchandise drops are coming soon — check back shortly!'}
              </p>
              {(activeCategorySlug !== 'all' || searchQuery) && (
                <Link
                  to="/merchandise"
                  onClick={() => { setSearchInput(''); setSearchQuery(''); }}
                  className="inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2.5 text-xs font-semibold text-on-primary"
                >
                  Browse All Merchandise
                </Link>
              )}
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5">
                {products.map((item) => <MerchandiseCard key={item.id} product={item} />)}
              </div>

              {totalPages > 1 && (
                <div className="flex items-center justify-center gap-3 pt-6">
                  <button
                    type="button"
                    disabled={!hasPrevious}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="inline-flex items-center gap-1 rounded-xl border border-surface-container bg-surface-container-lowest px-4 py-2 text-xs font-semibold disabled:opacity-40"
                  >
                    <ChevronLeft className="h-4 w-4" /> Prev
                  </button>
                  <span className="font-label text-xs text-on-surface-variant">
                    Page <strong>{page}</strong> of <strong>{totalPages}</strong>
                  </span>
                  <button
                    type="button"
                    disabled={!hasNext}
                    onClick={() => setPage((p) => p + 1)}
                    className="inline-flex items-center gap-1 rounded-xl border border-surface-container bg-surface-container-lowest px-4 py-2 text-xs font-semibold disabled:opacity-40"
                  >
                    Next <ChevronRight className="h-4 w-4" />
                  </button>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
