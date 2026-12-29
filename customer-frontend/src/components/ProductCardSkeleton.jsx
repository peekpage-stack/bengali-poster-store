/**
 * Editorial shimmer skeletons mirroring ProductCard geometry
 * to avoid layout shift during catalog fetches.
 */
export function ProductCardSkeleton() {
  return (
    <div
      className="flex min-w-0 flex-col overflow-hidden rounded-2xl border border-surface-container bg-surface-container-lowest shadow-subtle"
      aria-hidden="true"
    >
      <div className="bg-surface-container-low p-2.5 sm:p-4">
        <div className="atelier-skeleton aspect-[3/4] w-full rounded-xl" />
      </div>
      <div className="flex flex-1 flex-col justify-between p-3 sm:p-5 space-y-3">
        <div className="space-y-2">
          <div className="atelier-skeleton h-4 w-4/5 rounded-md" />
          <div className="atelier-skeleton h-3 w-3/5 rounded-md" />
        </div>
        <div className="flex items-center justify-between border-t border-surface-container pt-3">
          <div className="space-y-1.5">
            <div className="atelier-skeleton h-5 w-16 rounded-md" />
            <div className="atelier-skeleton h-2.5 w-24 rounded-md" />
          </div>
          <div className="flex items-center gap-2">
            <div className="atelier-skeleton h-9 w-9 rounded-lg" />
            <div className="atelier-skeleton h-9 w-16 rounded-lg hidden sm:block" />
          </div>
        </div>
      </div>
    </div>
  );
}

export function ProductGridSkeleton({ count = 8, className = 'grid grid-cols-2 gap-3 sm:gap-5 lg:grid-cols-4 2xl:grid-cols-5 3xl:grid-cols-6' }) {
  return (
    <div className={className} role="status" aria-label="Loading posters">
      {Array.from({ length: count }).map((_, idx) => (
        <ProductCardSkeleton key={idx} />
      ))}
    </div>
  );
}
