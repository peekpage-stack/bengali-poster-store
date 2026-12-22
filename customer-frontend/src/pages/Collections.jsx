import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Sparkles, ArrowRight, Palette } from 'lucide-react';
import RevealOnScroll from '../components/RevealOnScroll';
import SeoHead from '../components/SeoHead';
import { productsApi } from '../services/api';

export default function Collections() {
  const [collections, setCollections] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    productsApi.getCollections()
      .then((items) => {
        if (active) setCollections(items);
      })
      .catch(() => {
        if (active) setError('Unable to load collections. Please try again later.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: 'Collections', item: `${origin}/collections` },
    ],
  };

  return (
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-surface pb-16 sm:pb-24">
      <SeoHead
        title="Bengali Poster Collections & Categories | PeekPage"
        description="Explore curated Bengali poster categories and collections at PeekPage with transparent INR pricing and flat ₹69 India-wide shipping."
        canonicalPath="/collections"
        schemas={[breadcrumbSchema]}
      />

      <section className="relative border-b border-surface-container bg-gradient-to-b from-surface-container-low/80 to-surface py-8 sm:py-12">
        <div className="pointer-events-none absolute inset-0 paper-grain opacity-65" aria-hidden="true" />
        <div className="relative mx-auto w-full max-w-7xl px-4 sm:px-8 lg:px-12">
          <div className="max-w-3xl space-y-2.5 animate-hero-rise">
            <div className="atelier-badge bg-primary/10 px-3 py-1 text-primary">
              <Sparkles className="h-3 w-3" />
              <span>Exhibition Archives</span>
            </div>
            <h1 className="font-headline text-3xl font-normal text-on-surface sm:text-5xl">
              Curated Bengali Art Collections
            </h1>
            <p className="font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
              Browse active Bengali poster listings grouped into thematic exhibitions — from cinema nostalgia and literary classics to bold modern typography.
            </p>
          </div>
        </div>
      </section>

      <div className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-8 sm:py-12 lg:px-12">
        {loading ? (
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 sm:gap-8" role="status" aria-label="Loading collections">
            {[0, 1, 2, 3].map((idx) => (
              <div key={idx} className="overflow-hidden rounded-3xl border border-surface-container bg-surface-container-lowest">
                <div className="atelier-skeleton aspect-[16/9] w-full" />
                <div className="space-y-3 p-6 sm:p-8">
                  <div className="atelier-skeleton h-4 w-4/5 rounded" />
                  <div className="atelier-skeleton h-3 w-2/3 rounded" />
                </div>
              </div>
            ))}
          </div>
        ) : error ? (
          <p className="rounded-2xl border border-error/20 bg-error/5 py-12 text-center text-sm text-error" role="alert">
            {error}
          </p>
        ) : collections.length === 0 ? (
          <p className="rounded-2xl border border-surface-container bg-surface-container-low py-12 text-center text-sm text-on-surface-variant">
            No active poster categories are available yet.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-6 md:grid-cols-2 sm:gap-8">
            {collections.map((col, idx) => (
              <RevealOnScroll key={col.id} delay={Math.min(idx * 70, 280)}>
                <Link
                  to={`/collections/${col.id}`}
                  className="atelier-card group flex h-full flex-col overflow-hidden rounded-3xl hover:-translate-y-1.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <div className="relative aspect-[16/9] w-full overflow-hidden bg-surface-container">
                    {col.heroImage ? (
                      <img
                        src={col.heroImage}
                        alt={col.name}
                        loading="lazy"
                        className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.07]"
                      />
                    ) : (
                      <div className="flex h-full w-full items-center justify-center bg-gradient-to-br from-primary-fixed via-surface-container-low to-surface-container">
                        <Palette className="h-12 w-12 text-primary/45" />
                      </div>
                    )}
                    <div className="absolute inset-0 bg-gradient-to-t from-ink/85 via-ink/30 to-transparent" />
                    <span className="absolute right-4 top-4 rounded-full bg-surface-container-lowest/90 px-3 py-1 font-label text-[10px] font-bold text-on-surface shadow-sm backdrop-blur-sm">
                      {col.count} {col.count === 1 ? 'Plate' : 'Plates'}
                    </span>
                    <div className="absolute bottom-4 left-5 right-5 space-y-1 text-white transition-transform duration-300 group-hover:-translate-y-0.5 sm:bottom-6 sm:left-6 sm:right-6">
                      {col.bengaliName && (
                        <span className="block font-bengali text-xs text-primary-fixed sm:text-sm">
                          {col.bengaliName}
                        </span>
                      )}
                      <h2 className="font-headline text-2xl font-medium leading-tight sm:text-3xl">
                        {col.name}
                      </h2>
                      {col.tagline && (
                        <p className="font-label text-[11px] uppercase tracking-wider text-white/80 sm:text-xs">
                          {col.tagline}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-1 flex-col justify-between space-y-4 p-5 sm:p-7">
                    <p className="font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
                      {col.description}
                    </p>
                    <div className="flex items-center justify-between border-t border-surface-container pt-4 font-label text-xs">
                      <span className="font-medium text-on-surface-variant">
                        {col.count} Active Poster{col.count === 1 ? '' : 's'}
                      </span>
                      <span className="inline-flex items-center gap-1 font-bold text-primary transition-transform duration-300 group-hover:translate-x-1.5">
                        <span>Explore Exhibition</span>
                        <ArrowRight className="h-4 w-4" />
                      </span>
                    </div>
                  </div>
                </Link>
              </RevealOnScroll>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
