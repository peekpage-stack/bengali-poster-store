import { useEffect, useState, useCallback, useMemo } from 'react';
import {
  CreditCard,
  Search,
  Filter,
  RefreshCw,
  RefreshCcw,
  Copy,
  Check,
  CheckCircle2,
  AlertCircle,
  Clock,
  ArrowUpRight,
  ShieldAlert,
  Calendar,
  XCircle,
  HelpCircle,
  FileText,
  DollarSign,
  TrendingDown,
  ShieldCheck,
  Activity,
  Scale,
  Webhook,
} from 'lucide-react';
import { paymentApi } from '../services/paymentApi';
import { getApiErrorMessage } from '../services/api';
import TransactionDetailsModal from '../components/TransactionDetailsModal';
import InitiateRefundModal from '../components/InitiateRefundModal';
import RejectRefundModal from '../components/RejectRefundModal';
import {
  DisputesTab,
  GatewayHealthTab,
  MonitoringOverviewTab,
  SecurityAlertsTab,
  WebhookLogsTab,
} from '../components/PaymentMonitoringTabs';

function MethodBadge({ method }) {
  const styles = {
    RAZORPAY: 'bg-sky-50 text-sky-700 border-sky-200',
    UPI: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    DEBIT_CARD: 'bg-blue-50 text-blue-700 border-blue-200',
    CREDIT_CARD: 'bg-purple-50 text-purple-700 border-purple-200',
    NET_BANKING: 'bg-teal-50 text-teal-700 border-teal-200',
    COD: 'bg-amber-50 text-amber-700 border-amber-200',
  };
  const labels = {
    RAZORPAY: 'Prepaid (Razorpay)',
    UPI: 'UPI',
    DEBIT_CARD: 'Debit Card',
    CREDIT_CARD: 'Credit Card',
    NET_BANKING: 'Net Banking',
    COD: 'Cash on Delivery',
  };

  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${styles[method] || 'bg-gray-50 text-gray-700 border-gray-200'}`}>
      {labels[method] || method}
    </span>
  );
}

function StatusBadge({ status }) {
  const styles = {
    SUCCESS: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    CAPTURED: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    COLLECTED: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    AUTHORIZED: 'bg-blue-100 text-blue-900 border-blue-300',
    CREATED: 'bg-sky-100 text-sky-900 border-sky-300',
    PENDING: 'bg-amber-100 text-amber-900 border-amber-300',
    FAILED: 'bg-rose-100 text-rose-900 border-rose-300',
    CANCELLED: 'bg-stone-200 text-stone-800 border-stone-300',
    REFUNDED: 'bg-purple-100 text-purple-900 border-purple-300',
    PARTIALLY_REFUNDED: 'bg-indigo-100 text-indigo-900 border-indigo-300',
    COMPLETED: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    APPROVED: 'bg-blue-100 text-blue-900 border-blue-300',
    REJECTED: 'bg-rose-100 text-rose-900 border-rose-300',
  };
  const labels = {
    SUCCESS: 'Successful',
    CAPTURED: 'Captured / Paid',
    COLLECTED: 'COD Collected',
    AUTHORIZED: 'Authorized',
    CREATED: 'Processing',
    PENDING: 'Pending',
    FAILED: 'Failed',
    CANCELLED: 'Cancelled',
    REFUNDED: 'Refunded',
    PARTIALLY_REFUNDED: 'Partially Refunded',
    COMPLETED: 'Completed',
    APPROVED: 'Approved',
    REJECTED: 'Rejected',
  };

  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${styles[status] || 'bg-linen text-ink border-line'}`}>
      {labels[status] || status}
    </span>
  );
}

export default function PaymentManager() {
  const [activeTab, setActiveTab] = useState('transactions'); // 'transactions' or 'refunds'
  const [stats, setStats] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [refundRequests, setRefundRequests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Transactions filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [methodFilter, setMethodFilter] = useState('ALL');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [amountMin, setAmountMin] = useState('');
  const [amountMax, setAmountMax] = useState('');
  const [ordering, setOrdering] = useState('-created_at');
  const [txnPage, setTxnPage] = useState(1);
  const [totalTxnPages, setTotalTxnPages] = useState(1);
  const [totalTxnCount, setTotalTxnCount] = useState(0);

  // Refund filters
  const [refundStatusFilter, setRefundStatusFilter] = useState('ALL');
  const [refundSearch, setRefundSearch] = useState('');
  const [refundPage, setRefundPage] = useState(1);
  const [totalRefundPages, setTotalRefundPages] = useState(1);
  const [totalRefundCount, setTotalRefundCount] = useState(0);

  // Modals
  const [detailsModalTxn, setDetailsModalTxn] = useState(null);
  const [initiateRefundTxn, setInitiateRefundTxn] = useState(null);
  const [rejectRefundReq, setRejectRefundReq] = useState(null);
  const [copiedTxnId, setCopiedTxnId] = useState(null);

  // Payment method configuration (COD / Prepaid) persisted in PostgreSQL
  const [paySettings, setPaySettings] = useState(null);
  const [savingSettings, setSavingSettings] = useState(false);
  const [busyTxnId, setBusyTxnId] = useState(null);

  const fetchPaymentSettings = useCallback(async () => {
    try {
      const data = await paymentApi.getPaymentSettings();
      setPaySettings(data);
    } catch {
      // Non-blocking
    }
  }, []);

  const handleToggleSetting = async (field) => {
    if (!paySettings || savingSettings) return;
    setSavingSettings(true);
    setError('');
    try {
      const updated = await paymentApi.updatePaymentSettings({ [field]: !paySettings[field] });
      setPaySettings(updated);
      setSuccessMsg(`${field === 'cod_enabled' ? 'Cash on Delivery (COD)' : 'Prepaid / Razorpay'} turned ${updated[field] ? 'ON' : 'OFF'}.`);
      setTimeout(() => setSuccessMsg(''), 3500);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not update payment settings.'));
    } finally {
      setSavingSettings(false);
    }
  };

  const handleMarkCodCollected = async (txn) => {
    setBusyTxnId(txn.id);
    setError('');
    try {
      const res = await paymentApi.markCodCollected(txn.id);
      setSuccessMsg(res.message || 'COD payment marked as collected.');
      fetchStats();
      fetchTransactions();
      setTimeout(() => setSuccessMsg(''), 4000);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not mark COD payment collected.'));
    } finally {
      setBusyTxnId(null);
    }
  };

  const handleRefreshRazorpayStatus = async (txn) => {
    setBusyTxnId(txn.id);
    setError('');
    try {
      const res = await paymentApi.refreshRazorpayStatus(txn.id);
      setSuccessMsg(`Synced from Razorpay: ${res.gateway_status || res.status}.`);
      fetchStats();
      fetchTransactions();
      setTimeout(() => setSuccessMsg(''), 4000);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not refresh status from Razorpay.'));
    } finally {
      setBusyTxnId(null);
    }
  };

  // Fetch dashboard summary stats
  const fetchStats = useCallback(async () => {
    try {
      const data = await paymentApi.getDashboardStats();
      setStats(data);
    } catch {
      // Non-blocking
    }
  }, []);

  // Fetch transactions list
  const fetchTransactions = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = {
        page: txnPage,
        page_size: 15,
      };
      if (search.trim()) params.search = search.trim();
      if (statusFilter !== 'ALL') params.status = statusFilter;
      if (methodFilter !== 'ALL') params.method = methodFilter;
      if (dateFrom) params.date_from = dateFrom;
      if (dateTo) params.date_to = dateTo;
      if (amountMin) params.amount_min = amountMin;
      if (amountMax) params.amount_max = amountMax;
      if (ordering) params.ordering = ordering;

      const data = await paymentApi.getTransactions(params);
      const list = data.results || data || [];
      setTransactions(list);
      setTotalTxnCount(data.count ?? list.length);
      setTotalTxnPages(data.total_pages || Math.ceil((data.count || list.length) / 15) || 1);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load payment transactions.'));
    } finally {
      setLoading(false);
    }
  }, [txnPage, search, statusFilter, methodFilter, dateFrom, dateTo, amountMin, amountMax, ordering]);

  // Fetch refund requests list
  const fetchRefundRequests = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = {
        page: refundPage,
        page_size: 15,
      };
      if (refundSearch.trim()) params.search = refundSearch.trim();
      if (refundStatusFilter !== 'ALL') params.status = refundStatusFilter;

      const data = await paymentApi.getRefundRequests(params);
      const list = data.results || data || [];
      setRefundRequests(list);
      setTotalRefundCount(data.count ?? list.length);
      setTotalRefundPages(data.total_pages || Math.ceil((data.count || list.length) / 15) || 1);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load refund requests.'));
    } finally {
      setLoading(false);
    }
  }, [refundPage, refundSearch, refundStatusFilter]);

  useEffect(() => {
    fetchStats();
    fetchPaymentSettings();
  }, [fetchStats, fetchPaymentSettings]);

  useEffect(() => {
    if (activeTab === 'transactions') {
      fetchTransactions();
    } else {
      fetchRefundRequests();
    }
  }, [activeTab, fetchTransactions, fetchRefundRequests]);

  const handleCopyTxn = async (txnId) => {
    if (!txnId) return;
    try {
      await navigator.clipboard.writeText(txnId);
      setCopiedTxnId(txnId);
      setTimeout(() => setCopiedTxnId(null), 2000);
    } catch {
      setCopiedTxnId(null);
    }
  };

  const handleApproveRefund = async (refundId) => {
    if (!window.confirm('Are you sure you want to approve and execute this refund? Completed refunds cannot be automatically undone.')) {
      return;
    }
    setError('');
    try {
      const result = await paymentApi.approveRefund(refundId);
      setSuccessMsg(`Refund of ₹${result.amount} completed and confirmed with provider.`);
      fetchStats();
      fetchRefundRequests();
      setTimeout(() => setSuccessMsg(''), 4000);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to execute refund.'));
    }
  };

  const refreshCurrentTab = () => {
    fetchStats();
    if (activeTab === 'transactions') fetchTransactions();
    else fetchRefundRequests();
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="font-serif text-2xl font-bold text-ink sm:text-3xl">Payment & Refund Management</h1>
          <p className="mt-1 font-bangla text-sm text-terracotta">
            পেমেন্ট ও রিফান্ড ব্যবস্থাপনা — ট্রানজ্যাকশন ভেরিফিকেশন ও রিফান্ড
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start">
          <button
            type="button"
            onClick={() => paymentApi.exportCsv({
              search: search.trim() || undefined,
              method: methodFilter,
              status: statusFilter,
              date_from: dateFrom || undefined,
              date_to: dateTo || undefined,
              amount_min: amountMin || undefined,
              amount_max: amountMax || undefined,
            })}
            className="flex items-center gap-1.5 rounded border border-line bg-paper px-3 py-1.5 text-sm font-medium text-ink hover:bg-sand transition-colors"
          >
            <FileText size={14} />
            <span>Export CSV</span>
          </button>
          <button
            onClick={refreshCurrentTab}
            disabled={loading}
            className="flex items-center gap-1.5 rounded border border-line bg-paper px-3 py-1.5 text-sm font-medium text-ink hover:bg-sand transition-colors"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Persistent Payment Method Settings (COD / Prepaid) */}
      {paySettings && (
        <div className="rounded-lg border border-line bg-paper p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-muted">Active Checkout Payment Methods</p>
            <p className="mt-0.5 text-xs text-muted">
              Changes save to PostgreSQL and apply immediately to customer checkout.
              {!paySettings.razorpay_configured && (
                <span className="ml-2 font-semibold text-amber-700">Razorpay env keys not configured.</span>
              )}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled={savingSettings}
              onClick={() => handleToggleSetting('prepaid_enabled')}
              className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
                paySettings.prepaid_enabled
                  ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
                  : 'border-rose-300 bg-rose-50 text-rose-800'
              }`}
            >
              Prepaid / Razorpay: {paySettings.prepaid_enabled ? 'ON' : 'OFF'}
            </button>
            <button
              type="button"
              disabled={savingSettings}
              onClick={() => handleToggleSetting('cod_enabled')}
              className={`rounded-full border px-4 py-1.5 text-xs font-semibold transition-colors ${
                paySettings.cod_enabled
                  ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
                  : 'border-rose-300 bg-rose-50 text-rose-800'
              }`}
            >
              COD: {paySettings.cod_enabled ? 'ON' : 'OFF'}
            </button>
          </div>
        </div>
      )}

      {/* Dashboard KPI Summary Cards (Real PostgreSQL aggregates) */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Total Payments</p>
          <p className="mt-1 text-xl font-bold text-ink">{stats?.total_payments?.count || 0}</p>
          <p className="text-[11px] text-muted mt-0.5">₹{Number(stats?.total_payments?.total || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Successful / Collected</p>
          <p className="mt-1 text-xl font-bold text-emerald-700">₹{Number(stats?.successful?.total || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
          <p className="text-[11px] text-muted mt-0.5">{stats?.successful?.count || 0} payments</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Pending Payments</p>
          <p className="mt-1 text-xl font-bold text-amber-700">{stats?.pending?.count || 0}</p>
          <p className="text-[11px] text-muted mt-0.5">₹{Number(stats?.pending?.total || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Failed Payments</p>
          <p className="mt-1 text-xl font-bold text-rose-700">{stats?.failed?.count || 0}</p>
          <p className="text-[11px] text-muted mt-0.5">₹{Number(stats?.failed?.total || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Total Refunded</p>
          <p className="mt-1 text-xl font-bold text-danger">₹{Number(stats?.refunded_amount || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
          <p className="text-[11px] text-muted mt-0.5">{stats?.completed_refunds_count || 0} completed</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Prepaid Orders</p>
          <p className="mt-1 text-xl font-bold text-sky-700">{stats?.online?.count || 0}</p>
          <p className="text-[11px] text-muted mt-0.5">₹{Number(stats?.online?.total || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">COD Orders</p>
          <p className="mt-1 text-xl font-bold text-ink">{stats?.cod?.count || 0}</p>
          <p className="text-[11px] text-muted mt-0.5">₹{Number(stats?.cod?.total || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Pending COD Collection</p>
          <p className="mt-1 text-xl font-bold text-amber-700">₹{Number(stats?.cod_pending?.total || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
          <p className="text-[11px] text-muted mt-0.5">{stats?.cod_pending?.count || 0} awaiting cash</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Collected COD</p>
          <p className="mt-1 text-xl font-bold text-emerald-700">₹{Number(stats?.cod_collected?.total || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 })}</p>
          <p className="text-[11px] text-muted mt-0.5">{stats?.cod_collected?.count || 0} collected</p>
        </div>

        <div className="rounded-lg border border-line bg-paper p-3.5">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Pending Refunds</p>
          <p className={`mt-1 text-xl font-bold ${Number(stats?.pending_refunds_count || 0) > 0 ? 'text-amber-600' : 'text-ink'}`}>{stats?.pending_refunds_count || 0}</p>
          <p className="text-[11px] text-muted mt-0.5">Awaiting review</p>
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="flex items-center gap-2 rounded bg-danger/10 p-3 text-sm text-danger border border-danger/20">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {successMsg && (
        <div className="flex items-center gap-2 rounded bg-success/10 p-3 text-sm text-success border border-success/20">
          <CheckCircle2 size={16} />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Tabs */}
      <div className="flex overflow-x-auto border-b border-line">
        <button
          onClick={() => setActiveTab('transactions')}
          className={`flex shrink-0 items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition-colors ${
            activeTab === 'transactions'
              ? 'border-terracotta text-terracotta'
              : 'border-transparent text-muted hover:text-ink'
          }`}
        >
          <CreditCard size={16} />
          <span>Transactions ({totalTxnCount})</span>
        </button>

        <button
          onClick={() => setActiveTab('refunds')}
          className={`flex shrink-0 items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition-colors ${
            activeTab === 'refunds'
              ? 'border-terracotta text-terracotta'
              : 'border-transparent text-muted hover:text-ink'
          }`}
        >
          <RefreshCcw size={16} />
          <span>Refunds</span>
          {stats?.pending_refunds_count > 0 && (
            <span className="rounded-full bg-amber-500 px-2 py-0.2 text-[10px] font-bold text-white">
              {stats.pending_refunds_count}
            </span>
          )}
        </button>

        {[
          { id: 'monitoring', label: 'Monitoring', Icon: Activity },
          { id: 'security', label: 'Security Alerts', Icon: ShieldAlert },
          { id: 'disputes', label: 'Disputes', Icon: Scale },
          { id: 'health', label: 'Gateway Health', Icon: AlertCircle },
          { id: 'webhooks', label: 'Webhook Logs', Icon: Webhook },
        ].map(({ id, label, Icon }) => (
          <button
            key={id}
            onClick={() => setActiveTab(id)}
            className={`flex shrink-0 items-center gap-2 border-b-2 px-4 py-3 text-sm font-semibold transition-colors ${
              activeTab === id
                ? 'border-terracotta text-terracotta'
                : 'border-transparent text-muted hover:text-ink'
            }`}
          >
            <Icon size={15} />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {activeTab === 'monitoring' && <MonitoringOverviewTab />}
      {activeTab === 'security' && <SecurityAlertsTab />}
      {activeTab === 'disputes' && <DisputesTab />}
      {activeTab === 'health' && <GatewayHealthTab />}
      {activeTab === 'webhooks' && <WebhookLogsTab />}

      {/* Tab 1: Transactions View */}
      {activeTab === 'transactions' && (
        <div className="space-y-4">
          {/* Filters Bar */}
          <div className="rounded-lg border border-line bg-paper p-4 space-y-3">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
              <div className="relative flex-1">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setTxnPage(1);
                  }}
                  placeholder="Search by Transaction ID, Order ID, Customer name, Phone, or Email..."
                  className="w-full rounded border border-line bg-linen py-2 pl-9 pr-3 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {/* Method Filter */}
                <select
                  value={methodFilter}
                  onChange={(e) => {
                    setMethodFilter(e.target.value);
                    setTxnPage(1);
                  }}
                  className="rounded border border-line bg-linen px-3 py-2 text-xs font-medium text-ink focus:border-terracotta focus:outline-none"
                >
                  <option value="ALL">All Methods</option>
                  <option value="RAZORPAY">Prepaid (Razorpay)</option>
                  <option value="UPI">UPI</option>
                  <option value="DEBIT_CARD">Debit Card</option>
                  <option value="CREDIT_CARD">Credit Card</option>
                  <option value="NET_BANKING">Net Banking</option>
                  <option value="COD">Cash on Delivery</option>
                </select>

                {/* Status Filter */}
                <select
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    setTxnPage(1);
                  }}
                  className="rounded border border-line bg-linen px-3 py-2 text-xs font-medium text-ink focus:border-terracotta focus:outline-none"
                >
                  <option value="ALL">All Statuses</option>
                  <option value="CAPTURED">Captured / Paid</option>
                  <option value="SUCCESS">Successful</option>
                  <option value="COLLECTED">COD Collected</option>
                  <option value="AUTHORIZED">Authorized</option>
                  <option value="CREATED">Processing</option>
                  <option value="PENDING">Pending</option>
                  <option value="FAILED">Failed</option>
                  <option value="CANCELLED">Cancelled</option>
                  <option value="REFUNDED">Refunded</option>
                  <option value="PARTIALLY_REFUNDED">Partially Refunded</option>
                </select>

                <select
                  value={ordering}
                  onChange={(e) => { setOrdering(e.target.value); setTxnPage(1); }}
                  aria-label="Sort payments"
                  className="rounded border border-line bg-linen px-3 py-2 text-xs font-medium text-ink focus:border-terracotta focus:outline-none"
                >
                  <option value="-created_at">Newest first</option>
                  <option value="created_at">Oldest first</option>
                  <option value="-amount">Highest amount</option>
                  <option value="amount">Lowest amount</option>
                </select>

                {(search || statusFilter !== 'ALL' || methodFilter !== 'ALL' || dateFrom || dateTo || amountMin || amountMax) && (
                  <button
                    onClick={() => {
                      setSearch('');
                      setStatusFilter('ALL');
                      setMethodFilter('ALL');
                      setDateFrom('');
                      setDateTo('');
                      setAmountMin('');
                      setAmountMax('');
                      setOrdering('-created_at');
                      setTxnPage(1);
                    }}
                    className="text-xs text-terracotta hover:underline font-medium px-2 py-1"
                  >
                    Clear Filters
                  </button>
                )}
              </div>
            </div>

            {/* Date & Amount filter row */}
            <div className="flex flex-wrap items-center gap-3 pt-2 border-t border-line/60 text-xs text-muted">
              <div className="flex flex-wrap items-center gap-1.5">
                <Calendar size={13} className="text-muted" />
                <span>Date:</span>
                <input
                  type="date"
                  value={dateFrom}
                  onChange={(e) => {
                    setDateFrom(e.target.value);
                    setTxnPage(1);
                  }}
                  className="rounded border border-line bg-linen px-2 py-1 text-xs text-ink focus:border-terracotta focus:outline-none"
                />
                <span>to</span>
                <input
                  type="date"
                  value={dateTo}
                  onChange={(e) => {
                    setDateTo(e.target.value);
                    setTxnPage(1);
                  }}
                  className="rounded border border-line bg-linen px-2 py-1 text-xs text-ink focus:border-terracotta focus:outline-none"
                />
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <span>Amount (₹):</span>
                <input
                  type="number"
                  min="0"
                  placeholder="Min"
                  value={amountMin}
                  onChange={(e) => { setAmountMin(e.target.value); setTxnPage(1); }}
                  className="w-20 rounded border border-line bg-linen px-2 py-1 text-xs text-ink focus:border-terracotta focus:outline-none"
                />
                <span>–</span>
                <input
                  type="number"
                  min="0"
                  placeholder="Max"
                  value={amountMax}
                  onChange={(e) => { setAmountMax(e.target.value); setTxnPage(1); }}
                  className="w-20 rounded border border-line bg-linen px-2 py-1 text-xs text-ink focus:border-terracotta focus:outline-none"
                />
              </div>
            </div>
          </div>

          {/* Transactions Table */}
          <div className="overflow-hidden rounded-lg border border-line bg-paper shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-line bg-linen/70 text-xs uppercase tracking-wider text-muted font-semibold">
                  <tr>
                    <th className="px-4 py-3">Transaction ID</th>
                    <th className="px-4 py-3">Order ID</th>
                    <th className="px-4 py-3">Customer</th>
                    <th className="px-4 py-3">Method</th>
                    <th className="px-4 py-3">Amount</th>
                    <th className="px-4 py-3">Refunded</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Date</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {loading && transactions.length === 0 ? (
                    <tr>
                      <td colSpan={9} className="py-12 text-center text-muted">
                        Loading transactions...
                      </td>
                    </tr>
                  ) : transactions.length === 0 ? (
                    <tr>
                      <td colSpan={9} className="py-12 text-center text-muted">
                        No transactions found matching your criteria.
                      </td>
                    </tr>
                  ) : (
                    transactions.map((txn) => {
                      const remaining = Number(txn.remaining_refundable ?? (Number(txn.amount) - Number(txn.refunded_amount || 0)));
                      const canRefund = ['SUCCESS', 'CAPTURED', 'PARTIALLY_REFUNDED'].includes(txn.status) && remaining > 0;

                      return (
                        <tr key={txn.id} className="hover:bg-linen/40 transition-colors">
                          {/* Txn ID */}
                          <td className="px-4 py-3">
                            <div className="flex items-center gap-1.5">
                              <span className="font-mono text-xs font-semibold text-ink">{txn.transaction_id}</span>
                              <button
                                type="button"
                                onClick={() => handleCopyTxn(txn.transaction_id)}
                                className="rounded p-1 text-muted hover:bg-sand hover:text-ink transition-colors"
                                title="Copy Transaction ID"
                              >
                                {copiedTxnId === txn.transaction_id ? (
                                  <Check size={12} className="text-success" />
                                ) : (
                                  <Copy size={12} />
                                )}
                              </button>
                            </div>
                          </td>

                          {/* Order ID */}
                          <td className="px-4 py-3 font-mono font-semibold text-ink">
                            #{txn.order_id || txn.order}
                          </td>

                          {/* Customer */}
                          <td className="px-4 py-3">
                            <div className="font-medium text-ink">{txn.customer_name || '—'}</div>
                            <div className="text-xs text-muted">{txn.customer_email || txn.customer_phone || ''}</div>
                          </td>

                          {/* Method */}
                          <td className="px-4 py-3">
                            <MethodBadge method={txn.payment_method} />
                          </td>

                          {/* Amount */}
                          <td className="px-4 py-3 font-semibold text-ink">
                            ₹{Number(txn.amount).toFixed(2)}
                          </td>

                          {/* Refunded */}
                          <td className="px-4 py-3 font-mono text-xs text-danger">
                            {Number(txn.refunded_amount || 0) > 0 ? `₹${Number(txn.refunded_amount).toFixed(2)}` : '—'}
                          </td>

                          {/* Status */}
                          <td className="px-4 py-3">
                            <StatusBadge status={txn.status} />
                          </td>

                          {/* Date */}
                          <td className="px-4 py-3 text-xs text-muted whitespace-nowrap">
                            {new Date(txn.created_at).toLocaleDateString('en-IN', {
                              day: 'numeric',
                              month: 'short',
                              year: 'numeric',
                            })}
                          </td>

                          {/* Actions */}
                          <td className="px-4 py-3 text-right">
                            <div className="flex flex-wrap items-center justify-end gap-1.5">
                              <button
                                type="button"
                                onClick={() => setDetailsModalTxn(txn)}
                                className="rounded border border-line bg-paper px-2.5 py-1 text-xs font-medium text-ink hover:bg-sand transition-colors"
                              >
                                Details
                              </button>

                              {txn.payment_method === 'COD' && txn.status === 'PENDING' && (
                                <button
                                  type="button"
                                  disabled={busyTxnId === txn.id}
                                  onClick={() => handleMarkCodCollected(txn)}
                                  className="rounded border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-100 disabled:opacity-50"
                                >
                                  Mark Collected
                                </button>
                              )}

                              {txn.payment_method !== 'COD' && (txn.razorpay_payment_id || txn.transaction_id?.startsWith('pay_')) && (
                                <button
                                  type="button"
                                  disabled={busyTxnId === txn.id}
                                  onClick={() => handleRefreshRazorpayStatus(txn)}
                                  className="rounded border border-line bg-paper px-2.5 py-1 text-xs font-medium text-sky-700 hover:bg-sky-50 disabled:opacity-50"
                                >
                                  Sync Status
                                </button>
                              )}

                              {canRefund && (
                                <button
                                  type="button"
                                  onClick={() => setInitiateRefundTxn(txn)}
                                  className="rounded border border-line bg-paper px-2.5 py-1 text-xs font-medium text-danger hover:bg-danger/10 transition-colors"
                                >
                                  Refund
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            {totalTxnPages > 1 && (
              <div className="flex items-center justify-between border-t border-line bg-linen/40 px-4 py-3 text-xs text-muted">
                <div>
                  Page <strong className="text-ink">{txnPage}</strong> of <strong className="text-ink">{totalTxnPages}</strong> ({totalTxnCount} total)
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setTxnPage((p) => Math.max(p - 1, 1))}
                    disabled={txnPage <= 1}
                    className="rounded border border-line bg-paper px-2.5 py-1 font-medium text-ink hover:bg-sand disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    onClick={() => setTxnPage((p) => Math.min(p + 1, totalTxnPages))}
                    disabled={txnPage >= totalTxnPages}
                    className="rounded border border-line bg-paper px-2.5 py-1 font-medium text-ink hover:bg-sand disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 2: Refund Requests View */}
      {activeTab === 'refunds' && (
        <div className="space-y-4">
          {/* Refunds Filter */}
          <div className="flex flex-col gap-3 rounded-lg border border-line bg-paper p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted" />
              <input
                type="text"
                value={refundSearch}
                onChange={(e) => {
                  setRefundSearch(e.target.value);
                  setRefundPage(1);
                }}
                placeholder="Search refunds by ID, Order, Txn ID, or reason..."
                className="w-full rounded border border-line bg-linen py-2 pl-9 pr-3 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
              />
            </div>

            <div className="flex items-center gap-2">
              <select
                value={refundStatusFilter}
                onChange={(e) => {
                  setRefundStatusFilter(e.target.value);
                  setRefundPage(1);
                }}
                className="rounded border border-line bg-linen px-3 py-2 text-xs font-medium text-ink focus:border-terracotta focus:outline-none"
              >
                <option value="ALL">All Refund Statuses</option>
                <option value="PENDING">Pending Approval</option>
                <option value="APPROVED">Approved</option>
                <option value="COMPLETED">Completed</option>
                <option value="REJECTED">Rejected</option>
              </select>
            </div>
          </div>

          {/* Refund Requests Table */}
          <div className="overflow-hidden rounded-lg border border-line bg-paper shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-line bg-linen/70 text-xs uppercase tracking-wider text-muted font-semibold">
                  <tr>
                    <th className="px-4 py-3">Refund ID</th>
                    <th className="px-4 py-3">Order / Txn</th>
                    <th className="px-4 py-3">Customer</th>
                    <th className="px-4 py-3">Amount</th>
                    <th className="px-4 py-3">Reason</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Requested By & Date</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {loading && refundRequests.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="py-12 text-center text-muted">
                        Loading refund requests...
                      </td>
                    </tr>
                  ) : refundRequests.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="py-12 text-center text-muted">
                        No refund requests found.
                      </td>
                    </tr>
                  ) : (
                    refundRequests.map((ref) => {
                      const isPending = ref.status === 'PENDING' || ref.status === 'APPROVED';

                      return (
                        <tr key={ref.id} className="hover:bg-linen/40 transition-colors">
                          {/* Refund ID */}
                          <td className="px-4 py-3 font-mono font-semibold text-ink">
                            #{ref.id}
                          </td>

                          {/* Order / Txn */}
                          <td className="px-4 py-3">
                            <div className="font-semibold text-ink">Order #{ref.order_id}</div>
                            <div className="font-mono text-xs text-muted truncate max-w-[140px]">{ref.transaction_id}</div>
                          </td>

                          {/* Customer */}
                          <td className="px-4 py-3">
                            <div className="font-medium text-ink">{ref.customer_name || '—'}</div>
                            <div className="text-xs text-muted">{ref.customer_email || ''}</div>
                          </td>

                          {/* Amount */}
                          <td className="px-4 py-3 font-bold text-ink">
                            ₹{Number(ref.amount).toFixed(2)}
                          </td>

                          {/* Reason */}
                          <td className="px-4 py-3 text-xs text-muted max-w-[200px]">
                            <p className="truncate" title={ref.reason}>{ref.reason}</p>
                            {ref.rejection_reason && (
                              <p className="text-danger truncate" title={ref.rejection_reason}>
                                Rejected: {ref.rejection_reason}
                              </p>
                            )}
                          </td>

                          {/* Status */}
                          <td className="px-4 py-3">
                            <StatusBadge status={ref.status} />
                          </td>

                          {/* Requested By & Date */}
                          <td className="px-4 py-3 text-xs text-muted whitespace-nowrap">
                            <div>{ref.requested_by || 'Admin'}</div>
                            <div>{new Date(ref.requested_at).toLocaleDateString('en-IN')}</div>
                          </td>

                          {/* Actions */}
                          <td className="px-4 py-3 text-right">
                            {isPending ? (
                              <div className="flex items-center justify-end gap-1.5">
                                <button
                                  type="button"
                                  onClick={() => handleApproveRefund(ref.id)}
                                  className="btn-primary px-2.5 py-1 text-xs font-semibold"
                                  title="Approve and execute refund with payment provider"
                                >
                                  Approve
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setRejectRefundReq(ref)}
                                  className="rounded border border-line bg-paper px-2 py-1 text-xs font-medium text-danger hover:bg-danger/10 transition-colors"
                                  title="Reject refund request"
                                >
                                  Reject
                                </button>
                              </div>
                            ) : (
                              <span className="text-xs text-muted font-mono">{ref.refund_transaction_id || 'Processed'}</span>
                            )}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            {totalRefundPages > 1 && (
              <div className="flex items-center justify-between border-t border-line bg-linen/40 px-4 py-3 text-xs text-muted">
                <div>
                  Page <strong className="text-ink">{refundPage}</strong> of <strong className="text-ink">{totalRefundPages}</strong> ({totalRefundCount} total)
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setRefundPage((p) => Math.max(p - 1, 1))}
                    disabled={refundPage <= 1}
                    className="rounded border border-line bg-paper px-2.5 py-1 font-medium text-ink hover:bg-sand disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    onClick={() => setRefundPage((p) => Math.min(p + 1, totalRefundPages))}
                    disabled={refundPage >= totalRefundPages}
                    className="rounded border border-line bg-paper px-2.5 py-1 font-medium text-ink hover:bg-sand disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Modals */}
      {detailsModalTxn && (
        <TransactionDetailsModal
          transaction={detailsModalTxn}
          onClose={() => setDetailsModalTxn(null)}
          onRefundClick={(txn) => setInitiateRefundTxn(txn)}
          onVerified={() => {
            fetchStats();
            fetchTransactions();
          }}
        />
      )}

      {initiateRefundTxn && (
        <InitiateRefundModal
          transaction={initiateRefundTxn}
          onClose={() => setInitiateRefundTxn(null)}
          onRefundProcessed={() => {
            fetchStats();
            fetchTransactions();
          }}
        />
      )}

      {rejectRefundReq && (
        <RejectRefundModal
          refundRequest={rejectRefundReq}
          onClose={() => setRejectRefundReq(null)}
          onRejected={() => {
            fetchStats();
            fetchRefundRequests();
          }}
        />
      )}
    </div>
  );
}
