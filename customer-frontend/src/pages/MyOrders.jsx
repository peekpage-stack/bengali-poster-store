import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Download, ExternalLink, Package, RefreshCw, ShoppingBag } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import DeliveryBoyAnimation from '../components/DeliveryBoyAnimation';
import OrderIdCopy from '../components/OrderIdCopy';
import { ordersApi } from '../services/api';
import { formatOrderAmount, formatOrderDate, getOrderStatusInfo, isSafeTrackingUrl } from '../utils/orderStatus';

function getOrderError(error) {
  const status = error?.response?.status;
  if (status === 401 || status === 403) return 'Please sign in again to view your orders.';
  if (status === 404) return 'Your order history could not be found.';
  if (!error?.response) return 'Unable to reach the order service. Check your connection and retry.';
  return 'Your order history could not be loaded. Please try again.';
}

function getOrderList(data) {
  if (Array.isArray(data)) {
    return { results: data, count: data.length, next: null, previous: null, paginated: false };
  }
  if (data && Array.isArray(data.results)) {
    return {
      results: data.results,
      count: Number.isFinite(data.count) ? data.count : data.results.length,
      next: data.next || null,
      previous: data.previous || null,
      paginated: true,
    };
  }
  return { results: [], count: 0, next: null, previous: null, paginated: false };
}

function LoadingOrders() {
  return (
    <div className="rounded-2xl border border-surface-container bg-surface-container-low p-8 text-center" role="status">
      <div className="mx-auto h-9 w-9 animate-spin rounded-full border-2 border-primary border-t-transparent" />
      <p className="mt-3 font-headline text-lg text-on-surface">Loading your orders...</p>
    </div>
  );
}

export default function MyOrders() {
  const { user } = useAuth();
  const customerId = String(user?.id ?? '');
  const [page, setPage] = useState(1);
  const [retryVersion, setRetryVersion] = useState(0);
  const [downloadingId, setDownloadingId] = useState(null);
  const [result, setResult] = useState({
    customerId: '',
    loading: true,
    orders: [],
    count: 0,
    next: null,
    previous: null,
    paginated: false,
    error: '',
  });

  useEffect(() => {
    let active = true;
    ordersApi.getMyOrders(page > 1 ? { page } : {})
      .then((data) => {
        if (!active) return;
        const orderPage = getOrderList(data);
        setResult({
          customerId,
          loading: false,
          ...orderPage,
          error: '',
        });
      })
      .catch((error) => {
        if (!active) return;
        setResult({
          customerId,
          loading: false,
          orders: [],
          count: 0,
          next: null,
          previous: null,
          paginated: false,
          error: getOrderError(error),
        });
      });

    return () => {
      active = false;
    };
  }, [customerId, page, retryVersion]);

  // Lightweight polling (20s while visible) + refresh on tab return
  useEffect(() => {
    const refreshIfVisible = () => {
      if (document.visibilityState === 'visible') {
        setRetryVersion((version) => version + 1);
      }
    };
    const timer = setInterval(refreshIfVisible, 20000);
    document.addEventListener('visibilitychange', refreshIfVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener('visibilitychange', refreshIfVisible);
    };
  }, []);

  const isLoading = result.customerId !== customerId || result.loading;
  const retry = () => {
    setResult((previous) => ({ ...previous, loading: true, error: '' }));
    setRetryVersion((version) => version + 1);
  };

  return (
    <section className="min-h-[60vh] page-x mx-auto max-w-6xl py-10 sm:py-14">
      <div className="mb-7 flex flex-col gap-4 border-b border-surface-container pb-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="font-label text-xs font-bold uppercase tracking-widest text-primary">Your account</p>
          <h1 className="mt-1 font-headline text-3xl text-on-surface sm:text-4xl">My Orders</h1>
          <p className="mt-2 text-sm text-on-surface-variant">
            Your orders and their latest saved fulfilment status.
          </p>
        </div>
        <Link
          to="/shop"
          className="inline-flex items-center justify-center gap-2 self-start rounded-xl bg-primary px-4 py-2.5 text-xs font-semibold text-on-primary transition-colors hover:bg-primary-hover sm:self-auto"
        >
          <ShoppingBag className="h-4 w-4" />
          Continue shopping
        </Link>
      </div>

      {isLoading ? <LoadingOrders /> : null}

      {!isLoading && result.error && (
        <div className="rounded-2xl border border-error/20 bg-error/5 p-5" role="alert">
          <p className="text-sm text-error">{result.error}</p>
          <button
            type="button"
            onClick={retry}
            className="mt-4 inline-flex items-center gap-2 rounded-lg border border-surface-container px-3 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </button>
        </div>
      )}

      {!isLoading && !result.error && result.orders.length === 0 && (
        <div className="rounded-3xl border border-surface-container bg-surface-container-low p-8 text-center sm:p-12">
          <Package className="mx-auto h-10 w-10 text-primary" />
          <h2 className="mt-4 font-headline text-2xl text-on-surface">You haven't placed any orders yet.</h2>
          <p className="mt-2 text-sm text-on-surface-variant">
            Your completed order requests will appear here.
          </p>
          <Link
            to="/shop"
            className="mt-6 inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-3 text-sm font-semibold text-on-primary hover:bg-primary-hover"
          >
            Explore the shop <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      )}

      {!isLoading && !result.error && result.orders.length > 0 && (
        <>
          <div className="mb-4 flex items-center justify-between text-xs text-on-surface-variant">
            <span>{result.count} {result.count === 1 ? 'order' : 'orders'}</span>
            {result.paginated && <span>Page {page}</span>}
          </div>
          <div className="space-y-4">
            {result.orders.map((order) => {
              const status = getOrderStatusInfo(order.status);
              const items = Array.isArray(order.items) ? order.items : [];
              return (
                <article
                  key={order.id}
                  className="atelier-card rounded-2xl p-4 sm:p-6"
                >
                  <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                        <OrderIdCopy orderId={order.order_number || `PP-${order.id}`} label="Order ID" />
                        <span className={`rounded-full px-3 py-1 text-[11px] font-semibold ${status.className}`}>
                          {status.label}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-on-surface-variant">
                        Placed {formatOrderDate(order.created_at)}
                        {order.latest_status_at && ` · Updated ${formatOrderDate(order.latest_status_at)}`}
                      </p>
                    </div>
                    <p className="font-headline text-lg font-semibold text-primary">
                      {formatOrderAmount(order.total_amount)}
                    </p>
                  </div>

                  {/* Status-Driven Delivery Boy / Fulfilment Animation */}
                  <div className="mt-4">
                    <DeliveryBoyAnimation status={order.status} updatedAt={order.latest_status_at || order.updated_at} compact />
                  </div>

                  <div className="mt-4 divide-y divide-surface-container">
                    {items.map((item) => {
                      const title = item.poster_title || item.poster_details?.title || 'Poster';
                      const image = item.poster_details?.image_url;
                      return (
                        <div key={item.id} className="flex min-w-0 gap-3 py-3 first:pt-0 last:pb-0">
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
                              <p className="mt-0.5 break-words font-bengali text-xs text-on-surface-variant">
                                {item.poster_details.bengali_title}
                              </p>
                            )}
                            <p className="mt-1 text-xs text-on-surface-variant">
                              {item.size} · {item.frame_type} · Qty {item.quantity}
                            </p>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  <div className="mt-5 flex flex-wrap gap-2 border-t border-surface-container pt-4">
                    <Link
                      to={`/my-orders/${encodeURIComponent(order.order_number || order.id)}`}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3.5 py-2 text-xs font-semibold text-on-primary hover:bg-primary-hover"
                    >
                      View details <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                    <button
                      type="button"
                      disabled={downloadingId === order.id}
                      onClick={async () => {
                        setDownloadingId(order.id);
                        try {
                          await ordersApi.downloadInvoicePdf(order.order_number || order.id, order.order_number || `ORDER-${order.id}`);
                        } finally {
                          setDownloadingId(null);
                        }
                      }}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-surface-container px-3.5 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container disabled:opacity-50"
                    >
                      <Download className="h-3.5 w-3.5" />
                      {downloadingId === order.id ? 'Downloading…' : 'Download Invoice PDF'}
                    </button>
                    <Link
                      to={`/order-tracking/${order.id}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-surface-container px-3.5 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container"
                    >
                      Track order
                    </Link>
                    {isSafeTrackingUrl(order.tracking_url) && (
                      <a
                        href={order.tracking_url.trim()}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 rounded-lg border border-primary/40 bg-primary/8 px-3.5 py-2 text-xs font-semibold text-primary hover:bg-primary/15"
                      >
                        Track Your Order <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
          {result.paginated && (result.previous || result.next) && (
            <nav className="mt-6 flex justify-between" aria-label="Order history pages">
              <button
                type="button"
                disabled={!result.previous || page <= 1}
                onClick={() => {
                  setResult((previous) => ({ ...previous, loading: true }));
                  setPage((current) => Math.max(1, current - 1));
                }}
                className="rounded-lg border border-surface-container px-4 py-2 text-xs font-semibold text-on-surface disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={!result.next}
                onClick={() => {
                  setResult((previous) => ({ ...previous, loading: true }));
                  setPage((current) => current + 1);
                }}
                className="rounded-lg border border-surface-container px-4 py-2 text-xs font-semibold text-on-surface disabled:opacity-40"
              >
                Next
              </button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
