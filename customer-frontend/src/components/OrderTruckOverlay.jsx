import { CheckCircle2, Package, Sparkles, Truck } from 'lucide-react';

/**
 * Animated Delivery Truck overlay shown strictly during live order placement.
 * - stage='processing': truck drives left-to-right while backend creates order.
 * - stage='confirmed': truck reaches destination ONLY after backend confirms order ID.
 */
export default function OrderTruckOverlay({ stage = 'processing', orderId = null }) {
  const isConfirmed = stage === 'confirmed';

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center bg-ink/60 p-4 backdrop-blur-sm animate-backdrop-in"
      role="status"
      aria-live="assertive"
      aria-label={isConfirmed ? 'Order placed successfully' : 'Getting your order ready'}
    >
      <div className="w-full max-w-md rounded-3xl border border-primary/25 bg-surface p-7 sm:p-9 text-center shadow-2xl space-y-5">
        {/* Truck Road Track */}
        <div className="relative h-24 overflow-hidden rounded-2xl border border-surface-container bg-gradient-to-b from-amber-50 via-surface-container-low to-surface-container px-4">
          {/* Subtle clouds / sparks */}
          <div className="absolute left-6 top-3 h-2 w-10 rounded-full bg-white/80" aria-hidden="true" />
          <div className="absolute right-10 top-5 h-2 w-12 rounded-full bg-white/70" aria-hidden="true" />

          {/* Road line */}
          <div className="absolute inset-x-4 bottom-4 h-1 rounded-full bg-ink/15 overflow-hidden">
            <div
              className={`h-full rounded-full bg-gradient-to-r from-primary to-amber-500 transition-all duration-700 ${
                isConfirmed ? 'w-full' : 'w-2/3 animate-pulse'
              }`}
            />
          </div>

          {/* Destination pin */}
          <div
            className={`absolute right-4 bottom-6 flex h-9 w-9 items-center justify-center rounded-full border-2 shadow-sm transition-all duration-300 ${
              isConfirmed
                ? 'border-emerald-500 bg-emerald-500 text-white scale-110'
                : 'border-primary/40 bg-surface text-primary'
            }`}
          >
            {isConfirmed ? <CheckCircle2 className="h-5 w-5" /> : <Package className="h-4 w-4" />}
          </div>

          {/* Animated Delivery Truck */}
          <div
            className={`absolute bottom-5 flex items-center gap-1 rounded-xl bg-primary px-3 py-2 text-on-primary shadow-lg ${
              isConfirmed ? 'right-14 transition-all duration-500' : 'left-2 animate-truck-drive'
            }`}
          >
            <Truck className="h-6 w-6" />
          </div>
        </div>

        {/* Status Text */}
        {isConfirmed ? (
          <div className="space-y-2 animate-price-pop">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 font-label text-[11px] font-bold uppercase tracking-wider text-emerald-800">
              <Sparkles className="h-3.5 w-3.5" /> Confirmed by Server
            </div>
            <h2 className="font-headline text-2xl sm:text-3xl text-on-surface">
              Your order has been placed successfully!
            </h2>
            <p className="font-label text-xs text-on-surface-variant">
              {orderId ? `Order #${orderId} recorded. ` : ''}Opening your confirmation docket…
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            <h2 className="font-headline text-2xl sm:text-3xl text-on-surface">
              Getting your order ready...
            </h2>
            <p className="font-label text-xs text-on-surface-variant">
              Verifying stock, applying bulk discounts, and saving your order securely. Please wait.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
