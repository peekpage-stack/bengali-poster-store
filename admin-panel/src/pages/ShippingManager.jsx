import { useEffect, useState, useMemo, useCallback } from 'react';
import {
  Truck,
  Search,
  Filter,
  Copy,
  Check,
  Bell,
  Clock,
  History,
  AlertCircle,
  RefreshCw,
  ExternalLink,
  Phone,
  ShieldCheck,
  Calendar,
} from 'lucide-react';
import { adminOrdersApi, adaptAdminOrder } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';
import ManualCourierModal from '../components/ManualCourierModal';
import ManualStatusModal from '../components/ManualStatusModal';
import NotifyCustomerModal from '../components/NotifyCustomerModal';
import StatusTimelineModal from '../components/StatusTimelineModal';
import { ORDER_STATUS_LABELS } from '../data/orderStatus';

function PaymentBadge({ status }) {
  const styles = {
    PAID: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    PENDING: 'bg-amber-50 text-amber-800 border-amber-200',
    FAILED: 'bg-rose-50 text-rose-800 border-rose-200',
    REFUNDED: 'bg-purple-50 text-purple-800 border-purple-200',
    PARTIALLY_REFUNDED: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  };
  const label = {
    PAID: 'Paid',
    PENDING: 'Pending',
    FAILED: 'Failed',
    REFUNDED: 'Refunded',
    PARTIALLY_REFUNDED: 'Partially Refunded',
  }[status] || status;

  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${styles[status] || 'bg-gray-50 text-gray-700 border-gray-200'}`}>
      {label}
    </span>
  );
}

function OrderStatusBadge({ status }) {
  const styles = {
    PENDING: 'bg-amber-100 text-amber-900',
    CONFIRMED: 'bg-blue-100 text-blue-900',
    PROCESSING: 'bg-indigo-100 text-indigo-900',
    PACKED: 'bg-teal-100 text-teal-900',
    SHIPPED: 'bg-sky-100 text-sky-900',
    OUT_FOR_DELIVERY: 'bg-cyan-100 text-cyan-900',
    DELIVERED: 'bg-emerald-100 text-emerald-900',
    FAILED_DELIVERY: 'bg-orange-100 text-orange-900',
    CANCELLED: 'bg-rose-100 text-rose-900',
    RETURNED: 'bg-purple-100 text-purple-900',
    REFUNDED: 'bg-violet-100 text-violet-900',
  };

  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${styles[status] || 'bg-linen text-ink'}`}>
      {ORDER_STATUS_LABELS[status] || status}
    </span>
  );
}

const COURIER_FILTER_OPTIONS = [
  'All Couriers',
  'Blue Dart',
  'Delhivery',
  'DTDC',
  'India Post',
  'Ekart Logistics',
  'Shadowfax',
  'Xpressbees',
  'Professional Couriers',
];

export default function ShippingManager() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [courierFilter, setCourierFilter] = useState('ALL');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalCount, setTotalCount] = useState(0);

  // Modals state
  const [courierModalOrder, setCourierModalOrder] = useState(null);
  const [statusModalOrder, setStatusModalOrder] = useState(null);
  const [notifyModalOrder, setNotifyModalOrder] = useState(null);
  const [timelineModalOrder, setTimelineModalOrder] = useState(null);
  const [copiedAwb, setCopiedAwb] = useState(null);

  const fetchOrders = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = {
        page,
        page_size: 15,
      };
      if (search.trim()) params.search = search.trim();
      if (statusFilter !== 'ALL') params.status = statusFilter;
      if (courierFilter !== 'ALL') params.courier = courierFilter;
      if (dateFrom) params.date_from = dateFrom;
      if (dateTo) params.date_to = dateTo;

      const data = await adminOrdersApi.getAll(params);
      const adapted = (data.results || data || []).map(adaptAdminOrder);
      setOrders(adapted);
      setTotalCount(data.count ?? adapted.length);
      setTotalPages(data.total_pages || Math.ceil((data.count || adapted.length) / 15) || 1);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load shipping orders.'));
    } finally {
      setLoading(false);
    }
  }, [page, search, statusFilter, courierFilter, dateFrom, dateTo]);

  useEffect(() => {
    fetchOrders();
  }, [fetchOrders]);

  const handleCopyAwb = async (awb) => {
    if (!awb) return;
    try {
      await navigator.clipboard.writeText(awb);
      setCopiedAwb(awb);
      setTimeout(() => setCopiedAwb(null), 2000);
    } catch {
      setCopiedAwb(null);
    }
  };

  const handleOrderUpdated = (result) => {
    // Refresh the list after an update
    fetchOrders();
  };

  // Quick stats calculation
  const stats = useMemo(() => {
    const readyToShip = orders.filter((o) => ['CONFIRMED', 'PROCESSING', 'PACKED'].includes(o.status)).length;
    const inTransit = orders.filter((o) => ['SHIPPED', 'OUT_FOR_DELIVERY'].includes(o.status)).length;
    const delivered = orders.filter((o) => o.status === 'DELIVERED').length;
    return {
      total: totalCount || orders.length,
      readyToShip,
      inTransit,
      delivered,
    };
  }, [orders, totalCount]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="font-serif text-2xl font-bold text-ink sm:text-3xl">Shipping & Delivery</h1>
            <span className="rounded bg-terracotta/15 px-2.5 py-0.5 text-xs font-semibold text-terracotta">
              Manual AWB Mode
            </span>
          </div>
          <p className="mt-1 font-bangla text-sm text-terracotta">
            শিপিং ও ম্যানুয়াল কুরিয়ার ব্যবস্থাপনা — AWB ও ডেলিভারি ট্র্যাকিং
          </p>
        </div>

        <button
          onClick={fetchOrders}
          disabled={loading}
          className="flex items-center gap-1.5 self-start rounded border border-line bg-paper px-3 py-1.5 text-sm font-medium text-ink hover:bg-sand transition-colors"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          <span>Refresh</span>
        </button>
      </div>

      {/* KPI Stats */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted">Total Shipments</p>
          <p className="mt-1 text-2xl font-bold text-ink">{stats.total}</p>
          <p className="text-xs text-muted mt-0.5">All customer orders</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted">Ready to Ship</p>
          <p className="mt-1 text-2xl font-bold text-amber-600">{stats.readyToShip}</p>
          <p className="text-xs text-muted mt-0.5">Confirmed / Processing / Packed</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted">In Transit</p>
          <p className="mt-1 text-2xl font-bold text-sky-600">{stats.inTransit}</p>
          <p className="text-xs text-muted mt-0.5">Dispatched / Out for Delivery</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted">Delivered</p>
          <p className="mt-1 text-2xl font-bold text-emerald-600">{stats.delivered}</p>
          <p className="text-xs text-muted mt-0.5">Completed deliveries</p>
        </div>
      </div>

      {/* Search & Filters */}
      <div className="rounded-lg border border-line bg-paper p-4 space-y-3">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
          {/* Search bar */}
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search by Order ID, Customer name, Phone, or AWB number..."
              className="w-full rounded border border-line bg-linen py-2 pl-9 pr-3 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
            />
          </div>

          {/* Status Filter */}
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded border border-line bg-linen px-3 py-2 text-xs font-medium text-ink focus:border-terracotta focus:outline-none"
            >
              <option value="ALL">All Order Statuses</option>
              <option value="CONFIRMED">Confirmed</option>
              <option value="PROCESSING">Processing & Printing</option>
              <option value="PACKED">Packed</option>
              <option value="SHIPPED">Dispatched / In Transit</option>
              <option value="OUT_FOR_DELIVERY">Out for Delivery</option>
              <option value="DELIVERED">Delivered</option>
              <option value="FAILED_DELIVERY">Failed Delivery</option>
              <option value="RETURNED">Returned</option>
            </select>

            {/* Courier Filter */}
            <select
              value={courierFilter}
              onChange={(e) => {
                setCourierFilter(e.target.value);
                setPage(1);
              }}
              className="rounded border border-line bg-linen px-3 py-2 text-xs font-medium text-ink focus:border-terracotta focus:outline-none"
            >
              <option value="ALL">All Couriers</option>
              {COURIER_FILTER_OPTIONS.slice(1).map((courier) => (
                <option key={courier} value={courier}>
                  {courier}
                </option>
              ))}
            </select>

            {/* Clear filters button */}
            {(search || statusFilter !== 'ALL' || courierFilter !== 'ALL' || dateFrom || dateTo) && (
              <button
                onClick={() => {
                  setSearch('');
                  setStatusFilter('ALL');
                  setCourierFilter('ALL');
                  setDateFrom('');
                  setDateTo('');
                  setPage(1);
                }}
                className="text-xs text-terracotta hover:underline font-medium px-2 py-1"
              >
                Clear Filters
              </button>
            )}
          </div>
        </div>

        {/* Date Range Row */}
        <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-line/60 text-xs text-muted">
          <Calendar size={13} className="text-muted" />
          <span>Date Filter:</span>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => {
              setDateFrom(e.target.value);
              setPage(1);
            }}
            className="rounded border border-line bg-linen px-2 py-1 text-xs text-ink focus:border-terracotta focus:outline-none"
          />
          <span>to</span>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => {
              setDateTo(e.target.value);
              setPage(1);
            }}
            className="rounded border border-line bg-linen px-2 py-1 text-xs text-ink focus:border-terracotta focus:outline-none"
          />
        </div>
      </div>

      {/* Error alert */}
      {error && (
        <div className="flex items-center gap-2 rounded bg-danger/10 p-3 text-sm text-danger border border-danger/20">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* Orders Table */}
      <div className="overflow-hidden rounded-lg border border-line bg-paper shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line bg-linen/70 text-xs uppercase tracking-wider text-muted font-semibold">
              <tr>
                <th className="px-4 py-3">Order ID</th>
                <th className="px-4 py-3">Customer</th>
                <th className="px-4 py-3">Phone</th>
                <th className="px-4 py-3">Order Date</th>
                <th className="px-4 py-3">Amount</th>
                <th className="px-4 py-3">Payment</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Courier Company</th>
                <th className="px-4 py-3">AWB / Tracking</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {loading && orders.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-12 text-center text-muted">
                    Loading shipping details...
                  </td>
                </tr>
              ) : orders.length === 0 ? (
                <tr>
                  <td colSpan={10} className="py-12 text-center text-muted">
                    No orders match your filter criteria.
                  </td>
                </tr>
              ) : (
                orders.map((order) => {
                  const courier = order.courier_name || order.courierName;
                  const awb = order.tracking_number || order.awbNumber;
                  const hasAwb = Boolean(awb);

                  return (
                    <tr key={order.rawId || order.id} className="hover:bg-linen/40 transition-colors">
                      {/* Order ID */}
                      <td className="px-4 py-3 font-mono font-semibold text-ink">
                        #{order.rawId || order.id}
                      </td>

                      {/* Customer */}
                      <td className="px-4 py-3">
                        <div className="font-medium text-ink">{order.customer || order.full_name}</div>
                        <div className="text-xs text-muted">{order.city || '—'}</div>
                      </td>

                      {/* Phone */}
                      <td className="px-4 py-3">
                        {order.phone ? (
                          <a
                            href={`tel:${order.phone}`}
                            className="flex items-center gap-1 font-mono text-xs text-ink/80 hover:text-terracotta"
                          >
                            <Phone size={12} className="text-muted" />
                            {order.phone}
                          </a>
                        ) : (
                          <span className="text-muted text-xs">—</span>
                        )}
                      </td>

                      {/* Order Date */}
                      <td className="px-4 py-3 text-xs text-muted whitespace-nowrap">
                        {order.placed}
                      </td>

                      {/* Amount */}
                      <td className="px-4 py-3 font-semibold text-ink">
                        ₹{Number(order.total || order.total_amount || 0).toFixed(2)}
                      </td>

                      {/* Payment Status */}
                      <td className="px-4 py-3">
                        <PaymentBadge status={order.paymentStatus || order.payment_status || 'PENDING'} />
                      </td>

                      {/* Current Order Status */}
                      <td className="px-4 py-3">
                        <OrderStatusBadge status={order.status} />
                      </td>

                      {/* Courier Company */}
                      <td className="px-4 py-3">
                        {courier ? (
                          <span className="inline-flex items-center gap-1 rounded bg-sand/80 px-2 py-0.5 text-xs font-medium text-ink">
                            <Truck size={12} className="text-terracotta" />
                            {courier}
                          </span>
                        ) : (
                          <span className="text-xs text-muted italic">Not Assigned</span>
                        )}
                      </td>

                      {/* AWB Number with Copy action */}
                      <td className="px-4 py-3">
                        {hasAwb ? (
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-xs font-semibold text-ink">{awb}</span>
                            <button
                              type="button"
                              onClick={() => handleCopyAwb(awb)}
                              className="rounded p-1 text-muted hover:bg-sand hover:text-ink transition-colors"
                              title="Copy AWB Number"
                            >
                              {copiedAwb === awb ? (
                                <Check size={13} className="text-success" />
                              ) : (
                                <Copy size={13} />
                              )}
                            </button>
                            {order.tracking_url && (
                              <a
                                href={order.tracking_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="rounded p-1 text-terracotta hover:bg-terracotta/10 transition-colors"
                                title="Open Tracking Page"
                              >
                                <ExternalLink size={13} />
                              </a>
                            )}
                          </div>
                        ) : (
                          <span className="text-xs text-muted italic">—</span>
                        )}
                      </td>

                      {/* Actions */}
                      <td className="px-4 py-3 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          {/* Update Courier / AWB */}
                          <button
                            type="button"
                            onClick={() => setCourierModalOrder(order)}
                            className="rounded border border-line bg-paper px-2.5 py-1 text-xs font-medium text-ink hover:bg-sand transition-colors"
                            title="Edit Courier & AWB Details"
                          >
                            Courier / AWB
                          </button>

                          {/* Update Status */}
                          <button
                            type="button"
                            onClick={() => setStatusModalOrder(order)}
                            className="rounded border border-line bg-paper px-2.5 py-1 text-xs font-medium text-ink hover:bg-sand transition-colors"
                            title="Update Delivery Status"
                          >
                            Status
                          </button>

                          {/* Send Notification */}
                          <button
                            type="button"
                            onClick={() => setNotifyModalOrder(order)}
                            disabled={!courier || !hasAwb}
                            className="rounded border border-line bg-paper px-2 py-1 text-xs font-medium text-ink hover:bg-sand transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
                            title={!courier || !hasAwb ? 'Assign courier and AWB first' : 'Send Customer Shipping Notification'}
                          >
                            <Bell size={13} className="text-terracotta" />
                          </button>

                          {/* Status Timeline */}
                          <button
                            type="button"
                            onClick={() => setTimelineModalOrder(order)}
                            className="rounded border border-line bg-paper px-2 py-1 text-xs font-medium text-ink hover:bg-sand transition-colors"
                            title="View Status History Timeline"
                          >
                            <History size={13} className="text-muted" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Footer */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-line bg-linen/40 px-4 py-3 text-xs text-muted">
            <div>
              Showing page <strong className="text-ink">{page}</strong> of <strong className="text-ink">{totalPages}</strong> ({totalCount} total)
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => setPage((p) => Math.max(p - 1, 1))}
                disabled={page <= 1}
                className="rounded border border-line bg-paper px-2.5 py-1 font-medium text-ink hover:bg-sand disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                onClick={() => setPage((p) => Math.min(p + 1, totalPages))}
                disabled={page >= totalPages}
                className="rounded border border-line bg-paper px-2.5 py-1 font-medium text-ink hover:bg-sand disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Modals */}
      {courierModalOrder && (
        <ManualCourierModal
          order={courierModalOrder}
          onClose={() => setCourierModalOrder(null)}
          onUpdated={handleOrderUpdated}
        />
      )}

      {statusModalOrder && (
        <ManualStatusModal
          order={statusModalOrder}
          onClose={() => setStatusModalOrder(null)}
          onUpdated={handleOrderUpdated}
        />
      )}

      {notifyModalOrder && (
        <NotifyCustomerModal
          order={notifyModalOrder}
          onClose={() => setNotifyModalOrder(null)}
        />
      )}

      {timelineModalOrder && (
        <StatusTimelineModal
          order={timelineModalOrder}
          onClose={() => setTimelineModalOrder(null)}
        />
      )}
    </div>
  );
}
