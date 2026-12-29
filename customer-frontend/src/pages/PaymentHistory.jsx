import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  ChevronDown,
  ChevronUp,
  CreditCard,
  Download,
  ExternalLink,
  Printer,
  RefreshCw,
  Search,
  ShieldCheck,
  Truck,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import apiClient, { getApiErrorMessage, ordersApi, paymentsApi } from '../services/api';
import { startRazorpayCheckout } from '../utils/startRazorpayCheckout';

const FILTER_CHIPS = [
  { key: 'ALL', label: 'All Transactions', type: 'status' },
  { key: 'SUCCESSFUL', label: 'Successful', type: 'status' },
  { key: 'PENDING', label: 'Pending', type: 'status' },
  { key: 'FAILED', label: 'Failed', type: 'status' },
  { key: 'REFUNDED', label: 'Refunded', type: 'status' },
  { key: 'COD', label: 'COD', type: 'method' },
  { key: 'RAZORPAY', label: 'Razorpay', type: 'method' },
];

const STATUS_STYLE = {
  CAPTURED: { label: 'Paid / Captured', cls: 'bg-emerald-100 text-emerald-900 border-emerald-200', dot: 'bg-emerald-600' },
  SUCCESS: { label: 'Paid / Captured', cls: 'bg-emerald-100 text-emerald-900 border-emerald-200', dot: 'bg-emerald-600' },
  PAID: { label: 'Paid / Captured', cls: 'bg-emerald-100 text-emerald-900 border-emerald-200', dot: 'bg-emerald-600' },
  COLLECTED: { label: 'COD Collected', cls: 'bg-emerald-100 text-emerald-900 border-emerald-200', dot: 'bg-emerald-600' },
  AUTHORIZED: { label: 'Authorized', cls: 'bg-blue-100 text-blue-900 border-blue-200', dot: 'bg-blue-600' },
  CREATED: { label: 'Processing', cls: 'bg-sky-100 text-sky-900 border-sky-200', dot: 'bg-sky-600' },
  PENDING: { label: 'Pending', cls: 'bg-amber-100 text-amber-900 border-amber-200', dot: 'bg-amber-500' },
  FAILED: { label: 'Failed', cls: 'bg-rose-100 text-rose-900 border-rose-200', dot: 'bg-rose-600' },
  CANCELLED: { label: 'Cancelled', cls: 'bg-stone-200 text-stone-800 border-stone-300', dot: 'bg-stone-500' },
  PARTIALLY_REFUNDED: { label: 'Partially Refunded', cls: 'bg-indigo-100 text-indigo-900 border-indigo-200', dot: 'bg-indigo-600' },
  REFUNDED: { label: 'Refunded', cls: 'bg-purple-100 text-purple-900 border-purple-200', dot: 'bg-purple-600' },
};

function formatDateTime(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString('en-IN', {
      day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export default function PaymentHistory() {
  const { user } = useAuth();
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [methodFilter, setMethodFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [ordering, setOrdering] = useState('newest');
  const [page, setPage] = useState(1);
  const [reloadKey, setReloadKey] = useState(0);

  const [state, setState] = useState({
    loading: true,
    error: '',
    summary: null,
    results: [],
    count: 0,
    totalPages: 1,
  });

  const [expandedId, setExpandedId] = useState(null);
  const [receiptPayment, setReceiptPayment] = useState(null);
  const [retryingId, setRetryingId] = useState(null);
  const [downloadingId, setDownloadingId] = useState(null);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    let active = true;
    const params = {
      page,
      page_size: 10,
      ordering,
    };
    if (statusFilter !== 'ALL') params.status = statusFilter;
    if (methodFilter !== 'ALL') params.method = methodFilter;
    if (search.trim()) params.search = search.trim();
    if (dateFrom) params.date_from = dateFrom;
    if (dateTo) params.date_to = dateTo;

    paymentsApi.getMyPayments(params)
      .then((data) => {
        if (!active) return;
        setState({
          loading: false,
          error: '',
          summary: data?.summary || null,
          results: Array.isArray(data?.results) ? data.results : [],
          count: Number(data?.count || 0),
          totalPages: Number(data?.total_pages || 1),
        });
      })
      .catch((err) => {
        if (!active) return;
        setState((prev) => ({
          ...prev,
          loading: false,
          error: err?.response?.status === 401
            ? 'Please sign in again to view your payment history.'
            : 'Unable to load your payment history. Please retry.',
        }));
      });

    return () => { active = false; };
  }, [page, statusFilter, methodFilter, search, dateFrom, dateTo, ordering, reloadKey]);

  const handleChip = (chip) => {
    if (chip.key === 'ALL') {
      setStatusFilter('ALL');
      setMethodFilter('ALL');
    } else if (chip.type === 'status') {
      setStatusFilter(chip.key);
    } else {
      setMethodFilter((prev) => (prev === chip.key ? 'ALL' : chip.key));
    }
    setPage(1);
  };

  const clearFilters = () => {
    setStatusFilter('ALL');
    setMethodFilter('ALL');
    setSearch('');
    setDateFrom('');
    setDateTo('');
    setOrdering('newest');
    setPage(1);
  };

  const handleRetryPayment = async (payment) => {
    if (retryingId) return;
    setNotice('');
    setRetryingId(payment.id);
    await startRazorpayCheckout({
      api: apiClient,
      dbOrderId: payment.order_id,
      customer: {
        name: payment.order_details?.customer_name || user?.fullName || '',
        email: user?.email || '',
        contact: payment.order_details?.phone || user?.phone || '',
      },
      onSuccess: () => {
        setRetryingId(null);
        setNotice(`Payment verified for Order ${payment.order_number}.`);
        setReloadKey((k) => k + 1);
      },
      onFailure: (err) => {
        setRetryingId(null);
        setNotice(err?.response ? getApiErrorMessage(err) : (err?.message || 'Payment retry failed.'));
      },
      onDismiss: () => {
        setRetryingId(null);
      },
    });
  };

  const summary = state.summary;

  return (
    <section className="min-h-[65vh] atelier-container py-10 sm:py-12 space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 border-b border-surface-container pb-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Link to="/account" className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline mb-2">
            <ArrowLeft className="h-3.5 w-3.5" /> Back to My Account
          </Link>
          <p className="font-label text-xs font-bold uppercase tracking-widest text-primary">Payment Activity Center</p>
          <h1 className="mt-1 font-headline text-3xl text-on-surface sm:text-4xl">Payment History</h1>
          <p className="mt-1 text-sm text-on-surface-variant">
            Track your verified Razorpay prepaid transactions, Cash on Delivery collections, refunds, and receipts.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/my-orders" className="btn-atelier-secondary inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold">
            View My Orders
          </Link>
          <button
            type="button"
            onClick={() => { setState((p) => ({ ...p, loading: true })); setReloadKey((k) => k + 1); }}
            className="inline-flex items-center gap-1.5 rounded-xl border border-surface-container bg-surface px-4 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${state.loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Summary KPI Cards (Real Backend Data; Unpaid COD Never Counted as Paid) */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {[
          { label: 'Total Payments', value: summary?.total_payments ?? 0, tone: 'text-on-surface' },
          { label: 'Successfully Paid', value: summary?.successful_payments ?? 0, tone: 'text-emerald-700' },
          { label: 'Pending', value: summary?.pending_payments ?? 0, tone: 'text-amber-700' },
          { label: 'Failed', value: summary?.failed_payments ?? 0, tone: 'text-rose-700' },
          { label: 'Total Amount Paid', value: `₹${Number(summary?.total_amount_paid ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}`, tone: 'text-primary' },
          { label: 'Total Refunded', value: `₹${Number(summary?.total_refunded ?? 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}`, tone: 'text-purple-700' },
        ].map((card) => (
          <div key={card.label} className="rounded-2xl border border-surface-container bg-surface-container-low p-4 shadow-atelier">
            <p className="text-[10px] font-bold uppercase tracking-wider text-on-surface-variant">{card.label}</p>
            <p className={`mt-1.5 font-headline text-xl font-bold ${card.tone}`}>
              {state.loading && !summary ? '…' : card.value}
            </p>
          </div>
        ))}
      </div>

      {notice && (
        <div className="rounded-xl border border-surface-container bg-surface-container-low px-4 py-3 text-xs font-medium text-on-surface">
          {notice}
        </div>
      )}

      {/* Filters */}
      <div className="rounded-2xl border border-surface-container bg-surface-container-low p-4 space-y-3">
        <div className="flex flex-wrap gap-2">
          {FILTER_CHIPS.map((chip) => {
            const active = chip.key === 'ALL'
              ? statusFilter === 'ALL' && methodFilter === 'ALL'
              : chip.type === 'status'
                ? statusFilter === chip.key
                : methodFilter === chip.key;
            return (
              <button
                key={chip.key}
                type="button"
                onClick={() => handleChip(chip)}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                  active
                    ? 'border-primary bg-primary text-on-primary'
                    : 'border-surface-container bg-surface text-on-surface-variant hover:border-primary/40 hover:text-on-surface'
                }`}
              >
                {chip.label}
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative lg:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-on-surface-variant" />
            <input
              type="text"
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              placeholder="Search order number or Razorpay payment ID..."
              aria-label="Search payments"
              className="w-full rounded-xl border border-surface-container bg-surface py-2 pl-9 pr-3 text-xs text-on-surface outline-none focus:border-primary"
            />
          </div>
          <label className="flex items-center gap-1.5 rounded-xl border border-surface-container bg-surface px-2.5 py-1.5 text-xs text-on-surface-variant">
            <Calendar className="h-3.5 w-3.5 shrink-0" />
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => { setDateFrom(e.target.value); setPage(1); }}
              aria-label="From date"
              className="w-full bg-transparent text-xs text-on-surface outline-none"
            />
          </label>
          <label className="flex items-center gap-1.5 rounded-xl border border-surface-container bg-surface px-2.5 py-1.5 text-xs text-on-surface-variant">
            <Calendar className="h-3.5 w-3.5 shrink-0" />
            <input
              type="date"
              value={dateTo}
              onChange={(e) => { setDateTo(e.target.value); setPage(1); }}
              aria-label="To date"
              className="w-full bg-transparent text-xs text-on-surface outline-none"
            />
          </label>
          <select
            value={ordering}
            onChange={(e) => { setOrdering(e.target.value); setPage(1); }}
            aria-label="Sort payments"
            className="rounded-xl border border-surface-container bg-surface px-3 py-2 text-xs text-on-surface outline-none focus:border-primary"
          >
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="amount_desc">Highest amount</option>
            <option value="amount_asc">Lowest amount</option>
          </select>
        </div>

        {(search || statusFilter !== 'ALL' || methodFilter !== 'ALL' || dateFrom || dateTo) && (
          <div className="flex justify-end">
            <button type="button" onClick={clearFilters} className="text-xs font-semibold text-primary hover:underline">
              Clear all filters
            </button>
          </div>
        )}
      </div>

      {/* Error State */}
      {!state.loading && state.error && (
        <div className="rounded-2xl border border-error/20 bg-error/5 p-6 text-center" role="alert">
          <AlertCircle className="mx-auto h-8 w-8 text-error" />
          <p className="mt-2 text-sm text-error">{state.error}</p>
          <button
            type="button"
            onClick={() => { setState((p) => ({ ...p, loading: true })); setReloadKey((k) => k + 1); }}
            className="mt-3 rounded-xl border border-surface-container px-4 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container"
          >
            Retry
          </button>
        </div>
      )}

      {/* Loading Skeletons */}
      {state.loading && (
        <div className="space-y-3" aria-busy="true">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-24 animate-pulse rounded-2xl border border-surface-container bg-surface-container-low" />
          ))}
        </div>
      )}

      {/* Empty State */}
      {!state.loading && !state.error && state.results.length === 0 && (
        <div className="rounded-3xl border border-surface-container bg-surface-container-low p-12 text-center">
          <CreditCard className="mx-auto h-10 w-10 text-primary/60" />
          <h2 className="mt-3 font-headline text-2xl text-on-surface">No matching payment records</h2>
          <p className="mt-1 text-sm text-on-surface-variant">
            Try clearing your filters or explore our Bengali poster collection to place an order.
          </p>
          <Link to="/shop" className="mt-5 inline-flex rounded-xl bg-primary px-5 py-2.5 text-xs font-semibold text-on-primary hover:bg-primary-hover">
            Explore the Shop
          </Link>
        </div>
      )}

      {/* Chronological Payment Activity Timeline */}
      {!state.loading && !state.error && state.results.length > 0 && (
        <div className="relative space-y-4 sm:pl-6">
          <div className="pointer-events-none absolute bottom-3 left-2 top-3 hidden w-px bg-surface-container sm:block" />
          {state.results.map((p) => {
            const st = STATUS_STYLE[p.status] || { label: p.status, cls: 'bg-stone-100 text-stone-800 border-stone-200', dot: 'bg-stone-400' };
            const isCod = p.payment_method === 'COD';
            const expanded = expandedId === p.id;
            return (
              <article key={p.id} className="relative rounded-2xl border border-surface-container bg-surface p-4 shadow-atelier transition-shadow hover:shadow-md sm:p-5">
                <span className={`hidden sm:block absolute -left-[21px] top-6 h-3 w-3 rounded-full ring-4 ring-surface ${st.dot}`} />
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-headline text-lg font-semibold text-on-surface">{p.order_number}</span>
                      <span className={`inline-flex rounded-full border px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide ${st.cls}`}>
                        {st.label}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-full bg-surface-container px-2.5 py-0.5 text-[10px] font-semibold text-on-surface-variant">
                        {isCod ? <Truck className="h-3 w-3" /> : <ShieldCheck className="h-3 w-3" />}
                        {isCod ? 'Cash on Delivery' : 'Prepaid (Razorpay)'}
                      </span>
                    </div>
                    <p className="text-xs text-on-surface-variant">
                      {formatDateTime(p.paid_at || p.created_at)}
                      {' · '}Ref: <span className="font-mono text-on-surface">{p.razorpay_payment_id || p.transaction_id}</span>
                    </p>
                    {isCod && p.status === 'PENDING' && (
                      <p className="text-[11px] font-semibold text-amber-800">Payment due on delivery — not yet collected</p>
                    )}
                  </div>

                  <div className="flex shrink-0 items-center justify-between gap-3 sm:flex-col sm:items-end">
                    <p className="font-headline text-2xl font-bold text-primary">₹{Number(p.amount).toFixed(2)}</p>
                    <button
                      type="button"
                      onClick={() => setExpandedId(expanded ? null : p.id)}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
                    >
                      {expanded ? 'Hide details' : 'View details'}
                      {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                    </button>
                  </div>
                </div>

                {expanded && (
                  <div className="mt-4 space-y-4 border-t border-surface-container pt-4 text-xs">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      <div className="rounded-xl bg-surface-container-low p-3 space-y-1">
                        <p className="font-semibold uppercase tracking-wider text-[10px] text-on-surface-variant">Transaction Information</p>
                        <p>Transaction ID: <span className="font-mono text-on-surface">{p.transaction_id}</span></p>
                        {p.razorpay_order_id && <p>Razorpay Order: <span className="font-mono text-on-surface">{p.razorpay_order_id}</span></p>}
                        {p.razorpay_payment_id && <p>Razorpay Payment: <span className="font-mono text-on-surface">{p.razorpay_payment_id}</span></p>}
                        <p>Verification: <strong className="text-on-surface">{p.verification_status}</strong></p>
                      </div>

                      {p.order_details && (
                        <div className="rounded-xl bg-surface-container-low p-3 space-y-1">
                          <p className="font-semibold uppercase tracking-wider text-[10px] text-on-surface-variant">Order &amp; Amount Breakdown</p>
                          <p>Subtotal: <strong className="text-on-surface">₹{p.order_details.subtotal}</strong></p>
                          {Number(p.order_details.discount_amount) > 0 && (
                            <p>Discount{p.order_details.coupon_code ? ` (${p.order_details.coupon_code})` : ''}: <strong className="text-emerald-700">-₹{p.order_details.discount_amount}</strong></p>
                          )}
                          <p>Shipping: <strong className="text-on-surface">₹{p.order_details.shipping_charge}</strong></p>
                          <p>Final Total: <strong className="text-primary">₹{p.order_details.total_amount}</strong></p>
                        </div>
                      )}

                      <div className="rounded-xl bg-surface-container-low p-3 space-y-1">
                        <p className="font-semibold uppercase tracking-wider text-[10px] text-on-surface-variant">
                          {isCod ? 'COD Collection Info' : 'Refund & Status Info'}
                        </p>
                        <p>Order Fulfillment: <strong className="text-on-surface">{p.order_status}</strong></p>
                        {isCod && <p>Collected Date: <strong className="text-on-surface">{p.cod_collected_at ? formatDateTime(p.cod_collected_at) : 'Pending delivery collection'}</strong></p>}
                        {Number(p.refunded_amount) > 0 && <p>Refunded: <strong className="text-purple-700">₹{p.refunded_amount}</strong></p>}
                        {p.refund_info && (
                          <>
                            <p>Refund Status: <strong className="text-on-surface">{p.refund_info.status}</strong></p>
                            <p>Refund Ref: <span className="font-mono text-on-surface">{p.refund_info.reference}</span></p>
                          </>
                        )}
                        {p.failure_reason && <p className="text-error">Failure: {p.failure_reason}</p>}
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <Link
                        to={`/my-orders/${encodeURIComponent(p.order_number)}`}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-primary px-3.5 py-2 text-xs font-semibold text-on-primary hover:bg-primary-hover"
                      >
                        View Order <ExternalLink className="h-3.5 w-3.5" />
                      </Link>
                      {p.can_retry && (
                        <button
                          type="button"
                          disabled={retryingId === p.id}
                          onClick={() => handleRetryPayment(p)}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-primary/40 bg-primary/10 px-3.5 py-2 text-xs font-semibold text-primary hover:bg-primary/15 disabled:opacity-50"
                        >
                          <CreditCard className="h-3.5 w-3.5" />
                          {retryingId === p.id ? 'Opening Razorpay…' : 'Retry Payment'}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setReceiptPayment(p)}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-surface-container bg-surface-container-low px-3.5 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container"
                      >
                        <Printer className="h-3.5 w-3.5" />
                        Print Receipt
                      </button>
                      <button
                        type="button"
                        disabled={downloadingId === p.id}
                        onClick={async () => {
                          setDownloadingId(p.id);
                          try {
                            await ordersApi.downloadInvoicePdf(p.order_number, p.order_number);
                          } finally {
                            setDownloadingId(null);
                          }
                        }}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-surface-container bg-surface-container-low px-3.5 py-2 text-xs font-semibold text-on-surface hover:bg-surface-container disabled:opacity-50"
                      >
                        <Download className="h-3.5 w-3.5" />
                        {downloadingId === p.id ? 'Downloading…' : 'Invoice PDF'}
                      </button>
                      <Link
                        to="/contact-us"
                        className="inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-medium text-on-surface-variant hover:text-primary hover:underline"
                      >
                        Contact Support
                      </Link>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      {/* Pagination */}
      {state.totalPages > 1 && (
        <div className="flex items-center justify-between pt-2 text-xs text-on-surface-variant">
          <span>Showing page {page} of {state.totalPages} ({state.count} records)</span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-xl border border-surface-container px-4 py-2 font-semibold text-on-surface disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= state.totalPages}
              onClick={() => setPage((p) => Math.min(state.totalPages, p + 1))}
              className="rounded-xl border border-surface-container px-4 py-2 font-semibold text-on-surface disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}

      {/* Printable Non-GST Payment Receipt Modal */}
      {receiptPayment && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs" role="dialog" aria-modal="true" aria-label="Payment Receipt">
          <div className="w-full max-w-lg rounded-2xl border border-surface-container bg-surface p-6 shadow-2xl space-y-4">
            <div className="flex items-start justify-between border-b border-surface-container pb-3">
              <div>
                <p className="font-headline text-2xl font-bold text-on-surface">PeekPage</p>
                <p className="text-[11px] font-semibold uppercase tracking-wider text-primary">Payment Receipt (Non-GST)</p>
              </div>
              <button
                type="button"
                onClick={() => setReceiptPayment(null)}
                aria-label="Close receipt"
                className="rounded-lg p-1 text-on-surface-variant hover:bg-surface-container print:hidden"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div><span className="text-on-surface-variant">Customer:</span> <strong>{receiptPayment.order_details?.customer_name || user?.fullName}</strong></div>
              <div><span className="text-on-surface-variant">Order No:</span> <strong className="font-mono">{receiptPayment.order_number}</strong></div>
              <div><span className="text-on-surface-variant">Method:</span> <strong>{receiptPayment.payment_method === 'COD' ? 'Cash on Delivery' : 'Prepaid (Razorpay)'}</strong></div>
              <div><span className="text-on-surface-variant">Status:</span> <strong>{STATUS_STYLE[receiptPayment.status]?.label || receiptPayment.status}</strong></div>
              <div className="col-span-2"><span className="text-on-surface-variant">Reference:</span> <span className="font-mono">{receiptPayment.razorpay_payment_id || receiptPayment.transaction_id}</span></div>
              <div className="col-span-2"><span className="text-on-surface-variant">Date:</span> {formatDateTime(receiptPayment.paid_at || receiptPayment.created_at)}</div>
            </div>
            {receiptPayment.order_details && (
              <div className="space-y-1 border-t border-surface-container pt-3 text-xs">
                <div className="flex justify-between"><span>Product Subtotal</span><span>₹{receiptPayment.order_details.subtotal}</span></div>
                {Number(receiptPayment.order_details.discount_amount) > 0 && (
                  <div className="flex justify-between text-emerald-700"><span>Discount</span><span>-₹{receiptPayment.order_details.discount_amount}</span></div>
                )}
                <div className="flex justify-between"><span>Shipping Charge</span><span>₹{receiptPayment.order_details.shipping_charge}</span></div>
                <div className="flex justify-between border-t border-surface-container pt-2 font-bold text-sm">
                  <span>Final Amount</span><span>₹{receiptPayment.order_details.total_amount}</span>
                </div>
              </div>
            )}
            <p className="text-[10px] text-on-surface-variant">
              This is an ordinary payment summary receipt issued by PeekPage (Grand Trunk Road, Rishra 712248, West Bengal, India · peekpagewebsite@gmail.com). Not a GST tax invoice.
            </p>
            <div className="flex justify-end gap-2 pt-1 print:hidden">
              <button type="button" onClick={() => setReceiptPayment(null)} className="rounded-xl border border-surface-container px-4 py-2 text-xs font-semibold">Close</button>
              <button type="button" onClick={() => window.print()} className="inline-flex items-center gap-1.5 rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-on-primary hover:bg-primary-hover">
                <Printer className="h-3.5 w-3.5" /> Print / Save as PDF
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
