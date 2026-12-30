import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AlertCircle, ArrowLeft, CreditCard, Download, RefreshCw, ShoppingBag } from 'lucide-react';
import CustomerRoute from '../components/CustomerRoute';
import OrderStatusTimeline from '../components/OrderStatusTimeline';
import DeliveryBoyAnimation from '../components/DeliveryBoyAnimation';
import CourierTrackingCard from '../components/CourierTrackingCard';
import OrderIdCopy from '../components/OrderIdCopy';
import { useAuth } from '../context/AuthContext';
import apiClient, { getApiErrorMessage, ordersApi } from '../services/api';
import { formatOrderAmount, formatOrderDate, getOrderStatusInfo } from '../utils/orderStatus';
import { startRazorpayCheckout } from '../utils/startRazorpayCheckout';

function getOrderError(error) {
  const status = error?.response?.status;
  if (status === 404) return 'Order not found.';
  if (status === 401 || status === 403) return 'Please sign in again to view this order.';
  if (!error?.response) return 'Unable to reach the order service. Check your connection and retry.';
  return 'This order could not be loaded. Please try again.';
}

function OrderDetailsContent() {
  const { id } = useParams();
  const { user } = useAuth();
  const customerId = String(user?.id ?? '');
  const orderId = String(id ?? '');
  const validOrderId = /^(?:[1-9]\d*|PP-\d{4}-\d+)$/i.test(orderId);
  const [reloadVersion, setReloadVersion] = useState(0);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [retryingPay, setRetryingPay] = useState(false);
  const [payMessage, setPayMessage] = useState('');
  const [request, setRequest] = useState({
    customerId: '',
    orderId: '',
    loading: true,
    order: null,
    error: '',
    refreshError: '',
  });

  useEffect(() => {
    if (!validOrderId) return undefined;
    let active = true;
    ordersApi.getMyOrder(orderId)
      .then((order) => {
        if (!active) return;
        setRequest({
          customerId,
          orderId,
          loading: false,
          order,
          error: '',
          refreshError: '',
        });
      })
      .catch((error) => {
        if (!active) return;
        setRequest((previous) => {
          if (
            previous.customerId === customerId
            && previous.orderId === orderId
            && previous.order
          ) {
            return {
              ...previous,
              loading: false,
              refreshError: 'The latest order update could not be retrieved. The information shown may be out of date.',
            };
          }
          return {
            customerId,
            orderId,
            loading: false,
            order: null,
            error: getOrderError(error),
            refreshError: '',
          };
        });
      });

    return () => {
      active = false;
    };
  }, [customerId, orderId, reloadVersion, validOrderId]);

  // Event-driven refresh: no continuous polling; refresh once when returning to this tab
  useEffect(() => {
    if (!validOrderId) return undefined;
    const refreshOnReturn = () => {
      if (document.visibilityState === 'visible') {
        setReloadVersion((version) => version + 1);
      }
    };
    document.addEventListener('visibilitychange', refreshOnReturn);
    return () => {
      document.removeEventListener('visibilitychange', refreshOnReturn);
    };
  }, [validOrderId]);

  const currentRequest = request.customerId === customerId && request.orderId === orderId;
  const order = currentRequest ? request.order : null;
  const loading = validOrderId && (!currentRequest || (!order && request.loading));
  const error = !validOrderId
    ? 'Order not found.'
    : (!loading && !order && currentRequest ? request.error : '');
  const status = order ? getOrderStatusInfo(order.status) : null;

  const refresh = () => {
    setRequest((previous) => ({ ...previous, loading: true, refreshError: '' }));
    setReloadVersion((version) => version + 1);
  };

  return (
    <section className="min-h-[60vh] atelier-container py-10 sm:py-12">
      <Link to="/my-orders" className="inline-flex items-center gap-2 text-xs font-semibold text-primary hover:underline">
        <ArrowLeft className="h-4 w-4" /> Back to My Orders
      </Link>

      {loading && (
        <div className="mt-6 rounded-2xl border border-surface-container bg-surface-container-low p-8 text-center" role="status">
          <div className="mx-auto h-9 w-9 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          <p className="mt-3 font-headline text-lg text-on-surface">Loading order details...</p>
        </div>
      )}

      {!loading && error && (
        <div className="mt-6 rounded-2xl border border-error/20 bg-error/5 p-6 text-center" role="alert">
          <AlertCircle className="mx-auto h-9 w-9 text-error" />
          <h1 className="mt-3 font-headline text-2xl text-on-surface">Order Not Found</h1>
          <p className="mt-2 text-sm text-on-surface-variant">{error}</p>
          <div className="mt-5 flex flex-wrap justify-center gap-2">
            {validOrderId && (
              <button
                type="button"
                onClick={refresh}
                className="inline-flex items-center gap-2 rounded-lg border border-surface-container px-4 py-2 text-xs font-semibold text-on-surface"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Retry
              </button>
            )}
            <Link to="/my-orders" className="rounded-lg bg-primary px-4 py-2 text-xs font-semibold text-on-primary">
              My Orders
            </Link>
          </div>
        </div>
      )}

      {!loading && order && (
        <>
          <div className="mt-6 flex flex-col gap-4 border-b border-surface-container pb-6 sm:flex-row sm:items-end sm:justify-between">
            <div className="min-w-0">
              <p className="font-label text-xs font-bold uppercase tracking-widest text-primary">Order details</p>
              <div className="mt-1">
                <OrderIdCopy orderId={order.order_number || `PP-${order.id}`} label="Order ID" size="lg" />
              </div>
              <p className="mt-2 text-sm text-on-surface-variant">Placed {formatOrderDate(order.created_at)}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-full px-3 py-1.5 text-xs font-semibold ${status.className}`}>
                {status.label}
              </span>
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
                className="inline-flex items-center gap-1.5 rounded-lg border border-primary/40 bg-primary/8 px-3 py-2 text-xs font-semibold text-primary hover:bg-primary/15 disabled:opacity-50"
              >
                <Download className="h-3.5 w-3.5" />
                {downloadingPdf ? 'Preparing PDF…' : 'Download Invoice PDF'}
              </button>
              <button
                type="button"
                onClick={refresh}
                disabled={request.loading}
                className="inline-flex items-center gap-2 rounded-lg border border-surface-container px-3 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${request.loading ? 'animate-spin' : ''}`} />
                Refresh
              </button>
            </div>
          </div>

          {request.refreshError && currentRequest && (
            <p className="mt-4 rounded-xl border border-error/20 bg-error/5 p-3 text-xs text-error" role="alert">
              {request.refreshError}
            </p>
          )}

          <div className="mt-6">
            <DeliveryBoyAnimation status={order.status} updatedAt={order.latest_status_at || order.updated_at} />
          </div>

          <div className="mt-6 grid gap-5 lg:grid-cols-3">
            <div className="space-y-5 lg:col-span-2">
              <CourierTrackingCard order={order} />
              <section className="rounded-2xl border border-surface-container bg-surface-container-lowest p-4 sm:p-6">
                <h2 className="font-headline text-xl text-on-surface">Purchased posters</h2>
                <div className="mt-3 divide-y divide-surface-container">
                  {(order.items || []).map((item) => {
                    const title = item.poster_title || item.poster_details?.title || 'Poster';
                    const image = item.poster_details?.image_url;
                    const lineTotal = item.line_subtotal ?? Number(item.price) * Number(item.quantity);
                    return (
                      <article key={item.id} className="flex min-w-0 gap-4 py-4 first:pt-1">
                        {image ? (
                          <img
                            src={image}
                            alt={title}
                            className="h-24 w-16 flex-shrink-0 rounded-lg bg-surface-container object-cover"
                            onError={(event) => {
                              event.currentTarget.onerror = null;
                              event.currentTarget.src = '/logo-badge.png';
                            }}
                          />
                        ) : (
                          <div className="flex h-24 w-16 flex-shrink-0 items-center justify-center rounded-lg bg-surface-container text-primary" aria-label="Poster image unavailable">
                            <ShoppingBag className="h-6 w-6" />
                          </div>
                        )}
                        <div className="min-w-0 flex-1">
                          <h3 className="break-words font-medium text-on-surface">{title}</h3>
                          {item.poster_details?.bengali_title && (
                            <p className="mt-0.5 break-words font-bengali text-sm text-on-surface-variant">
                              {item.poster_details.bengali_title}
                            </p>
                          )}
                          <p className="mt-2 text-xs text-on-surface-variant">
                            {item.product_type === 'MERCHANDISE'
                              ? `${item.size || 'Standard'}${item.merchandise_sku ? ` · SKU ${item.merchandise_sku}` : ''} · Quantity ${item.quantity}`
                              : `${item.size}${item.dimensions ? ` (${item.dimensions})` : ''} · ${item.is_framed ? `With Frame (${item.frame_type})` : 'Without Frame'} · Quantity ${item.quantity}`}
                          </p>
                          <div className="mt-1 flex flex-wrap items-center gap-1.5">
                            {item.product_type === 'MERCHANDISE' && (
                              <span className="rounded bg-ink/10 text-ink px-1.5 py-0.2 text-[10px] font-bold">
                                MERCHANDISE
                              </span>
                            )}
                            {item.collection_name && (
                              <span className="rounded bg-purple-100 text-purple-900 px-1.5 py-0.2 text-[10px] font-semibold">
                                Collection: {item.collection_name}
                              </span>
                            )}
                            {item.custom_option_name && (
                              <span className="rounded bg-blue-100 text-blue-900 px-1.5 py-0.2 text-[10px] font-semibold">
                                Option: {item.custom_option_name}
                              </span>
                            )}
                            {item.is_framed && Number(item.frame_price) > 0 && (
                              <span className="rounded bg-surface-container text-on-surface px-1.5 py-0.2 text-[10px] font-semibold">
                                Frame ₹{item.frame_price}
                              </span>
                            )}
                            {item.product_type === 'MERCHANDISE' ? null : item.pricing_mode === 'SPECIAL' ? (
                              <span className="rounded bg-amber-100 text-amber-900 px-1.5 py-0.2 text-[10px] font-semibold">
                                Special Price
                              </span>
                            ) : (
                              <span className="rounded bg-primary/10 text-primary px-1.5 py-0.2 text-[10px] font-semibold">
                                Standard Global
                              </span>
                            )}
                            {item.applied_tier_label && (
                              <span className="text-[11px] font-medium text-primary">
                                Tier applied: {item.applied_tier_label}
                              </span>
                            )}
                          </div>
                          {item.materials_snapshot && (
                            <p className="mt-1 text-[11px] text-on-surface-variant">
                              Materials: {item.materials_snapshot}
                            </p>
                          )}
                          {item.is_bundle && Array.isArray(item.bundle_products_snapshot) && item.bundle_products_snapshot.length > 0 && (
                            <div className="mt-1.5 rounded-lg border border-emerald-200 bg-emerald-50/60 px-2.5 py-1.5 text-[11px]">
                              <p className="font-semibold text-emerald-900">
                                Collection Bundle Includes ({item.bundle_products_snapshot.length} posters):
                              </p>
                              <ul className="mt-0.5 list-disc list-inside text-on-surface-variant">
                                {item.bundle_products_snapshot.map((bp, bi) => (
                                  <li key={`${bp.poster_id || bi}`}>
                                    {bp.title}{bp.bengali_title ? ` (${bp.bengali_title})` : ''}
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                          <div className="mt-2 flex flex-wrap justify-between gap-2 text-xs">
                            <span className="text-on-surface-variant">
                              {item.regular_unit_price && Number(item.regular_unit_price) > Number(item.price) && (
                                <span className="mr-1.5 line-through">{formatOrderAmount(item.regular_unit_price)}</span>
                              )}
                              {formatOrderAmount(item.price)} each
                            </span>
                            <span className="font-semibold text-on-surface">
                              {formatOrderAmount(item.total_price ?? lineTotal)}
                            </span>
                          </div>
                          {Number(item.discount_amount) > 0 && (
                            <p className="mt-1 text-[11px] font-semibold text-emerald-700">
                              Bulk savings: {formatOrderAmount(item.discount_amount)}
                            </p>
                          )}
                        </div>
                      </article>
                    );
                  })}
                </div>
              </section>

              <section className="rounded-2xl border border-surface-container bg-surface-container-lowest p-4 sm:p-6">
                <h2 className="font-headline text-xl text-on-surface">Shipping information</h2>
                <div className="mt-3 space-y-1 break-words text-sm text-on-surface-variant">
                  <p className="font-semibold text-on-surface">{order.full_name}</p>
                  <p>{order.phone}{order.alternate_phone ? ` / ${order.alternate_phone}` : ''}</p>
                  <p>{order.address}</p>
                  <p>{order.city}{order.state ? `, ${order.state}` : ''} · {order.pincode}{order.country ? ` · ${order.country}` : ''}</p>
                </div>
                <p className="mt-2 text-[11px] text-on-surface-variant italic">
                  This delivery address is locked for this order. Contact support if you need help updating it before dispatch.
                </p>
              </section>
            </div>

            <aside className="space-y-5">
              <section className="rounded-2xl border border-surface-container bg-surface-container-low p-4 sm:p-5">
                <h2 className="font-headline text-xl text-on-surface">Order summary</h2>
                <div className="mt-4 space-y-2 border-b border-surface-container pb-4 text-sm">
                  <div className="flex justify-between gap-3"><span>Shipping</span><span>{formatOrderAmount(order.shipping_charge)}</span></div>
                  {Number(order.discount_amount) > 0 && (
                    <div className="flex justify-between gap-3 text-secondary">
                      <span>Discount{order.coupon_code ? ` (${order.coupon_code})` : ''}</span>
                      <span>-{formatOrderAmount(order.discount_amount)}</span>
                    </div>
                  )}
                  <div className="flex justify-between gap-3 border-t border-surface-container pt-2 font-semibold">
                    <span>Order total</span><span>{formatOrderAmount(order.total_amount)}</span>
                  </div>
                </div>
                <div className="mt-3 space-y-1.5 text-xs text-on-surface-variant">
                  <div className="flex justify-between gap-2">
                    <span>Payment Method</span>
                    <span className="font-semibold text-on-surface">
                      {order.payment_method === 'COD' ? 'Cash on Delivery (COD)' : 'Prepaid (Razorpay)'}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span>Payment Status</span>
                    <span className={`font-semibold ${['PAID', 'CAPTURED', 'COLLECTED'].includes(order.payment_status) ? 'text-emerald-700' : 'text-amber-800'}`}>
                      {order.payment_method === 'COD' && order.payment_status === 'PENDING'
                        ? 'Payment Pending – Pay on Delivery'
                        : (order.payment_status_display || order.payment_status || 'Pending')}
                    </span>
                  </div>
                  {order.razorpay_payment_id && (
                    <div className="flex justify-between gap-2">
                      <span>Payment ID</span>
                      <span className="font-mono text-on-surface">{order.razorpay_payment_id}</span>
                    </div>
                  )}
                  {order.razorpay_order_id && (
                    <div className="flex justify-between gap-2">
                      <span>Razorpay Order</span>
                      <span className="font-mono text-on-surface">{order.razorpay_order_id}</span>
                    </div>
                  )}
                </div>
                {payMessage && (
                  <p className="mt-2 rounded-lg bg-surface px-3 py-2 text-[11px] font-medium text-on-surface">{payMessage}</p>
                )}
                {order.payment_method !== 'COD'
                  && ['PENDING', 'FAILED'].includes((order.payment_status || 'PENDING').toUpperCase())
                  && !['CANCELLED', 'REFUNDED'].includes((order.status || '').toUpperCase()) && (
                  <button
                    type="button"
                    disabled={retryingPay}
                    onClick={async () => {
                      setPayMessage('');
                      setRetryingPay(true);
                      await startRazorpayCheckout({
                        api: apiClient,
                        dbOrderId: order.id,
                        customer: {
                          name: order.full_name || user?.fullName || '',
                          email: user?.email || '',
                          contact: order.phone || user?.phone || '',
                        },
                        onSuccess: () => {
                          setRetryingPay(false);
                          setPayMessage('Payment verified successfully!');
                          refresh();
                        },
                        onFailure: (err) => {
                          setRetryingPay(false);
                          setPayMessage(err?.response ? getApiErrorMessage(err) : (err?.message || 'Payment failed. Please retry.'));
                        },
                        onDismiss: () => {
                          setRetryingPay(false);
                        },
                      });
                    }}
                    className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-primary px-4 py-2.5 text-xs font-semibold text-on-primary hover:bg-primary-hover disabled:opacity-50"
                  >
                    <CreditCard className="h-3.5 w-3.5" />
                    {retryingPay ? 'Opening Razorpay…' : 'Retry Payment'}
                  </button>
                )}
                  <Link
                    to="/payment-history"
                    className="mt-2 inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-surface-container bg-surface px-4 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container"
                  >
                    <CreditCard className="h-3.5 w-3.5 text-primary" />
                    View Payment History
                  </Link>
              </section>

              <section className="rounded-2xl border border-surface-container bg-surface-container-lowest p-4 sm:p-5">
                <h2 className="font-headline text-xl text-on-surface">Current fulfilment status</h2>
                <div className="mt-4">
                  <OrderStatusTimeline status={order.status} statusHistory={order.status_history} />
                </div>
                <Link
                  to={`/order-tracking/${order.id}`}
                  className="mt-4 inline-flex w-full items-center justify-center rounded-xl bg-primary px-4 py-3 text-sm font-semibold text-on-primary hover:bg-primary-hover"
                >
                  Track this order
                </Link>
              </section>
            </aside>
          </div>
        </>
      )}
    </section>
  );
}

export default function OrderDetails() {
  return (
    <CustomerRoute>
      <OrderDetailsContent />
    </CustomerRoute>
  );
}
