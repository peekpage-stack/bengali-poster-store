import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronDown, HelpCircle, Search } from 'lucide-react';
import SeoHead from '../components/SeoHead';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { useShipping } from '../context/ShippingContext';

const FAQ_ITEMS = [
  {
    category: 'Shipping & Delivery',
    q: 'What are the shipping charges across India?',
    a: '{{SHIPPING_INFORMATION}} The exact shipping charge is calculated on our backend and shown clearly in your cart and checkout summary before you place an order.',
  },
  {
    category: 'Shipping & Delivery',
    q: 'When will my order be delivered?',
    a: 'The expected delivery date will be confirmed and communicated to the customer after order confirmation. You can also track live status updates and courier tracking links inside My Orders once dispatched.',
  },
  {
    category: 'Pricing & Bulk Discounts',
    q: 'How do mixed-design bulk discounts work?',
    a: 'For posters marked as Standard Global Pricing, adding multiple designs of the same size (for example, different A4 poster designs) combines their quantities toward the applicable bulk discount tier automatically. Each size (A5, A4, A3) is calculated independently. Special admin-priced posters use their individual fixed prices.',
  },
  {
    category: 'Pricing & Bulk Discounts',
    q: 'Is GST charged separately on PeekPage orders?',
    a: 'No. PeekPage is currently operated as a solo business without GST registration, so separate GST is not charged on orders. All prices shown are in INR (₹).',
  },
  {
    category: 'Cancellations & Replacements',
    q: 'Can I cancel my order after placing it?',
    a: 'Order cancellation requests are accepted before dispatch. Contact us via Email (peekpagewebsite@gmail.com), WhatsApp (+91 8697876239), or Instagram (@peekpage_) with your Order ID, registered full name, and registered email or phone number.',
  },
  {
    category: 'Cancellations & Replacements',
    q: 'What if my poster arrives damaged or defective?',
    a: 'Please report damaged, defective, or incorrect posters within 5 days of delivery and keep the original packaging until resolved. We recommend recording a continuous, unedited unboxing video starting from the sealed package to speed up verification. Replacement is our standard remedy for verified damaged or defective items.',
  },
  {
    category: 'Privacy & Account Security',
    q: 'How does PeekPage protect my personal information and password?',
    a: 'PeekPage does not sell customer information or share it with unrelated third parties for marketing. Promotional emails are strictly opt-in and separate from order updates. Customer passwords are stored using one-way cryptographic hashing and are never visible in plain text to anyone.',
  },
  {
    category: 'Customer Support',
    q: 'How can I contact PeekPage support?',
    a: `Our customer support is available ${OFFICIAL_BUSINESS.supportHours}. Email ${OFFICIAL_BUSINESS.email}, chat on WhatsApp (${OFFICIAL_BUSINESS.whatsappDisplay}), message us on Instagram (${OFFICIAL_BUSINESS.instagramHandle}), or use the Contact Us page.`,
  },
];

export default function FAQs() {
  const { shippingInformation, replacePlaceholders } = useShipping();
  const [openIndex, setOpenIndex] = useState(0);
  const [search, setSearch] = useState('');

  const filteredFaqs = search.trim()
    ? FAQ_ITEMS.filter(
        (f) =>
          f.q.toLowerCase().includes(search.toLowerCase()) ||
          f.a.toLowerCase().includes(search.toLowerCase()) ||
          f.category.toLowerCase().includes(search.toLowerCase())
      )
    : FAQ_ITEMS;

  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const faqSchema = {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: FAQ_ITEMS.map((item) => ({
      '@type': 'Question',
      name: item.q,
      acceptedAnswer: {
        '@type': 'Answer',
        text: replacePlaceholders(item.a),
      },
    })),
  };
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: 'FAQs', item: `${origin}/faqs` },
    ],
  };

  return (
    <div className="min-h-screen pb-16 sm:pb-24 bg-surface w-full max-w-full overflow-x-hidden">
      <SeoHead
        title="Frequently Asked Questions | PeekPage"
        description={`Answers about PeekPage India-wide shipping (${shippingInformation || 'calculated at checkout'}), mixed-design bulk poster discounts, pre-dispatch cancellations, damaged poster replacements, and privacy.`}
        canonicalPath="/faqs"
        schemas={[faqSchema, breadcrumbSchema]}
      />
      <div className="max-w-4xl mx-auto px-4 sm:px-8 w-full">
        {/* Header */}
        <div className="text-center space-y-2.5 sm:space-y-3 py-6 sm:py-8 border-b border-surface-container">
          <div className="inline-flex items-center gap-2 text-xs font-label uppercase tracking-widest text-primary font-bold">
            <HelpCircle className="w-4 h-4" />
            <span>Help Center</span>
          </div>
          <h1 className="font-headline text-2xl sm:text-4xl lg:text-5xl text-on-surface font-normal">
            Frequently Asked Questions
          </h1>
          <p className="text-xs sm:text-sm font-body text-on-surface-variant max-w-xl mx-auto">
            Answers about India-wide shipping ({shippingInformation || 'calculated dynamically'}), bulk poster pricing, pre-dispatch cancellations, damaged item replacements, and customer privacy.
          </p>

          {/* Search Box */}
          <div className="relative max-w-md mx-auto mt-4 sm:mt-6">
            <Search className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search shipping, pricing, returns, privacy..."
              className="w-full bg-surface-container-low text-on-surface text-xs font-label pl-10 pr-4 py-2.5 sm:py-3 rounded-2xl border border-surface-container outline-none focus:border-primary placeholder:text-outline"
            />
          </div>
        </div>

        {/* FAQ Accordion List */}
        <div className="my-8 sm:my-10 space-y-3 sm:space-y-4">
          {filteredFaqs.length === 0 ? (
            <div className="p-8 rounded-2xl bg-surface-container-low border border-surface-container text-center text-sm text-on-surface-variant">
              No FAQs matched “{search}”. Please{' '}
              <Link to="/contact-us" className="text-primary font-semibold hover:underline">contact us</Link> directly.
            </div>
          ) : (
            filteredFaqs.map((faq, idx) => {
              const isOpen = openIndex === idx;
              return (
                <div
                  key={faq.q}
                  className="rounded-2xl bg-surface-container-low border border-surface-container overflow-hidden transition-all"
                >
                  <button
                    type="button"
                    onClick={() => setOpenIndex(isOpen ? -1 : idx)}
                    aria-expanded={isOpen}
                    aria-controls={`faq-answer-${idx}`}
                    className="w-full p-4 sm:p-6 text-left flex items-start justify-between gap-3 sm:gap-4 rounded-2xl focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
                  >
                    <div className="space-y-1 min-w-0">
                      <span className="text-[10px] uppercase font-label tracking-widest text-primary font-bold block">
                        {faq.category}
                      </span>
                      <h2 className="font-headline text-base sm:text-xl font-medium text-on-surface">
                        {faq.q}
                      </h2>
                    </div>
                    <ChevronDown
                      className={`w-4 h-4 sm:w-5 sm:h-5 text-on-surface-variant transition-transform duration-300 mt-1 shrink-0 ${
                        isOpen ? 'rotate-180 text-primary' : ''
                      }`}
                    />
                  </button>

                  {isOpen && (
                    <div
                      id={`faq-answer-${idx}`}
                      className="px-4 sm:px-6 pb-5 sm:pb-6 pt-1 text-xs sm:text-sm font-body text-on-surface-variant leading-relaxed border-t border-surface-container/60 animate-in fade-in"
                    >
                      {replacePlaceholders(faq.a)}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>

        <div className="p-6 rounded-2xl bg-surface-container-low border border-surface-container text-center space-y-3">
          <p className="text-sm text-on-surface font-medium">Still have a question?</p>
          <div className="flex flex-wrap justify-center gap-3 text-xs font-label">
            <Link to="/contact-us" className="px-5 py-2.5 rounded-xl bg-primary text-on-primary font-semibold hover:bg-primary-hover transition-colors">
              Contact Us (24/7)
            </Link>
            <Link to="/shipping-policy" className="px-5 py-2.5 rounded-xl border border-surface-container bg-surface text-on-surface font-semibold hover:border-primary hover:text-primary transition-colors">
              Shipping Policy
            </Link>
            <Link to="/return-refund-policy" className="px-5 py-2.5 rounded-xl border border-surface-container bg-surface text-on-surface font-semibold hover:border-primary hover:text-primary transition-colors">
              Return &amp; Refund Policy
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
