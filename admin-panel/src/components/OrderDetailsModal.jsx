import { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  CreditCard,
  Download,
  ExternalLink,
  FileText,
  MapPin,
  PackageCheck,
  Printer,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldAlert,
  ShoppingBag,
  Truck,
  X,
} from 'lucide-react';
import { adminOrdersApi } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';
import {
  ORDER_STATUS_LABELS,
  PAYMENT_STATUS_LABELS,
  formatAdminOrderAmount,
  formatAdminOrderDate,
} from '../data/orderStatus';
import { StatusBadge, PaymentBadge } from './OrderRow';

function getLoadError(error) {
  if (error.response?.status === 404) return 'This order could not be found.';
  if (error.response?.status === 401 || error.response?.status === 403) {
    return 'Your administrator session is not authorized to view this order.';
  }
  return getApiErrorMessage(error, 'The order details could not be loaded.');
}

export default function OrderDetailsModal({
  orderId,
  reloadVersion,
  onClose,
  onEdit,
  onOrderUpdated,
}) {
  const [order, setOrder] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  // Internal Notes inline editing
  const [internalNotes, setInternalNotes] = useState('');
  const [savingNotes, setSavingNotes] = useState(false);
  const [notesSaved, setNotesSaved] = useState(false);

  // Return request modal inside order details
  const [showReturnModal, setShowReturnModal] = useState(false);
  const [returnReason, setReturnReason] = useState('');
  const [returnSubmitting, setReturnSubmitting] = useState(false);
  const [actionSuccess, setActionSuccess] = useState('');

  // Admin Edit Shipping Address modal
  const [showAddrModal, setShowAddrModal] = useState(false);
  const [addrSaving, setAddrSaving] = useState(false);
  const [addrForm, setAddrForm] = useState({
    full_name: '', phone: '', alternate_phone: '', house_flat: '',
    street_area: '', landmark: '', city: '', district: '', state: '',
    pincode: '', country: 'India', address_type: 'HOME', reason: '',
  });

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    adminOrdersApi
      .getById(orderId)
      .then((data) => {
        if (!active) return;
        setOrder(data);
        setInternalNotes(data.internal_notes || '');
      })
      .catch((requestError) => {
        if (!active) return;
        setError(getLoadError(requestError));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [orderId, reloadVersion, retry]);

  const handleSaveNotes = async () => {
    if (!order) return;
    setSavingNotes(true);
    try {
      const payload = {
        expected_updated_at: order.updated_at,
        internal_notes: internalNotes.trim(),
      };
      const updated = await adminOrdersApi.updateDelivery(order.id, payload);
      setOrder(updated.order);
      setNotesSaved(true);
      setTimeout(() => setNotesSaved(false), 2500);
      onOrderUpdated?.(updated);
    } catch (err) {
      alert(getApiErrorMessage(err, 'Failed to save internal fulfillment notes.'));
    } finally {
      setSavingNotes(false);
    }
  };

  const handleCreateReturn = async (e) => {
    e.preventDefault();
    if (!returnReason.trim()) return;
    setReturnSubmitting(true);
    try {
      await adminOrdersApi.createReturnRequest(order.id, {
        reason: returnReason.trim(),
      });
      setShowReturnModal(false);
      setReturnReason('');
      setActionSuccess('Return request initiated successfully.');
      setTimeout(() => setActionSuccess(''), 3000);
      setRetry((v) => v + 1);
      onOrderUpdated?.();
    } catch (err) {
      alert(getApiErrorMessage(err, 'Failed to create return request.'));
    } finally {
      setReturnSubmitting(false);
    }
  };

  const handleReviewReturn = async (returnId, status, notes = '') => {
    if (!window.confirm(`Are you sure you want to change return status to "${status}"?`)) return;
    try {
      await adminOrdersApi.reviewReturnRequest(returnId, {
        status,
        admin_notes: notes,
      });
      setActionSuccess(`Return request status updated to ${status}.`);
      setTimeout(() => setActionSuccess(''), 3000);
      setRetry((v) => v + 1);
      onOrderUpdated?.();
    } catch (err) {
      alert(getApiErrorMessage(err, 'Failed to update return status.'));
    }
  };

  return (
    <div
      className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-ink/50 p-3 py-6 sm:p-6 backdrop-blur-xs"
      role="presentation"
    >
      <section
        className="my-auto w-full max-w-4xl rounded-xl border border-line bg-white shadow-2xl overflow-hidden"
        role="dialog"
        aria-modal="true"
        aria-labelledby="order-details-title"
      >
        {/* Header */}
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-line bg-sand/20 p-5 sm:p-6">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold uppercase tracking-wide text-terracotta">
                Order Fulfilment
              </span>
              <span className="text-xs text-muted">• #{orderId}</span>
            </div>
            <h2 id="order-details-title" className="font-serif text-2xl font-semibold text-ink mt-0.5">
              {order?.order_number || `Order #${orderId}`}
            </h2>
          </div>

          <div className="flex items-center gap-2.5">
            {order && (
              <>
                <button
                  type="button"
                  onClick={() => adminOrdersApi.downloadInvoicePdf(order.id, order.order_number || `ORDER-${order.id}`)}
                  className="btn btn-outline btn-sm flex items-center gap-1.5"
                  title="Download Non-GST PDF invoice"
                >
                  <Download size={14} /> Download PDF
                </button>
                <button
                  type="button"
                  onClick={() => adminOrdersApi.openInvoicePrint(order.id)}
                  className="btn btn-outline btn-sm flex items-center gap-1.5"
                  title="Generate and print invoice"
                >
                  <Printer size={14} /> Print Invoice
                </button>
                <button
                  type="button"
                  onClick={() => adminOrdersApi.openPackingSlipPrint(order.id)}
                  className="btn btn-outline btn-sm flex items-center gap-1.5"
                  title="Generate warehouse dispatch packing slip"
                >
                  <PackageCheck size={14} /> Packing Slip
                </button>
              </>
            )}
            <button
              type="button"
              className="rounded-lg p-2 text-muted hover:bg-sand transition-colors"
              onClick={onClose}
              aria-label="Close order details"
            >
              <X size={20} />
            </button>
          </div>
        </header>

        {/* Content Body */}
        <div className="max-h-[78vh] overflow-y-auto p-5 sm:p-6 space-y-6">
          {loading && (
            <div className="py-16 text-center text-sm text-muted">
              <div className="inline-block h-8 w-8 animate-spin rounded-full border-3 border-terracotta border-t-transparent" />
              <p className="mt-3">Loading order details & history…</p>
            </div>
          )}

          {!loading && error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
              <p>{error}</p>
              <button
                type="button"
                className="btn btn-outline btn-sm mt-3"
                onClick={() => setRetry((value) => value + 1)}
              >
                <RefreshCw size={14} /> Retry
              </button>
            </div>
          )}

          {actionSuccess && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs font-semibold text-emerald-800 flex items-center gap-2 animate-in fade-in">
              <CheckCircle2 size={16} /> {actionSuccess}
            </div>
          )}

          {!loading && !error && order && (
            <>
              {/* Status and Customer Bar */}
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line bg-paper p-4">
                <div>
                  <p className="font-serif text-base font-semibold text-ink">
                    {order.customer_name || order.full_name}
                  </p>
                  <p className="text-xs text-muted">Recipient: {order.full_name}</p>
                  <p className="break-all text-xs text-muted">{order.customer_email || 'No email registered'}</p>
                  <p className="text-xs text-muted">Phone: {order.phone}</p>
                  <p className="mt-1 text-[11px] text-muted flex items-center gap-1.5">
                    <Clock size={12} /> Placed on {formatAdminOrderDate(order.created_at)}
                  </p>
                </div>

                <div className="text-right space-y-1.5">
                  <div className="flex items-center gap-2 justify-end">
                    <span className="text-xs font-semibold text-muted">Order:</span>
                    <StatusBadge status={order.status} statusDisplay={order.status_display} />
                  </div>
                  <div className="flex items-center gap-2 justify-end">
                    <span className="text-xs font-semibold text-muted">Payment:</span>
                    <PaymentBadge
                      status={order.payment_status}
                      paymentMethod={order.payment_method}
                    />
                  </div>
                  <p className="font-serif text-xl font-bold text-ink pt-1">
                    {formatAdminOrderAmount(order.total_amount)}
                  </p>
                </div>
              </div>

              {/* Items Section */}
              <section className="space-y-2">
                <h3 className="font-serif text-base font-semibold text-ink flex items-center gap-2">
                  <ShoppingBag size={16} className="text-terracotta" /> Purchased Items ({order.items?.length || 0})
                </h3>
                <div className="divide-y divide-line rounded-xl border border-line bg-white overflow-hidden">
                  {(order.items || []).map((item) => (
                    <article
                      key={item.id}
                      className="flex min-w-0 flex-wrap items-center justify-between gap-3 p-3.5 hover:bg-sand/10 transition-colors"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        {item.poster_details?.image_url ? (
                          <img
                            src={item.poster_details.image_url}
                            alt={item.poster_title}
                            className="h-12 w-10 shrink-0 rounded object-cover border border-line"
                          />
                        ) : (
                          <div className="h-12 w-10 shrink-0 rounded bg-sand/60 flex items-center justify-center text-[10px] font-bold text-muted border border-line">
                            Art
                          </div>
                        )}
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-sm text-ink">
                            {item.poster_title || item.poster_details?.title || 'Art Poster'}
                          </p>
                          {item.poster_details?.bengali_title && (
                            <p className="font-bangla text-xs text-terracotta">
                              {item.poster_details.bengali_title}
                            </p>
                          )}
                          <p className="text-xs text-muted mt-0.5">
                            {item.product_type === 'MERCHANDISE'
                              ? <>SKU: <span className="font-mono text-[11px] text-ink">{item.merchandise_sku || item.poster_details?.sku || 'MERCH'}</span> • {item.size || 'Standard'} • Qty {item.quantity}</>
                              : <>SKU: <span className="font-mono text-[11px] text-ink">{item.poster_details?.id ? `PST-${item.poster_details.id}` : 'PST'}</span> • {item.size}{item.dimensions ? ` (${item.dimensions})` : ''} • {item.is_framed ? `With Frame (${item.frame_type})` : 'Without Frame'} • Qty {item.quantity}</>}
                          </p>
                          <div className="flex flex-wrap items-center gap-1.5 mt-0.5">
                            {item.product_type === 'MERCHANDISE' && (
                              <span className="rounded bg-ink/10 text-ink px-1.5 py-0.2 text-[10px] font-bold">
                                MERCHANDISE
                              </span>
                            )}
                            {item.is_bundle && (
                              <span className="rounded bg-emerald-100 text-emerald-900 px-1.5 py-0.2 text-[10px] font-bold">
                                Collection Bundle ({item.bundle_item_count || (item.bundle_products_snapshot?.length || 0)} posters)
                              </span>
                            )}
                            {item.pricing_source === 'COLLECTION' && (
                              <span className="rounded bg-purple-100 text-purple-900 px-1.5 py-0.2 text-[10px] font-bold">
                                Collection: {item.collection_name || 'Special'}
                              </span>
                            )}
                            {item.custom_option_name && (
                              <span className="rounded bg-blue-100 text-blue-900 px-1.5 py-0.2 text-[10px] font-bold">
                                Option: {item.custom_option_name}
                              </span>
                            )}
                            {item.is_framed && Number(item.frame_price) > 0 && (
                              <span className="rounded bg-stone-100 text-stone-800 px-1.5 py-0.2 text-[10px] font-semibold">
                                Frame ₹{item.frame_price}
                              </span>
                            )}
                            {item.pricing_profile_name && (
                              <span className="rounded bg-linen text-ink px-1.5 py-0.2 text-[10px] border border-line">
                                Profile: {item.pricing_profile_name}
                              </span>
                            )}
                            {item.pricing_mode === 'SPECIAL' ? (
                              <span className="rounded bg-amber-100 text-amber-900 px-1.5 py-0.2 text-[10px] font-bold">
                                Special Price
                              </span>
                            ) : (
                              <span className="rounded bg-terracotta-tint text-terracotta-dark px-1.5 py-0.2 text-[10px] font-semibold">
                                Standard Global
                              </span>
                            )}
                            {item.applied_tier_label && (
                              <span className="text-[11px] font-medium text-terracotta">
                                Applied Tier: {item.applied_tier_label}
                              </span>
                            )}
                          </div>
                          {item.materials_snapshot && (
                            <p className="text-[10px] text-muted mt-0.5">Materials: {item.materials_snapshot}</p>
                          )}
                          {item.is_bundle && Array.isArray(item.bundle_products_snapshot) && item.bundle_products_snapshot.length > 0 && (
                            <div className="mt-1.5 rounded-md border border-line/70 bg-paper px-2.5 py-1.5 text-[11px]">
                              <p className="font-semibold text-ink mb-1">Included Posters in Bundle:</p>
                              <ul className="space-y-0.5 text-muted list-disc list-inside">
                                {item.bundle_products_snapshot.map((bp, bpIdx) => (
                                  <li key={`${bp.poster_id || bpIdx}`}>
                                    <span className="text-ink font-medium">{bp.title}</span>
                                    {bp.bengali_title ? ` (${bp.bengali_title})` : ''}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                        </div>
                      </div>

                      <div className="text-right text-xs">
                        {item.regular_unit_price && Number(item.regular_unit_price) > Number(item.price) && (
                          <p className="text-[11px] line-through text-muted">
                            {formatAdminOrderAmount(item.regular_unit_price)} regular
                          </p>
                        )}
                        <p className="text-muted">{formatAdminOrderAmount(item.price)} each</p>
                        <p className="font-semibold text-ink text-sm">
                          {formatAdminOrderAmount(item.total_price ?? item.line_subtotal)}
                        </p>
                        {Number(item.discount_amount) > 0 && (
                          <p className="text-[11px] font-semibold text-emerald-700">
                            Bulk savings: {formatAdminOrderAmount(item.discount_amount)}
                          </p>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              </section>

              {/* Pricing Breakdown Card */}
              <section className="rounded-xl border border-line bg-sand/20 p-4">
                <h3 className="font-serif text-sm font-semibold text-ink mb-3 flex items-center gap-2">
                  <CreditCard size={15} className="text-terracotta" /> Pricing & Payment Breakdown
                </h3>
                <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
                  <div className="rounded-lg border border-line/60 bg-white p-2.5">
                    <span className="text-muted block text-[11px]">Items Subtotal</span>
                    <span className="font-semibold text-ink text-sm">
                      {formatAdminOrderAmount(
                        order.pricing_breakdown?.subtotal ||
                        (order.items || []).reduce((acc, i) => acc + Number(i.line_subtotal || 0), 0)
                      )}
                    </span>
                  </div>

                  <div className="rounded-lg border border-line/60 bg-white p-2.5">
                    <span className="text-muted block text-[11px]">Discounts {order.coupon_code ? `(${order.coupon_code})` : ''}</span>
                    <span className="font-semibold text-emerald-700 text-sm">
                      -{formatAdminOrderAmount(order.discount_amount || 0)}
                    </span>
                    {Number(order.pricing_breakdown?.bulk_savings) > 0 && (
                      <span className="block text-[10px] font-medium text-emerald-700 mt-0.5">
                        Bulk saved: {formatAdminOrderAmount(order.pricing_breakdown.bulk_savings)}
                      </span>
                    )}
                  </div>

                  <div className="rounded-lg border border-line/60 bg-white p-2.5">
                    <span className="text-muted block text-[11px]">Shipping Charge</span>
                    <span className="font-semibold text-ink text-sm">
                      {Number(order.shipping_charge) > 0 ? formatAdminOrderAmount(order.shipping_charge) : 'Free'}
                    </span>
                  </div>

                  <div className="rounded-lg border border-line/60 bg-white p-2.5">
                    <span className="text-muted block text-[11px]">Tax / VAT</span>
                    <span className="font-semibold text-ink text-sm">
                      {formatAdminOrderAmount(order.tax_amount || 0)}
                    </span>
                  </div>

                  <div className="rounded-lg border border-ink/20 bg-ink p-2.5 text-linen">
                    <span className="text-linen/70 block text-[11px]">Final Total</span>
                    <span className="font-bold text-sm text-linen">
                      {formatAdminOrderAmount(order.total_amount)}
                    </span>
                  </div>
                </div>
              </section>

              {/* Addresses & Fulfillment Details Grid */}
              <div className="grid gap-5 md:grid-cols-2">
                {/* Shipping & Billing Address */}
                <section className="space-y-3">
                  <div className="rounded-xl border border-line bg-white p-4">
                    <div className="flex items-center justify-between gap-2 mb-2">
                      <h3 className="font-serif text-sm font-semibold text-ink flex items-center gap-1.5">
                        <MapPin size={15} className="text-terracotta" /> Shipping Address (Snapshot)
                      </h3>
                      <button
                        type="button"
                        onClick={() => {
                          const snap = order.shipping_snapshot;
                          setAddrForm({
                            full_name: snap?.full_name || order.full_name || '',
                            phone: snap?.phone || order.phone || '',
                            alternate_phone: snap?.alternate_phone || order.alternate_phone || '',
                            house_flat: snap?.house_flat || order.house_flat || '',
                            street_area: snap?.street_area || order.address || '',
                            landmark: snap?.landmark || order.landmark || '',
                            city: snap?.city || order.city || '',
                            district: snap?.district || order.district || '',
                            state: snap?.state || order.state || '',
                            pincode: snap?.pincode || order.pincode || '',
                            country: snap?.country || order.country || 'India',
                            address_type: snap?.address_type || order.address_type || 'HOME',
                            reason: '',
                          });
                          setShowAddrModal(true);
                        }}
                        className="btn btn-outline btn-sm !h-7 text-[11px]"
                      >
                        Edit Address
                      </button>
                    </div>
                    <div className="text-xs text-ink/90 leading-relaxed space-y-0.5">
                      <p className="font-semibold text-ink">{order.full_name} {order.address_type && <span className="ml-1 rounded bg-linen px-1.5 py-0.2 text-[10px] border border-line">{order.address_type}</span>}</p>
                      <p>{order.phone}{order.alternate_phone ? ` / ${order.alternate_phone}` : ''}</p>
                      <p>{order.address}</p>
                      <p className="font-medium text-muted">{order.city}{order.state ? `, ${order.state}` : ''} · {order.pincode} · {order.country || 'India'}</p>
                    </div>
                    {order.address_change_history?.length > 0 && (
                      <div className="mt-3 pt-2.5 border-t border-line/60 space-y-1.5">
                        <p className="text-[10px] font-bold uppercase tracking-wider text-muted">
                          Address Change History ({order.address_change_history.length})
                        </p>
                        {order.address_change_history.map((h) => (
                          <div key={h.id} className="rounded bg-sand/30 p-2 text-[11px]">
                            <p className="font-semibold text-ink">
                              Updated by {h.changed_by} · {formatAdminOrderDate(h.changed_at)}
                            </p>
                            {h.reason && <p className="text-muted">Reason: {h.reason}</p>}
                            <p className="text-[10px] text-muted mt-0.5">
                              From: {h.previous_address?.formatted_address || h.previous_address?.street_area}, {h.previous_address?.city} {h.previous_address?.pincode}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {order.billing_address && (
                    <div className="rounded-xl border border-line bg-white p-4">
                      <h3 className="font-serif text-sm font-semibold text-ink flex items-center gap-1.5 mb-2">
                        <FileText size={15} className="text-terracotta" /> Billing Address
                      </h3>
                      <p className="text-xs text-ink/80 leading-relaxed">{order.billing_address}</p>
                    </div>
                  )}
                </section>

                {/* Delivery & Logistics Details */}
                <section className="rounded-xl border border-line bg-white p-4 space-y-2.5">
                  <h3 className="font-serif text-sm font-semibold text-ink flex items-center gap-1.5 mb-2">
                    <Truck size={15} className="text-terracotta" /> Courier & Fulfilment Details
                  </h3>
                  <div className="text-xs space-y-2">
                    <div className="flex justify-between border-b border-line/40 py-1">
                      <span className="text-muted">Courier Provider:</span>
                      <span className="font-semibold text-ink">{order.courier_name || 'Not assigned'}</span>
                    </div>
                    <div className="flex justify-between border-b border-line/40 py-1">
                      <span className="text-muted">AWB / Tracking Number:</span>
                      <span className="font-mono font-semibold text-ink">
                        {order.tracking_number || 'Not assigned'}
                      </span>
                    </div>
                    {order.tracking_url && (
                      <div className="py-1">
                        <a
                          href={order.tracking_url}
                          target="_blank"
                          rel="noreferrer"
                          className="link-arrow text-xs flex items-center gap-1"
                        >
                          Track on Courier Portal <ExternalLink size={12} />
                        </a>
                      </div>
                    )}
                    {order.delivery_notes && (
                      <div className="border-t border-line/40 pt-2">
                        <span className="text-muted block text-[11px]">Customer Delivery Note:</span>
                        <p className="text-ink mt-0.5 bg-sand/30 p-2 rounded">{order.delivery_notes}</p>
                      </div>
                    )}
                    {order.cancellation_reason && (
                      <div className="rounded border border-red-200 bg-red-50 p-2 text-xs text-red-900 mt-2">
                        <span className="font-semibold block">Cancellation Reason:</span>
                        <p className="mt-0.5">{order.cancellation_reason}</p>
                        {order.cancelled_at && (
                          <p className="text-[10px] text-red-700 mt-1">
                            Cancelled at: {formatAdminOrderDate(order.cancelled_at)}
                          </p>
                        )}
                      </div>
                    )}
                  </div>
                </section>
              </div>

              {/* Read-only Purchase Consent & Terms Acceptance Record */}
              <section className="rounded-xl border border-line bg-white p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-serif text-sm font-semibold text-ink flex items-center gap-1.5">
                    <ShieldAlert size={15} className="text-terracotta" /> Purchase Consent &amp; Terms Acceptance
                  </h3>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold border ${
                      order.terms_acceptance?.accepted
                        ? 'bg-emerald-100 text-emerald-800 border-emerald-200'
                        : 'bg-amber-100 text-amber-800 border-amber-300'
                    }`}
                  >
                    {order.terms_acceptance?.accepted ? 'Consent Accepted: Yes' : 'Consent Accepted: No'}
                  </span>
                </div>
                {order.terms_acceptance?.accepted ? (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
                      <div className="rounded-lg bg-sand/25 border border-line/60 p-2.5">
                        <span className="text-muted block text-[11px]">Order ID</span>
                        <span className="font-mono font-semibold text-ink">{order.order_number || `#${order.id}`}</span>
                      </div>
                      <div className="rounded-lg bg-sand/25 border border-line/60 p-2.5">
                        <span className="text-muted block text-[11px]">Status</span>
                        <span className="font-semibold text-emerald-800">Yes (Verified at Checkout)</span>
                      </div>
                      <div className="rounded-lg bg-sand/25 border border-line/60 p-2.5">
                        <span className="text-muted block text-[11px]">Terms Version</span>
                        <span className="font-mono font-semibold text-ink break-all">
                          {order.terms_acceptance.policy_version || '—'}
                        </span>
                      </div>
                      <div className="rounded-lg bg-sand/25 border border-line/60 p-2.5">
                        <span className="text-muted block text-[11px]">Acceptance Timestamp</span>
                        <span className="font-semibold text-ink">
                          {formatAdminOrderDate(order.terms_acceptance.accepted_at)}
                        </span>
                      </div>
                    </div>
                    {order.terms_acceptance.consent_text && (
                      <div className="rounded-lg bg-sand/20 border border-line/60 p-2.5 text-xs">
                        <span className="text-muted block text-[10px] font-bold uppercase tracking-wider mb-1">Exact Consent Wording Accepted (Read-Only)</span>
                        <p className="text-ink whitespace-pre-line">{order.terms_acceptance.consent_text}</p>
                      </div>
                    )}
                  </>
                ) : (
                  <p className="text-xs text-muted">
                    No Purchase Consent / Terms acceptance record exists for this historical order. This record is read-only and cannot be modified.
                  </p>
                )}
              </section>

              {/* Invoice Information */}
              <section className="rounded-xl border border-line bg-white p-4">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                  <h3 className="font-serif text-sm font-semibold text-ink flex items-center gap-1.5">
                    <FileText size={15} className="text-terracotta" /> Invoice Information (Non-GST)
                  </h3>
                  <button
                    type="button"
                    onClick={() => adminOrdersApi.downloadInvoicePdf(order.id, order.order_number || `ORDER-${order.id}`)}
                    className="btn btn-outline btn-sm flex items-center gap-1.5"
                  >
                    <Download size={13} /> Download Invoice PDF
                  </button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  <div className="rounded-lg bg-sand/25 border border-line/60 p-2.5">
                    <span className="text-muted block text-[11px]">Invoice Number</span>
                    <span className="font-mono font-semibold text-ink">{order.invoice_number || 'Generated on first download'}</span>
                  </div>
                  <div className="rounded-lg bg-sand/25 border border-line/60 p-2.5">
                    <span className="text-muted block text-[11px]">Generation Date</span>
                    <span className="font-semibold text-ink">{order.invoice_generated_at ? formatAdminOrderDate(order.invoice_generated_at) : 'Not generated yet'}</span>
                  </div>
                  <div className="rounded-lg bg-sand/25 border border-line/60 p-2.5">
                    <span className="text-muted block text-[11px]">Availability</span>
                    <span className="font-semibold text-emerald-800">Available (PDF / HTML)</span>
                  </div>
                </div>
              </section>

              {/* Internal Notes Section */}
              <section className="rounded-xl border border-line bg-white p-4">
                <div className="flex items-center justify-between mb-2">
                  <h3 className="font-serif text-sm font-semibold text-ink flex items-center gap-1.5">
                    <FileText size={15} className="text-terracotta" /> Internal Fulfilment Notes
                  </h3>
                  {notesSaved && (
                    <span className="text-xs font-semibold text-emerald-600 flex items-center gap-1 animate-in fade-in">
                      <CheckCircle2 size={13} /> Notes saved
                    </span>
                  )}
                </div>
                <p className="text-xs text-muted mb-2">Private warehouse and packaging notes visible only to admins.</p>
                <textarea
                  value={internalNotes}
                  onChange={(e) => setInternalNotes(e.target.value)}
                  placeholder="e.g. Verified print quality, packed in rigid cylinder with bubble-wrap..."
                  rows={3}
                  className="field"
                />
                <div className="mt-2 flex justify-end">
                  <button
                    type="button"
                    onClick={handleSaveNotes}
                    disabled={savingNotes}
                    className="btn btn-ink btn-sm flex items-center gap-1.5"
                  >
                    <Save size={13} /> {savingNotes ? 'Saving...' : 'Save Notes'}
                  </button>
                </div>
              </section>

              {/* Return Requests Section */}
              <section className="rounded-xl border border-line bg-white p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-serif text-sm font-semibold text-ink flex items-center gap-1.5">
                    <RotateCcw size={15} className="text-terracotta" /> Return Request Management
                  </h3>
                  <button
                    type="button"
                    onClick={() => setShowReturnModal(true)}
                    className="btn btn-outline btn-sm text-xs"
                  >
                    + Initiate Return Request
                  </button>
                </div>

                {order.return_requests && order.return_requests.length > 0 ? (
                  <div className="divide-y divide-line rounded-lg border border-line text-xs">
                    {order.return_requests.map((ret) => (
                      <div key={ret.id} className="p-3 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-ink">Return #{ret.id}</span>
                          <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            ret.status === 'COMPLETED'
                              ? 'bg-emerald-100 text-emerald-800'
                              : ret.status === 'REJECTED'
                              ? 'bg-red-100 text-red-800'
                              : 'bg-amber-100 text-amber-800'
                          }`}>
                            {ret.status_display || ret.status}
                          </span>
                        </div>
                        <p><span className="text-muted">Reason:</span> {ret.reason}</p>
                        {ret.admin_notes && <p><span className="text-muted">Admin Note:</span> {ret.admin_notes}</p>}
                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-line/40">
                          <span className="text-muted text-[11px]">
                            Requested: {new Date(ret.requested_at).toLocaleDateString('en-GB')}
                          </span>
                          <div className="flex items-center gap-1.5">
                            {ret.status === 'PENDING' && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => handleReviewReturn(ret.id, 'APPROVED')}
                                  className="btn btn-outline btn-sm text-emerald-700 py-0.5 h-7 text-[11px]"
                                >
                                  Approve
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleReviewReturn(ret.id, 'REJECTED')}
                                  className="btn btn-outline btn-sm text-danger py-0.5 h-7 text-[11px]"
                                >
                                  Reject
                                </button>
                              </>
                            )}
                            {ret.status === 'APPROVED' && (
                              <button
                                type="button"
                                onClick={() => handleReviewReturn(ret.id, 'ITEMS_RECEIVED')}
                                className="btn btn-outline btn-sm text-indigo-700 py-0.5 h-7 text-[11px]"
                              >
                                Mark Items Received
                              </button>
                            )}
                            {ret.status === 'ITEMS_RECEIVED' && (
                              <button
                                type="button"
                                onClick={() => handleReviewReturn(ret.id, 'COMPLETED')}
                                className="btn btn-ink btn-sm py-0.5 h-7 text-[11px]"
                              >
                                Complete & Refund
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-muted bg-sand/20 p-3 rounded-lg text-center">
                    No return requests have been submitted for this order.
                  </p>
                )}
              </section>

              {/* Status History Timeline */}
              <section className="space-y-2">
                <h3 className="font-serif text-sm font-semibold text-ink flex items-center gap-1.5">
                  <Clock size={15} className="text-terracotta" /> Verified Status History
                </h3>
                {order.status_history?.length ? (
                  <ol className="divide-y divide-line rounded-xl border border-line bg-white text-xs">
                    {order.status_history.map((event) => (
                      <li key={event.id} className="p-3 space-y-1">
                        <div className="flex flex-wrap justify-between gap-2">
                          <span className="font-semibold text-ink">
                            {event.previous_status
                              ? `${ORDER_STATUS_LABELS[event.previous_status] || event.previous_status} → ${ORDER_STATUS_LABELS[event.new_status] || event.new_status}`
                              : ORDER_STATUS_LABELS[event.new_status] || event.new_status}
                          </span>
                          <time className="text-muted">{formatAdminOrderDate(event.changed_at)}</time>
                        </div>
                        <p className="text-muted text-[11px]">
                          By {event.actor_type === 'ADMIN' ? `Administrator ${event.changed_by}` : event.actor_type}
                        </p>
                        {event.customer_visible_note && (
                          <p className="mt-1 text-ink bg-sand/30 p-2 rounded">{event.customer_visible_note}</p>
                        )}
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="rounded-lg bg-paper p-3 text-xs text-muted">
                    No historical status events recorded.
                  </p>
                )}
              </section>

              {/* Footer Actions */}
              <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-4">
                {order.status !== 'CANCELLED' && order.status !== 'REFUNDED' && (
                  <button
                    type="button"
                    className="btn btn-primary btn-sm"
                    onClick={() => onEdit(order)}
                  >
                    Update Fulfilment / Status
                  </button>
                )}
                <button type="button" className="btn btn-outline btn-sm" onClick={onClose}>
                  Close
                </button>
              </div>
            </>
          )}
        </div>

        {/* Modal for Admin Editing Order Shipping Address */}
        {showAddrModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/60 p-4 overflow-y-auto">
            <div className="w-full max-w-lg rounded-xl border border-line bg-white p-5 shadow-2xl space-y-4">
              <div className="flex items-center justify-between border-b border-line pb-3">
                <h4 className="font-serif text-base font-semibold text-ink">Edit Order Shipping Address</h4>
                <button type="button" onClick={() => setShowAddrModal(false)} className="text-muted hover:text-ink">
                  <X size={18} />
                </button>
              </div>
              <p className="text-xs text-muted bg-amber-50 border border-amber-200 rounded-lg p-2.5">
                This updates <strong>Order #{order.id} only</strong> and records an audit log. It does NOT modify the customer&apos;s saved address book.
              </p>
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (!window.confirm(`Confirm updating shipping address for Order #${order.id}?`)) return;
                  setAddrSaving(true);
                  try {
                    const res = await adminOrdersApi.updateShippingAddress(order.id, addrForm);
                    setOrder(res.order);
                    setShowAddrModal(false);
                    setActionSuccess('Order shipping address updated and logged.');
                    setTimeout(() => setActionSuccess(''), 3000);
                    onOrderUpdated?.(res);
                  } catch (err) {
                    alert(getApiErrorMessage(err, 'Could not update shipping address.'));
                  } finally {
                    setAddrSaving(false);
                  }
                }}
                className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs"
              >
                <div>
                  <label className="label">Full Name *</label>
                  <input required className="field !h-8 text-xs" value={addrForm.full_name} onChange={(e) => setAddrForm((c) => ({ ...c, full_name: e.target.value }))} />
                </div>
                <div>
                  <label className="label">Phone *</label>
                  <input required className="field !h-8 text-xs" value={addrForm.phone} onChange={(e) => setAddrForm((c) => ({ ...c, phone: e.target.value }))} />
                </div>
                <div>
                  <label className="label">House / Flat</label>
                  <input className="field !h-8 text-xs" value={addrForm.house_flat} onChange={(e) => setAddrForm((c) => ({ ...c, house_flat: e.target.value }))} />
                </div>
                <div>
                  <label className="label">Landmark</label>
                  <input className="field !h-8 text-xs" value={addrForm.landmark} onChange={(e) => setAddrForm((c) => ({ ...c, landmark: e.target.value }))} />
                </div>
                <div className="sm:col-span-2">
                  <label className="label">Street / Area *</label>
                  <input required className="field !h-8 text-xs" value={addrForm.street_area} onChange={(e) => setAddrForm((c) => ({ ...c, street_area: e.target.value }))} />
                </div>
                <div>
                  <label className="label">City *</label>
                  <input required className="field !h-8 text-xs" value={addrForm.city} onChange={(e) => setAddrForm((c) => ({ ...c, city: e.target.value }))} />
                </div>
                <div>
                  <label className="label">State</label>
                  <input className="field !h-8 text-xs" value={addrForm.state} onChange={(e) => setAddrForm((c) => ({ ...c, state: e.target.value }))} />
                </div>
                <div>
                  <label className="label">PIN Code *</label>
                  <input required className="field !h-8 text-xs" value={addrForm.pincode} onChange={(e) => setAddrForm((c) => ({ ...c, pincode: e.target.value }))} />
                </div>
                <div>
                  <label className="label">Alternate Phone</label>
                  <input className="field !h-8 text-xs" value={addrForm.alternate_phone} onChange={(e) => setAddrForm((c) => ({ ...c, alternate_phone: e.target.value }))} />
                </div>
                <div className="sm:col-span-2">
                  <label className="label">Reason for Change (Audit Log)</label>
                  <input className="field !h-8 text-xs" placeholder="e.g. Customer requested correction before dispatch" value={addrForm.reason} onChange={(e) => setAddrForm((c) => ({ ...c, reason: e.target.value }))} />
                </div>
                <div className="sm:col-span-2 flex justify-end gap-2 pt-2">
                  <button type="button" onClick={() => setShowAddrModal(false)} className="btn btn-outline btn-sm">Cancel</button>
                  <button type="submit" disabled={addrSaving} className="btn btn-primary btn-sm">
                    {addrSaving ? 'Saving…' : 'Confirm & Save Address'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* Modal for Creating Return Request */}
        {showReturnModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/60 p-4">
            <div className="w-full max-w-md rounded-xl border border-line bg-white p-5 shadow-2xl animate-in fade-in">
              <div className="flex items-center justify-between border-b border-line pb-3">
                <h4 className="font-serif text-base font-semibold text-ink">Initiate Return Request</h4>
                <button type="button" onClick={() => setShowReturnModal(false)} className="text-muted hover:text-ink">
                  <X size={18} />
                </button>
              </div>
              <form onSubmit={handleCreateReturn} className="mt-4 space-y-4">
                <div>
                  <label className="label">Return Reason <span className="text-danger">*</span></label>
                  <textarea
                    value={returnReason}
                    onChange={(e) => setReturnReason(e.target.value)}
                    placeholder="Specify customer reason for returning poster..."
                    rows={3}
                    className="field"
                    required
                  />
                </div>
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowReturnModal(false)}
                    className="btn btn-outline btn-sm"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={returnSubmitting}
                    className="btn btn-primary btn-sm"
                  >
                    {returnSubmitting ? 'Submitting...' : 'Submit Request'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
