import { useEffect, useState } from 'react';
import {
  ZoomIn,
  Sparkles,
  Layers,
  BookOpen,
  Armchair,
  Grid,
  X,
} from 'lucide-react';
import { PRODUCT_SIZES } from '../services/api';
import { formatINRPrice } from '../utils/posterPricing';

const ROOM_PREVIEWS = [
  {
    id: 'gallery',
    name: 'Gallery Wall',
    icon: Grid,
    wallClass: 'wall-gallery',
    description: 'Clean sunlit gallery wall',
  },
  {
    id: 'living',
    name: 'Living Room',
    icon: Armchair,
    wallClass: 'wall-living',
    description: 'Warm living room above a sofa',
  },
  {
    id: 'study',
    name: 'Study',
    icon: BookOpen,
    wallClass: 'wall-study',
    description: 'Quiet study above a wooden desk',
  },
];

export default function FrameVisualizer({
  product,
  selectedSize,
  setSelectedSize,
  availableSizes = PRODUCT_SIZES,
  isFramed = false,
}) {
  const [activeRoom, setActiveRoom] = useState(ROOM_PREVIEWS[0]);
  const [zoomModalOpen, setZoomModalOpen] = useState(false);
  const [zoomOrigin, setZoomOrigin] = useState('50% 50%');
  const [isMagnified, setIsMagnified] = useState(false);
  const [failedImageSrc, setFailedImageSrc] = useState(null);
  const displayImage = isFramed ? (product?.framedImage || '') : (product?.image || '');
  const imageFailed = Boolean(displayImage && failedImageSrc === displayImage);

  useEffect(() => {
    if (!zoomModalOpen) return undefined;
    const handleKey = (e) => {
      if (e.key === 'Escape') setZoomModalOpen(false);
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', handleKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', handleKey);
    };
  }, [zoomModalOpen]);

  const handleZoomMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * 100;
    const y = ((e.clientY - rect.top) / rect.height) * 100;
    setZoomOrigin(`${Math.max(0, Math.min(100, x))}% ${Math.max(0, Math.min(100, y))}%`);
  };

  const renderPosterImage = (className, alt, isPrimary = true, style = undefined) => (
    displayImage && !imageFailed ? (
      <img
        src={displayImage}
        alt={product.imageAlt || `${alt}${isFramed ? ' (Framed)' : ''} – Bengali poster print by PeekPage`}
        width={600}
        height={800}
        loading={isPrimary ? 'eager' : 'lazy'}
        fetchPriority={isPrimary ? 'high' : undefined}
        decoding="async"
        className={className}
        style={style}
        onError={() => setFailedImageSrc(displayImage)}
      />
    ) : (
      <div className={`${className} flex items-center justify-center bg-surface-container px-4 text-center text-xs text-on-surface-variant`}>
        {isFramed ? 'Framed product preview is currently unavailable.' : 'Artwork unavailable'}
      </div>
    )
  );

  // Realistic relative scale simulation (unframed poster proportions)
  const getSizeScaleStyle = () => {
    switch (selectedSize.id) {
      case 'A5':
        return 'max-w-[165px] xs:max-w-[195px] sm:max-w-[235px]';
      case 'A4':
        return 'max-w-[215px] xs:max-w-[250px] sm:max-w-[315px]';
      case 'A3':
        return 'max-w-[260px] xs:max-w-[305px] sm:max-w-[395px]';
      default:
        return 'max-w-[215px] xs:max-w-[250px] sm:max-w-[315px]';
    }
  };

  return (
    <div className="flex w-full max-w-full flex-col gap-4 sm:gap-5">
      {/* Visualizer Display Stage */}
      <div
        className={`relative flex aspect-[4/5] w-full flex-col items-center justify-center overflow-hidden rounded-3xl border border-surface-container p-6 pt-14 pb-16 shadow-atelier transition-all duration-700 sm:aspect-square sm:p-10 sm:pt-16 sm:pb-20 lg:aspect-[4/4.3] ${activeRoom.wallClass}`}
      >
        {/* Subtle wall paper grain overlay */}
        <div className="pointer-events-none absolute inset-0 paper-grain opacity-70" aria-hidden="true" />

        {/* Ambient overhead gallery spotlight */}
        <div
          className="pointer-events-none absolute -top-6 left-1/2 h-40 w-3/4 -translate-x-1/2 rounded-full bg-white/45 blur-3xl transition-opacity duration-700"
          aria-hidden="true"
        />

        {/* Room Environment Silhouette Hints */}
        <div
          className={`pointer-events-none absolute inset-x-6 bottom-0 h-11 rounded-t-3xl border-t border-white/40 bg-secondary-container/85 shadow-[0_-8px_24px_-12px_rgba(58,48,42,0.2)] backdrop-blur-sm transition-all duration-500 sm:inset-x-14 sm:h-14 ${
            activeRoom.id === 'living' ? 'translate-y-0 opacity-100' : 'translate-y-6 opacity-0'
          }`}
          aria-hidden="true"
        >
          <div className="flex h-full items-center justify-center">
            <span className="font-label text-[10px] font-medium uppercase tracking-[0.2em] text-on-surface-variant">
              Sofa Scale Reference
            </span>
          </div>
        </div>

        <div
          className={`pointer-events-none absolute inset-x-0 bottom-0 h-9 border-t-2 border-primary-dark/60 bg-on-surface/85 shadow-[0_-8px_24px_-12px_rgba(17,17,17,0.4)] backdrop-blur-sm transition-all duration-500 sm:h-11 ${
            activeRoom.id === 'study' ? 'translate-y-0 opacity-100' : 'translate-y-6 opacity-0'
          }`}
          aria-hidden="true"
        >
          <div className="flex h-full items-center justify-center">
            <span className="font-label text-[10px] font-medium uppercase tracking-[0.2em] text-surface/80">
              Study Desk Reference
            </span>
          </div>
        </div>

        {/* Unframed Poster Print Presentation */}
        <div
          className={`relative z-10 w-full transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] ${getSizeScaleStyle()}`}
        >
          {/* Soft realistic wall shadow beneath poster sheet */}
          <div
            className="pointer-events-none absolute -inset-x-2 -bottom-3 top-3 rounded-lg bg-ink/20 blur-xl transition-all duration-500"
            aria-hidden="true"
          />

          <div
            key={selectedSize.id}
            className={`relative overflow-hidden rounded-[3px] shadow-gallery animate-price-pop ${
              isFramed ? 'bg-surface-container' : 'bg-surface-container-lowest p-[4px] sm:p-[6px] ring-1 ring-black/10'
            }`}
          >
            <div className="group relative aspect-[3/4] w-full overflow-hidden bg-surface-container">
              {renderPosterImage(
                'h-full w-full object-contain transition-transform duration-700 ease-out group-hover:scale-[1.03]',
                product.title,
              )}

              {/* Subtle paper sheen */}
              <div
                className="pointer-events-none absolute inset-0 bg-gradient-to-tr from-transparent via-white/5 to-white/15"
                aria-hidden="true"
              />

              {/* Size pill moved to top-left so it never collides with top-right room controls */}
              <span className="absolute left-2 top-2 rounded-full bg-primary/92 px-2 py-0.5 font-label text-[9px] font-bold uppercase tracking-wider text-white shadow-sm backdrop-blur-xs">
                {selectedSize.id} · {isFramed ? 'With Frame' : 'Unframed'}
              </span>

              {/* Zoom Trigger */}
              <button
                type="button"
                onClick={() => setZoomModalOpen(true)}
                aria-label="Inspect poster close-up"
                className="absolute bottom-2 right-2 inline-flex items-center gap-1 rounded-full bg-ink/75 px-2.5 py-1 font-label text-[10px] font-medium text-white backdrop-blur-sm transition-all hover:bg-ink hover:scale-105 focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
              >
                <ZoomIn className="h-3 w-3 text-primary-fixed" />
                <span className="hidden xs:inline">Inspect</span>
              </button>
            </div>
          </div>
        </div>

        {/* Room Environment Selector (Top Center-Right, clear of poster badge) */}
        <div
          className="absolute right-3 top-3 z-20 flex items-center gap-1 rounded-2xl border border-surface-container bg-surface-container-lowest/92 p-1 shadow-sm backdrop-blur-md sm:right-4 sm:top-4"
          role="group"
          aria-label="Preview room setting"
        >
          {ROOM_PREVIEWS.map((room) => {
            const Icon = room.icon;
            const isActive = activeRoom.id === room.id;
            return (
              <button
                key={room.id}
                type="button"
                onClick={() => setActiveRoom(room)}
                aria-pressed={isActive}
                aria-label={room.name}
                title={room.description}
                className={`flex items-center gap-1.5 rounded-xl px-2 py-1.5 font-label text-[11px] font-medium transition-all focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:px-2.5 ${
                  isActive
                    ? 'bg-primary text-on-primary shadow-xs'
                    : 'text-on-surface-variant hover:bg-surface-container hover:text-on-surface'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span className="hidden md:inline">{room.name}</span>
              </button>
            );
          })}
        </div>

        {/* Dimension Scale Pill (Top Left on canvas, clear of poster) */}
        <div className="absolute left-3 top-3 z-20 inline-flex items-center gap-1.5 rounded-2xl border border-surface-container bg-surface-container-lowest/92 px-2.5 py-1.5 font-label text-[10px] font-medium text-on-surface shadow-sm backdrop-blur-md sm:left-4 sm:top-4 sm:px-3 sm:text-xs">
          <Layers className="h-3.5 w-3.5 shrink-0 text-primary" />
          <span className="max-w-[115px] truncate sm:max-w-none">
            {selectedSize.dimensions || selectedSize.name}
          </span>
        </div>
      </div>

      {/* Size Switcher Strip */}
      <div className="rounded-2xl border border-surface-container bg-surface-container-low/90 p-3.5 sm:p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <span className="font-label text-[11px] font-bold uppercase tracking-widest text-on-surface sm:text-xs">
            Preview Poster Size
          </span>
          <span className="font-label text-[11px] text-on-surface-variant">
            {activeRoom.name} · {isFramed ? 'With Frame' : 'Unframed print'}
          </span>
        </div>
        <div className="grid grid-cols-3 gap-2 sm:gap-3" role="radiogroup" aria-label="Preview poster size">
          {availableSizes.map((size) => {
            const isSelected = selectedSize.id === size.id;
            return (
              <button
                key={size.id}
                type="button"
                role="radio"
                aria-checked={isSelected}
                onClick={() => setSelectedSize(size)}
                className={`relative rounded-xl border p-3 text-center transition-all duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:p-3.5 ${
                  isSelected
                    ? 'border-primary bg-surface-container-lowest shadow-subtle ring-1 ring-primary -translate-y-0.5'
                    : 'border-surface-container bg-surface hover:border-primary/40 hover:bg-surface-container'
                }`}
              >
                <div className="flex flex-wrap items-center justify-center gap-1">
                  <span className="font-headline text-sm font-bold text-on-surface sm:text-base">
                    {size.name}
                  </span>
                  {size.isPopular && (
                    <span className="rounded-full bg-primary/12 px-1.5 py-0.5 font-label text-[8px] font-bold uppercase tracking-wide text-primary sm:text-[9px]">
                      Popular
                    </span>
                  )}
                </div>
                {size.dimensions && (
                  <span className="mt-0.5 block font-label text-[9px] text-on-surface-variant sm:text-[10px]">
                    {size.dimensions}
                  </span>
                )}
                {size.basePrice > 0 && (
                  <span className="mt-1 block font-label text-[11px] font-bold text-primary sm:text-xs">
                    {formatINRPrice(size.basePrice)}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Interactive Close-Up Zoom Modal */}
      {zoomModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6"
          role="dialog"
          aria-modal="true"
          aria-labelledby="poster-zoom-title"
        >
          <div
            className="fixed inset-0 bg-ink/70 backdrop-blur-md animate-backdrop-in"
            onClick={() => setZoomModalOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 w-full max-w-xl space-y-4 rounded-3xl border border-surface-container bg-surface p-4 shadow-2xl sm:p-6 animate-in zoom-in-95">
            <div className="flex items-center justify-between border-b border-surface-container pb-3">
              <div className="flex items-center gap-2 min-w-0">
                <Sparkles className="h-4 w-4 shrink-0 text-primary sm:h-5 sm:w-5" />
                <h3
                  id="poster-zoom-title"
                  className="truncate font-headline text-lg font-medium text-on-surface sm:text-xl"
                >
                  {product.title} — Close-Up
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setZoomModalOpen(false)}
                aria-label="Close zoom preview"
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div
              className="relative aspect-[3/4] max-h-[65vh] w-full mx-auto overflow-hidden rounded-2xl border border-surface-container bg-surface-container shadow-inner cursor-zoom-in"
              onMouseMove={handleZoomMove}
              onMouseEnter={() => setIsMagnified(true)}
              onMouseLeave={() => {
                setIsMagnified(false);
                setZoomOrigin('50% 50%');
              }}
              onClick={() => setIsMagnified((v) => !v)}
            >
              {renderPosterImage(
                'h-full w-full object-contain transition-transform duration-300 ease-out',
                `${product.title} close-up`,
                false,
                {
                  transformOrigin: zoomOrigin,
                  transform: isMagnified ? 'scale(2)' : 'scale(1)',
                },
              )}
              <span className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full bg-ink/80 px-3 py-1 font-label text-[10px] font-medium text-white backdrop-blur-sm">
                {isMagnified ? 'Move cursor or click to reset' : 'Hover or click to magnify artwork'}
              </span>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-label text-on-surface-variant">
              <span>Size preview: <strong className="text-on-surface">{selectedSize.name}</strong> ({selectedSize.dimensions})</span>
              <span className="text-[11px]">{isFramed ? 'Admin-uploaded framed photo' : 'Unframed poster print'} · Colours may vary slightly across screens</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
