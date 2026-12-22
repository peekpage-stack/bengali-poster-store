import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Heart, Trash2, ShoppingBag, ArrowRight, Eye, Check } from 'lucide-react';
import { useWishlist } from '../context/WishlistContext';
import { useCart } from '../context/CartContext';
import QuickViewModal from '../components/QuickViewModal';
import { evaluatePosterPricing, formatINRPrice, getAvailableSizeOptions } from '../utils/posterPricing';

export default function Wishlist() {
  const { wishlist, removeFromWishlist, count } = useWishlist();
  const { addToCart, globalPricingTable } = useCart();
  const [quickViewProduct, setQuickViewProduct] = useState(null);
  const [movedId, setMovedId] = useState(null);

  const handleMoveToBag = (product) => {
    const options = getAvailableSizeOptions(product);
    const chosen = options.find((opt) => opt.id === 'A4') || options[0];
    if (!chosen) return;
    const res = addToCart(product, {
      size: {
        id: chosen.id,
        name: chosen.name || chosen.id,
        dimensions: chosen.dimensions || '',
      },
      quantity: 1,
    });
    if (res?.success) {
      setMovedId(product.id);
      setTimeout(() => {
        removeFromWishlist(product.id);
        setMovedId(null);
      }, 350);
    }
  };

  return (
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-surface pb-16 sm:pb-24">
      <section className="relative border-b border-surface-container bg-gradient-to-b from-surface-container-low/80 to-surface py-7 sm:py-10">
        <div className="pointer-events-none absolute inset-0 paper-grain opacity-60" aria-hidden="true" />
        <div className="relative mx-auto flex w-full max-w-7xl flex-col justify-between gap-4 px-4 sm:flex-row sm:items-end sm:px-8 lg:px-12">
          <div className="space-y-1.5">
            <div className="atelier-badge bg-tertiary/10 px-3 py-1 text-tertiary">
              <Heart className="h-3 w-3 fill-current" />
              <span>Saved Collection</span>
            </div>
            <h1 className="font-headline text-3xl font-normal text-on-surface sm:text-4xl lg:text-5xl">
              Your Poster Wishlist
            </h1>
            <p className="font-body text-xs text-on-surface-variant sm:text-sm">
              Keep your favourite Bengali poster prints together and move them to your bag whenever you are ready.
            </p>
          </div>
          <span className="inline-flex shrink-0 items-center self-start rounded-2xl border border-surface-container bg-surface-container-lowest px-4 py-2 font-label text-xs font-bold uppercase tracking-wider text-primary shadow-xs sm:self-auto">
            {count} {count === 1 ? 'Poster' : 'Posters'} Saved
          </span>
        </div>
      </section>

      <div className="mx-auto w-full max-w-7xl px-4 py-8 sm:px-8 sm:py-12 lg:px-12">
        {wishlist.length === 0 ? (
          <div className="mx-auto max-w-md space-y-5 rounded-3xl border border-surface-container bg-surface-container-low p-10 text-center shadow-subtle sm:p-14">
            <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl border border-tertiary/20 bg-tertiary/10 text-tertiary animate-float-slow">
              <Heart className="h-8 w-8 opacity-75" />
            </div>
            <div className="space-y-1.5">
              <h2 className="font-headline text-2xl text-on-surface sm:text-3xl">Your Wishlist is Empty</h2>
              <p className="font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
                Tap the heart icon on any Bengali poster to save it here for easy comparison later.
              </p>
            </div>
            <Link
              to="/shop"
              className="btn-atelier-cta inline-flex items-center gap-2 rounded-xl px-6 py-3 font-label text-xs font-semibold tracking-wider sm:text-sm"
            >
              <span>Browse Posters</span>
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-3 sm:gap-6 lg:grid-cols-4">
            {wishlist.map((product, idx) => {
              const options = getAvailableSizeOptions(product);
              const livePrices = options.map((opt) => (
                evaluatePosterPricing(product, opt.id, 1, { globalPricingTable }).regularUnitPrice
              ));
              const minPrice = livePrices.length > 0 ? Math.min(...livePrices) : (Number(product.price) || 0);
              const defaultOpt = options.find((opt) => opt.id === 'A4') || options[0];
              const isMoved = movedId === product.id;

              return (
                <article
                  key={product.id}
                  style={{ animationDelay: `${Math.min(idx * 45, 280)}ms` }}
                  className={`atelier-card group flex h-full min-w-0 flex-col overflow-hidden rounded-2xl hover:-translate-y-1 ${
                    isMoved ? 'animate-cart-item-out' : 'animate-cart-item-in'
                  }`}
                >
                  <Link
                    to={`/product/${product.id}`}
                    className="relative block overflow-hidden bg-surface-container-low p-2.5 sm:p-4"
                  >
                    <div className="relative aspect-[3/4] w-full overflow-hidden rounded-xl bg-surface-container shadow-[0_8px_22px_-12px_rgba(58,48,42,0.3)] ring-1 ring-black/5">
                      <img
                        src={product.image}
                        alt={product.title}
                        loading="lazy"
                        className="h-full w-full object-cover transition-transform duration-700 ease-out group-hover:scale-[1.06]"
                      />
                      <button
                        type="button"
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          removeFromWishlist(product.id);
                        }}
                        aria-label={`Remove ${product.title} from wishlist`}
                        title="Remove from Wishlist"
                        className="absolute right-2 top-2 flex h-8 w-8 items-center justify-center rounded-full bg-ink/65 text-white backdrop-blur-sm transition-colors hover:bg-error focus:outline-none focus-visible:ring-2 focus-visible:ring-white sm:right-2.5 sm:top-2.5"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>

                      <button
                        type="button"
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          setQuickViewProduct(product);
                        }}
                        aria-label={`Quick view ${product.title}`}
                        className="absolute bottom-2.5 left-1/2 hidden -translate-x-1/2 translate-y-2 items-center gap-1.5 rounded-full bg-surface-container-lowest/95 px-3.5 py-1.5 font-label text-[11px] font-semibold text-on-surface opacity-0 shadow-md backdrop-blur-md transition-all duration-300 hover:bg-primary hover:text-on-primary group-hover:translate-y-0 group-hover:opacity-100 sm:inline-flex"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        <span>Quick View</span>
                      </button>
                    </div>
                  </Link>

                  <div className="flex flex-1 flex-col justify-between bg-surface-container-lowest p-3 sm:p-4 lg:p-5">
                    <div className="min-w-0 space-y-1">
                      {product.collection && (
                        <span className="block truncate font-label text-[10px] font-bold uppercase tracking-widest text-primary">
                          {product.collection}
                        </span>
                      )}
                      <Link to={`/product/${product.id}`} className="block">
                        <h2 className="line-clamp-2 font-headline text-[15px] font-medium leading-snug text-on-surface transition-colors group-hover:text-primary sm:text-lg">
                          {product.title}
                        </h2>
                      </Link>
                      {product.bengaliTitle && (
                        <p className="line-clamp-1 font-bengali text-[11px] text-on-surface-variant sm:text-xs">
                          {product.bengaliTitle}
                        </p>
                      )}
                    </div>

                    <div className="mt-3 flex flex-col gap-2 border-t border-surface-container pt-3 sm:mt-4 sm:flex-row sm:items-center sm:justify-between">
                      <span className="font-headline text-lg font-semibold text-on-surface sm:text-2xl">
                        {options.length > 1 ? 'From ' : ''}{formatINRPrice(minPrice)}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleMoveToBag(product)}
                        className={`btn-atelier-cta inline-flex items-center justify-center gap-1.5 rounded-xl px-3 py-2 font-label text-[11px] font-semibold sm:text-xs ${
                          isMoved ? 'btn-atelier-success' : ''
                        }`}
                      >
                        {isMoved ? (
                          <>
                            <Check className="h-3.5 w-3.5" />
                            <span>Added</span>
                          </>
                        ) : (
                          <>
                            <ShoppingBag className="h-3.5 w-3.5" />
                            <span>Move {defaultOpt?.id || ''}</span>
                          </>
                        )}
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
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
