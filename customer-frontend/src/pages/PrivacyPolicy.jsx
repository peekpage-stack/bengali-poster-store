import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ShieldCheck, ExternalLink, Lock, Mail } from 'lucide-react';
import PolicyLayout from '../components/PolicyLayout';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { siteContentApi } from '../services/api';

const SECTIONS = [
  { id: 'overview', label: '1. Overview' },
  { id: 'data-collected', label: '2. Information We Collect' },
  { id: 'how-used', label: '3. How We Use Information' },
  { id: 'strict-usage', label: '4. No Sale or Unrelated Sharing' },
  { id: 'marketing-consent', label: '5. Marketing & Transactional Emails' },
  { id: 'razorpay', label: '6. Razorpay Payment Processing' },
  { id: 'passwords', label: '7. Password & Account Security' },
  { id: 'cookies', label: '8. Cookies & Local Storage' },
  { id: 'children', label: '9. Under-18 Customers & Guardian Data' },
  { id: 'rights', label: '10. Your Privacy Rights' },
  { id: 'retention', label: '11. Data Retention & Contact' },
];

export default function PrivacyPolicy() {
  const [effectiveDate, setEffectiveDate] = useState(OFFICIAL_BUSINESS.effectiveDate);

  useEffect(() => {
    siteContentApi.getBlock('privacy_policy')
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
      title="Privacy Policy"
      eyebrow="Customer Privacy & Data Protection"
      subtitle="How PeekPage collects, uses, secures, and protects your personal information when you browse, register, or order Bengali posters from our store."
      metaDescription="Read PeekPage's Privacy Policy covering customer data collection, marketing consent, password security, Razorpay payment processing, under-18 guardian consent, and privacy rights."
      effectiveDate={effectiveDate}
      lastUpdated={effectiveDate}
      sections={SECTIONS}
    >
      <section id="overview" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">1. Overview</h2>
        <p>
          <strong>PeekPage</strong> is an independently operated (solo) Bengali poster e-commerce store based at <strong>{OFFICIAL_BUSINESS.address}</strong>, serving customers across India in Indian Rupees (INR). This Privacy Policy explains what information we collect, why we collect it, how we protect it, and the choices you have regarding your personal data.
        </p>
        <p>
          By visiting our website, creating a customer account, submitting a contact enquiry, or placing an order, you acknowledge the practices described in this Privacy Policy. If you have questions about how your data is handled, you can reach us 24/7 at{' '}
          <a href={`mailto:${OFFICIAL_BUSINESS.email}`} className="text-primary font-semibold hover:underline">
            {OFFICIAL_BUSINESS.email}
          </a>.
        </p>
      </section>

      <section id="data-collected" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">2. Information We Collect</h2>
        <p>We only collect personal information that is necessary to operate the store, process orders, maintain account security, and provide customer support:</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-1">
          <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container space-y-2">
            <h3 className="font-label text-xs uppercase tracking-wider font-bold text-on-surface">Personal &amp; Order Information</h3>
            <ul className="list-disc pl-5 space-y-1 text-xs sm:text-sm">
              <li>Full name</li>
              <li>Email address</li>
              <li>Phone number and WhatsApp number (with country code)</li>
              <li>Shipping and billing addresses, city, and pincode</li>
              <li>Date of birth (used on the backend to calculate age category)</li>
              <li>Gender (optional)</li>
              <li>Order history, cart contents, and communication preferences</li>
              <li>Parent/guardian details for customers under 18 years of age</li>
            </ul>
          </div>
          <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container space-y-2">
            <h3 className="font-label text-xs uppercase tracking-wider font-bold text-on-surface">Technical &amp; Security Information</h3>
            <ul className="list-disc pl-5 space-y-1 text-xs sm:text-sm">
              <li>IP address (used for rate limiting, brute-force protection, and security logs)</li>
              <li>Browser session and authentication tokens</li>
              <li>Failed login / lockout audit events and request security logs</li>
              <li>Contact enquiry submissions (name, email, optional order ID, subject, message)</li>
              <li>Device/browser details transmitted naturally during HTTP requests</li>
            </ul>
          </div>
        </div>
        <p className="text-xs sm:text-sm">
          PeekPage does not collect Aadhaar numbers or sensitive government identity documents during customer registration or guardian verification.
        </p>
      </section>

      <section id="how-used" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">3. How We Use Information</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>Creating, authenticating, and managing your customer account.</li>
          <li>Processing, confirming, packing, shipping, and delivering poster orders.</li>
          <li>Confirming payments and retaining necessary order/transaction references.</li>
          <li>Sending order confirmations, payment updates, shipping notifications, and invoices.</li>
          <li>Responding to customer enquiries, cancellations, and replacement requests.</li>
          <li>Protecting the website against automated abuse, brute-force login attempts, and fraud.</li>
          <li>Sending promotional emails only if you have explicitly opted in to marketing communications.</li>
        </ul>
      </section>

      <section id="strict-usage" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">4. No Sale or Unrelated Sharing</h2>
        <div className="p-5 rounded-2xl bg-primary/5 border border-primary/20 flex items-start gap-3">
          <ShieldCheck className="w-5 h-5 text-primary shrink-0 mt-0.5" />
          <p className="text-on-surface font-medium text-sm">
            PeekPage does not sell customer personal information or share customer information with unrelated third parties for their independent marketing purposes.
          </p>
        </div>
        <p>
          We share only the minimum necessary information with service providers required to operate PeekPage and fulfill your order, such as payment processing through Razorpay, shipping and delivery partners, transactional email delivery, and website hosting/database infrastructure. We may also disclose information where required by applicable Indian law, legal process, or to protect customer and website safety.
        </p>
      </section>

      <section id="marketing-consent" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">5. Marketing &amp; Transactional Emails</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li><strong>Marketing emails are strictly opt-in:</strong> Customers are never automatically subscribed to promotional emails.</li>
          <li><strong>Never mandatory:</strong> Declining marketing emails does not affect your ability to create an account or purchase posters.</li>
          <li><strong>Separate from order updates:</strong> Transactional communications (order confirmation, payment updates, shipping status, password resets, and essential service notices) are managed separately from promotional marketing.</li>
          <li><strong>Easy withdrawal:</strong> You can update or withdraw your communication preferences at any time from your Account page or by emailing{' '}
            <a href={`mailto:${OFFICIAL_BUSINESS.email}`} className="text-primary font-semibold hover:underline">{OFFICIAL_BUSINESS.email}</a>.
          </li>
        </ul>
      </section>

      <section id="razorpay" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">6. Razorpay Payment Processing</h2>
        <p>
          PeekPage uses <strong>Razorpay</strong> as its payment gateway for online payments. When online payment is used, you interact with Razorpay&apos;s payment interface to complete the transaction securely.
        </p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>PeekPage does not store complete debit/credit card numbers or CVV codes on our servers.</li>
          <li>PeekPage may retain payment IDs, transaction references, payment statuses, and related order records for order fulfillment, accounting, dispute resolution, and customer support.</li>
          <li>Online payment data processed by Razorpay is governed by Razorpay&apos;s applicable privacy policy:{' '}
            <a
              href={OFFICIAL_BUSINESS.razorpayPrivacyUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-primary font-semibold hover:underline"
            >
              Razorpay Privacy Policy <ExternalLink className="w-3.5 h-3.5" />
            </a>.
          </li>
        </ul>
      </section>

      <section id="passwords" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">7. Password &amp; Account Security</h2>
        <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container flex items-start gap-3">
          <Lock className="w-5 h-5 text-primary shrink-0 mt-0.5" />
          <div className="space-y-1.5 text-sm">
            <p className="text-on-surface font-semibold">Passwords are never stored or viewed in plain text.</p>
            <p>
              Customer passwords are protected using one-way cryptographic hashing (Django PBKDF2-SHA256 password hashing). Plaintext passwords and password hashes are never returned in API responses, never written to application logs, and never visible to administrators in the Admin Panel. Password resets use expiring single-use verification tokens.
            </p>
          </div>
        </div>
      </section>

      <section id="cookies" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">8. Cookies &amp; Local Storage</h2>
        <p>PeekPage uses essential browser storage and cookies strictly required for website functionality and security:</p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>Maintaining login sessions and authenticating your account requests.</li>
          <li>Keeping items and selected poster sizes in your shopping bag across page visits.</li>
          <li>Remembering customer preferences and security verification states (such as login/form protection).</li>
          <li>Admin portal authentication uses separate HttpOnly-cookie sessions isolated from customer sessions.</li>
        </ul>
        <p>
          We do not currently embed third-party advertising trackers or behavioural profiling scripts on PeekPage. You can clear or manage cookies and browser storage in your browser settings, though disabling essential storage may affect sign-in and cart functionality.
        </p>
      </section>

      <section id="children" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">9. Under-18 Customers &amp; Guardian Data</h2>
        <p>
          Where a customer indicates a date of birth placing them under 18 years of age, PeekPage collects parent/guardian contact details and requires guardian verification and consent before enabling checkout and order workflows. Children&apos;s data is not used for targeted advertising or behavioural profiling. Details on guardian consent and withdrawal are available in your{' '}
          <Link to="/account" className="text-primary font-semibold hover:underline">Account</Link> settings.
        </p>
      </section>

      <section id="rights" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">10. Your Privacy Rights</h2>
        <p>You may contact us at any time to request:</p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>Access to the personal information associated with your PeekPage account.</li>
          <li>Correction of inaccurate or outdated profile details.</li>
          <li>Withdrawal of marketing or optional communication consent.</li>
          <li>Deletion of eligible personal information from your account.</li>
          <li>Assistance with privacy-related questions or concerns.</li>
        </ul>
        <p>
          Please note that certain order, invoice, payment reference, and security records may need to be retained where required for applicable law, accounting, dispute resolution, or fraud prevention.
        </p>
      </section>

      <section id="retention" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">11. Data Retention &amp; Contact</h2>
        <p>
          We retain personal information only for as long as needed to provide your account, fulfill orders, resolve enquiries, maintain security logs, and satisfy applicable legal obligations. For any privacy request or grievance, contact PeekPage at:
        </p>
        <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container space-y-1.5 text-sm">
          <p><strong className="text-on-surface">Brand:</strong> {OFFICIAL_BUSINESS.brandName}</p>
          <p><strong className="text-on-surface">Address:</strong> {OFFICIAL_BUSINESS.address}</p>
          <p className="flex items-center gap-2">
            <Mail className="w-4 h-4 text-primary shrink-0" />
            <a href={`mailto:${OFFICIAL_BUSINESS.email}`} className="text-primary font-semibold hover:underline">
              {OFFICIAL_BUSINESS.email}
            </a>
          </p>
          <p><strong className="text-on-surface">Support Hours:</strong> {OFFICIAL_BUSINESS.supportHours}</p>
        </div>
      </section>
    </PolicyLayout>
  );
}
