import { Link, useLocation } from 'react-router-dom';
import { ChevronRight, FileText, Mail, MessageCircle } from 'lucide-react';
import SeoHead from './SeoHead';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';

const POLICY_LINKS = [
  { to: '/privacy-policy', label: 'Privacy Policy' },
  { to: '/terms-and-conditions', label: 'Terms & Conditions' },
  { to: '/return-refund-policy', label: 'Return, Refund & Exchange' },
  { to: '/shipping-policy', label: 'Shipping & Delivery' },
  { to: '/contact-us', label: 'Contact Us' },
  { to: '/about-us', label: 'About Us' },
];

export default function PolicyLayout({
  title,
  metaDescription,
  eyebrow = 'PeekPage Policy',
  subtitle,
  effectiveDate = OFFICIAL_BUSINESS.effectiveDate,
  lastUpdated = OFFICIAL_BUSINESS.lastUpdated,
  sections = [],
  children,
}) {
  const { pathname } = useLocation();
  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: title, item: `${origin}${pathname}` },
    ],
  };

  return (
    <div className="min-h-screen bg-surface pb-16 sm:pb-24 w-full max-w-full overflow-x-hidden">
      <SeoHead
        title={`${title} | PeekPage`}
        description={metaDescription || subtitle || `${title} for PeekPage Bengali poster store.`}
        canonicalPath={pathname}
        schemas={[breadcrumbSchema]}
      />
      <div className="max-w-7xl mx-auto px-4 sm:px-8 lg:px-12 w-full">
        {/* Breadcrumb */}
        <nav aria-label="Breadcrumb" className="pt-6 pb-4 flex items-center gap-1.5 text-xs font-label text-on-surface-variant">
          <Link to="/" className="hover:text-primary transition-colors">Home</Link>
          <ChevronRight className="w-3.5 h-3.5 opacity-60" />
          <span className="text-on-surface font-medium truncate">{title}</span>
        </nav>

        {/* Page Header */}
        <header className="pb-8 border-b border-surface-container max-w-4xl">
          <div className="inline-flex items-center gap-2 text-[11px] font-label uppercase tracking-widest text-primary font-bold">
            <FileText className="w-3.5 h-3.5" />
            <span>{eyebrow}</span>
          </div>
          <h1 className="font-headline text-3xl sm:text-5xl text-on-surface font-normal mt-2 leading-tight">
            {title}
          </h1>
          {subtitle && (
            <p className="text-sm sm:text-base font-body text-on-surface-variant mt-3 leading-relaxed">
              {subtitle}
            </p>
          )}
          <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-label text-on-surface-variant">
            <span><strong className="text-on-surface">Effective Date:</strong> {effectiveDate}</span>
            <span><strong className="text-on-surface">Last Updated:</strong> {lastUpdated}</span>
            <span><strong className="text-on-surface">Brand:</strong> PeekPage</span>
          </div>
        </header>

        {/* Content Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 pt-8 sm:pt-10 items-start">
          {/* Sticky Sidebar TOC + Related Policies */}
          <aside className="lg:col-span-3 space-y-6 lg:sticky lg:top-[132px] order-2 lg:order-1">
            {sections.length > 0 && (
              <nav aria-label="On this page" className="p-5 rounded-2xl bg-surface-container-low border border-surface-container space-y-3">
                <h2 className="text-[11px] font-label uppercase tracking-widest text-on-surface font-bold">
                  On This Page
                </h2>
                <ul className="space-y-2 text-xs font-label text-on-surface-variant">
                  {sections.map((section) => (
                    <li key={section.id}>
                      <a
                        href={`#${section.id}`}
                        className="block leading-snug hover:text-primary transition-colors"
                      >
                        {section.label}
                      </a>
                    </li>
                  ))}
                </ul>
              </nav>
            )}

            <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container space-y-3">
              <h2 className="text-[11px] font-label uppercase tracking-widest text-on-surface font-bold">
                Policies &amp; Info
              </h2>
              <ul className="space-y-2 text-xs font-label">
                {POLICY_LINKS.map((link) => {
                  const active = pathname === link.to;
                  return (
                    <li key={link.to}>
                      <Link
                        to={link.to}
                        className={`block py-0.5 transition-colors ${
                          active ? 'text-primary font-bold' : 'text-on-surface-variant hover:text-primary'
                        }`}
                      >
                        {link.label}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>

            <div className="p-5 rounded-2xl bg-primary/5 border border-primary/20 space-y-3">
              <h2 className="text-xs font-label font-bold text-on-surface">Need Help?</h2>
              <p className="text-xs font-body text-on-surface-variant leading-relaxed">
                Support is available <strong>24 hours a day, 7 days a week</strong>.
              </p>
              <div className="space-y-2 text-xs font-label">
                <a
                  href={`mailto:${OFFICIAL_BUSINESS.email}`}
                  className="flex items-center gap-2 text-primary font-semibold hover:underline break-all"
                >
                  <Mail className="w-3.5 h-3.5 shrink-0" />
                  <span>{OFFICIAL_BUSINESS.email}</span>
                </a>
                <a
                  href={OFFICIAL_BUSINESS.whatsappUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-2 text-primary font-semibold hover:underline"
                >
                  <MessageCircle className="w-3.5 h-3.5 shrink-0" />
                  <span>WhatsApp ({OFFICIAL_BUSINESS.whatsappDisplay})</span>
                </a>
              </div>
            </div>
          </aside>

          {/* Main Policy Body */}
          <article className="lg:col-span-9 order-1 lg:order-2 space-y-8 sm:space-y-10 text-sm sm:text-[15px] font-body text-on-surface-variant leading-relaxed">
            {children}
          </article>
        </div>
      </div>
    </div>
  );
}
