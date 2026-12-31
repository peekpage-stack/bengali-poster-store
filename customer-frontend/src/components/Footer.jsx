import { Link } from 'react-router-dom';
import { ShieldCheck, Truck, Clock, Mail, MessageCircle, ExternalLink } from 'lucide-react';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { useShipping } from '../context/ShippingContext';

export default function Footer() {
  const { deliveryChargeLabel, shippingSummary, ready } = useShipping();
  return (
    <footer className="relative mt-20 overflow-hidden border-t border-outline-variant/50 bg-surface-container text-on-surface">
      <div className="pointer-events-none absolute inset-0 paper-grain opacity-50" aria-hidden="true" />

      <div className="relative atelier-container pb-10 pt-12 sm:pt-14">
        {/* Top Brand Statement & Service Highlights */}
        <div className="flex flex-col items-start justify-between gap-8 pb-10 lg:flex-row lg:items-center">
          <div className="max-w-xl space-y-2.5">
            <span className="block font-bengali text-lg text-primary sm:text-xl">
              “শিল্প ও সংস্কৃতি যখন ঘরের দেওয়ালে জীবন্ত হয়ে ওঠে”
            </span>
            <p className="font-body text-xs leading-relaxed text-on-surface-variant sm:text-sm">
              PeekPage is an independently operated Bengali poster store based at {OFFICIAL_BUSINESS.address}, serving customers across India in INR.
            </p>
          </div>

          <div className="grid w-full grid-cols-1 gap-3 sm:grid-cols-3 lg:w-auto lg:gap-4">
            <div className="flex items-center gap-3 rounded-2xl border border-surface-container-high bg-surface/80 px-4 py-3 shadow-xs">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <Truck className="h-4 w-4" />
              </span>
              <div className="font-label text-left">
                <span className="block text-xs font-semibold text-on-surface">{shippingSummary}</span>
                <span className="block text-[11px] text-on-surface-variant">Across India</span>
              </div>
            </div>
            <div className="flex items-center gap-3 rounded-2xl border border-surface-container-high bg-surface/80 px-4 py-3 shadow-xs">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <Clock className="h-4 w-4" />
              </span>
              <div className="font-label text-left">
                <span className="block text-xs font-semibold text-on-surface">24/7 Support</span>
                <span className="block text-[11px] text-on-surface-variant">Email, WhatsApp &amp; IG</span>
              </div>
            </div>
            <div className="flex items-center gap-3 rounded-2xl border border-surface-container-high bg-surface/80 px-4 py-3 shadow-xs">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <ShieldCheck className="h-4 w-4" />
              </span>
              <div className="font-label text-left">
                <span className="block text-xs font-semibold text-on-surface">Privacy First</span>
                <span className="block text-[11px] text-on-surface-variant">No Data Selling</span>
              </div>
            </div>
          </div>
        </div>

        <div className="editorial-rule" aria-hidden="true" />

        {/* Navigation Grid */}
        <div className="grid grid-cols-1 gap-10 py-12 md:grid-cols-2 lg:grid-cols-5">
          {/* Brand & Official Contact */}
          <div className="space-y-4 lg:col-span-2">
            <Link to="/" className="group inline-block">
              <img
                src="/logo.png"
                alt="PeekPage"
                className="h-10 w-auto object-contain transition-transform duration-300 group-hover:scale-105"
                onError={(e) => {
                  e.currentTarget.src = '/logo-badge.png';
                }}
              />
            </Link>
            <div className="max-w-sm space-y-2.5 text-xs leading-relaxed text-on-surface-variant">
              <p>{OFFICIAL_BUSINESS.address}</p>
              <a
                href={`mailto:${OFFICIAL_BUSINESS.email}`}
                className="group flex items-center gap-2 font-medium transition-colors hover:text-primary break-all"
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-surface/80 text-primary transition-colors group-hover:bg-primary group-hover:text-white">
                  <Mail className="h-3.5 w-3.5" />
                </span>
                <span>{OFFICIAL_BUSINESS.email}</span>
              </a>
              <a
                href={OFFICIAL_BUSINESS.whatsappUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="group flex items-center gap-2 font-medium transition-colors hover:text-primary"
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-surface/80 text-primary transition-colors group-hover:bg-primary group-hover:text-white">
                  <MessageCircle className="h-3.5 w-3.5" />
                </span>
                <span>WhatsApp: {OFFICIAL_BUSINESS.whatsappDisplay}</span>
              </a>
              <a
                href={OFFICIAL_BUSINESS.instagramUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="group flex items-center gap-2 font-medium transition-colors hover:text-primary"
              >
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-surface/80 text-primary transition-colors group-hover:bg-primary group-hover:text-white">
                  <ExternalLink className="h-3.5 w-3.5" />
                </span>
                <span>Instagram: {OFFICIAL_BUSINESS.instagramHandle}</span>
              </a>
            </div>
          </div>

          {/* Customer Support */}
          <div className="space-y-3.5">
            <h4 className="font-label text-xs font-bold uppercase tracking-widest text-on-surface">
              Customer Support
            </h4>
            <ul className="space-y-2.5 font-label text-xs text-on-surface-variant">
              <li><Link to="/contact-us" className="transition-colors hover:text-primary">Contact Us</Link></li>
              <li><Link to="/shipping-policy" className="transition-colors hover:text-primary">Shipping &amp; Delivery</Link></li>
              <li><Link to="/return-refund-policy" className="transition-colors hover:text-primary">Return &amp; Refund Policy</Link></li>
              <li><Link to="/order-tracking" className="transition-colors hover:text-primary">Track Your Order</Link></li>
              <li><Link to="/faqs" className="transition-colors hover:text-primary">FAQs</Link></li>
            </ul>
          </div>

          {/* Legal */}
          <div className="space-y-3.5">
            <h4 className="font-label text-xs font-bold uppercase tracking-widest text-on-surface">
              Legal
            </h4>
            <ul className="space-y-2.5 font-label text-xs text-on-surface-variant">
              <li><Link to="/privacy-policy" className="transition-colors hover:text-primary">Privacy Policy</Link></li>
              <li><Link to="/terms-and-conditions" className="transition-colors hover:text-primary">Terms &amp; Conditions</Link></li>
              <li>
                <a
                  href={OFFICIAL_BUSINESS.razorpayPrivacyUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 transition-colors hover:text-primary"
                >
                  <span>Razorpay Privacy</span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              </li>
            </ul>
          </div>

          {/* Explore PeekPage */}
          <div className="space-y-3.5">
            <h4 className="font-label text-xs font-bold uppercase tracking-widest text-on-surface">
              Explore PeekPage
            </h4>
            <ul className="space-y-2.5 font-label text-xs text-on-surface-variant">
              <li><Link to="/about-us" className="transition-colors hover:text-primary">About Us</Link></li>
              <li><Link to="/shop" className="transition-colors hover:text-primary">Shop All Posters</Link></li>
              <li><Link to="/collections" className="transition-colors hover:text-primary">Collections</Link></li>
              <li><Link to="/account" className="transition-colors hover:text-primary">My Account</Link></li>
              <li><Link to="/wishlist" className="transition-colors hover:text-primary">Saved Wishlist</Link></li>
            </ul>
          </div>
        </div>

        <div className="editorial-rule" aria-hidden="true" />

        {/* Bottom Copyright */}
        <div className="flex flex-col items-center justify-between gap-4 pt-7 font-label text-xs text-on-surface-variant sm:flex-row">
          <p>© {new Date().getFullYear()} PeekPage. All rights reserved.</p>
          <div className="flex flex-wrap items-center justify-center gap-x-5 gap-y-2">
            <Link to="/privacy-policy" className="transition-colors hover:text-primary">Privacy</Link>
            <Link to="/terms-and-conditions" className="transition-colors hover:text-primary">Terms</Link>
            <Link to="/shipping-policy" className="transition-colors hover:text-primary">
              {ready && deliveryChargeLabel ? `Shipping (${deliveryChargeLabel})` : 'Shipping'}
            </Link>
            <Link to="/return-refund-policy" className="transition-colors hover:text-primary">Returns</Link>
            <Link to="/contact-us" className="transition-colors hover:text-primary">Contact</Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
