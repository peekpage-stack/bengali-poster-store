import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Clock,
  Cpu,
  Database,
  Eye,
  Globe,
  HardDrive,
  Pause,
  Play,
  RefreshCw,
  Server,
  ShieldCheck,
  TrendingUp,
  Users,
  AlertTriangle,
} from 'lucide-react';
import { monitoringApi } from '../services/recycleBinService';
import { getApiErrorMessage } from '../services/api';

const RANGE_OPTIONS = [
  ['today', 'Today'],
  ['7d', '7 Days'],
  ['30d', '30 Days'],
  ['90d', '90 Days'],
];

const STATUS_BADGE = {
  Online: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  Warning: 'bg-amber-100 text-amber-800 border-amber-200',
  Degraded: 'bg-amber-100 text-amber-800 border-amber-200',
  Critical: 'bg-red-100 text-red-800 border-red-200',
  Offline: 'bg-red-100 text-red-800 border-red-200',
  'Not Available': 'bg-sand text-muted border-line',
};

function StatusPill({ status }) {
  const cls = STATUS_BADGE[status] || STATUS_BADGE['Not Available'];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${
        status === 'Online' ? 'bg-emerald-600'
          : status === 'Offline' || status === 'Critical' ? 'bg-red-600'
            : status === 'Warning' || status === 'Degraded' ? 'bg-amber-600'
              : 'bg-muted/60'
      }`} />
      {status || 'Not Available'}
    </span>
  );
}

function formatDuration(seconds) {
  const s = Math.max(0, Math.round(Number(seconds || 0)));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}m ${rem}s`;
}

function formatTime(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch {
    return iso;
  }
}

export default function MonitoringDashboard() {
  const [range, setRange] = useState('today');
  const [overview, setOverview] = useState(null);
  const [live, setLive] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [paused, setPaused] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const loadData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setError('');
    try {
      const [ov, lv] = await Promise.all([
        monitoringApi.getOverview({ range }),
        monitoringApi.getLiveVisitors(),
      ]);
      setOverview(ov);
      setLive(lv);
      setLastUpdated(new Date());
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not refresh live monitoring telemetry.'));
    } finally {
      if (!silent) setLoading(false);
    }
  }, [range]);

  useEffect(() => {
    loadData(false);
  }, [loadData]);

  useEffect(() => {
    if (paused) return undefined;
    const id = window.setInterval(() => loadData(true), 15000);
    return () => window.clearInterval(id);
  }, [paused, loadData]);

  const kpis = overview?.kpis || {};
  const funnel = overview?.funnel || {};
  const health = overview?.health || {};
  const topPages = overview?.top_pages || [];
  const devices = overview?.device_breakdown || [];
  const sources = overview?.traffic_sources || [];
  const series = overview?.traffic_series || [];
  const activeVisitors = live?.active_visitors || [];
  const maxSeriesViews = Math.max(1, ...series.map((d) => d.views || 0));
  const maxDeviceCount = Math.max(1, ...devices.map((d) => d.count || 0));
  const maxSourceCount = Math.max(1, ...sources.map((s) => s.count || 0));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="font-serif text-3xl font-semibold text-ink">Live Monitoring</h1>
            {overview && <StatusPill status={kpis.website_status} />}
          </div>
          <p className="mt-1 text-sm text-muted">
            Real-time anonymous traffic, server health, database connectivity, and verified e-commerce funnel metrics.
            {lastUpdated && (
              <span className="ml-2 text-xs text-ink/70">
                Last updated: {lastUpdated.toLocaleTimeString('en-IN')}
              </span>
            )}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-line bg-paper p-0.5">
            {RANGE_OPTIONS.map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setRange(val)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                  range === val ? 'bg-ink text-linen' : 'text-muted hover:text-ink'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setPaused((p) => !p)}
            className="btn btn-outline btn-sm inline-flex items-center gap-1.5"
          >
            {paused ? <Play size={13} /> : <Pause size={13} />}
            {paused ? 'Resume' : 'Pause'}
          </button>
          <button
            type="button"
            onClick={() => loadData(false)}
            disabled={loading}
            className="btn btn-outline btn-sm inline-flex items-center gap-1.5"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-danger">
          <AlertTriangle size={15} />
          <span>{error}</span>
        </div>
      )}

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { label: 'Active Visitors (5 min)', value: kpis.active_visitors ?? 0, icon: Activity },
          { label: 'Sessions', value: kpis.sessions_count ?? 0, icon: Users },
          { label: 'Page Views', value: kpis.page_views ?? 0, icon: Eye },
          { label: 'Avg Session Duration', value: formatDuration(kpis.avg_session_duration_sec), icon: Clock },
          { label: 'Bounce Rate', value: `${kpis.bounce_rate_percent ?? 0}%`, icon: TrendingUp },
          { label: 'API Requests', value: kpis.api_requests ?? 0, icon: Server },
          { label: 'Avg API Response', value: `${kpis.server_response_ms ?? 0} ms`, icon: Globe },
          { label: 'API Error Rate', value: `${kpis.api_error_rate_percent ?? 0}%`, icon: ShieldCheck },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="rounded-xl border border-line bg-paper p-4 shadow-sm">
              <div className="flex items-center justify-between text-muted">
                <span className="text-[11px] font-medium uppercase tracking-wider">{card.label}</span>
                <Icon size={15} className="text-terracotta" />
              </div>
              <p className="mt-2 font-serif text-2xl font-semibold text-ink">
                {loading && !overview ? '…' : card.value}
              </p>
            </div>
          );
        })}
      </div>

      {/* System Health Grid */}
      <div className="rounded-xl border border-line bg-paper p-5 shadow-sm">
        <h2 className="font-serif text-xl font-semibold text-ink">System & Database Health</h2>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-lg border border-line bg-linen/40 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-medium text-ink"><Database size={14} /> PostgreSQL</span>
              <StatusPill status={health.postgres?.status} />
            </div>
            <p className="mt-2 text-[11px] text-muted">
              Latency: {health.postgres?.latency_ms != null ? `${health.postgres.latency_ms} ms` : 'Not Available'}
            </p>
          </div>
          <div className="rounded-lg border border-line bg-linen/40 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-medium text-ink"><Database size={14} /> MongoDB</span>
              <StatusPill status={health.mongodb?.status} />
            </div>
            <p className="mt-2 text-[11px] text-muted">
              Latency: {health.mongodb?.latency_ms != null ? `${health.mongodb.latency_ms} ms` : 'Not Available'}
            </p>
          </div>
          <div className="rounded-lg border border-line bg-linen/40 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-medium text-ink"><Cpu size={14} /> CPU</span>
              <StatusPill status={health.cpu?.status} />
            </div>
            <p className="mt-2 text-[11px] text-muted">
              {health.cpu?.percent != null ? `${health.cpu.percent}% utilized` : 'Not Available'}
            </p>
          </div>
          <div className="rounded-lg border border-line bg-linen/40 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-medium text-ink"><Server size={14} /> Memory</span>
              <StatusPill status={health.ram?.status} />
            </div>
            <p className="mt-2 text-[11px] text-muted">
              {health.ram?.percent != null ? `${health.ram.used_gb} / ${health.ram.total_gb} GB (${health.ram.percent}%)` : 'Not Available'}
            </p>
          </div>
          <div className="rounded-lg border border-line bg-linen/40 p-3.5">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-medium text-ink"><HardDrive size={14} /> Disk</span>
              <StatusPill status={health.disk?.status} />
            </div>
            <p className="mt-2 text-[11px] text-muted">
              {health.disk?.used_percent != null ? `${health.disk.free_gb} GB free (${health.disk.used_percent}% used)` : 'Not Available'}
            </p>
          </div>
        </div>
      </div>

      {/* E-Commerce Funnel & Traffic Chart */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-line bg-paper p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="font-serif text-xl font-semibold text-ink">E-Commerce Funnel</h2>
            <span className="rounded-full bg-terracotta/15 px-2.5 py-0.5 text-[11px] font-semibold text-terracotta">
              Conversion: {funnel.conversion_rate_percent ?? 0}%
            </span>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
            {[
              ['Product Views', funnel.product_views ?? 0],
              ['Collection Views', funnel.collection_views ?? 0],
              ['Add to Cart', funnel.add_to_cart ?? 0],
              ['Checkout Started', funnel.checkout_starts ?? 0],
              ['Orders Placed', funnel.orders_placed ?? 0],
              ['Verified Payments', `${funnel.payments_success ?? 0} ok / ${funnel.payments_failed ?? 0} fail`],
            ].map(([lbl, val]) => (
              <div key={lbl} className="rounded-lg border border-line bg-linen/40 p-3">
                <p className="text-[10px] uppercase tracking-wider text-muted">{lbl}</p>
                <p className="mt-1 font-serif text-xl font-semibold text-ink">{val}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-line bg-paper p-5 shadow-sm">
          <h2 className="font-serif text-xl font-semibold text-ink">Traffic Trend</h2>
          {series.length === 0 ? (
            <p className="mt-8 text-center text-xs text-muted">No recorded page views for this time range yet.</p>
          ) : (
            <div className="mt-4 flex h-40 items-end gap-1.5 overflow-x-auto pb-1">
              {series.map((bucket) => {
                const heightPct = Math.max(6, Math.round(((bucket.views || 0) / maxSeriesViews) * 100));
                return (
                  <div key={bucket.label} className="flex min-w-[26px] flex-1 flex-col items-center gap-1">
                    <span className="text-[10px] text-muted">{bucket.views}</span>
                    <div
                      className="w-full rounded-t bg-terracotta/85 transition-all"
                      style={{ height: `${heightPct}%` }}
                      title={`${bucket.label}: ${bucket.views} views`}
                    />
                    <span className="text-[9px] text-muted">{bucket.label}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Top Pages, Devices, Sources */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        <div className="rounded-xl border border-line bg-paper p-5 shadow-sm">
          <h2 className="font-serif text-lg font-semibold text-ink">Top Pages</h2>
          <div className="mt-3 space-y-2 text-xs">
            {topPages.length === 0 ? (
              <p className="text-muted">No page views recorded yet.</p>
            ) : topPages.map((p) => (
              <div key={p.path} className="flex items-center justify-between border-b border-line/60 pb-1.5">
                <span className="truncate pr-2 font-mono text-[11px] text-ink">{p.path}</span>
                <span className="font-semibold text-terracotta">{p.views}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-line bg-paper p-5 shadow-sm">
          <h2 className="font-serif text-lg font-semibold text-ink">Devices</h2>
          <div className="mt-3 space-y-2.5 text-xs">
            {devices.length === 0 ? (
              <p className="text-muted">No session device data yet.</p>
            ) : devices.map((d) => (
              <div key={d.device_type}>
                <div className="mb-1 flex justify-between">
                  <span className="text-ink">{d.device_type}</span>
                  <span className="text-muted">{d.count}</span>
                </div>
                <div className="h-2 rounded-full bg-sand">
                  <div
                    className="h-full rounded-full bg-ink"
                    style={{ width: `${Math.round((d.count / maxDeviceCount) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
            <p className="pt-2 text-[11px] text-muted">
              New: {kpis.new_visitors ?? 0} · Returning: {kpis.returning_visitors ?? 0}
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-line bg-paper p-5 shadow-sm">
          <h2 className="font-serif text-lg font-semibold text-ink">Traffic Sources</h2>
          <div className="mt-3 space-y-2.5 text-xs">
            {sources.length === 0 ? (
              <p className="text-muted">No referrer data yet.</p>
            ) : sources.map((s) => (
              <div key={s.source}>
                <div className="mb-1 flex justify-between">
                  <span className="truncate pr-2 text-ink">{s.source}</span>
                  <span className="text-muted">{s.count}</span>
                </div>
                <div className="h-2 rounded-full bg-sand">
                  <div
                    className="h-full rounded-full bg-terracotta"
                    style={{ width: `${Math.round((s.count / maxSourceCount) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Live Anonymous Visitors Table */}
      <div className="overflow-hidden rounded-xl border border-line bg-paper shadow-sm">
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <div>
            <h2 className="font-serif text-xl font-semibold text-ink">Active Anonymous Visitors</h2>
            <p className="text-[11px] text-muted">Zero personal data stored — anonymous browser session IDs only.</p>
          </div>
          <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800">
            {live?.active_count ?? 0} active now
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-left text-xs">
            <thead className="border-b border-line bg-sand/50 text-[11px] uppercase tracking-wider text-muted">
              <tr>
                <th className="px-4 py-2.5">Session</th>
                <th className="px-4 py-2.5">Current Page</th>
                <th className="px-4 py-2.5">Device / Browser</th>
                <th className="px-4 py-2.5">Referrer</th>
                <th className="px-4 py-2.5">Views</th>
                <th className="px-4 py-2.5">Started</th>
                <th className="px-4 py-2.5">Last Seen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {activeVisitors.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-muted">
                    No active visitors in the last {live?.active_window_minutes ?? 5} minutes.
                  </td>
                </tr>
              ) : activeVisitors.map((v) => (
                <tr key={v.id} className="hover:bg-linen/40">
                  <td className="px-4 py-2.5 font-mono text-[11px] text-ink">{v.id}</td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-terracotta">{v.current_path}</td>
                  <td className="px-4 py-2.5 text-muted">{v.device_type} · {v.browser}</td>
                  <td className="px-4 py-2.5 text-muted">{v.referrer}</td>
                  <td className="px-4 py-2.5 text-ink">{v.page_views}</td>
                  <td className="px-4 py-2.5 text-muted">{formatTime(v.started_at)}</td>
                  <td className="px-4 py-2.5 text-muted">{formatTime(v.last_seen_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
