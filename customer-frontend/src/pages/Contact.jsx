import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Mail, MapPin, Clock, Send, MessageCircle, CheckCircle2, AlertCircle, ExternalLink } from 'lucide-react';
import SeoHead from '../components/SeoHead';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { siteContentApi } from '../services/api';
import { useShipping } from '../context/ShippingContext';

export default function Contact() {
  const { deliveryChargeLabel, ready } = useShipping();
  const [formData, setFormData] = useState({
    name: '',
    email: '',
    order_id: '',
    subject: 'Order Enquiry',
    message: '',
    website_url: '', // honeypot field matching backend BotProtectionService
  });
  const [submitting, setSubmitting] = useState(false);
  const [submittedInfo, setSubmittedInfo] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg('');

    const cleanName = formData.name.trim();
    const cleanEmail = formData.email.trim();
    const cleanMessage = formData.message.trim();
    if (!cleanName || !cleanEmail || !cleanMessage) {
      setErrorMsg('Please enter your full name, email address, and message.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await siteContentApi.submitContact({
        name: cleanName,
        email: cleanEmail,
        order_id: formData.order_id.trim(),
        subject: formData.subject,
        message: cleanMessage,
        website_url: formData.website_url,
      });
      setSubmittedInfo({
        id: res?.id,
        name: cleanName,
        email: cleanEmail,
        message: res?.message || 'Thank you for reaching out to PeekPage. We have received your enquiry.',
      });
      setFormData({
        name: '',
        email: '',
        order_id: '',
        subject: 'Order Enquiry',
        message: '',
        website_url: '',
      });
    } catch (err) {
      const serverMsg = err?.response?.data?.error || err?.response?.data?.detail;
      setErrorMsg(serverMsg || 'We could not send your enquiry right now. Please email peekpagewebsite@gmail.com or reach us on WhatsApp.');
    } finally {
      setSubmitting(false);
    }
  };

  const origin = typeof window !== 'undefined' ? window.location.origin : '';
  const breadcrumbSchema = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: `${origin}/` },
      { '@type': 'ListItem', position: 2, name: 'Contact Us', item: `${origin}/contact-us` },
    ],
  };

  return (
    <div className="min-h-screen pb-16 sm:pb-24 bg-surface w-full max-w-full overflow-x-hidden">
      <SeoHead
        title="Contact Us | PeekPage"
        description="Contact PeekPage 24/7 customer support at peekpagewebsite@gmail.com, WhatsApp (+91 8697876239), or Instagram (@peekpage_) for orders, cancellations, or replacements."
        canonicalPath="/contact-us"
        schemas={[breadcrumbSchema]}
      />
      <div className="atelier-container">
        {/* Header */}
        <div className="py-6 sm:py-8 border-b border-surface-container max-w-3xl">
          <div className="inline-flex items-center gap-2 text-xs font-label uppercase tracking-widest text-primary font-bold">
            <Clock className="w-4 h-4" />
            <span>Customer Support • 24/7 Available</span>
          </div>
          <h1 className="font-headline text-3xl sm:text-5xl text-on-surface font-normal mt-2">
            Contact PeekPage
          </h1>
          <p className="text-xs sm:text-sm font-body text-on-surface-variant mt-2 leading-relaxed">
            Our customer support is available <strong>24 hours a day, 7 days a week</strong>. Contact us for order assistance, pre-dispatch cancellations, damaged poster replacements, or general enquiries.
          </p>
        </div>

        {/* 2-Column Layout */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-12 my-8 sm:my-12 items-start">
          {/* Left: Real Contact Form */}
          <div className="lg:col-span-7 p-5 sm:p-8 rounded-3xl bg-surface-container-low border border-surface-container shadow-subtle w-full max-w-full">
            {submittedInfo ? (
              <div className="py-10 sm:py-12 text-center space-y-4">
                <div className="w-14 h-14 sm:w-16 sm:h-16 rounded-full bg-secondary-container text-primary flex items-center justify-center mx-auto">
                  <CheckCircle2 className="w-7 h-7 sm:w-8 sm:h-8" />
                </div>
                <h2 className="font-headline text-xl sm:text-2xl text-on-surface font-medium">
                  Enquiry Received{submittedInfo.id ? ` (#${submittedInfo.id})` : ''}
                </h2>
                <p className="text-xs sm:text-sm font-body text-on-surface-variant max-w-md mx-auto leading-relaxed">
                  Thank you, <strong>{submittedInfo.name}</strong>. {submittedInfo.message} We will reply to <strong>{submittedInfo.email}</strong>.
                </p>
                <button
                  type="button"
                  onClick={() => setSubmittedInfo(null)}
                  className="px-6 py-2.5 rounded-xl bg-primary text-on-primary font-label text-xs font-semibold hover:bg-primary-hover transition-colors"
                >
                  Send Another Message
                </button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <h2 className="font-headline text-xl sm:text-2xl text-on-surface font-normal">Send Us a Message</h2>

                {errorMsg && (
                  <div className="p-3.5 rounded-xl bg-error/10 border border-error/20 text-xs text-error flex items-start gap-2" role="alert">
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>{errorMsg}</span>
                  </div>
                )}

                {/* Honeypot field — hidden from humans */}
                <div className="sr-only" aria-hidden="true">
                  <label htmlFor="contact-website-url">Leave this blank</label>
                  <input
                    id="contact-website-url"
                    type="text"
                    tabIndex={-1}
                    autoComplete="off"
                    value={formData.website_url}
                    onChange={(e) => setFormData({ ...formData, website_url: e.target.value })}
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4">
                  <div>
                    <label htmlFor="contact-name" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                      Full Name *
                    </label>
                    <input
                      id="contact-name"
                      type="text"
                      required
                      maxLength={150}
                      value={formData.name}
                      onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                      placeholder="Your full name"
                      className="w-full bg-surface text-on-surface text-xs font-body px-3.5 py-2.5 sm:py-3 rounded-xl border border-surface-container outline-none focus:border-primary"
                    />
                  </div>

                  <div>
                    <label htmlFor="contact-email" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                      Email Address *
                    </label>
                    <input
                      id="contact-email"
                      type="email"
                      required
                      maxLength={254}
                      value={formData.email}
                      onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                      placeholder="you@example.com"
                      className="w-full bg-surface text-on-surface text-xs font-body px-3.5 py-2.5 sm:py-3 rounded-xl border border-surface-container outline-none focus:border-primary"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4">
                  <div>
                    <label htmlFor="contact-order-id" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                      Order ID (Optional)
                    </label>
                    <input
                      id="contact-order-id"
                      type="text"
                      maxLength={50}
                      value={formData.order_id}
                      onChange={(e) => setFormData({ ...formData, order_id: e.target.value })}
                      placeholder="e.g. ORD-123"
                      className="w-full bg-surface text-on-surface text-xs font-body px-3.5 py-2.5 sm:py-3 rounded-xl border border-surface-container outline-none focus:border-primary"
                    />
                  </div>

                  <div>
                    <label htmlFor="contact-subject" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                      Subject
                    </label>
                    <select
                      id="contact-subject"
                      value={formData.subject}
                      onChange={(e) => setFormData({ ...formData, subject: e.target.value })}
                      className="w-full bg-surface text-on-surface text-xs font-label px-3.5 py-2.5 sm:py-3 rounded-xl border border-surface-container outline-none focus:border-primary"
                    >
                      <option value="Order Enquiry">Order &amp; Delivery Enquiry</option>
                      <option value="Order Cancellation (Before Dispatch)">Order Cancellation (Before Dispatch)</option>
                      <option value="Damaged / Defective Replacement">Damaged / Defective Poster Replacement</option>
                      <option value="Privacy / Account Request">Privacy / Account / Consent Request</option>
                      <option value="General Enquiry">General Enquiry</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label htmlFor="contact-message" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                    Message *
                  </label>
                  <textarea
                    id="contact-message"
                    rows={5}
                    required
                    maxLength={4000}
                    value={formData.message}
                    onChange={(e) => setFormData({ ...formData, message: e.target.value })}
                    placeholder="Share your question or include your Order ID and details so we can help quickly..."
                    className="w-full bg-surface text-on-surface text-xs font-body p-3.5 rounded-xl border border-surface-container outline-none focus:border-primary"
                  />
                </div>

                <p className="text-[11px] font-body text-on-surface-variant">
                  By submitting this form, you agree that we may use your contact details to respond to your enquiry as described in our{' '}
                  <Link to="/privacy-policy" className="text-primary font-semibold hover:underline">Privacy Policy</Link>.
                </p>

                <button
                  type="submit"
                  disabled={submitting}
                  className="btn-atelier-cta w-full py-3.5 rounded-xl font-label text-xs sm:text-sm font-semibold tracking-wider flex items-center justify-center gap-2 disabled:opacity-60"
                >
                  <Send className="w-4 h-4" />
                  <span>{submitting ? 'Sending Enquiry…' : 'Send Message to PeekPage'}</span>
                </button>
              </form>
            )}
          </div>

          {/* Right: Confirmed Official Business Details */}
          <div className="lg:col-span-5 space-y-6 w-full max-w-full">
            <div className="p-6 sm:p-8 rounded-3xl bg-surface-container-low border border-surface-container space-y-6">
              <div className="space-y-1">
                <span className="font-label text-[11px] uppercase tracking-widest text-primary font-bold">Official Details</span>
                <h2 className="font-headline text-xl sm:text-2xl text-on-surface font-normal">
                  PeekPage Support
                </h2>
              </div>

              <div className="space-y-4 text-xs sm:text-sm font-body text-on-surface-variant">
                <div className="flex items-start gap-3">
                  <MapPin className="w-4 h-4 text-primary mt-0.5 shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">Business Address</span>
                    <p>{OFFICIAL_BUSINESS.address}</p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <Mail className="w-4 h-4 text-primary mt-0.5 shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">Customer Support Email</span>
                    <a href={`mailto:${OFFICIAL_BUSINESS.email}`} className="text-primary font-semibold hover:underline break-all">
                      {OFFICIAL_BUSINESS.email}
                    </a>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <MessageCircle className="w-4 h-4 text-primary mt-0.5 shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">WhatsApp</span>
                    <a
                      href={OFFICIAL_BUSINESS.whatsappUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-primary font-semibold hover:underline"
                    >
                      {OFFICIAL_BUSINESS.whatsappDisplay}
                    </a>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <ExternalLink className="w-4 h-4 text-primary mt-0.5 shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">Instagram</span>
                    <a
                      href={OFFICIAL_BUSINESS.instagramUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-primary font-semibold hover:underline"
                    >
                      {OFFICIAL_BUSINESS.instagramHandle}
                    </a>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <Clock className="w-4 h-4 text-primary mt-0.5 shrink-0" />
                  <div>
                    <span className="block font-bold text-on-surface">Support Hours</span>
                    <p>{OFFICIAL_BUSINESS.supportHours}</p>
                  </div>
                </div>
              </div>

              {/* Direct Action Buttons */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2">
                <a
                  href={`mailto:${OFFICIAL_BUSINESS.email}`}
                  className="py-2.5 px-4 rounded-xl border border-surface-container bg-surface text-xs font-label font-semibold text-on-surface hover:border-primary hover:text-primary flex items-center justify-center gap-2 transition-colors"
                >
                  <Mail className="w-3.5 h-3.5" />
                  <span>Email Us</span>
                </a>
                <a
                  href={OFFICIAL_BUSINESS.whatsappUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="py-2.5 px-4 rounded-xl bg-primary text-on-primary text-xs font-label font-semibold hover:bg-primary-hover flex items-center justify-center gap-2 transition-colors"
                >
                  <MessageCircle className="w-3.5 h-3.5" />
                  <span>WhatsApp Chat</span>
                </a>
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container text-xs font-body text-on-surface-variant space-y-2">
              <p className="font-label font-bold text-on-surface uppercase tracking-wider text-[11px]">Helpful Links</p>
              <div className="flex flex-wrap gap-x-4 gap-y-1.5 font-label">
                <Link to="/shipping-policy" className="text-primary hover:underline">
                  {ready && deliveryChargeLabel ? `Shipping (${deliveryChargeLabel})` : 'Shipping Policy'}
                </Link>
                <Link to="/return-refund-policy" className="text-primary hover:underline">Replacements &amp; Cancellation</Link>
                <Link to="/privacy-policy" className="text-primary hover:underline">Privacy Policy</Link>
                <Link to="/terms-and-conditions" className="text-primary hover:underline">Terms &amp; Conditions</Link>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
