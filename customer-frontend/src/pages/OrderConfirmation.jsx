import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AlertCircle, CheckCircle2, Download, Layers } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import CelebrationOverlay from '../components/CelebrationOverlay';
import OrderIdCopy from '../components/OrderIdCopy';
import { ordersApi } from '../services/api';
import { formatOrderAmount, formatOrderDate, getOrderStatusInfo } from '../utils/orderStatus';

export default function OrderConfirmation() {
  const { id } = useParams();
  const { user } = useAuth();
  const customerId = String(user?.id ?? '');
  const validOrderId = /^(?:[1-9]\d*|PP-\d{4}-\d+)$/i.test(String(id ?? ''));
  const [retryVersion, setRetryVersion] = useState(0);
  const [celebrateKey, setCelebrateKey] = useState(null);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [result, setResult] = useState({
    customerId: '',
    orderId: '',
    order: null,
    error: '',
  });

  useEffect(() => {
    if (!validOrderId) return undefined;
    let active = true;
    ordersApi.getMyOrder(id)
      .then((result) => {
        if (!active) return;
        setResult({ customerId, orderId: String(id), order: result, error: '' });
        try {
          const storageKey = `peekpage_celebrated_order_${result.id}`;
          if (!window.sessionStorage.getItem(storageKey)) {
            window.sessionStorage.setItem(storageKey, '1');
            setCelebrateKey(`order-${result.id}-${Date.now()}`);
          }
        } catch {
          // Ignore storage unavailability
        }
      })
      .catch((requestError) => {
        if (!active) return;
        const status = requestError?.response?.status;
        const error = status === 404
          ? 'Order not found.'
          : status === 401 || status === 403
            ? 'Please sign in again to view this order.'
            : !requestError?.response
              ? 'Unable to reach the order service. Check your connection and retry.'
              : 'Order confirmation could not be loaded.';
        setResult({ customerId, orderId: String(id), order: null, error });
      });
    return () => {
      active = false;
    };
  }, [customerId, id, retryVersion, validOrderId]);

  const requestMatches = result.customerId === customerId && result.orderId === String(id);
  const order = requestMatches ? result.order : null;
  const loading = validOrderId && !requestMatches;
  const error = !validOrderId ? 'Order not found.' : (requestMatches ? result.error : '');

  if (loading) {
    return (
      <div className="min-h-screen py-24 flex items-center justify-center bg-surface">
        <div className="w-10 h-10 border-2 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (error || !order) {
    return (
      <section className="min-h-[60vh] page-x mx-auto max-w-3xl py-16 text-center">
        <AlertCircle size={42} className="mx-auto text-error" />
        <h1 className="mt-4 font-headline text-3xl text-on-surface">Order Not Found</h1>
        <p className="mt-3 text-sm text-on-surface-variant" role="alert">
          {error || 'This order could not be loaded.'}
        </p>
        <div className="mt-6 flex justify-center gap-2">
          {validOrderId && (
            <button
              type="button"
              onClick={() => {
                setResult((previous) => ({ ...previous, orderId: '' }));
                setRetryVersion((version) => version + 1);
              }}
              className="rounded-xl border border-surface-container px-5 py-3 text-sm"
            >
              Retry
            </button>
          )}
          <Link to="/my-orders" className="inline-flex px-5 py-3 rounded-xl bg-primary text-on-primary text-sm">My Orders</Link>
        </div>
      </section>
    );
  }

  const status = getOrderStatusInfo(order.status);

  return (
    <section className="relative min-h-[60vh] page-x mx-auto max-w-4xl py-12 sm:py-16">
      <CelebrationOverlay triggerKey={celebrateKey} type="order" large />
      <div className="text-center animate-hero-rise">
        <CheckCircle2 size={54} className="mx-auto text-secondary animate-emoji-celebrate" />
        <p className="mt-4 text-xs font-label uppercase tracking-widest text-primary font-bold">Order confirmed</p>
        <h1 className="mt-2 font-headline text-3xl sm:text-5xl text-on-surface">
          Your order has been placed successfully!
        </h1>
        <div className="mt-3 flex justify-center">
          <OrderIdCopy orderId={order.order_number || `PP-${order.id}`} size="lg" />
        </div>
        <p className="mt-2 text-sm text-on-surface-variant">
          Thank you, {order.full_name}. No online payment has been collected or confirmed yet.
        </p>
      </div>

      <div className="mt-8 rounded-3xl border border-surface-container bg-surface-container-low p-5 shadow-atelier animate-cart-item-in sm:p-7">
        <div className="grid gap-4 sm:grid-cols-3 text-sm">
          <div><p className="text-xs text-on-surface-variant">Order ID</p><div className="mt-1"><OrderIdCopy orderId={order.order_number || `PP-${order.id}`} label="" /></div></div>
          <div><p className="text-xs text-on-surface-variant">Created</p><p className="mt-1 font-medium">{formatOrderDate(order.created_at)}</p></div>
          <div><p className="text-xs text-on-surface-variant">Status</p><p className="mt-1 font-medium">{status.label}</p></div>
        </div>

        <h2 className="mt-7 border-b border-surface-container pb-2 font-headline text-xl">Items</h2>
        <div className="divide-y divide-surface-container">
          {(order.items || []).map((item) => {
            const title = item.poster_title || item.poster_details?.title || 'Poster';
            const image = item.poster_details?.image_url;
            return (
              <div key={item.id} className="flex items-center gap-3 py-4">
                {image ? (
                  <img
                    src={image}
                    alt={title}
                    className="h-16 w-12 rounded object-cover bg-surface-container"
                    onError={(event) => {
                      event.currentTarget.onerror = null;
                      event.currentTarget.src = '/logo-badge.png';
                    }}
                  />
                ) : (
                  <div className="flex h-16 w-12 items-center justify-center rounded bg-surface-container text-primary" aria-label="Poster image unavailable">
                    <AlertCircle size={18} />
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <p className="break-words font-medium text-on-surface">{title}</p>
                  {item.poster_details?.bengali_title && (
                    <p className="break-words font-bengali text-xs text-on-surface-variant">{item.poster_details.bengali_title}</p>
                  )}
                  <p className="text-xs text-on-surface-variant">
                    {item.size}{item.dimensions ? ` (${item.dimensions})` : ''} · {item.is_framed ? `With Frame (${item.frame_type})` : 'Without Frame'} · Qty {item.quantity}
                  </p>
                  {(item.collection_name || item.custom_option_name || item.materials_snapshot) && (
                    <p className="text-[11px] text-on-surface-variant mt-0.5">
                      {item.collection_name ? `Collection: ${item.collection_name} · ` : ''}
                      {item.custom_option_name ? `Option: ${item.custom_option_name} · ` : ''}
                      {item.materials_snapshot ? `Materials: ${item.materials_snapshot}` : ''}
                    </p>
                  )}
                  {item.is_bundle && Array.isArray(item.bundle_products_snapshot) && item.bundle_products_snapshot.length > 0 && (
                    <div className="mt-1.5 rounded-lg border border-emerald-200 bg-emerald-50/60 px-2.5 py-1.5 text-[11px]">
                      <p className="inline-flex items-center gap-1 font-semibold text-emerald-900">
                        <Layers className="h-3 w-3" /> Bundle Includes ({item.bundle_products_snapshot.length} posters):
                      </p>
                      <ul className="mt-0.5 list-disc list-inside text-on-surface-variant">
                        {item.bundle_products_snapshot.map((bp, bi) => (
                          <li key={`${bp.poster_id || bi}`}>{bp.title}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
                <div className="text-right text-sm">
                  <p>{formatOrderAmount(item.price)} each</p>
                  <p className="font-semibold">{formatOrderAmount(item.line_subtotal ?? Number(item.price) * item.quantity)}</p>
                </div>
              </div>
            );
          })}
        </div>

        <div className="mt-4 space-y-1 border-t border-surface-container pt-4 text-sm">
          <div className="flex justify-between"><span>Shipping</span><span>{formatOrderAmount(order.shipping_charge)}</span></div>
          {Number(order.discount_amount) > 0 && <div className="flex justify-between"><span>Discount{order.coupon_code ? ` (${order.coupon_code})` : ''}</span><span>-{formatOrderAmount(order.discount_amount)}</span></div>}
          <div className="flex justify-between border-t border-surface-container pt-2 font-semibold"><span>Order total (unpaid)</span><span>{formatOrderAmount(order.total_amount)}</span></div>
        </div>

        <div className="mt-6 rounded-xl bg-surface p-4 text-xs text-on-surface-variant">
          <p className="font-semibold text-on-surface">{order.full_name} · {order.phone}</p>
          <p className="mt-1">{order.address}, {order.city} {order.pincode}</p>
        </div>
      </div>

      <div className="mt-8 flex flex-wrap justify-center gap-2.5">
        <button
          type="button"
          disabled={downloadingPdf}
          onClick={async () => {
            setDownloadingPdf(true);
            try {
              await ordersApi.downloadInvoicePdf(order.order_number || order.id, order.order_number || `ORDER-${order.id}`);
            } finally {
              setDownloadingPdf(false);
            }
          }}
          className="btn-atelier-secondary inline-flex items-center gap-2 px-6 py-3 rounded-xl text-sm font-semibold disabled:opacity-50"
        >
          <Download className="h-4 w-4" />
          <span>{downloadingPdf ? 'Preparing PDF…' : 'Download Invoice PDF'}</span>
        </button>
        <Link to={`/my-orders/${encodeURIComponent(order.order_number || order.id)}`} className="btn-atelier-secondary inline-flex px-6 py-3 rounded-xl text-sm font-semibold">View details</Link>
        <Link to={`/order-tracking/${order.id}`} className="btn-atelier-cta inline-flex px-6 py-3 rounded-xl text-sm font-semibold">Track My Order</Link>
        <Link to="/shop" className="btn-atelier-secondary inline-flex px-6 py-3 rounded-xl text-sm font-semibold">Continue Shopping</Link>
      </div>
    </section>
  );
}
