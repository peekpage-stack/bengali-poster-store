import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import PolicyLayout from '../components/PolicyLayout';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { siteContentApi } from '../services/api';
import { useShipping } from '../context/ShippingContext';

const SECTIONS = [
  { id: 'acceptance', label: '1. Introduction & Acceptance' },
  { id: 'accounts', label: '2. Customer Accounts' },
  { id: 'products-pricing', label: '3. Products, Sizes & Pricing' },
  { id: 'orders-payments', label: '4. Orders & Payments' },
  { id: 'shipping-cancellation', label: '5. Shipping & Cancellations' },
  { id: 'returns', label: '6. Damaged Items & Replacements' },
  { id: 'acceptable-use', label: '7. Acceptable Website Use' },
  { id: 'ip', label: '8. Intellectual Property' },
  { id: 'liability', label: '9. Limitation of Liability' },
  { id: 'governing-law', label: '10. Governing Law & Changes' },
  { id: 'contact', label: '11. Contact Information' },
];

export default function TermsConditions() {
  const { shippingInformation } = useShipping();
  const [effectiveDate, setEffectiveDate] = useState(OFFICIAL_BUSINESS.effectiveDate);

  useEffect(() => {
    siteContentApi.getBlock('terms_and_conditions')
      .then((data) => {
        if (data?.effective_date) {
          const parsed = new Date(data.effective_date);
          if (!Number.isNaN(parsed.getTime())) {
            setEffectiveDate(parsed.toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' }));
          }
        }
      })
      .catch(() => {});
  }, []);

  return (
    <PolicyLayout
      title="Terms & Conditions"
      eyebrow="Terms of Service"
      subtitle="The terms that govern browsing, account registration, pricing, orders, shipping, and customer support on PeekPage."
      metaDescription="Read PeekPage's Terms & Conditions covering customer accounts, INR poster pricing, bulk discounts, Razorpay payments, cancellations, shipping, and applicable Indian law."
      effectiveDate={effectiveDate}
      lastUpdated={effectiveDate}
      sections={SECTIONS}
    >
      <section id="acceptance" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">1. Introduction &amp; Acceptance</h2>
        <p>
          Welcome to <strong>PeekPage</strong>, an independently operated (solo) Bengali poster e-commerce store based at <strong>{OFFICIAL_BUSINESS.address}</strong>. By accessing this website or placing an order, you agree to these Terms &amp; Conditions together with our{' '}
          <Link to="/privacy-policy" className="text-primary font-semibold hover:underline">Privacy Policy</Link>,{' '}
          <Link to="/shipping-policy" className="text-primary font-semibold hover:underline">Shipping &amp; Delivery Policy</Link>, and{' '}
          <Link to="/return-refund-policy" className="text-primary font-semibold hover:underline">Return, Refund &amp; Exchange Policy</Link>.
        </p>
      </section>

      <section id="accounts" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">2. Customer Accounts</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>You are responsible for providing accurate, current registration and delivery details.</li>
          <li>Keep your account password confidential. Passwords are stored using one-way cryptographic hashing and cannot be viewed by PeekPage staff.</li>
          <li>Customers under 18 years of age must complete parent/guardian verification and consent before checkout is enabled.</li>
          <li>PeekPage may temporarily restrict login attempts after repeated failed logins to protect customer accounts from unauthorized access.</li>
        </ul>
      </section>

      <section id="products-pricing" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">3. Products, Sizes &amp; Pricing</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>All prices on PeekPage are displayed in <strong>Indian Rupees (INR / ₹)</strong>.</li>
          <li>Poster prices depend on the selected size (such as A5, A4, or A3), applicable global bulk discount tiers for standard posters, or individual admin-configured pricing for special posters.</li>
          <li>The server-side backend calculation at checkout is the final authority for product prices, bulk discounts, coupons, and shipping charges.</li>
          <li><strong>GST Status:</strong> GST registration is not currently available for PeekPage, and separate GST is not currently charged on orders.</li>
          <li>Slight colour variations may occur between digital screens and printed posters due to display calibration.</li>
          <li>We reserve the right to correct obvious pricing or listing errors before order dispatch and will notify affected customers promptly.</li>
        </ul>
      </section>

      <section id="orders-payments" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">4. Orders &amp; Payments</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>Placing an order constitutes an offer to purchase the selected items subject to stock availability and order confirmation.</li>
          <li>Online payments are supported through <strong>Razorpay</strong> (where enabled for checkout). PeekPage retains order and payment reference records needed for confirmation, support, and reconciliation.</li>
          <li>Where an unpaid order request or Cash on Delivery option is displayed during checkout, no card or banking credentials are requested by PeekPage directly.</li>
          <li>Confirmed historical orders retain the price snapshot applied at the time the order was placed.</li>
        </ul>
      </section>

      <section id="shipping-cancellation" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">5. Shipping &amp; Cancellations</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>{shippingInformation || 'Standard India-wide shipping is calculated dynamically by our server at checkout.'}</li>
          <li>{OFFICIAL_BUSINESS.deliveryDatePolicy}</li>
          <li>Order cancellation requests are only accepted <strong>before dispatch</strong> via email ({OFFICIAL_BUSINESS.email}), WhatsApp, or Instagram. Full cancellation steps are listed in our{' '}
            <Link to="/return-refund-policy" className="text-primary font-semibold hover:underline">Return, Refund &amp; Exchange Policy</Link>.
          </li>
        </ul>
      </section>

      <section id="returns" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">6. Damaged Items &amp; Replacements</h2>
        <p>
          If your poster arrives damaged or defective, please report it within <strong>5 days of delivery</strong> with your Order ID and supporting evidence (we request a continuous unboxing video starting from the sealed package to help verify transit damage quickly). Replacement is our intended standard remedy for verified damaged or defective posters. Please review our complete{' '}
          <Link to="/return-refund-policy" className="text-primary font-semibold hover:underline">Return, Refund &amp; Exchange Policy</Link>{' '}
          for full details. Nothing in these Terms limits statutory consumer rights under applicable Indian law.
        </p>
      </section>

      <section id="acceptable-use" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">7. Acceptable Website Use</h2>
        <p>You agree not to:</p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>Attempt to manipulate prices, quantities, discounts, coupons, or order payloads.</li>
          <li>Access another customer&apos;s account, orders, addresses, invoices, or personal data.</li>
          <li>Submit malicious files, scripts, spam, or automated bot requests.</li>
          <li>Interfere with rate limiting, authentication, or website infrastructure.</li>
        </ul>
      </section>

      <section id="ip" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">8. Intellectual Property</h2>
        <p>
          The PeekPage brand name, storefront layout, product copy, and original website assets are protected by applicable intellectual property laws. You may not copy, resell, or redistribute website assets without prior written permission from PeekPage.
        </p>
      </section>

      <section id="liability" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">9. Limitation of Liability</h2>
        <p>
          To the extent permitted by applicable Indian law, PeekPage is not liable for indirect or unforeseeable losses caused by events outside our reasonable control (such as weather disruptions, courier network delays, or inaccurate delivery details entered by the customer). Nothing in these Terms excludes liability where exclusion is prohibited under Indian consumer protection law.
        </p>
      </section>

      <section id="governing-law" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">10. Governing Law &amp; Changes</h2>
        <p>
          These Terms &amp; Conditions are governed by the laws of <strong>India</strong>. We may update these Terms periodically to reflect operational, product, or legal updates; the updated effective date will be shown at the top of this page. Continued use of the website after updates constitutes acceptance of the revised Terms.
        </p>
      </section>

      <section id="contact" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">11. Contact Information</h2>
        <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container space-y-1.5 text-sm">
          <p><strong className="text-on-surface">Brand:</strong> {OFFICIAL_BUSINESS.brandName}</p>
          <p><strong className="text-on-surface">Address:</strong> {OFFICIAL_BUSINESS.address}</p>
          <p><strong className="text-on-surface">Email:</strong>{' '}
            <a href={`mailto:${OFFICIAL_BUSINESS.email}`} className="text-primary font-semibold hover:underline">{OFFICIAL_BUSINESS.email}</a>
          </p>
          <p><strong className="text-on-surface">WhatsApp:</strong>{' '}
            <a href={OFFICIAL_BUSINESS.whatsappUrl} target="_blank" rel="noopener noreferrer" className="text-primary font-semibold hover:underline">{OFFICIAL_BUSINESS.whatsappDisplay}</a>
          </p>
          <p><strong className="text-on-surface">Instagram:</strong>{' '}
            <a href={OFFICIAL_BUSINESS.instagramUrl} target="_blank" rel="noopener noreferrer" className="text-primary font-semibold hover:underline">{OFFICIAL_BUSINESS.instagramHandle}</a>
          </p>
          <p><strong className="text-on-surface">Support Hours:</strong> {OFFICIAL_BUSINESS.supportHours}</p>
        </div>
      </section>
    </PolicyLayout>
  );
}
