import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AlertCircle, CheckCircle2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { ordersApi } from '../services/api';
import { formatOrderAmount, formatOrderDate, getOrderStatusInfo } from '../utils/orderStatus';

export default function OrderConfirmation() {
  const { id } = useParams();
  const { user } = useAuth();
  const customerId = String(user?.id ?? '');
  const validOrderId = /^[1-9]\d*$/.test(String(id ?? ''));
  const [retryVersion, setRetryVersion] = useState(0);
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
        if (active) setResult({ customerId, orderId: String(id), order: result, error: '' });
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
    <section className="min-h-[60vh] page-x mx-auto max-w-4xl py-12 sm:py-16">
      <div className="text-center">
        <CheckCircle2 size={54} className="mx-auto text-secondary" />
        <p className="mt-4 text-xs font-label uppercase tracking-widest text-primary font-bold">Order recorded</p>
        <h1 className="mt-2 font-headline text-3xl sm:text-5xl text-on-surface">Thank you, {order.full_name}</h1>
        <p className="mt-3 text-sm text-on-surface-variant">
          Your order request was saved. No online payment has been taken or confirmed.
        </p>
      </div>

      <div className="mt-8 rounded-2xl border border-surface-container bg-surface-container-low p-5 sm:p-7">
        <div className="grid gap-4 sm:grid-cols-3 text-sm">
          <div><p className="text-xs text-on-surface-variant">Order ID</p><p className="mt-1 font-headline text-2xl">#{order.id}</p></div>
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
                  <p className="text-xs text-on-surface-variant">{item.size} · {item.frame_type} · Qty {item.quantity}</p>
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

      <div className="mt-8 flex flex-wrap justify-center gap-2">
        <Link to={`/my-orders/${order.id}`} className="inline-flex px-6 py-3 rounded-xl border border-surface-container text-on-surface text-sm font-semibold">View details</Link>
        <Link to={`/order-tracking/${order.id}`} className="inline-flex px-6 py-3 rounded-xl border border-surface-container text-on-surface text-sm font-semibold">Track order</Link>
        <Link to="/my-orders" className="inline-flex px-6 py-3 rounded-xl border border-surface-container text-on-surface text-sm font-semibold">My Orders</Link>
        <Link to="/shop" className="inline-flex px-6 py-3 rounded-xl bg-primary text-on-primary text-sm font-semibold">Continue exploring</Link>
      </div>
    </section>
  );
}
