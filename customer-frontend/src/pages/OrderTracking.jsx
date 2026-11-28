import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Copy, Package, RefreshCw, Truck } from 'lucide-react';
import CustomerRoute from '../components/CustomerRoute';
import OrderStatusTimeline from '../components/OrderStatusTimeline';
import { useAuth } from '../context/AuthContext';
import { ordersApi } from '../services/api';
import { formatOrderAmount, formatOrderDate, getOrderStatusInfo } from '../utils/orderStatus';

function getOrderError(error) {
  const status = error?.response?.status;
  if (status === 404) return 'Order not found.';
  if (status === 401 || status === 403) return 'Please sign in again to view this order.';
  if (!error?.response) return 'Unable to reach the order service. Check your connection and retry.';
  return 'This order could not be loaded. Please try again.';
}

function TrackingIndex() {
  return (
    <section className="min-h-[55vh] page-x mx-auto flex max-w-3xl items-center justify-center py-12">
      <div className="w-full rounded-3xl border border-surface-container bg-surface-container-low p-7 text-center sm:p-10">
        <Package className="mx-auto h-11 w-11 text-primary" />
        <p className="mt-4 font-label text-xs font-bold uppercase tracking-widest text-primary">Order tracking</p>
        <h1 className="mt-2 font-headline text-3xl text-on-surface">Choose an order to track</h1>
        <p className="mx-auto mt-3 max-w-lg text-sm text-on-surface-variant">
          Tracking is available only for orders in your signed-in account. Select one from your order history.
        </p>
        <Link
          to="/my-orders"
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-3 text-sm font-semibold text-on-primary hover:bg-primary-hover"
        >
          View My Orders
        </Link>
      </div>
    </section>
  );
}

function TrackingDetails({ id }) {
  const { user } = useAuth();
  const customerId = String(user?.id ?? '');
  const orderId = String(id ?? '');
  const validOrderId = /^[1-9]\d*$/.test(orderId);
  const [reloadVersion, setReloadVersion] = useState(0);
  const [copyMessage, setCopyMessage] = useState('');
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
              refreshError: 'The latest tracking update could not be retrieved. The information shown may be out of date.',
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

  const currentRequest = request.customerId === customerId && request.orderId === orderId;
  const order = currentRequest ? request.order : null;
  const loading = validOrderId && (!currentRequest || (!order && request.loading));
  const error = !validOrderId
    ? 'Order not found.'
    : (!loading && !order && currentRequest ? request.error : '');
  const status = order ? getOrderStatusInfo(order.status) : null;

  const refresh = () => {
    setCopyMessage('');
    setRequest((previous) => ({ ...previous, loading: true, refreshError: '' }));
    setReloadVersion((version) => version + 1);
  };

  const copyTrackingNumber = async () => {
    if (!order?.tracking_number) return;
    try {
      await navigator.clipboard.writeText(order.tracking_number);
      setCopyMessage('Tracking number copied.');
    } catch {
      setCopyMessage('Could not copy the tracking number on this device.');
    }
  };

  return (
    <section className="min-h-[60vh] page-x mx-auto max-w-6xl py-10 sm:py-14">
      <Link to={`/my-orders/${orderId}`} className="inline-flex items-center gap-2 text-xs font-semibold text-primary hover:underline">
        <ArrowLeft className="h-4 w-4" /> Back to order details
      </Link>

      {loading && (
        <div className="mt-6 rounded-2xl border border-surface-container bg-surface-container-low p-8 text-center" role="status">
          <div className="mx-auto h-9 w-9 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          <p className="mt-3 font-headline text-lg text-on-surface">Loading current order status...</p>
        </div>
      )}

      {!loading && error && (
        <div className="mt-6 rounded-2xl border border-error/20 bg-error/5 p-6 text-center" role="alert">
          <h1 className="font-headline text-2xl text-on-surface">Order Not Found</h1>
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
          <header className="mt-6 flex flex-col gap-4 border-b border-surface-container pb-6 sm:flex-row sm:items-end sm:justify-between">
            <div className="min-w-0">
              <p className="font-label text-xs font-bold uppercase tracking-widest text-primary">Order tracking</p>
              <h1 className="mt-1 break-words font-headline text-3xl text-on-surface sm:text-4xl">Order #{order.id}</h1>
              <p className="mt-2 text-sm text-on-surface-variant">Placed {formatOrderDate(order.created_at)}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-full px-3 py-1.5 text-xs font-semibold ${status.className}`}>
                {status.label}
              </span>
              <button
                type="button"
                onClick={refresh}
                disabled={request.loading}
                className="inline-flex items-center gap-2 rounded-lg border border-surface-container px-3 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${request.loading ? 'animate-spin' : ''}`} />
                Refresh status
              </button>
            </div>
          </header>

          {request.refreshError && currentRequest && (
            <p className="mt-4 rounded-xl border border-error/20 bg-error/5 p-3 text-xs text-error" role="alert">
              {request.refreshError}
            </p>
          )}

          <div className="mt-6 grid items-start gap-6 lg:grid-cols-12">
            <div className="space-y-6 lg:col-span-7">
              <section className="rounded-3xl border border-surface-container bg-surface-container-lowest p-5 shadow-subtle sm:p-7">
                <div className="flex items-center gap-2 border-b border-surface-container pb-4">
                  <Truck className="h-5 w-5 text-primary" />
                  <h2 className="font-headline text-xl font-semibold text-on-surface">Fulfilment status</h2>
                </div>
                <div className="mt-4">
                  <OrderStatusTimeline status={order.status} statusHistory={order.status_history} />
                </div>
                <p className="mt-4 text-xs text-on-surface-variant">
                  Status was last retrieved from your order record. No live courier location or delivery estimate is available.
                </p>
              </section>

              <section className="rounded-3xl border border-surface-container bg-surface-container-lowest p-5 shadow-subtle sm:p-7">
                <h2 className="font-headline text-xl font-semibold text-on-surface">Courier details</h2>
                <div className="mt-4 space-y-4 text-sm">
                  <div>
                    <p className="text-xs text-on-surface-variant">Courier partner</p>
                    <p className="mt-1 font-medium text-on-surface">
                      {order.courier_name || 'Courier partner not assigned yet.'}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-on-surface-variant">Tracking number</p>
                    {order.tracking_number ? (
                      <div className="mt-1 flex flex-wrap items-center gap-2">
                        <span className="break-all font-mono font-semibold text-on-surface">{order.tracking_number}</span>
                        <button
                          type="button"
                          onClick={copyTrackingNumber}
                          className="inline-flex items-center gap-1 rounded-md border border-surface-container px-2 py-1 text-[11px] text-primary hover:bg-surface-container"
                        >
                          <Copy className="h-3 w-3" /> Copy
                        </button>
                      </div>
                    ) : (
                      <p className="mt-1 text-on-surface-variant">
                        Tracking details will be available once your order has been dispatched.
                      </p>
                    )}
                    {copyMessage && <p className="mt-1 text-xs text-on-surface-variant" role="status">{copyMessage}</p>}
                  </div>
                  {order.delivery_notes && (
                    <div>
                      <p className="text-xs text-on-surface-variant">Delivery information</p>
                      <p className="mt-1 break-words text-on-surface">{order.delivery_notes}</p>
                    </div>
                  )}
                </div>
              </section>

              <section className="rounded-3xl border border-surface-container bg-surface-container-lowest p-5 shadow-subtle sm:p-7">
                <h2 className="font-headline text-xl font-semibold text-on-surface">Delivery destination</h2>
                <div className="mt-3 space-y-1 break-words text-sm text-on-surface-variant">
                  <p className="font-semibold text-on-surface">{order.full_name}</p>
                  <p>{order.phone}</p>
                  <p>{order.address}</p>
                  <p>{order.city} · {order.pincode}</p>
                </div>
              </section>
            </div>

            <aside className="lg:col-span-5">
              <section className="rounded-3xl border border-surface-container bg-surface-container-low p-5 sm:p-6">
                <h2 className="font-headline text-xl font-semibold text-on-surface">Order summary</h2>
                <p className="mt-1 text-xs text-on-surface-variant">
                  Current status: {status.label}
                </p>
                <div className="mt-4 divide-y divide-surface-container">
                  {(order.items || []).map((item) => {
                    const title = item.poster_title || item.poster_details?.title || 'Poster';
                    const image = item.poster_details?.image_url;
                    return (
                      <div key={item.id} className="flex min-w-0 gap-3 py-3 first:pt-0">
                        {image ? (
                          <img
                            src={image}
                            alt={title}
                            className="h-16 w-12 flex-shrink-0 rounded-md bg-surface-container object-cover"
                            onError={(event) => {
                              event.currentTarget.onerror = null;
                              event.currentTarget.src = '/logo-badge.png';
                            }}
                          />
                        ) : (
                          <div className="flex h-16 w-12 flex-shrink-0 items-center justify-center rounded-md bg-surface-container text-primary" aria-label="Poster image unavailable">
                            <Package className="h-5 w-5" />
                          </div>
                        )}
                        <div className="min-w-0 flex-1">
                          <p className="break-words text-sm font-medium text-on-surface">{title}</p>
                          {item.poster_details?.bengali_title && (
                            <p className="break-words font-bengali text-xs text-on-surface-variant">
                              {item.poster_details.bengali_title}
                            </p>
                          )}
                          <p className="mt-1 text-xs text-on-surface-variant">
                            {item.size} · {item.frame_type} · Qty {item.quantity}
                          </p>
                          <p className="mt-1 text-right text-xs font-semibold text-primary">
                            {formatOrderAmount(item.line_subtotal ?? Number(item.price) * Number(item.quantity))}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
                <p className="mt-3 border-t border-surface-container pt-3 text-right font-headline text-xl font-bold text-primary">
                  {formatOrderAmount(order.total_amount)}
                </p>
                <p className="mt-2 text-xs text-on-surface-variant">
                  Order placement is not payment confirmation.
                </p>
              </section>
            </aside>
          </div>
        </>
      )}
    </section>
  );
}

export default function OrderTracking() {
  const { id } = useParams();
  return (
    <CustomerRoute>
      {id ? <TrackingDetails id={id} /> : <TrackingIndex />}
    </CustomerRoute>
  );
}
