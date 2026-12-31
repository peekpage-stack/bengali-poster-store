import { useState, useEffect, useCallback } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Search,
  X,
  Sparkles,
  ArrowUpDown,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Layers,
} from 'lucide-react';
import ProductCard from '../components/ProductCard';
import CollectionBundleCard from '../components/CollectionBundleCard';
import { ProductGridSkeleton } from '../components/ProductCardSkeleton';
import QuickViewModal from '../components/QuickViewModal';
import SeoHead from '../components/SeoHead';
import { useCart } from '../context/CartContext';
import { useShipping } from '../context/ShippingContext';
import { productsApi } from '../services/api';

const PAGE_SIZE = 12;

export default function Shop() {
  const { priceRevision } = useCart();
  const { shippingInformation } = useShipping();
  const [searchParams, setSearchParams] = useSearchParams();

  const initialSearch = searchParams.get('search') || '';
  const initialCategoryParam = searchParams.get('categories') || searchParams.get('category') || '';
  const initialSelectedCategories =
    initialCategoryParam && initialCategoryParam !== 'All'
      ? initialCategoryParam.split(',').map((s) => s.trim()).filter(Boolean)
      : [];
  const initialPage = Math.max(1, parseInt(searchParams.get('page') || '1', 10) || 1);
  const initialType = (() => {
    const raw = (searchParams.get('type') || 'all').toLowerCase();
    return raw === 'bundles' || raw === 'posters' ? raw : 'all';
  })();

  const [categories, setCategories] = useState([]);
  const [products, setProducts] = useState([]);
  const [collections, setCollections] = useState([]);
  const [itemTypeFilter, setItemTypeFilter] = useState(initialType);
  const [totalCount, setTotalCount] = useState(0);
  const [hasNext, setHasNext] = useState(false);
  const [hasPrevious, setHasPrevious] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [quickViewProduct, setQuickViewProduct] = useState(null);

  const [searchInput, setSearchInput] = useState(initialSearch);
  const [searchQuery, setSearchQuery] = useState(initialSearch);
  const [selectedCategories, setSelectedCategories] = useState(initialSelectedCategories);
  const [selectedSort, setSelectedSort] = useState('newest');
  const [page, setPage] = useState(initialPage);

  // Sync URL search param changes (e.g., clicking a category from Navbar or Home)
  useEffect(() => {
    const paramSearch = searchParams.get('search') || '';
    const paramCats = searchParams.get('categories') || searchParams.get('category') || '';
    const nextCats =
      paramCats && paramCats !== 'All'
        ? paramCats.split(',').map((s) => s.trim()).filter(Boolean)
        : [];
    const paramPage = Math.max(1, parseInt(searchParams.get('page') || '1', 10) || 1);
    const paramType = (searchParams.get('type') || 'all').toLowerCase();
    const nextType = paramType === 'bundles' || paramType === 'posters' ? paramType : 'all';

    setSearchInput(paramSearch);
    setSearchQuery(paramSearch);
    setSelectedCategories(nextCats);
    setItemTypeFilter(nextType);
    setPage(paramPage);
  }, [searchParams]);

  // Fetch active dynamic categories from backend
  useEffect(() => {
    let active = true;
    productsApi.getCategories()
      .then((list) => {
        if (active) setCategories(list);
      })
      .catch(() => {
        if (active) setCategories([]);
      });
    return () => {
      active = false;
    };
  }, [priceRevision]);

  // Fetch products with server-side search, multi-category filtering, sorting & pagination
  const fetchProducts = useCallback(() => {
    let active = true;
    setLoading(true);
    setError(null);

    const sortMap = {
      newest: '-created_at',
      'price-low': 'base_price',
      'price-high': '-base_price',
      'title-az': 'title',
    };

    const posterPromise = itemTypeFilter === 'bundles'
      ? Promise.resolve({ results: [], count: 0, next: null, previous: null })
      : productsApi.getAll({
          search: searchQuery.trim() || undefined,
          categories: selectedCategories,
          ordering: sortMap[selectedSort] || '-created_at',
          page,
          pageSize: PAGE_SIZE,
        });

    const collectionPromise = (itemTypeFilter === 'posters' || (itemTypeFilter === 'all' && page > 1))
      ? Promise.resolve([])
      : productsApi.getCollections({
          bundleOnly: true,
          search: searchQuery.trim() || undefined,
          categories: selectedCategories,
          ordering: sortMap[selectedSort] || '-created_at',
        }).catch(() => []);

    Promise.all([posterPromise, collectionPromise])
      .then(([data, cols]) => {
        if (!active) return;
        const safeCols = Array.isArray(cols) ? cols : [];
        setProducts(data.results || []);
        setCollections(safeCols);
        setTotalCount(
          itemTypeFilter === 'bundles'
            ? safeCols.length
            : (Number(data.count) || 0) + (page === 1 ? safeCols.length : 0)
        );
        setHasNext(itemTypeFilter === 'bundles' ? false : Boolean(data.next));
        setHasPrevious(itemTypeFilter === 'bundles' ? false : Boolean(data.previous));
        setLoading(false);
      })
      .catch((err) => {
        if (!active) return;
        setError(err.message || 'Unable to connect to the backend API. Please verify server status.');
        setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [searchQuery, selectedCategories, selectedSort, page, itemTypeFilter]);

  useEffect(() => {
    const cancel = fetchProducts();
    return cancel;
  }, [fetchProducts, priceRevision]);

  // Debounce search input updates
  useEffect(() => {
    const timer = setTimeout(() => {
      if (searchInput !== searchQuery) {
        setSearchQuery(searchInput);
        setPage(1);
        const next = new URLSearchParams(searchParams);
        if (searchInput.trim()) next.set('search', searchInput.trim());
        else next.delete('search');
        next.delete('page');
        setSearchParams(next, { replace: true });
      }
    }, 300);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchInput]);

  const toggleCategorySlug = (slug) => {
    const nextCats = selectedCategories.includes(slug)
      ? selectedCategories.filter((s) => s !== slug)
      : [...selectedCategories, slug];

    setSelectedCategories(nextCats);
    setPage(1);
    const next = new URLSearchParams(searchParams);
    if (nextCats.length > 0) next.set('category', nextCats.join(','));
    else next.delete('category');
    next.delete('categories');
    next.delete('page');
    setSearchParams(next, { replace: true });
  };

  const resetFilters = () => {
    setSearchInput('');
    setSearchQuery('');
    setSelectedCategories([]);
    setSelectedSort('newest');
    setItemTypeFilter('all');
    setPage(1);
    setSearchParams({});
  };

  const setTypeFilter = (nextType) => {
    setItemTypeFilter(nextType);
    setPage(1);
    const next = new URLSearchParams(searchParams);
    if (nextType === 'all') next.delete('type');
    else next.set('type', nextType);
    next.delete('page');
    setSearchParams(next, { replace: true });
  };

  const goToPage = (nextPage) => {
    const clamped = Math.max(1, nextPage);
    setPage(clamped);
    const next = new URLSearchParams(searchParams);
    if (clamped > 1) next.set('page', String(clamped));
    else next.delete('page');
    setSearchParams(next, { replace: true });
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const activeCategoryNames = selectedCategories.map((slug) => {
    const match = categories.find(
      (c) => c.slug === slug || c.name_en.toLowerCase() === slug.toLowerCase(),
    );
    return match ? match.name_en : slug;
  });

  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));
  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const shopTitle = activeCategoryNames.length === 1
    ? `${activeCategoryNames[0]} Posters Online | PeekPage`
    : 'Shop Bengali Posters Online | PeekPage';
  const shopDescription = activeCategoryNames.length === 1
    ? `Browse ${activeCategoryNames[0]} Bengali posters at PeekPage with transparent INR pricing and A5/A4/A3 sizes. ${shippingInformation || ''}`.trim()
    : `Browse all active Bengali posters at PeekPage with transparent INR pricing, A5/A4/A3 sizes, and mixed-design bulk discounts. ${shippingInformation || ''}`.trim();
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: 'Shop Posters', item: `${origin}/shop` },
    ],
  };

  return (
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-surface pb-16 sm:pb-24">
      <SeoHead
        title={shopTitle}
        description={shopDescription}
        canonicalPath="/shop"
        schemas={[breadcrumbSchema]}
      />

      {/* Editorial Header Band */}
      <section className="relative border-b border-surface-container bg-gradient-to-b from-surface-container-low/80 to-surface py-6 sm:py-9">
        <div className="pointer-events-none absolute inset-0 paper-grain opacity-60" aria-hidden="true" />
        <div className="relative atelier-container">
          {/* Breadcrumbs */}
          <nav aria-label="Breadcrumb" className="mb-4 flex items-center gap-2 font-label text-xs uppercase tracking-wider text-on-surface-variant">
            <Link to="/" className="transition-colors hover:text-primary">Home</Link>
            <span>/</span>
            <Link
              to="/shop"
              onClick={resetFilters}
              className={activeCategoryNames.length ? 'transition-colors hover:text-primary' : 'font-semibold text-primary'}
            >
              Catalog
            </Link>
            {activeCategoryNames.length > 0 && (
              <>
                <span>/</span>
                <span className="truncate font-semibold text-primary">
                  {activeCategoryNames.join(', ')}
                </span>
              </>
            )}
          </nav>

          <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end animate-hero-rise">
            <div className="space-y-1.5">
              <div className="atelier-badge bg-primary/10 px-3 py-1 text-primary">
                <Sparkles className="h-3 w-3" />
                <span>Complete Poster Gallery</span>
              </div>
              <h1 className="font-headline text-3xl font-normal text-on-surface sm:text-4xl lg:text-5xl">
                {activeCategoryNames.length === 1 ? activeCategoryNames[0] : 'Curated Bengali Poster Catalog'}
              </h1>
              <p className="max-w-2xl font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
                Explore archival Bengali cinema, typography, literature, and cultural poster prints in A5, A4, and A3 sizes with automatic mixed-design bulk pricing.
              </p>
            </div>

            <div className="shrink-0 rounded-2xl border border-surface-container bg-surface-container-lowest/90 px-4 py-3 text-left shadow-xs md:text-right">
              <span className="block font-label text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">
                Matching Plates
              </span>
              <span className="font-headline text-2xl font-semibold text-primary">
                {loading ? '—' : totalCount}{' '}
                <span className="text-base font-normal text-on-surface">
                  Artwork{totalCount === 1 ? '' : 's'}
                </span>
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* Sticky Filter & Search Control Bar (sits cleanly beneath 104px/116px fixed header) */}
      <div className="sticky top-[104px] z-30 border-b border-surface-container bg-surface/96 py-3 backdrop-blur-md shadow-xs sm:top-[116px] sm:py-4">
        <div className="atelier-container space-y-3">
          <div className="flex flex-col items-center justify-between gap-3 lg:flex-row">
            {/* Search Input Box */}
            <div className="relative w-full lg:w-[26rem]">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-on-surface-variant" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Search Bengali posters, titles, or themes..."
                aria-label="Search posters"
                className="atelier-input w-full py-2.5 pl-10 pr-9 font-label text-xs placeholder:text-outline"
              />
              {searchInput && (
                <button
                  type="button"
                  onClick={() => setSearchInput('')}
                  aria-label="Clear search"
                  className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-0.5 text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>

            {/* Sort & Clear Controls */}
            <div className="flex w-full items-center justify-between gap-2 sm:gap-3 lg:w-auto lg:justify-end">
              {(selectedCategories.length > 0 || searchQuery.trim()) && (
                <button
                  type="button"
                  onClick={resetFilters}
                  className="btn-atelier-secondary inline-flex shrink-0 items-center gap-1 rounded-xl px-3 py-2 font-label text-xs font-semibold"
                >
                  <X className="h-3.5 w-3.5" />
                  <span>Clear filters</span>
                </button>
              )}

              <div className="relative flex-1 sm:flex-initial">
                <select
                  value={selectedSort}
                  onChange={(e) => {
                    setSelectedSort(e.target.value);
                    setPage(1);
                  }}
                  aria-label="Sort posters"
                  className="atelier-input w-full cursor-pointer appearance-none truncate py-2.5 pl-3.5 pr-9 font-label text-xs font-medium sm:w-auto"
                >
                  <option value="newest">Newest Arrivals</option>
                  <option value="price-low">Price: Low to High</option>
                  <option value="price-high">Price: High to Low</option>
                  <option value="title-az">Title: A to Z</option>
                </select>
                <ArrowUpDown className="pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-on-surface-variant" />
              </div>
            </div>
          </div>

          {/* Item Type Filter (All / Individual Posters / Collection Bundles) */}
          <div className="flex flex-wrap items-center gap-2">
            {[
              { key: 'all', label: 'All Items' },
              { key: 'posters', label: 'Individual Posters' },
              { key: 'bundles', label: 'Bundles / Collections', icon: true },
            ].map((tab) => {
              const active = itemTypeFilter === tab.key;
              return (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setTypeFilter(tab.key)}
                  aria-pressed={active}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1 font-label text-[11px] transition-all ${
                    active
                      ? (tab.key === 'bundles' ? 'bg-emerald-700 text-white font-bold shadow-xs' : 'bg-on-surface text-surface font-bold shadow-xs')
                      : 'border border-surface-container bg-surface-container-low text-on-surface-variant hover:border-primary/40 hover:text-on-surface'
                  }`}
                >
                  {tab.icon && <Layers className="h-3 w-3" />}
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>

          {/* Dynamic Multi-Category Chips */}
          <div className="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-none">
            <button
              type="button"
              onClick={() => {
                setSelectedCategories([]);
                setPage(1);
                const next = new URLSearchParams(searchParams);
                next.delete('category');
                next.delete('categories');
                next.delete('page');
                setSearchParams(next, { replace: true });
              }}
              aria-pressed={selectedCategories.length === 0}
              className={`shrink-0 rounded-full px-4 py-1.5 font-label text-xs transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                selectedCategories.length === 0
                  ? 'bg-primary font-semibold text-on-primary shadow-xs'
                  : 'border border-surface-container bg-surface-container-low text-on-surface hover:border-primary/40 hover:bg-surface-container'
              }`}
            >
              All Categories
            </button>
            {categories.map((cat) => {
              const isSelected = selectedCategories.includes(cat.slug);
              return (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => toggleCategorySlug(cat.slug)}
                  aria-pressed={isSelected}
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-4 py-1.5 font-label text-xs transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                    isSelected
                      ? 'bg-primary font-semibold text-on-primary shadow-xs'
                      : 'border border-surface-container bg-surface-container-low text-on-surface hover:border-primary/40 hover:bg-surface-container'
                  }`}
                >
                  <span>{cat.name_en}</span>
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] leading-none ${
                      isSelected ? 'bg-white/20 text-white' : 'bg-surface-container text-on-surface-variant'
                    }`}
                  >
                    {cat.product_count ?? 0}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Product Grid Content */}
      <div className="atelier-container pt-6 sm:pt-8">
        {loading ? (
          <ProductGridSkeleton count={8} />
        ) : error ? (
          <div className="mx-auto max-w-lg space-y-4 rounded-3xl border border-error/20 bg-surface-container-low p-8 text-center shadow-subtle sm:p-10">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-error/10 text-error">
              <AlertCircle className="h-6 w-6" />
            </div>
            <h3 className="font-headline text-2xl text-on-surface">Unable to Retrieve Artworks</h3>
            <p className="font-body text-xs text-on-surface-variant sm:text-sm">{error}</p>
            <button
              type="button"
              onClick={fetchProducts}
              className="btn-atelier-cta rounded-xl px-6 py-2.5 font-label text-xs font-semibold"
            >
              Retry Connection
            </button>
          </div>
        ) : (products.length > 0 || collections.length > 0) ? (
          <>
            <div className="grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5 3xl:grid-cols-6">
              {collections.map((col, idx) => (
                <div
                  key={`bundle-${col.id}`}
                  style={{ animationDelay: `${Math.min(idx * 35, 210)}ms` }}
                  className="animate-cart-item-in"
                >
                  <CollectionBundleCard collection={col} />
                </div>
              ))}
              {products.map((product, idx) => (
                <div
                  key={product.id}
                  style={{ animationDelay: `${Math.min((collections.length + idx) * 35, 280)}ms` }}
                  className="animate-cart-item-in"
                >
                  <ProductCard
                    product={product}
                    onQuickView={setQuickViewProduct}
                  />
                </div>
              ))}
            </div>

            {/* Pagination */}
            {totalPages > 1 && (
              <nav
                aria-label="Catalog pagination"
                className="mt-12 flex items-center justify-center gap-3 font-label text-xs"
              >
                <button
                  type="button"
                  onClick={() => goToPage(page - 1)}
                  disabled={!hasPrevious || page <= 1}
                  className="btn-atelier-secondary inline-flex items-center gap-1 rounded-xl px-4 py-2.5 font-semibold disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <ChevronLeft className="h-4 w-4" />
                  <span>Previous</span>
                </button>
                <span className="rounded-xl border border-surface-container bg-surface-container-low px-4 py-2 text-on-surface-variant">
                  Page <strong className="text-on-surface">{page}</strong> of{' '}
                  <strong className="text-on-surface">{totalPages}</strong>
                </span>
                <button
                  type="button"
                  onClick={() => goToPage(page + 1)}
                  disabled={!hasNext || page >= totalPages}
                  className="btn-atelier-secondary inline-flex items-center gap-1 rounded-xl px-4 py-2.5 font-semibold disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <span>Next</span>
                  <ChevronRight className="h-4 w-4" />
                </button>
              </nav>
            )}
          </>
        ) : (
          <div className="mx-auto max-w-lg space-y-4 rounded-3xl border border-surface-container bg-surface-container-low p-10 text-center shadow-subtle sm:p-12">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10 text-primary">
              <Search className="h-6 w-6" />
            </div>
            <h3 className="font-headline text-2xl text-on-surface">No Artworks Found</h3>
            <p className="font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
              {searchQuery || selectedCategories.length > 0
                ? 'No posters matched your current search or category selection. Try removing a filter or exploring the full collection.'
                : 'The gallery currently contains no active poster listings. Please check back shortly.'}
            </p>
            {(searchQuery || selectedCategories.length > 0) && (
              <button
                type="button"
                onClick={resetFilters}
                className="btn-atelier-cta rounded-xl px-6 py-2.5 font-label text-xs font-semibold"
              >
                Clear All Filters
              </button>
            )}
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
