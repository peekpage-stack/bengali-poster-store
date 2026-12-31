import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Truck, Clock, MapPin, PackageCheck } from 'lucide-react';
import PolicyLayout from '../components/PolicyLayout';
import { OFFICIAL_BUSINESS } from '../utils/businessInfo';
import { siteContentApi } from '../services/api';
import { useShipping } from '../context/ShippingContext';

const SECTIONS = [
  { id: 'charges', label: '1. Shipping Charges Across India' },
  { id: 'delivery-date', label: '2. Expected Delivery Date' },
  { id: 'coverage', label: '3. Delivery Coverage' },
  { id: 'tracking', label: '4. Order Updates & Tracking' },
  { id: 'address', label: '5. Address Accuracy & Failed Delivery' },
  { id: 'damaged-in-transit', label: '6. Damaged or Delayed Shipments' },
];

export default function ShippingPolicy() {
  const { deliveryChargeLabel, shippingInformation, freeShippingEnabled, freeShippingThresholdLabel, estimatedDeliveryDays, ready, replacePlaceholders } = useShipping();
  const [effectiveDate, setEffectiveDate] = useState(OFFICIAL_BUSINESS.effectiveDate);

  useEffect(() => {
    siteContentApi.getBlock('shipping_policy')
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
      title="Shipping & Delivery Policy"
      eyebrow="Shipping Information"
      subtitle="Transparent shipping charges across India, order confirmation timelines, and tracking information for PeekPage poster orders."
      metaDescription={replacePlaceholders(`PeekPage Shipping & Delivery Policy: ${shippingInformation || 'Transparent India-wide shipping.'} Expected delivery date is confirmed and communicated after order confirmation.`)}
      effectiveDate={effectiveDate}
      lastUpdated={effectiveDate}
      sections={SECTIONS}
    >
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="p-5 rounded-2xl bg-primary/5 border border-primary/20 space-y-1.5">
          <div className="flex items-center gap-2 text-primary font-label text-xs uppercase tracking-wider font-bold">
            <Truck className="w-4 h-4" />
            <span>Shipping Charge</span>
          </div>
          <p className="font-headline text-3xl text-on-surface font-semibold">
            {ready ? (deliveryChargeLabel === 'FREE' ? 'FREE' : `${deliveryChargeLabel} Flat`) : '—'}
          </p>
          <p className="text-xs text-on-surface-variant">Across India (INR)</p>
        </div>

        <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container space-y-1.5">
          <div className="flex items-center gap-2 text-primary font-label text-xs uppercase tracking-wider font-bold">
            <Clock className="w-4 h-4" />
            <span>Delivery Date</span>
          </div>
          <p className="text-sm font-semibold text-on-surface leading-snug">
            {OFFICIAL_BUSINESS.deliveryDatePolicy}
          </p>
        </div>
      </div>

      <section id="charges" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">1. Shipping Charges Across India</h2>
        <p>
          {shippingInformation || 'Applicable shipping charges are calculated dynamically by the server and shown clearly in your shopping bag and checkout order summary before you place an order.'}
          {ready && freeShippingEnabled && freeShippingThresholdLabel && freeShippingThresholdLabel !== 'Disabled' && freeShippingThresholdLabel !== 'All orders' ? (
            <> Free shipping automatically applies on orders of <strong>{freeShippingThresholdLabel}</strong> or more.</>
          ) : null}
          {' '}Estimated delivery window: <strong>{estimatedDeliveryDays}</strong>. The exact charge is calculated by the server and shown clearly in your shopping bag and checkout order summary before you place an order.
        </p>
        <p>
          We do not charge hidden handling fees at checkout. All orders ship from our base at <strong>{OFFICIAL_BUSINESS.address}</strong>.
        </p>
      </section>

      <section id="delivery-date" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">2. Expected Delivery Date</h2>
        <div className="p-5 rounded-2xl bg-surface-container-low border border-surface-container flex items-start gap-3">
          <Clock className="w-5 h-5 text-primary shrink-0 mt-0.5" />
          <p className="text-sm text-on-surface font-medium">
            {OFFICIAL_BUSINESS.deliveryDatePolicy}
          </p>
        </div>
        <p>
          Delivery estimates depend on order confirmation, stock availability, and the destination pincode. We prefer to confirm your actual expected delivery date after your order is reviewed rather than quoting an inaccurate guaranteed date upfront.
        </p>
      </section>

      <section id="coverage" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">3. Delivery Coverage</h2>
        <p className="flex items-start gap-2.5">
          <MapPin className="w-4 h-4 text-primary shrink-0 mt-1" />
          <span>
            PeekPage ships orders across serviceable pincodes in <strong>India</strong>. If your location cannot be serviced after you place an order, our support team will contact you promptly to discuss options.
          </span>
        </p>
      </section>

      <section id="tracking" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">4. Order Updates &amp; Tracking</h2>
        <ul className="list-disc pl-5 space-y-1.5">
          <li>You can check your live order status anytime in{' '}
            <Link to="/my-orders" className="text-primary font-semibold hover:underline">My Orders</Link>{' '}
            or on our{' '}
            <Link to="/order-tracking" className="text-primary font-semibold hover:underline">Order Tracking</Link> page.
          </li>
          <li>When your order is dispatched and a courier tracking URL is added by our team, the tracking link will appear directly inside your Order Details page.</li>
          <li>Order status updates may also be sent via your selected transactional email or WhatsApp preferences.</li>
        </ul>
      </section>

      <section id="address" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">5. Address Accuracy &amp; Failed Delivery</h2>
        <p>
          Please double-check your full name, phone number, street address, city, and 6-digit pincode before placing an order. If you notice a mistake in your delivery address, contact us immediately before dispatch at{' '}
          <a href={`mailto:${OFFICIAL_BUSINESS.email}`} className="text-primary font-semibold hover:underline">{OFFICIAL_BUSINESS.email}</a>{' '}
          or via{' '}
          <a href={OFFICIAL_BUSINESS.whatsappUrl} target="_blank" rel="noopener noreferrer" className="text-primary font-semibold hover:underline">WhatsApp ({OFFICIAL_BUSINESS.whatsappDisplay})</a>.
        </p>
      </section>

      <section id="damaged-in-transit" className="scroll-mt-28 space-y-3">
        <h2 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">6. Damaged or Delayed Shipments</h2>
        <p className="flex items-start gap-2.5">
          <PackageCheck className="w-4 h-4 text-primary shrink-0 mt-1" />
          <span>
            If your shipment is delayed beyond the communicated expected delivery date or arrives damaged, please contact our 24/7 support team. For damaged or defective posters, please review our{' '}
            <Link to="/return-refund-policy" className="text-primary font-semibold hover:underline">Return, Refund &amp; Exchange Policy</Link>{' '}
            for the 5-day reporting guidance and unboxing video checklist.
          </span>
        </p>
      </section>
    </PolicyLayout>
  );
}
