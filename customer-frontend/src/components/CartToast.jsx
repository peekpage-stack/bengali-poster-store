import { Link } from 'react-router-dom';
import { Check, ShoppingBag, X } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { formatINRPrice } from '../utils/posterPricing';

export default function CartToast() {
  const { cartToast, dismissToast, openCart } = useCart();

  if (!cartToast) return null;

  return (
    <div
      key={cartToast.key}
      role="status"
      aria-live="polite"
      className="fixed right-3 top-[112px] z-[60] w-[calc(100vw-24px)] max-w-sm rounded-2xl border border-primary/25 bg-surface/95 p-3.5 shadow-2xl backdrop-blur-xl animate-toast-in sm:right-6 sm:top-[124px]"
    >
      <div className="flex items-start gap-3">
        <div className="relative h-14 w-11 shrink-0 overflow-hidden rounded-lg border border-surface-container bg-surface-container">
          {cartToast.image ? (
            <img src={cartToast.image} alt="" className="h-full w-full object-cover" />
          ) : (
            <div className="flex h-full w-full items-center justify-center text-primary">
              <ShoppingBag className="h-4 w-4" />
            </div>
          )}
          <span className="absolute -bottom-1 -right-1 flex h-5 w-5 items-center justify-center rounded-full bg-emerald-600 text-white shadow">
            <Check className="h-3 w-3" />
          </span>
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <p className="font-label text-[10px] font-bold uppercase tracking-widest text-emerald-700">
              Added to your bag
            </p>
            <button
              type="button"
              onClick={dismissToast}
              aria-label="Dismiss notification"
              className="rounded-full p-0.5 text-on-surface-variant hover:bg-surface-container hover:text-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <p className="mt-0.5 truncate font-headline text-sm font-semibold text-on-surface">
            {cartToast.title}
          </p>
          <p className="font-label text-[11px] text-on-surface-variant">
            {cartToast.size} · Qty {cartToast.quantity} · {formatINRPrice(cartToast.unitPrice)} each
          </p>

          <div className="mt-2.5 flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                dismissToast();
                openCart();
              }}
              className="btn-atelier-cta rounded-lg px-3 py-1.5 font-label text-[11px] font-semibold tracking-wide focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              Open Bag
            </button>
            <Link
              to="/cart"
              onClick={dismissToast}
              className="rounded-lg border border-surface-container bg-surface-container-low px-3 py-1.5 font-label text-[11px] font-semibold text-on-surface hover:bg-surface-container focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              View Cart
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
