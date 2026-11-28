import { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { ArrowLeft, BookOpen } from 'lucide-react';
import ProductCard from '../components/ProductCard';
import { productsApi } from '../services/api';

export default function CollectionDetail() {
  const { id } = useParams();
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
        if (active) setRequestState({
          id,
          collection: null,
          error: 'Unable to load this collection.',
        });
      });
    return () => {
      active = false;
    };
  }, [id]);

  const loading = requestState.id !== id;
  const collection = requestState.collection;
  const error = requestState.error;

  if (loading) {
    return (
      <div className="min-h-screen py-20 bg-surface flex items-center justify-center">
        <div className="text-center space-y-3">
          <div className="w-10 h-10 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="font-headline text-lg text-on-surface">Curating Exhibition Folio...</p>
        </div>
      </div>
    );
  }

  if (error || !collection) {
    return (
      <div className="min-h-screen py-20 bg-surface flex items-center justify-center">
        <div className="text-center space-y-3">
          <p className="font-headline text-lg text-on-surface" role="alert">
            {error || 'Collection not found.'}
          </p>
          <Link to="/collections" className="text-sm text-primary hover:underline">Browse collections</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen pb-16 sm:pb-20 bg-surface w-full max-w-full overflow-x-hidden">
      <div className="max-w-7xl mx-auto px-4 sm:px-8 lg:px-12 w-full">
        
        {/* Breadcrumb */}
        <Link
          to="/collections"
          className="inline-flex items-center gap-2 text-xs font-label uppercase tracking-widest text-on-surface-variant hover:text-primary transition-colors my-4 sm:my-6"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>All Archival Archives</span>
        </Link>

        {/* Hero Exhibition Banner */}
        <div className="relative rounded-3xl overflow-hidden shadow-atelier mb-8 sm:mb-12 border border-surface-container">
          <div className="relative aspect-[21/9] min-h-[240px] sm:min-h-[300px] w-full bg-surface-container">
            <img
              src={collection.heroImage}
              alt={collection.name}
              className="w-full h-full object-cover"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/40 to-black/20" />
            
            <div className="absolute bottom-6 sm:bottom-8 left-5 sm:left-10 right-5 sm:right-10 text-white space-y-1.5 sm:space-y-2 max-w-3xl">
              <span className="font-bengali text-sm sm:text-lg text-primary-fixed block">
                {collection.bengaliName}
              </span>
              <h1 className="font-headline text-2xl sm:text-4xl lg:text-5xl font-medium leading-tight">
                {collection.name}
              </h1>
              <p className="text-xs sm:text-sm font-label text-white/90 tracking-wide">
                {collection.tagline}
              </p>
            </div>
          </div>
        </div>

        {/* Curatorial Essay */}
        <div className="p-6 sm:p-8 rounded-3xl bg-surface-container-low border border-surface-container mb-8 sm:mb-12 max-w-4xl">
          <div className="flex items-center gap-2 text-xs font-label uppercase tracking-widest text-primary font-bold mb-2">
            <BookOpen className="w-4 h-4" />
            <span>Curatorial Essay & Provenance</span>
          </div>
          <p className="font-body text-xs sm:text-sm text-on-surface leading-relaxed">
            {collection.description}
          </p>
        </div>

        {/* Artworks In This Collection */}
        <div className="space-y-6">
          <div className="flex items-center justify-between pb-4 border-b border-surface-container">
            <h2 className="font-headline text-xl sm:text-3xl text-on-surface font-normal">
              Archival Plates in Exhibition ({collection.items?.length || 0})
            </h2>
            <span className="text-xs font-label uppercase tracking-wider text-primary font-bold">
              300 GSM Cotton Rag
            </span>
          </div>

          {collection.items && collection.items.length > 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
              {collection.items.map((product) => (
                <ProductCard key={product.id} product={product} />
              ))}
            </div>
          ) : (
            <div className="py-12 text-center space-y-2 bg-surface-container-low rounded-2xl border border-surface-container p-6">
              <h3 className="font-headline text-lg text-on-surface">No Plates Currently in This Exhibition</h3>
              <p className="text-xs font-body text-on-surface-variant max-w-md mx-auto">
                Posters for this curatorial theme are being catalogued. Browse our full gallery for available artwork.
              </p>
              <div className="pt-2">
                <Link
                  to="/shop"
                  className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-primary text-on-primary font-label text-xs font-semibold hover:bg-primary-hover transition-colors"
                >
                  Browse Full Catalog
                </Link>
              </div>
            </div>
          )}
        </div>

      </div>
    </div>
  );
}
