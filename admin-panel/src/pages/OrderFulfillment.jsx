import { useEffect, useState, useMemo } from 'react';
import {
  Download,
  Filter,
  Package,
  PackageCheck,
  RefreshCw,
  RotateCcw,
  Search,
  ShoppingBag,
  Truck,
  CheckCircle2,
  X,
  CreditCard,
} from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import OrderRow from '../components/OrderRow.jsx';
import OrderDetailsModal from '../components/OrderDetailsModal.jsx';
import DeliveryUpdateModal from '../components/DeliveryUpdateModal.jsx';
import { useOrderDeletion } from '../context/OrderDeletionContext.jsx';
import { useBulkSelection } from '../hooks/useBulkSelection.js';
import {
  BulkActionToolbar,
  BulkResultSummary,
  SelectAllCheckbox,
} from '../components/BulkActionToolbar.jsx';
import { adminOrdersApi, adaptAdminOrder } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';
import {
  ORDER_STATUS_LABELS,
  ORDER_STATUS_OPTIONS,
  PAYMENT_STATUS_LABELS,
  PAYMENT_STATUS_OPTIONS,
  formatAdminOrderAmount,
  formatAdminOrderDate,
} from '../data/orderStatus';

function getOrderPage(data) {
  if (Array.isArray(data)) {
    return { results: data, count: data.length, next: null, previous: null };
  }
  if (data && Array.isArray(data.results)) {
    const responseCount = Number(data.count);
    return {
      results: data.results,
      count: Number.isFinite(responseCount) ? responseCount : data.results.length,
      next: data.next,
      previous: data.previous,
    };
  }
  throw new Error('The orders service returned an unsupported response.');
}

export default function OrderFulfillment() {
  const location = useLocation();
  const navigate = useNavigate();
  const { registerPendingDeletion } = useOrderDeletion();

  // Active view: 'orders' or 'returns'
  const [activeView, setActiveView] = useState('orders');

  // Orders State
  const [orders, setOrders] = useState([]);
  const [count, setCount] = useState(0);
  const [next, setNext] = useState(null);
  const [previous, setPrevious] = useState(null);
  const [statusFilter, setStatusFilter] = useState('');
  const [paymentFilter, setPaymentFilter] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [reloadVersion, setReloadVersion] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [selectedOrderId, setSelectedOrderId] = useState(null);
  const [editingOrder, setEditingOrder] = useState(null);
  const [openingEditorId, setOpeningEditorId] = useState(null);
  const [exportingCsv, setExportingCsv] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteLoading, setDeleteLoading] = useState(false);

  const {
    selectedItems: selectedOrders,
    selectedCount,
    isSelected,
    toggleOne,
    allOnPageSelected,
    someOnPageSelected,
    toggleSelectAllOnPage,
    clearSelection,
  } = useBulkSelection(orders);
  const [bulkStatusModalOpen, setBulkStatusModalOpen] = useState(false);
  const [bulkStatusValue, setBulkStatusValue] = useState('PROCESSING');
  const [bulkCancellationReason, setBulkCancellationReason] = useState('');
  const [bulkDeliveryNotes, setBulkDeliveryNotes] = useState('');
  const [bulkSubmitting, setBulkSubmitting] = useState(false);
  const [bulkResult, setBulkResult] = useState(null);

  // Return Requests State
  const [returns, setReturns] = useState([]);
  const [returnsLoading, setReturnsLoading] = useState(false);
  const [returnsFilter, setReturnsFilter] = useState('');

  useEffect(() => {
    const orderId = Number(location.state?.openOrderId);
    if (!Number.isSafeInteger(orderId) || orderId < 1) return;
    setSelectedOrderId(orderId);
    navigate(location.pathname, { replace: true, state: null });
  }, [location.pathname, location.state, navigate]);

  // Load Orders
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    const params = { page, page_size: 20 };
    if (statusFilter) params.status = statusFilter;
    if (paymentFilter) params.payment_status = paymentFilter;
    if (search) params.search = search;

    adminOrdersApi
      .getAll(params)
      .then((data) => {
        if (!active) return;
        const orderPage = getOrderPage(data);
        setOrders(orderPage.results.map(adaptAdminOrder));
        setCount(orderPage.count);
        setNext(orderPage.next);
        setPrevious(orderPage.previous);
      })
      .catch((requestError) => {
        if (active) setError(getApiErrorMessage(requestError, 'Orders could not be loaded.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [statusFilter, paymentFilter, page, reloadVersion, search]);

  useEffect(() => {
    const refreshAfterUndo = () => setReloadVersion((version) => version + 1);
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    window.addEventListener('admin:order-deletion-updated', refreshAfterUndo);
    return () => {
      window.removeEventListener('admin:undo-completed', refreshAfterUndo);
      window.removeEventListener('admin:order-deletion-updated', refreshAfterUndo);
    };
  }, []);

  const confirmDeleteOrder = async () => {
    if (!deleteTarget) return;
    setDeleteLoading(true);
    setError('');
    try {
      const resp = await adminOrdersApi.deleteOrder(deleteTarget.id);
      registerPendingDeletion(resp);
      setNotice(resp.message || `Order #${deleteTarget.id} scheduled for deletion.`);
      if (selectedOrderId === deleteTarget.id) {
        setSelectedOrderId(null);
      }
      setDeleteTarget(null);
      setReloadVersion((version) => version + 1);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'Could not schedule order deletion.'));
      setDeleteTarget(null);
    } finally {
      setDeleteLoading(false);
    }
  };

  const handleBulkStatusSubmit = async (event) => {
    event.preventDefault();
    if (!selectedOrders.length) return;
    if (bulkStatusValue === 'CANCELLED' && !bulkCancellationReason.trim()) {
      setError('A cancellation reason is required when bulk cancelling orders.');
      return;
    }

    setBulkSubmitting(true);
    setError('');
    setBulkResult(null);
    try {
      const payload = {
        orders: selectedOrders.map((order) => ({
          id: order.id,
          expected_updated_at: order.updated_at,
        })),
        status: bulkStatusValue,
      };
      if (bulkDeliveryNotes.trim()) payload.delivery_notes = bulkDeliveryNotes.trim();
      if (bulkStatusValue === 'CANCELLED') payload.cancellation_reason = bulkCancellationReason.trim();

      const resp = await adminOrdersApi.bulkUpdateStatus(payload);
      setBulkResult(resp);
      setBulkStatusModalOpen(false);
      setBulkCancellationReason('');
      setBulkDeliveryNotes('');
      clearSelection();
      setReloadVersion((version) => version + 1);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError, 'Bulk order status update failed.'));
    } finally {
      setBulkSubmitting(false);
    }
  };

  // Load Returns
  const loadReturns = () => {
    setReturnsLoading(true);
    const params = {};
    if (returnsFilter) params.status = returnsFilter;
    adminOrdersApi
      .getReturnRequests(params)
      .then((data) => {
        const list = Array.isArray(data) ? data : data.results || [];
        setReturns(list);
      })
      .catch(() => {})
      .finally(() => {
        setReturnsLoading(false);
      });
  };

  useEffect(() => {
    if (activeView === 'returns') {
      loadReturns();
    }
  }, [activeView, returnsFilter, reloadVersion]);

  // KPI Quick Stats
  const kpiStats = useMemo(() => {
    let activeOrders = 0;
    let inTransit = 0;
    let delivered = 0;
    orders.forEach((o) => {
      if (['PENDING', 'CONFIRMED', 'PROCESSING', 'PACKED'].includes(o.status)) {
        activeOrders += 1;
      } else if (['SHIPPED', 'OUT_FOR_DELIVERY'].includes(o.status)) {
        inTransit += 1;
      } else if (o.status === 'DELIVERED') {
        delivered += 1;
      }
    });
    return { activeOrders, inTransit, delivered };
  }, [orders]);

  const refresh = () => {
    setNotice('');
    setReloadVersion((version) => version + 1);
  };

  const updateComplete = (result, committed = true) => {
    if (committed) {
      setNotice(
        result.audit?.recorded === false ? result.audit.warning : 'Order update saved successfully.'
      );
    }
    setReloadVersion((version) => version + 1);
  };

  const submitSearch = (event) => {
    event.preventDefault();
    setPage(1);
    setSearch(searchInput.trim());
  };

  const openEditor = async (id) => {
    setNotice('');
    setOpeningEditorId(id);
    try {
      const currentOrder = await adminOrdersApi.getById(id);
      setEditingOrder(currentOrder);
    } catch (requestError) {
      setNotice(getApiErrorMessage(requestError, 'Current order details could not be loaded.'));
    } finally {
      setOpeningEditorId(null);
    }
  };

  const handleDownloadCsv = async () => {
    setExportingCsv(true);
    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      if (paymentFilter) params.payment_status = paymentFilter;
      if (search) params.search = search;
      await adminOrdersApi.downloadOrdersCsv(params);
      setNotice('Orders export CSV downloaded successfully.');
    } catch {
      setNotice('Failed to download orders CSV.');
    } finally {
      setExportingCsv(false);
    }
  };

  const handleReviewReturn = async (returnId, status, notes = '') => {
    if (!window.confirm(`Update return status to "${status}"?`)) return;
    try {
      await adminOrdersApi.reviewReturnRequest(returnId, { status, admin_notes: notes });
      setNotice(`Return request #${returnId} updated to ${status}.`);
      loadReturns();
      setReloadVersion((v) => v + 1);
    } catch (err) {
      alert(getApiErrorMessage(err, 'Failed to update return request status.'));
    }
  };

  return (
    <div className="mx-auto max-w-[1400px] space-y-6">
      {/* Page Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-ink">Order Management</h1>
          <p className="mt-1 font-bangla text-xs text-terracotta">
            অর্ডার ফুলফিলমেন্ট ও ট্র্যাকিং • Lifecycle statuses, shipping couriers, invoices, and returns
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleDownloadCsv}
            disabled={exportingCsv}
            className="btn btn-outline btn-sm flex items-center gap-1.5"
            title="Download CSV report of orders"
          >
            <Download size={14} /> {exportingCsv ? 'Exporting...' : 'Export CSV'}
          </button>
          <button
            type="button"
            className="btn btn-outline btn-sm flex items-center gap-1.5"
            onClick={refresh}
            disabled={loading}
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-line/70 bg-white p-4">
          <div className="flex items-center justify-between text-muted">
            <span className="text-xs font-semibold uppercase tracking-wider">Total Orders</span>
            <ShoppingBag size={18} className="text-terracotta" />
          </div>
          <p className="mt-2 text-2xl font-bold text-ink">{count}</p>
          <p className="mt-0.5 text-xs text-muted">Across all channels</p>
        </div>

        <div className="rounded-xl border border-line/70 bg-white p-4">
          <div className="flex items-center justify-between text-muted">
            <span className="text-xs font-semibold uppercase tracking-wider">In Processing</span>
            <Package size={18} className="text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-amber-800">{kpiStats.activeOrders}</p>
          <p className="mt-0.5 text-xs text-muted">Pending, printing, packing</p>
        </div>

        <div className="rounded-xl border border-line/70 bg-white p-4">
          <div className="flex items-center justify-between text-muted">
            <span className="text-xs font-semibold uppercase tracking-wider">In Transit</span>
            <Truck size={18} className="text-sky-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-sky-800">{kpiStats.inTransit}</p>
          <p className="mt-0.5 text-xs text-muted">Dispatched with couriers</p>
        </div>

        <div className="rounded-xl border border-line/70 bg-white p-4">
          <div className="flex items-center justify-between text-muted">
            <span className="text-xs font-semibold uppercase tracking-wider">Delivered</span>
            <PackageCheck size={18} className="text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-emerald-800">{kpiStats.delivered}</p>
          <p className="mt-0.5 text-xs text-muted">Fulfilled successfully</p>
        </div>
      </div>

      {/* Notice Banner */}
      {notice && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs font-medium text-emerald-900 animate-in fade-in">
          <span>{notice}</span>
          <button onClick={() => setNotice('')} className="rounded p-1 hover:bg-black/5">
            <X size={14} />
          </button>
        </div>
      )}

      {/* View Tabs: All Orders vs Return Requests */}
      <div className="flex border-b border-line gap-6 text-sm font-semibold">
        <button
          type="button"
          onClick={() => setActiveView('orders')}
          className={`flex items-center gap-2 border-b-2 py-3 transition-colors ${
            activeView === 'orders'
              ? 'border-terracotta text-terracotta'
              : 'border-transparent text-muted hover:text-ink'
          }`}
        >
          <ShoppingBag size={16} /> All Orders
        </button>

        <button
          type="button"
          onClick={() => setActiveView('returns')}
          className={`flex items-center gap-2 border-b-2 py-3 transition-colors ${
            activeView === 'returns'
              ? 'border-terracotta text-terracotta'
              : 'border-transparent text-muted hover:text-ink'
          }`}
        >
          <RotateCcw size={16} /> Return Requests
        </button>
      </div>

      {/* ORDERS VIEW */}
      {activeView === 'orders' && (
        <div className="space-y-4">
          {/* Filters Bar */}
          <div className="flex flex-col gap-3 rounded-xl border border-line/70 bg-white p-4">
            {/* Status Chips */}
            <div className="no-scrollbar flex gap-1.5 overflow-x-auto pb-1">
              <button
                type="button"
                onClick={() => {
                  setStatusFilter('');
                  setPage(1);
                }}
                className={`chip ${!statusFilter ? 'chip-active' : ''}`}
              >
                All Statuses
              </button>
              {ORDER_STATUS_OPTIONS.map(([value, label]) => (
                <button
                  type="button"
                  key={value}
                  onClick={() => {
                    setStatusFilter(value);
                    setPage(1);
                  }}
                  className={`chip whitespace-nowrap ${statusFilter === value ? 'chip-active' : ''}`}
                >
                  {label}
                </button>
              ))}
            </div>

            {/* Second Row: Payment Filter & Search Form */}
            <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2 border-t border-line/40">
              {/* Payment Filter Dropdown */}
              <div className="flex items-center gap-2 w-full sm:w-auto">
                <CreditCard size={15} className="text-muted shrink-0" />
                <select
                  value={paymentFilter}
                  onChange={(e) => {
                    setPaymentFilter(e.target.value);
                    setPage(1);
                  }}
                  className="field h-9 text-xs py-0 sm:w-48"
                >
                  <option value="">All Payment States</option>
                  {PAYMENT_STATUS_OPTIONS.map(([val, label]) => (
                    <option key={val} value={val}>{label}</option>
                  ))}
                </select>
              </div>

              {/* Search Form */}
              <form onSubmit={submitSearch} className="flex w-full gap-2 sm:max-w-md">
                <div className="relative flex-1">
                  <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
                  <input
                    id="order-search"
                    className="field h-9 pl-9 pr-8 text-xs"
                    value={searchInput}
                    maxLength="100"
                    onChange={(event) => setSearchInput(event.target.value)}
                    placeholder="Search by order ID, name, email, phone, city, tracking..."
                  />
                  {searchInput && (
                    <button
                      type="button"
                      onClick={() => {
                        setSearchInput('');
                        setSearch('');
                      }}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink"
                    >
                      <X size={13} />
                    </button>
                  )}
                </div>
                <button type="submit" className="btn btn-ink btn-sm h-9 px-4 text-xs">
                  Search
                </button>
              </form>
            </div>
          </div>

          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
              <p>{error}</p>
              <button type="button" className="btn btn-outline btn-sm mt-3" onClick={refresh}>Retry</button>
            </div>
          )}

          <BulkResultSummary
            result={bulkResult}
            itemLabel="order"
            onDismiss={() => setBulkResult(null)}
          />

          <BulkActionToolbar
            selectedCount={selectedCount}
            onClear={clearSelection}
            itemLabel="order"
          >
            <button
              type="button"
              onClick={() => setBulkStatusModalOpen(true)}
              className="btn btn-primary btn-sm"
            >
              Bulk Update Status
            </button>
          </BulkActionToolbar>

          {/* Orders Table */}
          <div className="rounded-xl border border-line/70 bg-white overflow-hidden shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-sand/30 font-semibold text-muted border-b border-line">
                  <tr>
                    <th className="w-10 px-4 py-3">
                      <SelectAllCheckbox
                        checked={allOnPageSelected}
                        indeterminate={someOnPageSelected}
                        onChange={toggleSelectAllOnPage}
                        label="Select all orders on current page"
                      />
                    </th>
                    <th className="px-4 py-3">Order ID & Courier</th>
                    <th className="px-4 py-3">Customer & Recipient</th>
                    <th className="hidden px-4 py-3 sm:table-cell">Placed Date</th>
                    <th className="hidden px-4 py-3 md:table-cell">Items</th>
                    <th className="px-4 py-3">Total Amount</th>
                    <th className="px-4 py-3">Status & Payment</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {!loading && !error && orders.map((order) => (
                    <OrderRow
                      key={order.id}
                      order={order}
                      onView={setSelectedOrderId}
                      onDelivery={openEditor}
                      onDelete={setDeleteTarget}
                      deliveryLoading={openingEditorId === order.id}
                      selected={isSelected(order.id)}
                      onToggleSelect={toggleOne}
                    />
                  ))}
                  {loading && (
                    <tr>
                      <td colSpan={8} className="px-4 py-16 text-center text-muted">
                        <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-terracotta border-t-transparent" />
                        <p className="mt-2 text-xs">Loading orders…</p>
                      </td>
                    </tr>
                  )}
                  {!loading && !error && orders.length === 0 && (
                    <tr>
                      <td colSpan={8} className="px-4 py-16 text-center text-muted">
                        <ShoppingBag size={28} className="mx-auto mb-2 text-faint" />
                        <p className="font-semibold text-ink">No orders found</p>
                        <p className="text-xs mt-0.5">Try modifying your search or status filter.</p>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination Bar */}
            <div className="flex items-center justify-between border-t border-line px-5 py-3.5 text-xs text-muted">
              <span>
                {count > 0 ? `Showing ${(page - 1) * 20 + 1} to ${Math.min(page * 20, count)} of ${count} orders` : '0 orders'}
              </span>
              {(previous || next) && (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    className="btn btn-outline btn-sm px-3 text-xs"
                    disabled={!previous || loading}
                    onClick={() => setPage((value) => Math.max(1, value - 1))}
                  >
                    Previous
                  </button>
                  <span className="font-semibold text-ink px-2">Page {page}</span>
                  <button
                    type="button"
                    className="btn btn-outline btn-sm px-3 text-xs"
                    disabled={!next || loading}
                    onClick={() => setPage((value) => value + 1)}
                  >
                    Next
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* RETURNS MANAGEMENT VIEW */}
      {activeView === 'returns' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between gap-3 rounded-xl border border-line/70 bg-white p-4">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-muted">Filter Status:</span>
              {['', 'PENDING', 'APPROVED', 'ITEMS_RECEIVED', 'COMPLETED', 'REJECTED'].map((st) => (
                <button
                  key={st}
                  onClick={() => setReturnsFilter(st)}
                  className={`chip text-xs ${returnsFilter === st ? 'chip-active' : ''}`}
                >
                  {st || 'All Returns'}
                </button>
              ))}
            </div>

            <button
              onClick={loadReturns}
              disabled={returnsLoading}
              className="btn btn-outline btn-sm flex items-center gap-1.5"
            >
              <RefreshCw size={13} className={returnsLoading ? 'animate-spin' : ''} /> Refresh
            </button>
          </div>

          <div className="rounded-xl border border-line/70 bg-white overflow-hidden shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-sand/30 font-semibold text-muted border-b border-line">
                  <tr>
                    <th className="px-4 py-3">Return ID</th>
                    <th className="px-4 py-3">Order</th>
                    <th className="px-4 py-3">Customer</th>
                    <th className="px-4 py-3">Reason</th>
                    <th className="px-4 py-3">Refund Amount</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {returnsLoading ? (
                    <tr>
                      <td colSpan={7} className="p-12 text-center text-muted">
                        <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-terracotta border-t-transparent" />
                        <p className="mt-2 text-xs">Loading return requests...</p>
                      </td>
                    </tr>
                  ) : returns.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="p-12 text-center text-muted">
                        <RotateCcw size={28} className="mx-auto mb-2 text-faint" />
                        <p className="font-semibold text-ink">No return requests found</p>
                      </td>
                    </tr>
                  ) : (
                    returns.map((ret) => (
                      <tr key={ret.id} className="hover:bg-sand/20 transition-colors">
                        <td className="px-4 py-3 font-mono font-semibold text-ink">#{ret.id}</td>
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => setSelectedOrderId(ret.order)}
                            className="font-medium text-terracotta hover:underline font-mono"
                          >
                            Order #{ret.order}
                          </button>
                        </td>
                        <td className="px-4 py-3">
                          <p className="font-medium text-ink">{ret.customer_name || 'Customer'}</p>
                          <p className="text-muted text-[11px]">{ret.customer_email}</p>
                        </td>
                        <td className="px-4 py-3 max-w-[260px] truncate" title={ret.reason}>
                          {ret.reason}
                        </td>
                        <td className="px-4 py-3 font-semibold text-ink">
                          {formatAdminOrderAmount(ret.refund_amount)}
                        </td>
                        <td className="px-4 py-3">
                          <span className={`inline-block rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                            ret.status === 'COMPLETED'
                              ? 'bg-emerald-100 text-emerald-800'
                              : ret.status === 'REJECTED'
                              ? 'bg-red-100 text-red-800'
                              : 'bg-amber-100 text-amber-800'
                          }`}>
                            {ret.status_display || ret.status}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="flex items-center justify-end gap-1.5">
                            {ret.status === 'PENDING' && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => handleReviewReturn(ret.id, 'APPROVED')}
                                  className="btn btn-outline btn-sm text-emerald-700 h-7 px-2.5 text-[11px]"
                                >
                                  Approve
                                </button>
                                <button
                                  type="button"
                                  onClick={() => handleReviewReturn(ret.id, 'REJECTED')}
                                  className="btn btn-outline btn-sm text-danger h-7 px-2.5 text-[11px]"
                                >
                                  Reject
                                </button>
                              </>
                            )}
                            {ret.status === 'APPROVED' && (
                              <button
                                type="button"
                                onClick={() => handleReviewReturn(ret.id, 'ITEMS_RECEIVED')}
                                className="btn btn-outline btn-sm text-indigo-700 h-7 px-2.5 text-[11px]"
                              >
                                Items Received
                              </button>
                            )}
                            {ret.status === 'ITEMS_RECEIVED' && (
                              <button
                                type="button"
                                onClick={() => handleReviewReturn(ret.id, 'COMPLETED')}
                                className="btn btn-ink btn-sm h-7 px-2.5 text-[11px]"
                              >
                                Complete & Refund
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* Order Details Modal */}
      {selectedOrderId && (
        <OrderDetailsModal
          orderId={selectedOrderId}
          reloadVersion={reloadVersion}
          onClose={() => setSelectedOrderId(null)}
          onEdit={(order) => setEditingOrder(order)}
          onOrderUpdated={() => setReloadVersion((v) => v + 1)}
        />
      )}

      {/* Delivery & Fulfilment Update Modal */}
      {editingOrder && (
        <DeliveryUpdateModal
          order={editingOrder}
          onClose={() => setEditingOrder(null)}
          onUpdated={(result) => updateComplete(result, result.audit?.not_required !== true)}
        />
      )}

      {/* Scheduled Order Deletion Confirmation Modal */}
      {deleteTarget && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-order-modal-title"
        >
          <div className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-xl">
            <h3 id="delete-order-modal-title" className="font-serif text-lg font-semibold text-ink">
              Delete Order #{deleteTarget.id}
            </h3>
            <p className="mt-2 text-xs leading-relaxed text-muted">
              Are you sure you want to delete this order? It will be moved to the Recycle Bin where you can restore it anytime. Financial and payment records remain protected.
            </p>
            <div className="mt-5 flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                disabled={deleteLoading}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDeleteOrder}
                disabled={deleteLoading}
                className="btn btn-sm bg-danger text-white hover:bg-red-700"
              >
                {deleteLoading ? 'Scheduling…' : 'Yes, Delete Order'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Bulk Update Order Status Modal */}
      {bulkStatusModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-labelledby="bulk-order-status-title"
        >
          <form
            onSubmit={handleBulkStatusSubmit}
            className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-xl space-y-4"
          >
            <div>
              <h3 id="bulk-order-status-title" className="font-serif text-lg font-semibold text-ink">
                Bulk Update Order Status
              </h3>
              <p className="mt-1 text-xs text-muted">
                You are updating <span className="font-semibold text-ink">{selectedCount}</span> selected order{selectedCount === 1 ? '' : 's'}. Payment status will not be altered.
              </p>
            </div>

            <div>
              <label htmlFor="bulk-order-status-select" className="label">
                New Order Status
              </label>
              <select
                id="bulk-order-status-select"
                className="field"
                value={bulkStatusValue}
                onChange={(e) => setBulkStatusValue(e.target.value)}
              >
                {ORDER_STATUS_OPTIONS.filter(([val]) => val !== 'REFUNDED').map(([val, label]) => (
                  <option key={val} value={val}>{label}</option>
                ))}
              </select>
            </div>

            {bulkStatusValue === 'CANCELLED' && (
              <div>
                <label htmlFor="bulk-order-cancel-reason" className="label">
                  Cancellation Reason <span className="text-danger">*</span>
                </label>
                <textarea
                  id="bulk-order-cancel-reason"
                  rows={2}
                  required
                  className="field"
                  value={bulkCancellationReason}
                  onChange={(e) => setBulkCancellationReason(e.target.value)}
                  placeholder="Enter reason for cancelling selected orders..."
                />
              </div>
            )}

            <div>
              <label htmlFor="bulk-order-delivery-notes" className="label">
                Delivery Note (optional)
              </label>
              <input
                id="bulk-order-delivery-notes"
                type="text"
                className="field"
                value={bulkDeliveryNotes}
                onChange={(e) => setBulkDeliveryNotes(e.target.value)}
                placeholder="Optional note recorded on updated orders"
              />
            </div>

            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setBulkStatusModalOpen(false)}
                disabled={bulkSubmitting}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={bulkSubmitting}
                className="btn btn-primary btn-sm"
              >
                {bulkSubmitting ? 'Updating…' : `Update ${selectedCount} Order${selectedCount === 1 ? '' : 's'}`}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
