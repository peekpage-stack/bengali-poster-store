import { useEffect, useState } from 'react';
import { AlertTriangle, Package, RefreshCw, ShoppingBag, Users } from 'lucide-react';
import { Link } from 'react-router-dom';
import DashboardTrendChart from '../components/DashboardTrendChart.jsx';
import { StatusBadge } from '../components/OrderRow.jsx';
import { formatAdminOrderAmount } from '../data/orderStatus';
import { adminDashboardApi } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';

const DATE_PRESETS = [
  ['today', 'Today'],
  ['last7', 'Last 7 days'],
  ['last30', 'Last 30 days'],
  ['month', 'Current month'],
  ['year', 'Current year'],
  ['all', 'All time'],
  ['custom', 'Custom range'],
];

const STATUS_BAR_STYLES = {
  PENDING: 'bg-gold',
  PROCESSING: 'bg-terracotta',
  SHIPPED: 'bg-sky-500',
  OUT_FOR_DELIVERY: 'bg-purple-500',
  DELIVERED: 'bg-emerald-500',
  CANCELLED: 'bg-red-500',
};

const countFormat = new Intl.NumberFormat('en-IN');
const compactMoneyFormat = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  notation: 'compact',
  maximumFractionDigits: 1,
});

function formatDashboardDate(value) {
  if (!value) return 'Date unavailable';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Date unavailable';
  return date.toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

function kolkataToday() {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const values = Object.fromEntries(parts.map(({ type, value }) => [type, value]));
  return `${values.year}-${values.month}-${values.day}`;
}

function addDays(value, offset) {
  const date = new Date(`${value}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

function selectedRange(range, customStart, customEnd, today) {
  if (range === 'all') return { params: {}, error: '' };
  if (range === 'custom') {
    if (!customStart || !customEnd) {
      return { params: null, error: 'Choose both dates to load a custom range.' };
    }
    if (customStart > customEnd) {
      return { params: null, error: 'The start date must be on or before the end date.' };
    }
    if (customEnd > today) {
      return { params: null, error: 'The end date cannot be in the future.' };
    }
    return {
      params: { start_date: customStart, end_date: customEnd },
      error: '',
    };
  }

  const start = {
    today,
    last7: addDays(today, -6),
    last30: addDays(today, -29),
    month: `${today.slice(0, 7)}-01`,
    year: `${today.slice(0, 4)}-01-01`,
  }[range];
  return { params: { start_date: start, end_date: today }, error: '' };
}

function formatActivityDate(value) {
  if (!value) return 'Date unavailable';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Date unavailable';
  return date.toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

function describeActivity(activity) {
  const orderId = activity.order_id ? ` #${activity.order_id}` : '';
  const poster = activity.poster_title ? ` “${activity.poster_title}”` : '';
  const descriptions = {
    CREATE_POSTER: `Created poster${poster}`,
    UPDATE_POSTER: `Updated poster${poster}`,
    DELETE_POSTER: `Deleted poster${poster}`,
    ORDER_STATUS_UPDATED: `Updated fulfilment status for order${orderId}`,
    ORDER_DELIVERY_DETAILS_UPDATED: `Updated delivery details for order${orderId}`,
    ORDER_CANCELLED: `Cancelled order${orderId}`,
    LOGIN: 'Administrator signed in',
  };
  return descriptions[activity.action] || `Recorded action: ${activity.action || 'Unknown'}`;
}

function MetricCard({ label, value, note, icon: Icon }) {
  return (
    <article className="card min-w-0 p-5">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs font-semibold text-muted">{label}</p>
        <span className="rounded-lg bg-terracotta-tint p-2 text-terracotta-dark">
          <Icon size={17} aria-hidden="true" />
        </span>
      </div>
      <p className="mt-2 break-words font-serif text-3xl leading-tight text-ink">{value}</p>
      <p className="mt-2 text-xs leading-relaxed text-muted">{note}</p>
    </article>
  );
}

export default function Dashboard() {
  const [range, setRange] = useState('last30');
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [analytics, setAnalytics] = useState(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(true);
  const [analyticsError, setAnalyticsError] = useState('');
  const [activities, setActivities] = useState([]);
  const [activitiesLoading, setActivitiesLoading] = useState(true);
  const [activitiesError, setActivitiesError] = useState('');

  const today = kolkataToday();
  const rangeState = selectedRange(range, customStart, customEnd, today);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const requestRange = selectedRange(range, customStart, customEnd, today);

    setAnalytics(null);
    setAnalyticsError('');
    if (!requestRange.params) {
      setAnalyticsLoading(false);
      return () => {
        active = false;
        controller.abort();
      };
    }

    setAnalyticsLoading(true);
    adminDashboardApi.getStats(requestRange.params, controller.signal)
      .then((data) => {
        if (active) setAnalytics(data);
      })
      .catch((error) => {
        if (active && !controller.signal.aborted) {
          setAnalytics(null);
          setAnalyticsError(getApiErrorMessage(error, 'Dashboard analytics could not be loaded.'));
        }
      })
      .finally(() => {
        if (active) setAnalyticsLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [range, customStart, customEnd, today, refreshVersion]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setActivities([]);
    setActivitiesError('');
    setActivitiesLoading(true);

    adminDashboardApi.getRecentActivities({ limit: 8, signal: controller.signal })
      .then((response) => {
        if (!active) return;
        if (!response.available) {
          setActivitiesError('Recent administrator activity is unavailable.');
          return;
        }
        setActivities(response.logs);
      })
      .catch((error) => {
        if (active && !controller.signal.aborted) {
          setActivities([]);
          setActivitiesError(getApiErrorMessage(error, 'Recent administrator activity is unavailable.'));
        }
      })
      .finally(() => {
        if (active) setActivitiesLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [refreshVersion]);

  const summary = analytics?.summary;
  const orderDistribution = analytics?.order_status_distribution || [];
  const maxStatusCount = Math.max(0, ...orderDistribution.map((item) => item.count));
  const loading = analyticsLoading || activitiesLoading;

  return (
    <div className="mx-auto max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="font-bangla text-terracotta">শুভ অপরাহ্ন · PeekPage Studio</p>
          <h1 className="text-4xl md:text-5xl">Atelier Control</h1>
          <p className="mt-1 text-sm text-muted">Verified business analytics from PostgreSQL and recorded admin activity from MongoDB.</p>
        </div>
        <button
          type="button"
          className="btn btn-outline btn-sm"
          onClick={() => setRefreshVersion((version) => version + 1)}
          disabled={loading}
        >
          <RefreshCw size={15} className={loading ? 'animate-spin' : ''} aria-hidden="true" />
          Refresh dashboard
        </button>
      </div>

      <section className="card mt-6 flex flex-col gap-3 p-4 md:flex-row md:items-end md:justify-between" aria-label="Dashboard date range">
        <div className="w-full md:max-w-xs">
          <label className="label" htmlFor="dashboard-range">Order and registration period</label>
          <select
            id="dashboard-range"
            className="field"
            value={range}
            onChange={(event) => setRange(event.target.value)}
          >
            {DATE_PRESETS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </div>
        {range === 'custom' && (
          <div className="grid w-full gap-3 sm:grid-cols-2 md:max-w-xl">
            <div>
              <label className="label" htmlFor="dashboard-start-date">Start date · Kolkata</label>
              <input
                id="dashboard-start-date"
                className="field"
                type="date"
                max={today}
                value={customStart}
                onChange={(event) => setCustomStart(event.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="dashboard-end-date">End date · inclusive</label>
              <input
                id="dashboard-end-date"
                className="field"
                type="date"
                max={today}
                value={customEnd}
                onChange={(event) => setCustomEnd(event.target.value)}
              />
            </div>
          </div>
        )}
      </section>

      {rangeState.error && (
        <p className="mt-3 text-sm text-amber-800" role="status">{rangeState.error}</p>
      )}
      <p className="mt-3 text-xs text-muted">
        Order and new-registration metrics use creation dates in Asia/Kolkata. Product and stock figures show current catalogue state.
      </p>
      {range === 'all' && analytics?.metadata.trend_range_is_limited && (
        <p className="mt-1 text-xs text-muted">
          All-time summaries include the full record history; trend charts are limited to the latest 60 months.
        </p>
      )}

      {analyticsError && (
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
          <p>Dashboard analytics are unavailable: {analyticsError}</p>
          <button type="button" className="btn btn-outline btn-sm" onClick={() => setRefreshVersion((version) => version + 1)}>
            Retry
          </button>
        </div>
      )}

      <section className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Key figures" aria-busy={analyticsLoading}>
        {analyticsLoading ? (
          Array.from({ length: 4 }, (_, index) => (
            <div key={index} className="card grid min-h-36 place-items-center p-5 text-sm text-muted">Loading verified analytics…</div>
          ))
        ) : summary ? (
          <>
            <MetricCard
              label="Orders placed"
              value={countFormat.format(summary.total_orders)}
              note={`${countFormat.format(summary.non_cancelled_orders)} not currently cancelled in the selected period`}
              icon={ShoppingBag}
            />
            <MetricCard
              label="Non-cancelled order value"
              value={formatAdminOrderAmount(summary.non_cancelled_order_value)}
              note="Stored historical order totals; not verified payment revenue"
              icon={ShoppingBag}
            />
            <MetricCard
              label="Orders in processing"
              value={countFormat.format(summary.processing_orders)}
              note={`${countFormat.format(summary.pending_orders)} pending confirmation in the selected period`}
              icon={ShoppingBag}
            />
            <MetricCard
              label="Active stock alerts"
              value={countFormat.format(summary.low_stock_products + summary.out_of_stock_products)}
              note={`${countFormat.format(summary.out_of_stock_products)} out of stock · low-stock threshold ≤ ${analytics.metadata.low_stock_threshold}`}
              icon={AlertTriangle}
            />
          </>
        ) : (
          <div className="card p-5 text-sm text-muted sm:col-span-2 xl:col-span-4">
            {range === 'custom' ? 'Choose a valid date range to load dashboard analytics.' : 'No analytics are currently available.'}
          </div>
        )}
      </section>

      {summary && (
        <>
          <section className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Current catalogue and customer context">
            <div className="card p-4">
              <p className="text-xs font-semibold text-muted">Registered customers</p>
              <p className="mt-1 text-2xl font-semibold">{countFormat.format(summary.registered_customers)}</p>
              <p className="text-xs text-muted">{countFormat.format(summary.new_customers)} new in selected period</p>
            </div>
            <div className="card p-4">
              <p className="text-xs font-semibold text-muted">Active posters</p>
              <p className="mt-1 text-2xl font-semibold">{countFormat.format(summary.active_products)}</p>
              <p className="text-xs text-muted">{countFormat.format(summary.total_products)} product records total</p>
            </div>
            <div className="card p-4">
              <p className="text-xs font-semibold text-muted">Active available stock</p>
              <p className="mt-1 text-2xl font-semibold">{countFormat.format(summary.active_available_stock)}</p>
              <p className="text-xs text-muted">Current active poster inventory</p>
            </div>
            <div className="card p-4">
              <p className="text-xs font-semibold text-muted">Active customer accounts</p>
              <p className="mt-1 text-2xl font-semibold">{countFormat.format(summary.active_customers)}</p>
              <p className="text-xs text-muted">{countFormat.format(summary.repeat_customers)} repeat purchasers in selected period</p>
            </div>
          </section>

          <section className="mt-6 grid gap-4 lg:grid-cols-[1fr_1.2fr]">
            <div className="card p-5">
              <h2 className="text-2xl">Order status distribution</h2>
              <p className="mt-1 text-xs text-muted">Current statuses of orders created in the selected period.</p>
              {summary.total_orders === 0 ? (
                <p className="mt-6 text-sm text-muted">No orders were created in this period.</p>
              ) : (
                <ul className="mt-5 space-y-3">
                  {orderDistribution.map((item) => (
                    <li key={item.status} className="grid grid-cols-[minmax(92px,auto)_1fr_auto] items-center gap-3 text-sm">
                      <span className="truncate text-muted">{item.label}</span>
                      <span className="h-2 overflow-hidden rounded-full bg-sand">
                        <span
                          className={`block h-full rounded-full ${STATUS_BAR_STYLES[item.status] || 'bg-muted'}`}
                          style={{ width: `${maxStatusCount ? (item.count / maxStatusCount) * 100 : 0}%` }}
                        />
                      </span>
                      <span className="min-w-8 text-right font-semibold">{countFormat.format(item.count)}</span>
                    </li>
                  ))}
                </ul>
              )}
              {summary.unknown_status_orders > 0 && (
                <p className="mt-3 text-xs text-amber-800">
                  {countFormat.format(summary.unknown_status_orders)} order(s) have unrecognized legacy statuses and are included in totals.
                </p>
              )}
            </div>
            <DashboardTrendChart
              title="Order volume"
              description={`Orders created per ${analytics.metadata.trend_granularity} period; the current period may be incomplete.`}
              data={analytics.order_trends}
              valueKey="orders"
              formatValue={(value) => countFormat.format(value)}
            />
          </section>

          <section className="mt-4 grid gap-4 lg:grid-cols-2">
            <DashboardTrendChart
              title="Order value trend · not revenue"
              description="Stored non-cancelled order totals by order creation period. Cancellation is based on current status."
              data={analytics.order_value_trends}
              valueKey="non_cancelled_order_value"
              formatValue={(value) => formatAdminOrderAmount(value)}
              formatAxisValue={(value) => compactMoneyFormat.format(value)}
              color="#526f68"
            />
            <DashboardTrendChart
              title="Customer registrations"
              description="New registered customer accounts by account creation period."
              data={analytics.customer_registration_trends}
              valueKey="registrations"
              formatValue={(value) => countFormat.format(value)}
              color="#8a6e9a"
            />
          </section>

          <section className="mt-6 grid gap-4 xl:grid-cols-2">
            <div className="card overflow-hidden">
              <div className="flex items-center justify-between gap-3 p-5">
                <div>
                  <h2 className="text-2xl">Recent orders</h2>
                  <p className="mt-1 text-xs text-muted">Latest orders within the selected period.</p>
                </div>
                <Link to="/orders" className="link-arrow whitespace-nowrap">View all</Link>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[620px] text-left text-sm">
                  <thead className="bg-paper text-xs text-muted">
                    <tr>
                      <th className="px-4 py-2.5 font-semibold">Order</th>
                      <th className="px-4 py-2.5 font-semibold">Customer</th>
                      <th className="px-4 py-2.5 font-semibold">Items</th>
                      <th className="px-4 py-2.5 font-semibold">Order total</th>
                      <th className="px-4 py-2.5 font-semibold">Status</th>
                      <th className="px-4 py-2.5 font-semibold">Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.recent_orders.map((order) => (
                      <tr key={order.id} className="border-t border-line/70">
                        <td className="whitespace-nowrap px-4 py-3">
                          <span className="font-semibold">#{order.id}</span>
                          <span className="mt-1 block text-[11px] text-muted">{formatDashboardDate(order.created_at)}</span>
                        </td>
                        <td className="max-w-40 truncate px-4 py-3" title={order.customer_name}>{order.customer_name || 'Customer'}</td>
                        <td className="px-4 py-3">{countFormat.format(order.item_count)}</td>
                        <td className="whitespace-nowrap px-4 py-3 font-semibold">{formatAdminOrderAmount(order.total_amount)}</td>
                        <td className="px-4 py-3"><StatusBadge status={order.status} statusDisplay={order.status_display} /></td>
                        <td className="px-4 py-3">
                          <Link
                            to="/orders"
                            state={{ openOrderId: order.id }}
                            className="text-xs font-semibold text-terracotta hover:underline"
                          >
                            View details
                          </Link>
                        </td>
                      </tr>
                    ))}
                    {analytics.recent_orders.length === 0 && (
                      <tr><td colSpan={6} className="px-4 py-8 text-center text-sm text-muted">No orders were created in this period.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card overflow-hidden">
              <div className="p-5">
                <h2 className="text-2xl">Inventory alerts</h2>
                <p className="mt-1 text-xs text-muted">Current active posters with zero stock or stock at/below {analytics.metadata.low_stock_threshold} units.</p>
              </div>
              <div className="divide-y divide-line/70">
                {analytics.inventory_alerts.map((item) => (
                  <div key={item.id} className="flex items-center gap-3 px-5 py-3">
                    <span className="grid h-14 w-10 shrink-0 place-items-center overflow-hidden rounded-md border border-line bg-terracotta-tint text-terracotta-dark">
                      {item.image_url ? (
                        <img src={item.image_url} alt="" className="h-full w-full object-cover" />
                      ) : (
                        <Package size={17} aria-hidden="true" />
                      )}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold" title={item.title}>{item.title}</p>
                      {item.bengali_title && <p className="truncate font-bangla text-xs text-terracotta">{item.bengali_title}</p>}
                      <p className={`mt-1 text-xs font-semibold ${item.stock === 0 ? 'text-red-700' : 'text-amber-800'}`}>
                        {item.stock === 0 ? 'Out of stock' : `${item.stock} units remaining`}
                      </p>
                    </div>
                    <Link to="/products" className="text-xs font-semibold text-terracotta hover:underline">Manage</Link>
                  </div>
                ))}
                {analytics.inventory_alerts.length === 0 && (
                  <p className="px-5 pb-5 text-sm text-muted">No active products currently need stock attention.</p>
                )}
              </div>
              {analytics.summary.low_stock_products + analytics.summary.out_of_stock_products > analytics.inventory_alerts.length && (
                <p className="border-t border-line/70 px-5 py-3 text-xs text-muted">
                  Showing the 10 most urgent products. Open Product Management for the full inventory.
                </p>
              )}
            </div>
          </section>

          <section className="mt-4 grid gap-4 xl:grid-cols-2">
            <div className="card overflow-hidden">
              <div className="p-5">
                <h2 className="text-2xl">Best-selling posters</h2>
                <p className="mt-1 text-xs text-muted">Units and merchandise value from orders not currently cancelled; excludes shipping.</p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[520px] text-left text-sm">
                  <thead className="bg-paper text-xs text-muted">
                    <tr>
                      <th className="px-4 py-2.5 font-semibold">Poster</th>
                      <th className="px-4 py-2.5 font-semibold">Units</th>
                      <th className="px-4 py-2.5 font-semibold">Orders</th>
                      <th className="px-4 py-2.5 font-semibold">Merchandise value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.best_selling_products.map((item) => (
                      <tr key={item.poster_id} className="border-t border-line/70">
                        <td className="max-w-56 px-4 py-3">
                          <div className="flex items-center gap-2">
                            {item.image_url && (
                              <img src={item.image_url} alt="" className="h-10 w-7 shrink-0 rounded border border-line object-cover" />
                            )}
                            <div className="min-w-0">
                              <p className="truncate font-semibold" title={item.title}>{item.title}</p>
                              {item.bengali_title && <p className="truncate font-bangla text-xs text-terracotta">{item.bengali_title}</p>}
                              <p className="truncate text-[11px] text-muted">{item.category}</p>
                            </div>
                          </div>
                        </td>
                        <td className="px-4 py-3">{countFormat.format(item.total_ordered_quantity)}</td>
                        <td className="px-4 py-3">{countFormat.format(item.distinct_orders)}</td>
                        <td className="whitespace-nowrap px-4 py-3">{formatAdminOrderAmount(item.historical_merchandise_value)}</td>
                      </tr>
                    ))}
                    {analytics.best_selling_products.length === 0 && (
                      <tr><td colSpan={4} className="px-4 py-8 text-center text-sm text-muted">No qualifying purchases in this period.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card overflow-hidden">
              <div className="p-5">
                <h2 className="text-2xl">Category performance</h2>
                <p className="mt-1 text-xs text-muted">Sales use historical item prices; category and inventory use the current poster record.</p>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[480px] text-left text-sm">
                  <thead className="bg-paper text-xs text-muted">
                    <tr>
                      <th className="px-4 py-2.5 font-semibold">Category</th>
                      <th className="px-4 py-2.5 font-semibold">Active posters</th>
                      <th className="px-4 py-2.5 font-semibold">Units sold</th>
                      <th className="px-4 py-2.5 font-semibold">Merchandise value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.category_performance.map((item) => (
                      <tr key={item.category} className="border-t border-line/70">
                        <td className="px-4 py-3">{item.category_display}</td>
                        <td className="px-4 py-3">{countFormat.format(item.active_products)}</td>
                        <td className="px-4 py-3">{countFormat.format(item.ordered_units)}</td>
                        <td className="whitespace-nowrap px-4 py-3">{formatAdminOrderAmount(item.non_cancelled_merchandise_value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </section>
        </>
      )}

      <section className="card mt-6 p-5" aria-labelledby="admin-activity-heading" aria-busy={activitiesLoading}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 id="admin-activity-heading" className="text-2xl">Recent administrator activity</h2>
            <p className="mt-1 text-xs text-muted">Recorded audit events only · activity feed is stored separately in MongoDB.</p>
          </div>
          <Link to="/orders" className="link-arrow">Open order management</Link>
        </div>
        {activitiesLoading ? (
          <p className="mt-5 text-sm text-muted" role="status">Loading recorded activity…</p>
        ) : activitiesError ? (
          <p className="mt-5 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" role="status">
            Activity feed unavailable: {activitiesError} PostgreSQL analytics remain available.
          </p>
        ) : activities.length === 0 ? (
          <p className="mt-5 text-sm text-muted">No administrator activity has been recorded.</p>
        ) : (
          <ul className="mt-4 divide-y divide-line/70">
            {activities.map((activity, index) => (
              <li key={`${activity.timestamp}-${activity.action}-${index}`} className="flex flex-wrap items-center justify-between gap-x-5 gap-y-1 py-3 text-sm">
                <div className="min-w-0">
                  <p className="font-medium text-ink">{describeActivity(activity)}</p>
                  <p className="text-xs text-muted">Administrator: {activity.admin || 'Unavailable'}</p>
                </div>
                <time className="text-xs text-muted">{formatActivityDate(activity.timestamp)}</time>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
