import { Link } from 'react-router-dom';
import { ArrowRight, Compass } from 'lucide-react';

export default function NotFound() {
  return (
    <section className="flex min-h-[68vh] items-center justify-center bg-surface px-4 py-16 sm:px-8 sm:py-24">
      <div className="w-full max-w-lg space-y-6 rounded-3xl border border-surface-container bg-surface-container-low p-8 text-center shadow-atelier sm:p-12 animate-in zoom-in-95">
        <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl border border-primary/20 bg-primary/10 text-primary animate-float-slow">
          <Compass className="h-8 w-8" />
        </div>
        <div className="space-y-2">
          <p className="font-label text-xs font-bold uppercase tracking-[0.2em] text-primary">
            Page 404
          </p>
          <h1 className="font-headline text-3xl font-normal text-on-surface sm:text-4xl">
            This gallery room doesn’t exist
          </h1>
          <p className="font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
            The link may be outdated or mistyped. Let’s take you back to explore PeekPage’s Bengali posters.
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-3">
          <Link
            to="/shop"
            className="btn-atelier-cta inline-flex items-center gap-2 rounded-xl px-6 py-3 font-label text-xs font-semibold tracking-wider sm:text-sm"
          >
            <span>Explore Posters</span>
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            to="/"
            className="btn-atelier-secondary inline-flex items-center rounded-xl px-6 py-3 font-label text-xs font-semibold sm:text-sm"
          >
            Return Home
          </Link>
        </div>
      </div>
    </section>
  );
}
