import { useState, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useCart } from '../context/CartContext';
import { useAuth } from '../context/AuthContext';
import { useShipping } from '../context/ShippingContext';
import { useWishlist } from '../context/WishlistContext';
import {
  ShoppingBag,
  Heart,
  User,
  Search,
  Menu,
  X,
  ShieldCheck,
  ArrowRight,
  ChevronDown,
  Check,
  LayoutGrid,
} from 'lucide-react';
import { productsApi, siteContentApi } from '../services/api';
import { formatINRPrice } from '../utils/posterPricing';
import { CountdownClock } from './DynamicPromotionsAndNotices';

export default function Navbar() {
  const location = useLocation();
  const navigate = useNavigate();
  const { openCart, itemsCount, priceRevision } = useCart();
  const { user, isAuthenticated } = useAuth();
  const { shippingInformation, shippingSummary } = useShipping();
  const { count: wishlistCount } = useWishlist();

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [catalogItems, setCatalogItems] = useState([]);
  const [navCategories, setNavCategories] = useState([]);
  const [catMenuOpen, setCatMenuOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [copiedCode, setCopiedCode] = useState(false);
  const [topAnnouncements, setTopAnnouncements] = useState([]);
  const [topSnippets, setTopSnippets] = useState([]);
  const [topPromoBanners, setTopPromoBanners] = useState([]);
  const [promoServerTime, setPromoServerTime] = useState(null);
  const [expiredPromoIds, setExpiredPromoIds] = useState(() => new Set());
  const [dismissedAnnIds, setDismissedAnnIds] = useState(() => new Set());
  const [tickerIdx, setTickerIdx] = useState(0);

  const [catalogLoaded, setCatalogLoaded] = useState(false);
  const [catsLoaded, setCatsLoaded] = useState(false);

  const loadNavCategories = (force = false) => {
    if (catsLoaded && !force) return;
    productsApi.getCategories()
      .then((list) => {
        setNavCategories(list);
        setCatsLoaded(true);
      })
      .catch(() => setNavCategories([]));
  };

  useEffect(() => {
    // Only load lightweight top-bar promotions on mount; full catalog & categories load lazily on interaction
    setCatalogLoaded(false);
    setCatsLoaded(false);
    siteContentApi.getAnnouncements()
      .then((res) => {
        setTopAnnouncements(Array.isArray(res?.announcements) ? res.announcements : []);
        setTopSnippets(Array.isArray(res?.snippets) ? res.snippets : []);
      })
      .catch(() => {});
    siteContentApi.getPromotionalBanners('TOP_BAR')
      .then((res) => {
        setTopPromoBanners(Array.isArray(res?.banners) ? res.banners : []);
        setPromoServerTime(res?.server_time || null);
      })
      .catch(() => {});
  }, [priceRevision]);

  // Lazy-load search catalog only when customer opens the search overlay
  useEffect(() => {
    if (!searchOpen || catalogLoaded) return undefined;
    let active = true;
    productsApi
      .getAll()
      .then((data) => {
        if (!active) return;
        setCatalogItems(data.results || []);
        setCatalogLoaded(true);
      })
      .catch(() => {
        if (active) setCatalogItems([]);
      });
    return () => { active = false; };
  }, [searchOpen, catalogLoaded]);

  // Lazy-load navigation categories when dropdown or mobile menu opens
  useEffect(() => {
    if ((catMenuOpen || mobileMenuOpen) && !catsLoaded) {
      loadNavCategories();
    }
  }, [catMenuOpen, mobileMenuOpen, catsLoaded]);

  const activeTopPromos = topPromoBanners.filter((b) => !(b.hide_when_expired && expiredPromoIds.has(b.id)));
  const activeTopBarAnnouncements = topAnnouncements.filter(
    (a) => (a.display_location === 'TOP_BAR' || a.display_location === 'ALL_PAGES') && !dismissedAnnIds.has(a.id)
  );
  const activeMaintenance = topAnnouncements.filter(
    (a) => a.announcement_type === 'MAINTENANCE'
      && (a.display_location === 'MAINTENANCE_BANNER' || a.display_location === 'ALL_PAGES')
      && !dismissedAnnIds.has(a.id)
  );
  const combinedTicker = [
    ...activeTopPromos.map((b) => ({ kind: 'promo', id: `p-${b.id}`, raw: b })),
    ...activeTopBarAnnouncements.filter((a) => a.announcement_type !== 'MAINTENANCE').map((a) => ({ kind: 'ann', id: `a-${a.id}`, raw: a })),
    ...topSnippets.filter((s) => s.announcement_type !== 'MAINTENANCE' && !dismissedAnnIds.has(s.id)).map((s) => ({ kind: 'snip', id: s.id, raw: s })),
  ];
  const currentTicker = combinedTicker.length > 0 ? combinedTicker[tickerIdx % combinedTicker.length] : null;

  useEffect(() => {
    if (combinedTicker.length <= 1) return undefined;
    const timer = setInterval(() => setTickerIdx((i) => i + 1), 6000);
    return () => clearInterval(timer);
  }, [combinedTicker.length]);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 18);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (!mobileMenuOpen && !searchOpen && !catMenuOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') {
        setMobileMenuOpen(false);
        setSearchOpen(false);
        setCatMenuOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileMenuOpen, searchOpen, catMenuOpen]);

  useEffect(() => {
    if (!mobileMenuOpen && !searchOpen) return undefined;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = prev;
    };
  }, [mobileMenuOpen, searchOpen]);

  const handleCopyPromo = async () => {
    try {
      await navigator.clipboard.writeText('BENGAL10');
      setCopiedCode(true);
      setTimeout(() => setCopiedCode(false), 2000);
    } catch {
      navigate('/shop');
    }
  };

  const navLinks = [
    { name: 'Home', path: '/' },
    { name: 'Shop', path: '/shop' },
    { name: 'Collections', path: '/collections' },
    { name: 'Merchandise', path: '/merchandise' },
    { name: 'About', path: '/about-us' },
    { name: 'FAQs', path: '/faqs' },
    { name: 'Contact', path: '/contact-us' },
  ];

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    if (searchQuery.trim()) {
      setSearchOpen(false);
      navigate(`/shop?search=${encodeURIComponent(searchQuery.trim())}`);
      setSearchQuery('');
    }
  };

  const handleQuickSelect = (productId) => {
    setSearchOpen(false);
    setSearchQuery('');
    navigate(`/product/${productId}`);
  };

  const filteredPreview = searchQuery.trim()
    ? catalogItems.filter(
        (p) =>
          p.title?.toLowerCase().includes(searchQuery.toLowerCase()) ||
          p.bengaliTitle?.includes(searchQuery) ||
          p.collection?.toLowerCase().includes(searchQuery.toLowerCase())
      ).slice(0, 4)
    : [];

  const firstName = (user?.fullName || user?.full_name || '').trim().split(/\s+/)[0];

  return (
    <>
      <header
        className={`fixed left-0 right-0 top-0 z-50 w-full max-w-full transition-shadow duration-300 ${
          scrolled ? 'shadow-nav-scrolled' : 'shadow-nav'
        }`}
      >
        {/* Top Dynamic Announcement / Promotional Ribbon Bar */}
        <div
          className={`px-3 py-1.5 text-center font-label text-[10px] font-medium uppercase tracking-wider sm:px-4 sm:py-2 sm:text-[11px] sm:tracking-widest overflow-hidden ${
            currentTicker?.kind === 'promo' && currentTicker.raw.bg_style === 'CRIMSON'
              ? 'bg-[#8c3c3c] text-white'
              : currentTicker?.kind === 'promo' && currentTicker.raw.bg_style === 'GOLD'
                ? 'bg-[#c8a75d] text-[#2a221d]'
                : currentTicker?.kind === 'promo' && currentTicker.raw.bg_style === 'CHARCOAL'
                  ? 'bg-[#3a302a] text-[#faf5ee]'
                  : 'bg-primary text-on-primary'
          }`}
        >
          <div className="atelier-container flex items-center justify-center gap-2 sm:gap-3 truncate">
            {currentTicker ? (
              currentTicker.kind === 'promo' ? (
                <>
                  <span className="truncate font-semibold">{currentTicker.raw.promo_text}</span>
                  {currentTicker.raw.timer_enabled && currentTicker.raw.expires_at && (
                    <CountdownClock
                      expiresAt={currentTicker.raw.expires_at}
                      serverTime={promoServerTime}
                      onExpire={() => setExpiredPromoIds((prev) => new Set(prev).add(currentTicker.raw.id))}
                    />
                  )}
                  {currentTicker.raw.link_url && (
                    currentTicker.raw.link_url.startsWith('http') ? (
                      <a href={currentTicker.raw.link_url} target="_blank" rel="noopener noreferrer" className="underline font-bold">
                        {currentTicker.raw.link_text || 'Shop Now'}
                      </a>
                    ) : (
                      <Link to={currentTicker.raw.link_url} className="underline font-bold">
                        {currentTicker.raw.link_text || 'Shop Now'}
                      </Link>
                    )
                  )}
                </>
              ) : (
                <>
                  <span className="truncate font-semibold">
                    {currentTicker.raw.title ? `${currentTicker.raw.title}: ` : ''}{currentTicker.raw.content}
                  </span>
                  {currentTicker.raw.link_url && (
                    currentTicker.raw.link_url.startsWith('http') ? (
                      <a href={currentTicker.raw.link_url} target="_blank" rel="noopener noreferrer" className="underline font-bold">
                        {currentTicker.raw.link_text || 'Learn More'}
                      </a>
                    ) : (
                      <Link to={currentTicker.raw.link_url} className="underline font-bold">
                        {currentTicker.raw.link_text || 'Learn More'}
                      </Link>
                    )
                  )}
                  {currentTicker.raw.is_dismissible && (
                    <button
                      type="button"
                      onClick={() => setDismissedAnnIds((prev) => new Set(prev).add(currentTicker.raw.id))}
                      aria-label="Dismiss announcement"
                      className="rounded p-0.5 hover:bg-black/15"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  )}
                </>
              )
            ) : (
              <>
                <span className="hidden md:inline">{shippingInformation || shippingSummary}</span>
                <span className="hidden md:inline opacity-60">•</span>
                <span>Curated Bengali Posters</span>
                <span className="opacity-60">•</span>
                <button
                  type="button"
                  onClick={handleCopyPromo}
                  aria-label="Copy promo code BENGAL10"
                  className="inline-flex items-center gap-1 rounded font-bold underline tracking-wider transition-opacity hover:opacity-85 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/80"
                >
                  {copiedCode ? (
                    <>
                      <Check className="h-3 w-3" />
                      <span>COPIED BENGAL10</span>
                    </>
                  ) : (
                    <span>USE CODE: BENGAL10</span>
                  )}
                </button>
              </>
            )}
          </div>
        </div>

        {/* Main Frosted Glass Header */}
        <div
          className={`h-16 border-b transition-all duration-300 sm:h-20 ${
            scrolled
              ? 'glass-nav-scrolled border-outline-variant/80'
              : 'glass-nav border-outline-variant/45'
          }`}
        >
          <div className="atelier-container flex h-full items-center justify-between gap-3 sm:gap-6 lg:gap-8">
            {/* Left: Mobile Hamburger & Brand */}
            <div className="flex items-center gap-2 sm:gap-4">
              <button
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                className="-ml-1 rounded-lg p-1.5 text-on-surface transition-colors hover:bg-surface-container hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary lg:hidden"
                aria-label="Open Navigation Menu"
              >
                <Menu className="h-5 w-5 sm:h-6 sm:w-6" />
              </button>

              <Link
                to="/"
                className="group flex items-center gap-2 rounded-lg py-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <img
                  src="/logo.png"
                  alt="PeekPage"
                  className="h-8 w-auto object-contain transition-transform duration-300 group-hover:scale-105 sm:h-10"
                  onError={(e) => {
                    e.currentTarget.src = '/logo-badge.png';
                  }}
                />
              </Link>
            </div>

            {/* Desktop Navigation Links */}
            <nav
              aria-label="Main navigation"
              className="hidden items-center gap-6 font-label text-[13.5px] font-medium tracking-wide lg:flex xl:gap-9 2xl:gap-11"
            >
              {navLinks.map((link) => {
                const isActive =
                  link.path === '/'
                    ? location.pathname === '/'
                    : location.pathname.startsWith(link.path);

                if (link.path === '/collections' && navCategories.length > 0) {
                  return (
                    <div
                      key={link.path}
                      className="relative"
                      onMouseEnter={() => {
                        setCatMenuOpen(true);
                        loadNavCategories();
                      }}
                      onMouseLeave={() => setCatMenuOpen(false)}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          const next = !catMenuOpen;
                          setCatMenuOpen(next);
                          if (next) loadNavCategories();
                        }}
                        className={`relative inline-flex items-center gap-1 rounded py-1 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                          isActive
                            ? 'font-bold text-primary'
                            : 'text-on-surface hover:text-primary'
                        }`}
                        aria-expanded={catMenuOpen}
                        aria-haspopup="menu"
                      >
                        <span>Collections</span>
                        <ChevronDown
                          className={`h-3.5 w-3.5 transition-transform duration-200 ${
                            catMenuOpen ? 'rotate-180' : ''
                          }`}
                        />
                        {isActive && (
                          <span className="absolute bottom-0 left-0 right-0 h-[2px] rounded-full bg-primary" />
                        )}
                      </button>

                      {catMenuOpen && (
                        <div className="absolute left-0 top-full z-50 w-72 pt-2.5">
                          <div
                            role="menu"
                            className="rounded-2xl border border-outline-variant/60 bg-surface/98 p-2.5 shadow-2xl backdrop-blur-xl animate-toast-in"
                          >
                            <div className="grid grid-cols-2 gap-1.5">
                              <Link
                                to="/shop"
                                role="menuitem"
                                onClick={() => setCatMenuOpen(false)}
                                className="flex items-center justify-between rounded-xl bg-primary/8 px-3 py-2 text-[11px] font-semibold text-primary transition-colors hover:bg-primary/15"
                              >
                                <span>All Posters</span>
                                <ArrowRight className="h-3 w-3" />
                              </Link>
                              <Link
                                to="/collections"
                                role="menuitem"
                                onClick={() => setCatMenuOpen(false)}
                                className="flex items-center justify-between rounded-xl bg-surface-container-low px-3 py-2 text-[11px] font-semibold text-on-surface transition-colors hover:bg-surface-container"
                              >
                                <span>Archives</span>
                                <LayoutGrid className="h-3 w-3 text-primary" />
                              </Link>
                            </div>
                            <div className="my-2 border-t border-surface-container" />
                            <p className="px-2.5 pb-1 font-label text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">
                              Browse by Category
                            </p>
                            <div className="max-h-64 space-y-0.5 overflow-y-auto">
                              {navCategories.map((cat) => (
                                <Link
                                  key={cat.id}
                                  role="menuitem"
                                  to={`/shop?category=${encodeURIComponent(cat.slug)}`}
                                  onClick={() => setCatMenuOpen(false)}
                                  className="flex items-center justify-between rounded-xl px-3 py-2 text-xs text-on-surface transition-colors hover:bg-surface-container"
                                >
                                  <span className="truncate font-medium">{cat.name_en}</span>
                                  <span className="ml-2 shrink-0 rounded-full bg-surface-container-low px-2 py-0.5 text-[10px] font-semibold text-on-surface-variant">
                                    {cat.product_count ?? 0}
                                  </span>
                                </Link>
                              ))}
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                }

                return (
                  <Link
                    key={link.path}
                    to={link.path}
                    className={`group relative rounded py-1 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
                      isActive
                        ? 'font-semibold text-primary'
                        : 'text-on-surface-variant hover:text-on-surface'
                    }`}
                  >
                    {link.name}
                    <span
                      className={`absolute bottom-0 left-0 right-0 h-[2px] origin-left rounded-full bg-primary transition-transform duration-300 ${
                        isActive ? 'scale-x-100' : 'scale-x-0 group-hover:scale-x-100'
                      }`}
                    />
                  </Link>
                );
              })}
            </nav>

            {/* Right Action Icons */}
            <div className="flex items-center gap-1 sm:gap-2.5">
              {/* Search Icon */}
              <button
                type="button"
                onClick={() => setSearchOpen(true)}
                className="flex h-9 w-9 items-center justify-center rounded-full text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:h-10 sm:w-10"
                aria-label="Search Catalog"
              >
                <Search className="h-[18px] w-[18px] sm:h-5 sm:w-5" />
              </button>

              {/* Wishlist Icon */}
              <Link
                to="/wishlist"
                className="relative flex h-9 w-9 items-center justify-center rounded-full text-on-surface-variant transition-colors hover:bg-surface-container hover:text-tertiary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:h-10 sm:w-10"
                aria-label={`Wishlist (${wishlistCount} saved)`}
              >
                <Heart className="h-[18px] w-[18px] sm:h-5 sm:w-5" />
                {wishlistCount > 0 && (
                  <span
                    key={`wl-${wishlistCount}`}
                    className="absolute right-0.5 top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-tertiary px-1 text-[9px] font-bold leading-none text-white shadow-sm animate-price-pop sm:right-1 sm:top-1 sm:text-[10px]"
                  >
                    {wishlistCount}
                  </span>
                )}
              </Link>

              {/* Account Link */}
              <Link
                to={isAuthenticated ? '/account' : '/login'}
                className="hidden items-center gap-2 rounded-full p-1.5 pr-3 font-label text-xs text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:flex"
                aria-label={isAuthenticated ? 'My Account' : 'Sign In'}
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-surface-container-high text-primary">
                  <User className="h-4 w-4" />
                </span>
                <span className="hidden font-medium xl:inline">
                  {isAuthenticated ? (firstName || 'Account') : 'Sign In'}
                </span>
              </Link>

              {/* Cart Drawer Trigger */}
              <button
                type="button"
                onClick={openCart}
                className="btn-atelier-cta relative flex items-center gap-1.5 rounded-full px-3 py-1.5 sm:gap-2 sm:px-4 sm:py-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
                aria-label={`Open Shopping Bag (${itemsCount} items)`}
              >
                <ShoppingBag
                  key={`bag-${itemsCount}`}
                  className={`h-3.5 w-3.5 sm:h-4 sm:w-4 ${itemsCount > 0 ? 'animate-bag-bounce' : ''}`}
                />
                <span className="font-label text-[11px] font-bold tracking-wider sm:text-xs">
                  <span className="hidden xs:inline">BAG </span>({itemsCount})
                </span>
              </button>
            </div>
          </div>
        </div>

        {/* Prominent Maintenance Notice Banner (informational only; never blocks checkout) */}
        {activeMaintenance.length > 0 && (
          <div className="border-b border-amber-300 bg-amber-50 px-4 py-2 text-amber-950" role="alert">
            {activeMaintenance.map((m) => (
              <div key={m.id} className="atelier-container flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <strong className="font-semibold">{m.title}:</strong>{' '}
                  <span>{m.content}</span>
                  {m.scheduled_window_text && (
                    <span className="ml-2 font-semibold">({m.scheduled_window_text})</span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  {m.link_url && (
                    <Link to={m.link_url} className="font-bold underline">{m.link_text || 'Details'}</Link>
                  )}
                  {m.is_dismissible && (
                    <button
                      type="button"
                      onClick={() => setDismissedAnnIds((prev) => new Set(prev).add(m.id))}
                      aria-label="Dismiss maintenance notice"
                      className="rounded p-0.5 hover:bg-amber-200/60"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </header>

      {/* Mobile Slide-Out Drawer */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation menu"
        >
          <div
            className="fixed inset-0 bg-ink/50 backdrop-blur-sm animate-backdrop-in"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <div className="fixed bottom-0 left-0 top-0 z-10 flex w-[85%] max-w-xs flex-col justify-between bg-surface p-6 shadow-2xl animate-in slide-in-from-left">
            <div>
              <div className="flex items-center justify-between border-b border-surface-container pb-5">
                <Link
                  to="/"
                  onClick={() => setMobileMenuOpen(false)}
                  className="flex items-center"
                >
                  <img
                    src="/logo.png"
                    alt="PeekPage"
                    className="h-8 w-auto object-contain"
                  />
                </Link>
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(false)}
                  aria-label="Close navigation menu"
                  className="flex h-9 w-9 items-center justify-center rounded-full text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              <nav aria-label="Mobile navigation" className="mt-5 flex flex-col gap-1">
                {navLinks.map((link) => {
                  const isActive =
                    link.path === '/'
                      ? location.pathname === '/'
                      : location.pathname.startsWith(link.path);
                  return (
                    <Link
                      key={link.path}
                      to={link.path}
                      onClick={() => setMobileMenuOpen(false)}
                      className={`flex items-center justify-between rounded-xl px-3 py-2.5 font-label text-sm transition-colors ${
                        isActive
                          ? 'bg-primary/10 font-semibold text-primary'
                          : 'font-medium text-on-surface hover:bg-surface-container hover:text-primary'
                      }`}
                    >
                      <span>{link.name}</span>
                      <ArrowRight className="h-3.5 w-3.5 opacity-50" />
                    </Link>
                  );
                })}
                <div className="my-2 border-t border-surface-container" />
                <Link
                  to={isAuthenticated ? '/account' : '/login'}
                  onClick={() => setMobileMenuOpen(false)}
                  className="flex items-center gap-2.5 rounded-xl bg-surface-container-low px-3 py-3 font-label text-sm font-semibold text-primary transition-colors hover:bg-surface-container"
                >
                  <User className="h-4 w-4" />
                  <span>{isAuthenticated ? (firstName ? `Account (${firstName})` : 'My Account') : 'Sign In / Register'}</span>
                </Link>
              </nav>
            </div>

            <div className="space-y-1.5 rounded-2xl border border-surface-container bg-surface-container-low p-4 font-label text-xs">
              <div className="flex items-center gap-2 font-semibold text-primary">
                <ShieldCheck className="h-4 w-4 shrink-0" />
                <span>{shippingInformation || shippingSummary}</span>
              </div>
              <p className="text-[11px] leading-relaxed text-on-surface-variant">
                Curated Bengali posters in A5, A4 &amp; A3 with automatic mixed-design bulk pricing.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Search Overlay Modal */}
      {searchOpen && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center px-3 pt-20 sm:px-4"
          role="dialog"
          aria-modal="true"
          aria-label="Search PeekPage catalog"
        >
          <div
            className="fixed inset-0 bg-ink/50 backdrop-blur-md animate-backdrop-in"
            onClick={() => setSearchOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 w-full max-w-2xl rounded-3xl border border-surface-container bg-surface p-4 shadow-2xl sm:p-6 animate-in zoom-in-95">
            <div className="flex items-center justify-between gap-2 border-b border-surface-container pb-3 sm:pb-4">
              <div className="flex flex-1 items-center gap-2.5">
                <Search className="h-5 w-5 shrink-0 text-primary" />
                <form onSubmit={handleSearchSubmit} className="flex-1">
                  <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search Bengali posters, artists, or themes..."
                    aria-label="Search posters"
                    className="w-full bg-transparent font-body text-sm text-on-surface outline-none placeholder:text-outline sm:text-base"
                    autoFocus
                  />
                </form>
              </div>
              <button
                type="button"
                onClick={() => setSearchOpen(false)}
                aria-label="Close search"
                className="flex h-8 w-8 items-center justify-center rounded-full text-on-surface-variant transition-colors hover:bg-surface-container hover:text-on-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {/* Live Search Suggestions */}
            {searchQuery.trim() ? (
              <div className="mt-4">
                <p className="mb-2 font-label text-[11px] uppercase tracking-widest text-on-surface-variant">
                  Matching Artworks ({filteredPreview.length})
                </p>
                {filteredPreview.length > 0 ? (
                  <div className="max-h-64 space-y-1.5 overflow-y-auto">
                    {filteredPreview.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => handleQuickSelect(item.id)}
                        className="flex w-full items-center gap-3 rounded-2xl p-2 text-left transition-colors hover:bg-surface-container focus:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:gap-4"
                      >
                        <img
                          src={item.image}
                          alt=""
                          className="h-14 w-11 shrink-0 rounded-lg object-cover shadow-sm"
                        />
                        <div className="min-w-0 flex-1">
                          <span className="block truncate font-headline text-sm font-medium text-on-surface sm:text-base">
                            {item.title}
                          </span>
                          <span className="block truncate text-[11px] text-on-surface-variant">
                            {item.bengaliTitle ? `${item.bengaliTitle} • ` : ''}{item.collection}
                          </span>
                        </div>
                        <span className="shrink-0 font-headline text-sm font-semibold text-primary sm:text-base">
                          {formatINRPrice(item.price)}
                        </span>
                      </button>
                    ))}
                    <button
                      type="button"
                      onClick={handleSearchSubmit}
                      className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-xl bg-surface-container-low py-2.5 font-label text-xs font-semibold text-primary transition-colors hover:bg-surface-container"
                    >
                      <span>View all results for &ldquo;{searchQuery.trim()}&rdquo;</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ) : (
                  <p className="py-6 text-center text-xs text-on-surface-variant sm:text-sm">
                    No artworks matched &ldquo;{searchQuery}&rdquo;. Press Enter to search the full catalog.
                  </p>
                )}
              </div>
            ) : (
              <div className="mt-4 space-y-3">
                <p className="font-label text-[11px] uppercase tracking-widest text-on-surface-variant">
                  Explore Categories &amp; Themes
                </p>
                <div className="flex flex-wrap gap-2">
                  {(navCategories.length > 0
                    ? navCategories.slice(0, 6).map((c) => c.name_en)
                    : ['Satyajit Ray', 'Charulata', 'Kolkata Tramway', 'Gitanjali', 'Jamini Roy', 'Apu Trilogy']
                  ).map((tag) => (
                    <button
                      key={tag}
                      type="button"
                      onClick={() => setSearchQuery(tag)}
                      className="rounded-full border border-surface-container bg-surface-container-low px-3 py-1.5 font-label text-xs text-on-surface transition-colors hover:border-primary/40 hover:bg-surface-container hover:text-primary"
                    >
                      {tag}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
