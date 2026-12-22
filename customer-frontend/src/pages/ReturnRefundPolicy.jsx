import { useEffect, useState } from 'react';
import { Video, PackageCheck, Mail, MessageCircle, ExternalLink, AlertCircle } from 'lucide-react';
import PolicyLayout from '../components/PolicyLayout';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { siteContentApi } from '../services/api';

const SECTIONS = [
  { id: 'overview', label: '1. Overview' },
  { id: 'damaged', label: '2. Damaged or Defective Posters' },
  { id: 'unboxing-video', label: '3. Unboxing Video Guidelines' },
  { id: 'replacement', label: '4. Replacement & Resolution' },
  { id: 'cancellation', label: '5. Order Cancellation (Before Dispatch)' },
  { id: 'packaging', label: '6. Packaging & Claim Requirements' },
  { id: 'contact', label: '7. How to Reach Support' },
];

export default function ReturnRefundPolicy() {
  const [effectiveDate, setEffectiveDate] = useState(OFFICIAL_BUSINESS.effectiveDate);

  useEffect(() => {
    siteContentApi.getBlock('return_refund_policy')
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
      title="Return, Refund & Exchange Policy"
      eyebrow="Replacements & Cancellations"
      subtitle="Clear, fair guidance on reporting damaged or defective posters, recording an unboxing video, requesting a replacement, and cancelling orders before dispatch."
      metaDescription="PeekPage Return, Refund & Exchange Policy: 5-day damage reporting guidance, unboxing video checklist, replacement remedy, and pre-dispatch order cancellation steps."
      effectiveDate={effectiveDate}
      lastUpdated={effectiveDate}
      sections={SECTIONS}
    >
      <section id="overview" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">1. Overview</h2>
        <p>
          At <strong>PeekPage</strong>, we want every Bengali poster to reach you in great condition. This policy explains how to request a cancellation before dispatch and how to report a damaged, defective, or incorrect poster after delivery.
        </p>
        <p>
          Nothing in this policy limits or overrides any statutory rights you may have as a consumer under applicable Indian law.
        </p>
      </section>

      <section id="damaged" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">2. Damaged or Defective Posters</h2>
        <p>
          If your order arrives damaged in transit, misprinted, defective, or with the wrong item/size, please contact our 24/7 support team <strong>within 5 days of delivery</strong> so we can investigate and assist you promptly.
        </p>
        <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 flex items-start gap-3 text-sm text-on-surface">
          <AlertCircle className="w-5 h-5 text-primary shrink-0 mt-0.5" />
          <p>
            Reporting within 5 days helps us verify shipping damage quickly with our fulfillment partners. This reporting guideline does not waive any statutory consumer rights available to you under Indian law.
          </p>
        </div>
      </section>

      <section id="unboxing-video" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">3. Unboxing Video Guidelines</h2>
        <div className="p-5 sm:p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-3">
          <div className="flex items-center gap-2 text-primary font-label text-xs uppercase tracking-wider font-bold">
            <Video className="w-4 h-4" />
            <span>Recommended Unboxing Checklist</span>
          </div>
          <ul className="list-disc pl-5 space-y-1.5 text-sm">
            <li>Record a <strong>continuous, unedited, clear video</strong> before breaking the seal.</li>
            <li>Start by showing the <strong>completely sealed package</strong> and shipping label clearly.</li>
            <li>Keep the package within the camera frame throughout opening.</li>
            <li>Show the condition of each poster (and any visible damage, defect, or wrong item) clearly in good lighting.</li>
            <li>Do not pause, cut, or splice the video while opening the package.</li>
          </ul>
          <p className="text-xs sm:text-sm text-on-surface-variant">
            Providing an unboxing video significantly speeds up verification and replacement approval. If you are unable to share an unboxing video, please still contact us with clear photographs and your Order ID—lawful claims are reviewed individually rather than dismissed automatically.
          </p>
        </div>
      </section>

      <section id="replacement" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">4. Replacement &amp; Resolution</h2>
        <div className="p-5 rounded-2xl bg-primary/5 border border-primary/20 flex items-start gap-3">
          <PackageCheck className="w-5 h-5 text-primary shrink-0 mt-0.5" />
          <div className="space-y-1.5 text-sm">
            <p className="text-on-surface font-semibold">Replacement is our standard remedy for verified damaged or defective posters.</p>
            <p>
              Once your claim is verified, PeekPage will arrange a replacement for the affected poster(s). If a replacement cannot be supplied (for example, if a design is unavailable), our support team will discuss an appropriate alternative resolution or refund applicable to your order under Indian consumer law.
            </p>
          </div>
        </div>
        <p className="text-sm">
          Please confirm any return or replacement instructions with our support team before sending any package back.
        </p>
      </section>

      <section id="cancellation" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">5. Order Cancellation (Before Dispatch)</h2>
        <p>
          You can request to cancel an order <strong>before it has been dispatched</strong>. Once an order has been handed over for shipping, cancellation requests cannot be guaranteed through the pre-dispatch process.
        </p>
        <p>To request a cancellation, please contact us through any official channel below and include:</p>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>Your <strong>Order ID</strong></li>
          <li>Your <strong>registered full name</strong></li>
          <li>Your <strong>registered email address or phone number</strong></li>
          <li>A brief note confirming you wish to cancel the order (optional reason)</li>
        </ul>
      </section>

      <section id="packaging" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">6. Packaging &amp; Claim Requirements</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>Please <strong>retain all original packaging</strong> (tubes, envelopes, wraps, and shipping labels) until your claim is resolved.</li>
          <li>Keep the poster unused and in the condition received while our team reviews your request.</li>
          <li>Have your <strong>Order ID</strong> and clear photographs/video ready when contacting support.</li>
        </ul>
      </section>

      <section id="contact" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">7. How to Reach Support (24/7)</h2>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <a
            href={`mailto:${OFFICIAL_BUSINESS.email}`}
            className="p-4 rounded-2xl bg-surface-container-low border border-surface-container hover:border-primary/50 transition-colors space-y-1.5"
          >
            <Mail className="w-5 h-5 text-primary" />
            <p className="font-label text-xs font-bold text-on-surface">Email</p>
            <p className="text-xs text-primary break-all">{OFFICIAL_BUSINESS.email}</p>
          </a>
          <a
            href={OFFICIAL_BUSINESS.whatsappUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="p-4 rounded-2xl bg-surface-container-low border border-surface-container hover:border-primary/50 transition-colors space-y-1.5"
          >
            <MessageCircle className="w-5 h-5 text-primary" />
            <p className="font-label text-xs font-bold text-on-surface">WhatsApp</p>
            <p className="text-xs text-primary">{OFFICIAL_BUSINESS.whatsappDisplay}</p>
          </a>
          <a
            href={OFFICIAL_BUSINESS.instagramUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="p-4 rounded-2xl bg-surface-container-low border border-surface-container hover:border-primary/50 transition-colors space-y-1.5"
          >
            <ExternalLink className="w-5 h-5 text-primary" />
            <p className="font-label text-xs font-bold text-on-surface">Instagram</p>
            <p className="text-xs text-primary">{OFFICIAL_BUSINESS.instagramHandle}</p>
          </a>
        </div>
        <p className="text-xs text-on-surface-variant">
          Support Availability: <strong>{OFFICIAL_BUSINESS.supportHours}</strong>. Address: {OFFICIAL_BUSINESS.address}.
        </p>
      </section>
    </PolicyLayout>
  );
}
