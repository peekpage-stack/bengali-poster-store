import { useEffect, useState } from 'react';
import { RefreshCw, Search } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import OrderRow from '../components/OrderRow.jsx';
import OrderDetailsModal from '../components/OrderDetailsModal.jsx';
import DeliveryUpdateModal from '../components/DeliveryUpdateModal.jsx';
import { adminOrdersApi, adaptAdminOrder } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';
import { ORDER_STATUS_LABELS, ORDER_STATUS_OPTIONS } from '../data/orderStatus';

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
  const [orders, setOrders] = useState([]);
  const [count, setCount] = useState(0);
  const [next, setNext] = useState(null);
  const [previous, setPrevious] = useState(null);
  const [filter, setFilter] = useState('');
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

  useEffect(() => {
    const orderId = Number(location.state?.openOrderId);
    if (!Number.isSafeInteger(orderId) || orderId < 1) return;
    setSelectedOrderId(orderId);
    navigate(location.pathname, { replace: true, state: null });
  }, [location.pathname, location.state, navigate]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    const params = { page, page_size: 20 };
    if (filter) params.status = filter;
    if (search) params.search = search;

    adminOrdersApi.getAll(params)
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

    return () => { active = false; };
  }, [filter, page, reloadVersion, search]);

  const refresh = () => {
    setNotice('');
    setReloadVersion((version) => version + 1);
  };

  const updateComplete = (result, committed = true) => {
    if (committed) {
      setNotice(result.audit?.recorded === false
        ? result.audit.warning
        : 'Order update saved.');
    }
    setReloadVersion((version) => version + 1);
  };

  const submitSearch = (event) => {
    event.preventDefault();
    setPage(1);
    setSearch(searchInput.trim());
  };

  const setStatusFilter = (value) => {
    setPage(1);
    setFilter(value);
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

  return (
    <div className="mx-auto max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-4xl md:text-5xl">Orders & dispatch</h1>
          <p className="mt-1 text-muted">Manage saved customer orders and their verified fulfilment status.</p>
        </div>
        <button type="button" className="btn btn-outline btn-sm" onClick={refresh} disabled={loading}>
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Refresh orders
        </button>
      </div>

      {notice && <p className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900" role="status">{notice}</p>}

      <div className="mt-6 flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
          <button type="button" onClick={() => setStatusFilter('')} className={`chip ${!filter ? 'chip-active' : ''}`}>
            All statuses
          </button>
          {ORDER_STATUS_OPTIONS.map(([value, label]) => (
            <button
              type="button"
              key={value}
              onClick={() => setStatusFilter(value)}
              className={`chip whitespace-nowrap ${filter === value ? 'chip-active' : ''}`}
            >
              {ORDER_STATUS_LABELS[value]}
            </button>
          ))}
        </div>

        <form onSubmit={submitSearch} className="flex w-full gap-2 lg:max-w-md">
          <label className="sr-only" htmlFor="order-search">Search orders by order ID, customer, email, phone or tracking number</label>
          <input
            id="order-search"
            className="field min-w-0"
            value={searchInput}
            maxLength="100"
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Order ID, name, email, phone or tracking"
          />
          <button type="submit" className="btn btn-ink btn-sm"><Search size={15} /> Search</button>
        </form>
      </div>

      {error && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
          <p>{error}</p>
          <button type="button" className="btn btn-outline btn-sm mt-3" onClick={refresh}>Retry</button>
        </div>
      )}

      <div className="card mt-4 overflow-x-auto">
        <table className="w-full min-w-[780px] text-left text-sm">
          <thead className="bg-paper text-xs text-muted">
            <tr>
              <th className="px-4 py-2.5 font-semibold">Order</th>
              <th className="px-4 py-2.5 font-semibold">Customer</th>
              <th className="hidden px-4 py-2.5 font-semibold sm:table-cell">Placed</th>
              <th className="hidden px-4 py-2.5 font-semibold md:table-cell">Items</th>
              <th className="px-4 py-2.5 font-semibold">Total</th>
              <th className="px-4 py-2.5 font-semibold">Status</th>
              <th className="px-4 py-2.5 font-semibold">Actions</th>
            </tr>
          </thead>
          <tbody>
            {!loading && !error && orders.map((order) => (
              <OrderRow
                key={order.id}
                order={order}
                onView={setSelectedOrderId}
                onDelivery={openEditor}
                deliveryLoading={openingEditorId === order.id}
              />
            ))}
            {loading && (
              <tr><td colSpan={7} className="px-4 py-12 text-center text-muted" role="status">Loading orders…</td></tr>
            )}
            {!loading && !error && orders.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-12 text-center text-muted">
                  {search || filter
                    ? 'No orders match the selected search and status.'
                    : 'No customer orders have been placed yet.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-xs text-muted">
        <span>{count} {count === 1 ? 'order' : 'orders'} match the current filters.</span>
        {(previous || next) && (
          <div className="flex items-center gap-2">
            <span>Page {page}</span>
            <button type="button" className="btn btn-outline btn-sm" disabled={!previous || loading} onClick={() => setPage((value) => Math.max(1, value - 1))}>Previous</button>
            <button type="button" className="btn btn-outline btn-sm" disabled={!next || loading} onClick={() => setPage((value) => value + 1)}>Next</button>
          </div>
        )}
      </div>

      {selectedOrderId && (
        <OrderDetailsModal
          orderId={selectedOrderId}
          reloadVersion={reloadVersion}
          onClose={() => setSelectedOrderId(null)}
          onEdit={(order) => setEditingOrder(order)}
        />
      )}
      {editingOrder && (
        <DeliveryUpdateModal
          order={editingOrder}
          onClose={() => setEditingOrder(null)}
          onUpdated={(result) => updateComplete(result, result.audit?.not_required !== true)}
        />
      )}
    </div>
  );
}
