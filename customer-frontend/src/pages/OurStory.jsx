import { Link } from 'react-router-dom';
import { ArrowRight, ShieldCheck, Truck, Clock, MessageCircle } from 'lucide-react';
import SeoHead from '../components/SeoHead';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { useShipping } from '../context/ShippingContext';

export default function OurStory() {
  const { shippingInformation } = useShipping();
  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: 'About Us', item: `${origin}/about-us` },
    ],
  };

  return (
    <div className="min-h-screen pb-16 sm:pb-24 bg-surface w-full max-w-full overflow-x-hidden">
      <SeoHead
        title="About Us | PeekPage"
        description={`About PeekPage — an independently operated Bengali poster e-commerce store based in Rishra, West Bengal, India. ${shippingInformation || 'Transparent India-wide shipping.'}`}
        canonicalPath="/about-us"
        schemas={[breadcrumbSchema]}
      />
      <div className="max-w-4xl mx-auto px-4 sm:px-8 w-full">
        {/* Header */}
        <header className="text-center space-y-3 sm:space-y-4 py-8 border-b border-surface-container">
          <span className="font-bengali text-sm sm:text-base text-primary block">
            আমাদের সম্পর্কে
          </span>
          <h1 className="font-headline text-3xl sm:text-5xl text-on-surface font-normal tracking-tight">
            About PeekPage
          </h1>
          <p className="font-label text-[11px] sm:text-xs uppercase tracking-widest text-on-surface-variant max-w-xl mx-auto">
            Bengali Poster Store • Rishra, West Bengal, India
          </p>
        </header>

        {/* Honest Mission & Overview */}
        <article className="py-8 sm:py-12 space-y-8 text-on-surface-variant font-body text-sm sm:text-base leading-relaxed">
          <p className="font-headline text-xl sm:text-2xl italic text-on-surface leading-snug text-center max-w-2xl mx-auto">
            “Bringing Bengali art, culture, typography, and cinematic nostalgia directly to your walls across India.”
          </p>

          <p>
            <strong>PeekPage</strong> is an independently operated (solo) online Bengali poster store based at <strong>{OFFICIAL_BUSINESS.address}</strong>. We focus on making expressive Bengali-themed posters accessible in standard sizes (such as A5, A4, and A3), with transparent INR pricing and bulk discounts when you shop multiple standard poster designs together.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 sm:gap-6">
            <div className="p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-2">
              <div className="flex items-center gap-2 text-primary font-label text-xs font-bold uppercase tracking-wider">
                <Truck className="w-4 h-4" />
                <span>Simple India-Wide Shipping</span>
              </div>
              <p className="text-sm text-on-surface-variant">
                {shippingInformation || 'Shipping charges are calculated dynamically and shown clearly at checkout.'} {OFFICIAL_BUSINESS.deliveryDatePolicy}
              </p>
            </div>

            <div className="p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-2">
              <div className="flex items-center gap-2 text-primary font-label text-xs font-bold uppercase tracking-wider">
                <ShieldCheck className="w-4 h-4" />
                <span>Transparent Policies &amp; Privacy</span>
              </div>
              <p className="text-sm text-on-surface-variant">
                We do not sell customer data or subscribe customers to marketing emails without opt-in consent. Customer passwords are always stored securely hashed.
              </p>
            </div>

            <div className="p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-2">
              <div className="flex items-center gap-2 text-primary font-label text-xs font-bold uppercase tracking-wider">
                <Clock className="w-4 h-4" />
                <span>24/7 Customer Support</span>
              </div>
              <p className="text-sm text-on-surface-variant">
                Have a question about an order, size, cancellation before dispatch, or damaged item replacement? Reach us anytime via email, WhatsApp, or Instagram.
              </p>
            </div>

            <div className="p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-2">
              <div className="flex items-center gap-2 text-primary font-label text-xs font-bold uppercase tracking-wider">
                <MessageCircle className="w-4 h-4" />
                <span>Clear Pricing &amp; Bulk Tiers</span>
              </div>
              <p className="text-sm text-on-surface-variant">
                All prices are listed in Indian Rupees (INR). Mix different eligible standard poster designs of the same size to unlock automatic quantity-based discounts calculated by our backend.
              </p>
            </div>
          </div>

          <section className="p-6 sm:p-8 rounded-3xl bg-surface-container-low border border-surface-container space-y-3">
            <h2 className="font-headline text-2xl text-on-surface font-normal">Official Business Information</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs sm:text-sm">
              <p><strong className="text-on-surface">Brand Name:</strong> {OFFICIAL_BUSINESS.brandName}</p>
              <p><strong className="text-on-surface">Currency:</strong> {OFFICIAL_BUSINESS.currency}</p>
              <p className="sm:col-span-2"><strong className="text-on-surface">Address:</strong> {OFFICIAL_BUSINESS.address}</p>
              <p><strong className="text-on-surface">Email:</strong>{' '}
                <a href={`mailto:${OFFICIAL_BUSINESS.email}`} className="text-primary font-semibold hover:underline break-all">{OFFICIAL_BUSINESS.email}</a>
              </p>
              <p><strong className="text-on-surface">Support Hours:</strong> {OFFICIAL_BUSINESS.supportHours}</p>
              <p><strong className="text-on-surface">WhatsApp:</strong>{' '}
                <a href={OFFICIAL_BUSINESS.whatsappUrl} target="_blank" rel="noopener noreferrer" className="text-primary font-semibold hover:underline">{OFFICIAL_BUSINESS.whatsappDisplay}</a>
              </p>
              <p><strong className="text-on-surface">Instagram:</strong>{' '}
                <a href={OFFICIAL_BUSINESS.instagramUrl} target="_blank" rel="noopener noreferrer" className="text-primary font-semibold hover:underline">{OFFICIAL_BUSINESS.instagramHandle}</a>
              </p>
            </div>
          </section>
        </article>

        {/* CTAs */}
        <div className="flex flex-wrap items-center justify-center gap-3 pt-6 border-t border-surface-container">
          <Link
            to="/shop"
            className="inline-flex items-center gap-2 px-6 sm:px-8 py-3 rounded-xl bg-primary text-on-primary font-label text-xs sm:text-sm font-semibold hover:bg-primary-hover transition-colors shadow-subtle"
          >
            <span>Explore Posters</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
          <Link
            to="/collections"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl border border-surface-container bg-surface text-on-surface font-label text-xs sm:text-sm font-semibold hover:border-primary hover:text-primary transition-colors"
          >
            <span>Browse Collections</span>
          </Link>
          <Link
            to="/contact-us"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl border border-surface-container bg-surface text-on-surface font-label text-xs sm:text-sm font-semibold hover:border-primary hover:text-primary transition-colors"
          >
            <span>Contact Us</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
