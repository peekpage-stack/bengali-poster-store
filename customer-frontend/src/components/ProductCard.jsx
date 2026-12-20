import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Heart, Eye, ShoppingBag, Check } from 'lucide-react';
import { useCart } from '../context/CartContext';
import { useWishlist } from '../context/WishlistContext';

export default function ProductCard({ product }) {
  const { addToCart } = useCart();
  const { toggleWishlist, isInWishlist } = useWishlist();
  const [isHovered, setIsHovered] = useState(false);
  const [addedNotice, setAddedNotice] = useState(false);
  const [imageFailed, setImageFailed] = useState(false);

  const isFavorited = isInWishlist(product.id);
  const baseA4Price = Number(product.price) || 0;

  const handleQuickAdd = (e) => {
    e.preventDefault();
    e.stopPropagation();
    const added = addToCart(product, {
      size: { id: 'A4', name: 'A4', dimensions: '21 × 29.7 cm (8.3 × 11.7 in)' },
      quantity: 1,
    });
    if (added) {
      setAddedNotice(true);
      setTimeout(() => setAddedNotice(false), 2000);
    }
  };

  const handleWishlistClick = (e) => {
    e.preventDefault();
    e.stopPropagation();
    toggleWishlist(product);
  };

  return (
    <div
      className="group relative flex min-w-0 flex-col overflow-hidden rounded-xl border border-surface-container bg-surface-container-lowest shadow-subtle transition-all duration-500 hover:shadow-atelier"
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
    >
      {/* Artwork Image Container */}
      <Link to={`/product/${product.id}`} className="relative block overflow-hidden bg-surface-container-low p-2 sm:p-5">
        <div className="relative aspect-[3/4] w-full rounded-lg overflow-hidden bg-surface-container flex items-center justify-center shadow-inner">
          {product.image && !imageFailed ? (
            <img
              src={isHovered && product.hoverImage ? product.hoverImage : product.image}
              alt={product.title}
              className="w-full h-full object-cover transition-transform duration-700 ease-out group-hover:scale-105"
              loading="lazy"
              onError={() => setImageFailed(true)}
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center bg-surface-container px-4 text-center text-xs text-on-surface-variant">
              Artwork unavailable
            </div>
          )}

          {/* Premium Quality Badge */}
          <div className="absolute left-2 top-2 flex items-center gap-1 rounded-md bg-surface-container-lowest/95 px-1.5 py-1 font-label text-[8px] font-bold uppercase tracking-wide text-amber-700 shadow-sm backdrop-blur-md sm:left-3 sm:top-3 sm:gap-1.5 sm:px-2.5 sm:text-[10px] sm:tracking-wider">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
            <span>Premium Print</span>
          </div>

          {/* Floating Wishlist Action */}
          <button
            onClick={handleWishlistClick}
            className={`absolute right-2 top-2 flex h-9 w-9 items-center justify-center rounded-full shadow-sm transition-all duration-200 sm:right-3 sm:top-3 ${
              isFavorited
                ? 'bg-tertiary text-white scale-110'
                : 'bg-surface-container-lowest/90 backdrop-blur-md text-on-surface hover:text-tertiary hover:scale-110'
            }`}
            aria-label="Save to Wishlist"
          >
            <Heart className={`w-4 h-4 ${isFavorited ? 'fill-current' : ''}`} />
          </button>
        </div>
      </Link>

      {/* Metadata */}
      <div className="flex min-w-0 flex-grow flex-col justify-between bg-surface-container-lowest p-3 sm:p-5">
        <div className="min-w-0">
          <Link to={`/product/${product.id}`} className="block group-hover:text-primary transition-colors">
            <h3 className="line-clamp-2 break-words font-headline text-sm font-medium leading-snug text-on-surface sm:text-xl">
              {product.title}
            </h3>
            <p className="mt-0.5 line-clamp-2 break-words font-bengali text-[11px] text-on-surface-variant/90 sm:text-xs">
              {product.bengaliTitle}
            </p>
          </Link>
        </div>

        {/* Pricing & Quick Add */}
        <div className="mt-3 grid min-w-0 gap-2 border-t border-surface-container pt-3 sm:mt-4 sm:flex sm:items-center sm:justify-between sm:gap-2">
          <div className="min-w-0">
            <div className="flex items-baseline gap-2">
              <span className="font-headline text-xl font-semibold text-on-surface sm:text-2xl">
                ₹{baseA4Price}
              </span>
              <span className="text-[10px] font-label text-on-surface-variant/70">
                A4
              </span>
            </div>
            <span className="inline-block break-words text-[9px] font-label font-bold text-emerald-700 sm:text-[10px]">
              A4 print • Final quote at checkout
            </span>
          </div>

          <div className="flex items-center justify-end gap-2">
            <Link
              to={`/product/${product.id}`}
              className="flex h-10 w-10 items-center justify-center rounded-lg bg-surface-container text-on-surface transition-colors hover:bg-surface-container-high sm:h-auto sm:w-auto sm:p-2"
              title="View Details & Sizes"
            >
              <Eye className="w-4 h-4" />
            </Link>

            <button
              onClick={handleQuickAdd}
              disabled={Number(product.stock) < 1}
              aria-label={addedNotice ? `Added ${product.title} to cart` : `Add ${product.title} in A4 size to cart`}
              className={`flex h-10 min-w-10 items-center justify-center gap-1.5 rounded-lg px-2 font-label text-xs font-semibold tracking-wider shadow-sm transition-all disabled:cursor-not-allowed disabled:opacity-50 sm:h-auto sm:px-3.5 sm:py-2 ${
                addedNotice
                  ? 'bg-secondary text-white'
                  : 'bg-primary hover:bg-primary-hover text-on-primary active:scale-95'
              }`}
            >
              {addedNotice ? (
                <>
                  <Check className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Added</span>
                </>
              ) : (
                <>
                  <ShoppingBag className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">{Number(product.stock) > 0 ? 'Add A4' : 'Out of stock'}</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
