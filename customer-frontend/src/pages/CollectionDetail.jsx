import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { ArrowLeft, BookOpen, Palette } from 'lucide-react';
import ProductCard from '../components/ProductCard';
import QuickViewModal from '../components/QuickViewModal';
import SeoHead from '../components/SeoHead';
import { useCart } from '../context/CartContext';
import { productsApi } from '../services/api';

export default function CollectionDetail() {
  const { id } = useParams();
  const { priceRevision } = useCart();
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
    return () => {
      active = false;
    };
  }, [id, priceRevision]);

  const loading = requestState.id !== id;
  const collection = requestState.collection;
  const error = requestState.error;

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center bg-surface py-20">
        <div className="space-y-3 text-center">
          <div className="mx-auto h-10 w-10 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          <p className="font-headline text-lg text-on-surface">Opening Exhibition Room…</p>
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
    : `Explore ${colTitle} Bengali posters at PeekPage. Flat ₹69 shipping across India.`;
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: 'Collections', item: `${origin}/collections` },
      { '@type': 'ListItem', position: 3, name: colTitle, item: `${origin}/collections/${id}` },
    ],
  };

  return (
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-surface pb-16 sm:pb-24">
      <SeoHead
        title={`${colTitle} Posters | PeekPage`}
        description={colDesc}
        canonicalPath={`/collections/${id}`}
        image={collection.heroImage}
        schemas={[breadcrumbSchema]}
      />
      <div className="mx-auto w-full max-w-7xl px-4 sm:px-8 lg:px-12">
        {/* Back Breadcrumb */}
        <Link
          to="/collections"
          className="my-5 inline-flex items-center gap-2 font-label text-xs uppercase tracking-widest text-on-surface-variant transition-colors hover:text-primary sm:my-6"
        >
          <ArrowLeft className="h-4 w-4" />
          <span>All Collections</span>
        </Link>

        {/* Hero Exhibition Banner */}
        <div className="relative mb-8 overflow-hidden rounded-3xl border border-surface-container shadow-atelier animate-hero-rise sm:mb-12">
          <div className="relative aspect-[21/9] min-h-[240px] w-full bg-surface-container sm:min-h-[300px]">
            {collection.heroImage ? (
              <img
                src={collection.heroImage}
                alt={collection.name}
                className="h-full w-full object-cover"
              />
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

        {/* Curatorial Essay */}
        <div className="mb-8 max-w-4xl rounded-3xl border border-surface-container bg-surface-container-low p-6 sm:mb-12 sm:p-8">
          <div className="mb-2 flex items-center gap-2 font-label text-xs font-bold uppercase tracking-widest text-primary">
            <BookOpen className="h-4 w-4" />
            <span>About This Collection</span>
          </div>
          <p className="font-body text-xs leading-relaxed text-on-surface sm:text-sm">
            {collection.description}
          </p>
        </div>

        {/* Artworks In This Collection */}
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-surface-container pb-4">
            <h2 className="font-headline text-2xl font-normal text-on-surface sm:text-3xl">
              Posters in This Exhibition ({collection.items?.length || 0})
            </h2>
            <span className="atelier-badge bg-primary/10 px-3 py-1 text-primary">
              A5 · A4 · A3
            </span>
          </div>

          {collection.items && collection.items.length > 0 ? (
            <div className="grid grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-4">
              {collection.items.map((product, idx) => (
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
            <div className="space-y-3 rounded-3xl border border-surface-container bg-surface-container-low p-10 text-center">
              <h3 className="font-headline text-xl text-on-surface">
                No Posters Currently in This Collection
              </h3>
              <p className="mx-auto max-w-md font-body text-xs text-on-surface-variant sm:text-sm">
                Explore our full catalog for currently available Bengali posters.
              </p>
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
        onClose={() => setQuickViewProduct(null)}
      />
    </div>
  );
}
