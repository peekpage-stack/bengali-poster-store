import { useState, useEffect, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Search,
  X,
  ChevronDown,
  Sparkles,
  ArrowUpDown,
  AlertCircle
} from 'lucide-react';
import ProductCard from '../components/ProductCard';
import { buildCollections, productsApi } from '../services/api';

export default function Shop() {
  const [searchParams, setSearchParams] = useSearchParams();

  const initialSearch = searchParams.get('search') || '';
  const initialCategory = searchParams.get('category') || 'All';
  const initialCollection = searchParams.get('collection') || 'All';

  return (
    <ShopCatalogue
      key={searchParams.toString()}
      initialSearch={initialSearch}
      initialCategory={initialCategory}
      initialCollection={initialCollection}
      setSearchParams={setSearchParams}
    />
  );
}

function ShopCatalogue({ initialSearch, initialCategory, initialCollection, setSearchParams }) {
  const [products, setProducts] = useState([]);
  const [request, setRequest] = useState({ key: '', error: '', count: 0, next: null, previous: null });
  const [searchQuery, setSearchQuery] = useState(initialSearch);
  const [debouncedSearch, setDebouncedSearch] = useState(initialSearch.trim());
  const [selectedCategory, setSelectedCategory] = useState(initialCategory);
  const [selectedCollection, setSelectedCollection] = useState(initialCollection);
  const [selectedSort, setSelectedSort] = useState('featured');
  const [page, setPage] = useState(1);
  const [reloadVersion, setReloadVersion] = useState(0);
  const requestKey = JSON.stringify([page, debouncedSearch, selectedSort, reloadVersion]);
  const loading = request.key !== requestKey;
  const error = request.key === requestKey ? request.error : '';

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchQuery.trim()), 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  useEffect(() => {
    let active = true;
    const ordering = selectedSort === 'price-low'
      ? 'base_price'
      : selectedSort === 'price-high'
        ? '-base_price'
        : undefined;

    productsApi.getAll({ page, search: debouncedSearch, ordering })
      .then((data) => {
        if (active) {
          setProducts(data.results || []);
          setRequest({
            key: requestKey,
            error: '',
            count: data.count,
            next: data.next,
            previous: data.previous,
          });
        }
      })
      .catch((err) => {
        if (active) {
          setProducts([]);
          setRequest({
            key: requestKey,
            error: err.message || 'Unable to connect to the backend API. Please verify server status.',
            count: 0,
            next: null,
            previous: null,
          });
        }
      });

    return () => {
      active = false;
    };
  }, [debouncedSearch, page, reloadVersion, requestKey, selectedSort]);

  const categoryOptions = useMemo(() => [
    { label: 'All', value: 'All' },
    ...Array.from(new Map(
      products
        .filter((product) => product.category)
        .map((product) => [product.category, {
          label: product.categoryDisplay || product.category,
          value: product.category,
        }])
    ).values()),
  ], [products]);

  // Derive collection options from active products.
  const collectionsList = useMemo(() => {
    return buildCollections(products);
  }, [products]);

  // Filter and sort products
  const filteredProducts = useMemo(() => {
    let result = [...products];

    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      result = result.filter(
        (p) =>
          p.title?.toLowerCase().includes(q) ||
          p.bengaliTitle?.includes(q) ||
          p.collection?.toLowerCase().includes(q) ||
          p.synopsis?.toLowerCase().includes(q) ||
          (Array.isArray(p.tags) && p.tags.some((t) => t.toLowerCase().includes(q)))
      );
    }

    if (selectedCategory !== 'All') {
      const target = selectedCategory.toLowerCase();
      result = result.filter((p) => p.category?.toLowerCase() === target);
    }

    if (selectedCollection !== 'All') {
      result = result.filter((p) => p.category === selectedCollection);
    }

    return result;
  }, [products, searchQuery, selectedCategory, selectedCollection]);

  const resetFilters = () => {
    setSearchQuery('');
    setDebouncedSearch('');
    setSelectedCategory('All');
    setSelectedCollection('All');
    setSelectedSort('featured');
    setPage(1);
    setSearchParams({});
  };
  const paginationControls = (request.previous || request.next) && (
    <nav className="mt-8 flex items-center justify-between" aria-label="Product pages">
      <button
        type="button"
        disabled={!request.previous || loading}
        onClick={() => setPage((current) => Math.max(1, current - 1))}
        className="rounded-xl border border-surface-container px-4 py-2 text-xs font-label font-semibold text-on-surface disabled:opacity-40"
      >
        Previous
      </button>
      <span className="text-xs font-label text-on-surface-variant" aria-live="polite">
        Page {page}
      </span>
      <button
        type="button"
        disabled={!request.next || loading}
        onClick={() => setPage((current) => current + 1)}
        className="rounded-xl border border-surface-container px-4 py-2 text-xs font-label font-semibold text-on-surface disabled:opacity-40"
      >
        Next
      </button>
    </nav>
  );

  return (
    <div className="min-h-screen pb-16 sm:pb-20 bg-surface w-full max-w-full overflow-x-hidden">
      <div className="max-w-7xl mx-auto px-4 sm:px-8 lg:px-12 w-full">
        
        {/* Curatorial Header */}
        <div className="py-6 sm:py-8 border-b border-surface-container flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 text-xs font-label uppercase tracking-widest text-primary font-bold">
              <Sparkles className="w-4 h-4" />
              <span>Kolkata Atelier Exhibition</span>
            </div>
            <h1 className="font-headline text-3xl sm:text-4xl lg:text-5xl text-on-surface font-normal mt-1">
              Curated Bengal Art Catalog
            </h1>
            <p className="text-xs sm:text-sm font-body text-on-surface-variant mt-2 max-w-2xl leading-relaxed">
              Explore our permanent catalog of Bengali cinema serigraphs, colonial lithographs, and literary typography on 300 GSM cotton rag.
            </p>
          </div>

          <div className="text-left md:text-right">
            <span className="font-label text-xs uppercase tracking-wider text-on-surface-variant block">
              Permanent Vault
            </span>
            <span className="font-headline text-xl sm:text-2xl font-semibold text-primary">
              {request.count} Artworks
            </span>
          </div>
        </div>

        {/* Sticky Filter & Search Control Bar */}
        <div className="sticky top-16 sm:top-20 z-30 py-3 sm:py-4 bg-surface/95 backdrop-blur-md border-b border-surface-container my-4 sm:my-6">
          <div className="flex flex-col lg:flex-row items-center justify-between gap-3 sm:gap-4">
            
            {/* Search Input Box */}
            <div className="relative w-full lg:w-96">
              <Search className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => { setSearchQuery(e.target.value); setPage(1); }}
                placeholder="Search Ray, Charulata, Tramway..."
                aria-label="Search poster titles"
                className="w-full bg-surface-container-low text-on-surface text-xs font-label pl-10 pr-9 py-2.5 rounded-xl border border-surface-container outline-none focus:border-primary focus:bg-surface placeholder:text-outline transition-all"
              />
              {searchQuery && (
                <button
                  type="button"
                  onClick={() => { setSearchQuery(''); setPage(1); }}
                  aria-label="Clear search"
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-on-surface-variant hover:text-on-surface"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
            </div>

            {/* Category Filter Chips */}
            <div className="w-full lg:w-auto flex items-center gap-1.5 sm:gap-2 overflow-x-auto pb-1 lg:pb-0 scrollbar-none">
              {categoryOptions.map((cat) => (
                <button
                  key={cat.label}
                  onClick={() => { setSelectedCategory(cat.value); setPage(1); }}
                  className={`px-3 py-1.5 rounded-full text-xs font-label whitespace-nowrap transition-all ${
                    selectedCategory === cat.value
                      ? 'bg-primary text-on-primary font-semibold shadow-xs'
                      : 'bg-surface-container text-on-surface hover:bg-surface-container-high'
                  }`}
                >
                  {cat.label}
                </button>
              ))}
            </div>

            {/* Sort & Filter Controls */}
            <div className="w-full lg:w-auto flex items-center justify-between lg:justify-end gap-2 sm:gap-3">
              {/* Collection Dropdown */}
              <div className="relative flex-1 sm:flex-initial">
                <select
                  value={selectedCollection}
                  onChange={(e) => { setSelectedCollection(e.target.value); setPage(1); }}
                  aria-label="Filter by collection"
                  className="w-full sm:w-auto appearance-none bg-surface-container-low text-on-surface text-xs font-label pl-3 pr-8 py-2.5 rounded-xl border border-surface-container outline-none focus:border-primary cursor-pointer truncate"
                >
                  <option value="All">All Collections</option>
                  {collectionsList.map((c) => (
                    <option key={c.id || c.name} value={c.name}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <ChevronDown className="w-3.5 h-3.5 absolute right-2.5 top-1/2 -translate-y-1/2 text-on-surface-variant pointer-events-none" />
              </div>

              {/* Sort Dropdown */}
              <div className="relative flex-1 sm:flex-initial">
                <select
                  value={selectedSort}
                  onChange={(e) => { setSelectedSort(e.target.value); setPage(1); }}
                  aria-label="Sort products"
                  className="w-full sm:w-auto appearance-none bg-surface-container-low text-on-surface text-xs font-label pl-3 pr-8 py-2.5 rounded-xl border border-surface-container outline-none focus:border-primary cursor-pointer truncate"
                >
                  <option value="featured">Curatorial Choice</option>
                  <option value="price-low">Price: Low to High</option>
                  <option value="price-high">Price: High to Low</option>
                </select>
                <ArrowUpDown className="w-3.5 h-3.5 absolute right-2.5 top-1/2 -translate-y-1/2 text-on-surface-variant pointer-events-none" />
              </div>
            </div>

          </div>
        </div>

        {/* Loading State */}
        {loading ? (
          <div className="py-20 text-center space-y-3">
            <div className="w-10 h-10 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto" />
            <p className="font-headline text-lg text-on-surface">Consulting Atelier Vault...</p>
          </div>
        ) : error ? (
          /* Error State */
          <div className="py-16 sm:py-20 text-center space-y-4 bg-surface-container-low rounded-2xl border border-error/20 p-6 sm:p-8">
            <div className="w-10 h-10 rounded-full bg-error/10 text-error flex items-center justify-center mx-auto">
              <AlertCircle className="w-5 h-5" />
            </div>
            <h3 className="font-headline text-xl sm:text-2xl text-on-surface">Unable to Retrieve Artworks</h3>
            <p className="text-xs font-body text-on-surface-variant max-w-md mx-auto">
              {error}
            </p>
            <button
              onClick={() => setReloadVersion((version) => version + 1)}
              className="px-6 py-2.5 rounded-xl bg-primary text-on-primary font-label text-xs font-semibold hover:bg-primary-hover transition-colors"
            >
              Retry Connection
            </button>
          </div>
        ) : filteredProducts.length > 0 ? (
          /* Artwork Grid */
          <div>
            <div className="grid grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-4">
              {filteredProducts.map((product) => (
                <ProductCard key={product.id} product={product} />
              ))}
            </div>
          </div>
        ) : (
          /* Empty State */
          <div className="py-16 sm:py-20 text-center space-y-4 bg-surface-container-low rounded-2xl border border-surface-container p-6 sm:p-8">
            <h3 className="font-headline text-xl sm:text-2xl text-on-surface">No Artworks Found</h3>
            <p className="text-xs font-body text-on-surface-variant max-w-md mx-auto">
              {products.length === 0
                ? 'The atelier vault currently contains no active poster listings. Check back soon as new curatorial plates are added.'
                : `We couldn't find any artwork matching your query "${searchQuery}". Try exploring other categories or clearing active filters.`}
            </p>
            {products.length > 0 && (
              <button
                onClick={resetFilters}
                className="px-6 py-2.5 rounded-xl bg-primary text-on-primary font-label text-xs font-semibold hover:bg-primary-hover transition-colors"
              >
                Reset All Filters
              </button>
            )}
            {!loading && !error && paginationControls}
          </div>
        )}

      </div>
    </div>
  );
}
