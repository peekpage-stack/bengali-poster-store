import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  RefreshCcw,
  Scale,
  Search,
  ShieldAlert,
  Webhook,
} from 'lucide-react';
import { paymentApi } from '../services/paymentApi';
import { getApiErrorMessage } from '../services/api';

const fmtINR = (val) =>
  `₹${Number(val || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

const fmtTime = (iso) => {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString('en-IN', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
};

function Badge({ tone = 'neutral', children }) {
  const map = {
    success: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    danger: 'bg-rose-100 text-rose-900 border-rose-300',
    warning: 'bg-amber-100 text-amber-900 border-amber-300',
    info: 'bg-sky-100 text-sky-900 border-sky-300',
    neutral: 'bg-linen text-ink border-line',
  };
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${map[tone] || map.neutral}`}>
      {children}
    </span>
  );
}

export function MonitoringOverviewTab() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await paymentApi.getMonitoringOverview();
      setData(res);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load payment monitoring overview.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (loading && !data) {
    return <div className="rounded-lg border border-line bg-paper p-8 text-center text-sm text-muted">Loading payment monitoring metrics…</div>;
  }
  if (error) {
    return <div className="rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">{error}</div>;
  }
  if (!data) return null;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-xs text-muted">All metrics are calculated live from PostgreSQL payment and webhook records.</p>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded border border-line bg-paper px-3 py-1.5 text-xs font-semibold text-ink hover:bg-sand"
        >
          <RefreshCcw size={13} className={loading ? 'animate-spin' : ''} /> Refresh
        </button>
      </div>

      {/* Active Downtime Alert Banner */}
      {data.downtime_alerts?.length > 0 && (
        <div className="rounded-lg border border-rose-300 bg-rose-50 p-3.5 text-xs text-rose-900 space-y-1">
          <div className="flex items-center gap-2 font-bold">
            <AlertTriangle size={15} />
            <span>Gateway Downtime Alert ({data.downtime_alerts.length})</span>
          </div>
          {data.downtime_alerts.map((ev) => (
            <p key={ev.id}>
              <strong>{ev.status}</strong>{ev.method ? ` · ${ev.method}` : ''}: {ev.message}
            </p>
          ))}
        </div>
      )}

      {/* Primary KPI Grid — Captured vs Authorized vs Pending vs Failed */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Captured Payments</p>
          <p className="mt-1 text-xl font-bold text-emerald-700">{fmtINR(data.captured.total)}</p>
          <p className="text-[11px] text-muted mt-0.5">{data.captured.count} captured/successful</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Authorized (Uncaptured)</p>
          <p className="mt-1 text-xl font-bold text-sky-700">{fmtINR(data.authorized.total)}</p>
          <p className="text-[11px] text-muted mt-0.5">{data.authorized.count} awaiting capture</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Pending Payments</p>
          <p className="mt-1 text-xl font-bold text-amber-700">{fmtINR(data.pending.total)}</p>
          <p className="text-[11px] text-muted mt-0.5">{data.pending.count} pending/created</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Failed Payments</p>
          <p className="mt-1 text-xl font-bold text-rose-700">{fmtINR(data.failed.total)}</p>
          <p className="text-[11px] text-muted mt-0.5">{data.failed.count} failed attempts</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Total Payment Volume</p>
          <p className="mt-1 text-xl font-bold text-ink">{fmtINR(data.payment_volume)}</p>
          <p className="text-[11px] text-muted mt-0.5">Captured + refunded gross</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Total Refunded</p>
          <p className="mt-1 text-xl font-bold text-purple-700">{fmtINR(data.refunded_total)}</p>
          <p className="text-[11px] text-muted mt-0.5">{data.full_refund_count} full · {data.partial_refund_count} partial</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Success Rate</p>
          <p className="mt-1 text-xl font-bold text-emerald-700">{data.success_rate}%</p>
          <p className="text-[11px] text-muted mt-0.5">Captured / (Captured + Failed)</p>
        </div>
        <div className="rounded-lg border border-line bg-paper p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Failed Rate</p>
          <p className="mt-1 text-xl font-bold text-rose-700">{data.failed_rate}%</p>
          <p className="text-[11px] text-muted mt-0.5">
            {data.counts.open_security_alerts} security · {data.counts.open_disputes} disputes
          </p>
        </div>
      </div>

      {/* Recent Webhook Activity */}
      <div className="rounded-lg border border-line bg-paper overflow-hidden">
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <h3 className="flex items-center gap-2 text-sm font-bold text-ink">
            <Webhook size={15} className="text-terracotta" /> Recent Webhook Activity
          </h3>
          {data.counts.failed_webhooks > 0 && (
            <Badge tone="danger">{data.counts.failed_webhooks} Failed</Badge>
          )}
        </div>
        {data.recent_webhooks?.length === 0 ? (
          <p className="p-6 text-center text-xs text-muted">No Razorpay webhook events received yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-linen/60 text-[11px] uppercase tracking-wider text-muted">
                <tr>
                  <th className="px-4 py-2.5">Event</th>
                  <th className="px-4 py-2.5">Order / Payment</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Received</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.recent_webhooks.map((ev) => (
                  <tr key={ev.id} className="hover:bg-linen/40">
                    <td className="px-4 py-2.5 font-mono text-[11px] font-semibold text-ink">{ev.event_type}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-muted">
                      {ev.razorpay_order_id || '—'} / {ev.razorpay_payment_id || '—'}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge tone={ev.status === 'PROCESSED' ? 'success' : ev.status === 'FAILED' ? 'danger' : 'warning'}>
                        {ev.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-muted">{fmtTime(ev.received_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function SecurityAlertsTab() {
  const [alerts, setAlerts] = useState([]);
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [severityFilter, setSeverityFilter] = useState('ALL');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(null);
  const [notes, setNotes] = useState('');
  const [nextStatus, setNextStatus] = useState('INVESTIGATING');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await paymentApi.getSecurityAlerts({
        status: statusFilter,
        severity: severityFilter,
        search: search || undefined,
      });
      setAlerts(res.results || []);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load security alerts.'));
    } finally {
      setLoading(false);
    }
  }, [statusFilter, severityFilter, search]);

  useEffect(() => { load(); }, [load]);

  const handleSave = async (e) => {
    e.preventDefault();
    if (!editing) return;
    setSaving(true);
    try {
      await paymentApi.updateSecurityAlert(editing.id, { status: nextStatus, admin_notes: notes });
      setEditing(null);
      load();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to update security alert.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-paper p-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-muted" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search order, payment, email, summary…"
            className="w-full rounded border border-line bg-linen py-1.5 pl-8 pr-3 text-xs text-ink focus:border-terracotta focus:outline-none"
          />
        </div>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded border border-line bg-linen px-2.5 py-1.5 text-xs">
          <option value="ALL">All Statuses</option>
          <option value="OPEN">Open</option>
          <option value="INVESTIGATING">Investigating</option>
          <option value="RESOLVED">Resolved</option>
        </select>
        <select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)} className="rounded border border-line bg-linen px-2.5 py-1.5 text-xs">
          <option value="ALL">All Severities</option>
          <option value="CRITICAL">Critical</option>
          <option value="HIGH">High</option>
          <option value="MEDIUM">Medium</option>
          <option value="LOW">Low</option>
        </select>
        <button type="button" onClick={load} className="rounded border border-line bg-paper px-3 py-1.5 text-xs font-semibold hover:bg-sand">
          Refresh
        </button>
      </div>

      {error && <div className="rounded border border-danger/30 bg-danger/10 p-3 text-xs text-danger">{error}</div>}

      <div className="rounded-lg border border-line bg-paper overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-line bg-linen/60 text-[11px] uppercase tracking-wider text-muted">
            <tr>
              <th className="px-4 py-2.5">Alert</th>
              <th className="px-4 py-2.5">Severity</th>
              <th className="px-4 py-2.5">Order / Customer</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {loading ? (
              <tr><td colSpan={5} className="p-6 text-center text-muted">Loading alerts…</td></tr>
            ) : alerts.length === 0 ? (
              <tr><td colSpan={5} className="p-6 text-center text-muted">No security alerts recorded for this filter.</td></tr>
            ) : alerts.map((a) => (
              <tr key={a.id} className="hover:bg-linen/40">
                <td className="px-4 py-3">
                  <p className="font-semibold text-ink">{a.alert_type.replaceAll('_', ' ')}</p>
                  <p className="text-[11px] text-muted">{a.summary}</p>
                </td>
                <td className="px-4 py-3">
                  <Badge tone={a.severity === 'CRITICAL' || a.severity === 'HIGH' ? 'danger' : a.severity === 'MEDIUM' ? 'warning' : 'info'}>
                    {a.severity}
                  </Badge>
                </td>
                <td className="px-4 py-3 text-[11px] text-muted">
                  <p>{a.order_number || a.razorpay_order_id || '—'}</p>
                  <p>{a.customer_email || a.razorpay_payment_id || ''}</p>
                </td>
                <td className="px-4 py-3">
                  <Badge tone={a.status === 'RESOLVED' ? 'success' : a.status === 'INVESTIGATING' ? 'warning' : 'danger'}>
                    {a.status}
                  </Badge>
                </td>
                <td className="px-4 py-3">
                  <button
                    type="button"
                    onClick={() => { setEditing(a); setNotes(a.admin_notes || ''); setNextStatus(a.status === 'OPEN' ? 'INVESTIGATING' : a.status); }}
                    className="rounded border border-terracotta/40 bg-terracotta/10 px-2.5 py-1 text-[11px] font-semibold text-terracotta hover:bg-terracotta/20"
                  >
                    Investigate
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4">
          <form onSubmit={handleSave} className="w-full max-w-md rounded-lg border border-line bg-paper p-5 shadow-xl space-y-3">
            <h4 className="flex items-center gap-2 font-serif text-base font-bold text-ink">
              <ShieldAlert size={16} className="text-terracotta" /> Investigate Security Alert
            </h4>
            <p className="text-xs text-muted">{editing.summary}</p>
            <select value={nextStatus} onChange={(e) => setNextStatus(e.target.value)} className="w-full rounded border border-line bg-linen px-3 py-2 text-xs">
              <option value="OPEN">Open</option>
              <option value="INVESTIGATING">Investigating</option>
              <option value="RESOLVED">Resolved</option>
            </select>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Internal investigation notes…"
              className="w-full rounded border border-line bg-linen px-3 py-2 text-xs focus:border-terracotta focus:outline-none"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setEditing(null)} className="rounded border border-line px-3 py-1.5 text-xs">Cancel</button>
              <button type="submit" disabled={saving} className="btn-primary px-4 py-1.5 text-xs">{saving ? 'Saving…' : 'Save'}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

export function DisputesTab() {
  const [disputes, setDisputes] = useState([]);
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(null);
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await paymentApi.getDisputes({ status: statusFilter });
      setDisputes(res.results || []);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load disputes.'));
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => { load(); }, [load]);

  const handleSaveNotes = async (e) => {
    e.preventDefault();
    if (!editing) return;
    setSaving(true);
    try {
      await paymentApi.updateDisputeNotes(editing.id, notes);
      setEditing(null);
      load();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to save dispute notes.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2 rounded-lg border border-line bg-paper p-3">
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded border border-line bg-linen px-2.5 py-1.5 text-xs">
          <option value="ALL">All Dispute Statuses</option>
          <option value="CREATED">Created</option>
          <option value="ACTION_REQUIRED">Action Required</option>
          <option value="UNDER_REVIEW">Under Review</option>
          <option value="WON">Won</option>
          <option value="LOST">Lost</option>
          <option value="CLOSED">Closed</option>
        </select>
        <button type="button" onClick={load} className="rounded border border-line bg-paper px-3 py-1.5 text-xs font-semibold hover:bg-sand">Refresh</button>
      </div>

      {error && <div className="rounded border border-danger/30 bg-danger/10 p-3 text-xs text-danger">{error}</div>}

      <div className="rounded-lg border border-line bg-paper overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-line bg-linen/60 text-[11px] uppercase tracking-wider text-muted">
            <tr>
              <th className="px-4 py-2.5">Dispute ID</th>
              <th className="px-4 py-2.5">Order / Payment</th>
              <th className="px-4 py-2.5">Amount</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Deadline</th>
              <th className="px-4 py-2.5">Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {loading ? (
              <tr><td colSpan={6} className="p-6 text-center text-muted">Loading disputes…</td></tr>
            ) : disputes.length === 0 ? (
              <tr><td colSpan={6} className="p-6 text-center text-muted">No Razorpay payment disputes received.</td></tr>
            ) : disputes.map((d) => (
              <tr key={d.id} className="hover:bg-linen/40">
                <td className="px-4 py-3 font-mono text-[11px] font-semibold text-ink">{d.dispute_id}</td>
                <td className="px-4 py-3 text-[11px] text-muted">
                  <p>{d.order_number || '—'}</p>
                  <p className="font-mono">{d.razorpay_payment_id || '—'}</p>
                </td>
                <td className="px-4 py-3 font-semibold text-ink">{fmtINR(d.amount)}</td>
                <td className="px-4 py-3">
                  <Badge tone={d.action_required || d.status === 'LOST' ? 'danger' : d.status === 'WON' ? 'success' : 'warning'}>
                    {d.action_required ? <AlertCircle size={11} /> : <Scale size={11} />}
                    {d.status}
                  </Badge>
                  <p className="text-[10px] text-muted mt-0.5">{d.latest_event}</p>
                </td>
                <td className="px-4 py-3 text-muted">{fmtTime(d.respond_by)}</td>
                <td className="px-4 py-3">
                  <button
                    type="button"
                    onClick={() => { setEditing(d); setNotes(d.admin_notes || ''); }}
                    className="rounded border border-line bg-linen px-2.5 py-1 text-[11px] font-semibold text-ink hover:bg-sand"
                  >
                    Notes
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4">
          <form onSubmit={handleSaveNotes} className="w-full max-w-md rounded-lg border border-line bg-paper p-5 shadow-xl space-y-3">
            <h4 className="font-serif text-base font-bold text-ink">Dispute Internal Notes — {editing.dispute_id}</h4>
            <p className="text-[11px] text-muted">Status updates come strictly from Razorpay webhooks. Notes here are internal only.</p>
            <textarea
              rows={4}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Evidence checklist, customer outreach notes…"
              className="w-full rounded border border-line bg-linen px-3 py-2 text-xs focus:border-terracotta focus:outline-none"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setEditing(null)} className="rounded border border-line px-3 py-1.5 text-xs">Cancel</button>
              <button type="submit" disabled={saving} className="btn-primary px-4 py-1.5 text-xs">{saving ? 'Saving…' : 'Save Notes'}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}

export function GatewayHealthTab() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reconcileInput, setReconcileInput] = useState('');
  const [reconcileResult, setReconcileResult] = useState(null);
  const [reconciling, setReconciling] = useState(false);
  const [reconcileError, setReconcileError] = useState('');
  const isMountedRef = useRef(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await paymentApi.getGatewayHealth();
      if (isMountedRef.current) setData(res);
    } catch (err) {
      if (isMountedRef.current) setError(getApiErrorMessage(err, 'Failed to load gateway health events.'));
    } finally {
      if (isMountedRef.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    isMountedRef.current = true;
    load();
    return () => {
      isMountedRef.current = false;
    };
  }, [load]);

  const handleReconcile = async (applySafeFixes = false) => {
    const ids = reconcileInput.split(',').map((s) => s.trim()).filter(Boolean).map(Number).filter(Number.isFinite);
    if (!ids.length) {
      setReconcileError('Enter one or more numeric local Payment IDs separated by commas to reconcile.');
      return;
    }
    setReconciling(true);
    setReconcileError('');
    try {
      const res = await paymentApi.reconcilePayments(ids, applySafeFixes);
      if (isMountedRef.current) setReconcileResult(res);
      if (applySafeFixes && isMountedRef.current) load();
    } catch (err) {
      if (isMountedRef.current) setReconcileError(getApiErrorMessage(err, 'Reconciliation check failed.'));
    } finally {
      if (isMountedRef.current) setReconciling(false);
    }
  };

  if (loading && !data) {
    return <div className="rounded-lg border border-line bg-paper p-8 text-center text-sm text-muted">Loading Razorpay gateway health…</div>;
  }
  if (error) {
    return <div className="rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">{error}</div>;
  }
  if (!data) {
    return (
      <div className="rounded-lg border border-line bg-paper p-8 text-center text-xs text-muted">
        No gateway health data available yet.
      </div>
    );
  }

  const renderSection = (title, items, emptyText, tone) => (
    <div className="rounded-lg border border-line bg-paper overflow-hidden">
      <div className="flex items-center justify-between border-b border-line px-4 py-3">
        <h4 className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-ink">
          <Activity size={14} className="text-terracotta" /> {title}
        </h4>
        <Badge tone={items.length > 0 ? tone : 'neutral'}>{items.length}</Badge>
      </div>
      {items.length === 0 ? (
        <p className="p-4 text-xs text-muted">{emptyText}</p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((item) => (
            <li key={item.id} className="px-4 py-3 text-xs space-y-0.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-ink">{item.event_type}{item.method ? ` (${item.method})` : ''}</span>
                <span className="text-[11px] text-muted">{fmtTime(item.updated_at)}</span>
              </div>
              <p className="text-muted">{item.message}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Badge tone={data.active_downtime?.length ? 'danger' : data.has_events ? 'success' : 'neutral'}>
            {data.gateway_status_label || (data.has_events ? 'No Active Incidents' : 'Unknown / No Events Received')}
          </Badge>
          <span className="text-[11px] text-muted">
            Last webhook: {fmtTime(data.last_webhook_received_at)}
            {data.last_webhook_event_type ? ` (${data.last_webhook_event_type})` : ''}
          </span>
        </div>
        <button type="button" onClick={load} className="rounded border border-line bg-paper px-3 py-1.5 text-xs font-semibold hover:bg-sand">Refresh</button>
      </div>

      {!data?.has_events ? (
        <div className="rounded-lg border border-line bg-paper p-8 text-center space-y-1">
          <CheckCircle2 size={24} className="mx-auto text-muted" />
          <p className="text-sm font-semibold text-ink">Status Unknown — No Gateway Health Events Received</p>
          <p className="text-xs text-muted">
            Absence of downtime webhooks does not guarantee gateway health. Razorpay downtime and health decline notifications will appear here once delivered.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {renderSection('Active Gateway Downtime', data.active_downtime || [], 'No active downtime reported.', 'danger')}
          {renderSection('Scheduled Maintenance / Downtime', data.scheduled_downtime || [], 'No scheduled downtime reported.', 'warning')}
          {renderSection('Active Health Decline Alerts', data.active_health_alerts || [], 'No active health alerts.', 'warning')}
          {renderSection('Historical Resolved Incidents', [...(data.resolved_downtime || []), ...(data.historical_health_alerts || [])], 'No resolved historical incidents yet.', 'success')}
        </div>
      )}

      {/* Controlled Manual Reconciliation Panel (Zero Polling) */}
      <div className="rounded-lg border border-line bg-paper p-4 space-y-3">
        <div>
          <h4 className="text-xs font-bold uppercase tracking-wider text-ink">Manual Payment Reconciliation (On-Demand)</h4>
          <p className="text-[11px] text-muted">
            Compare selected local Payment IDs directly against Razorpay API. Read-only by default — never runs automatically in the background.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            value={reconcileInput}
            onChange={(e) => setReconcileInput(e.target.value)}
            placeholder="Local Payment ID(s), e.g. 12, 15"
            className="flex-1 min-w-[200px] rounded border border-line bg-linen px-3 py-1.5 text-xs"
          />
          <button
            type="button"
            disabled={reconciling}
            onClick={() => handleReconcile(false)}
            className="rounded border border-line bg-paper px-3 py-1.5 text-xs font-semibold hover:bg-sand disabled:opacity-50"
          >
            {reconciling ? 'Checking…' : 'Check Discrepancies'}
          </button>
          <button
            type="button"
            disabled={reconciling}
            onClick={() => handleReconcile(true)}
            className="btn-primary px-3 py-1.5 text-xs disabled:opacity-50"
          >
            Reconcile &amp; Sync Captured
          </button>
        </div>
        {reconcileError && (
          <div className="rounded border border-danger/30 bg-danger/10 p-2.5 text-xs text-danger">{reconcileError}</div>
        )}
        {reconcileResult && (
          <div className="rounded border border-line bg-linen/50 p-3 text-xs space-y-1">
            <p className="font-semibold text-ink">
              Checked {reconcileResult.checked_count} · Discrepancies: {reconcileResult.discrepancy_count}
            </p>
            {(reconcileResult.results || []).map((r) => (
              <p key={r.payment_id} className="font-mono text-[11px] text-muted">
                Payment #{r.payment_id} ({r.order_number || '—'}): local={r.local_status}, gateway={r.gateway_status || 'N/A'}
                {r.discrepancies?.length ? ` · ${r.discrepancies.join(', ')}` : ' · OK'}
                {r.fixed ? ' [SYNCED]' : ''}
              </p>
            ))}
          </div>
        )}
      </div>

      {/* Recent Failed Webhooks */}
      {data.recent_webhook_failures?.length > 0 && (
        <div className="rounded-lg border border-rose-300 bg-rose-50/70 p-4 space-y-1.5 text-xs">
          <p className="font-bold text-rose-900">Recent Failed Webhook Events ({data.recent_webhook_failures.length})</p>
          {data.recent_webhook_failures.map((f) => (
            <p key={f.id} className="font-mono text-[11px] text-rose-900">
              {f.event_type} ({f.event_id}) · retries={f.retry_count} · {f.error_message || 'Error'}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

export function WebhookLogsTab() {
  const [logs, setLogs] = useState([]);
  const [eventType, setEventType] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [paymentId, setPaymentId] = useState('');
  const [orderId, setOrderId] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [loading, setLoading] = useState(true);
  const [retryingId, setRetryingId] = useState(null);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await paymentApi.getWebhookLogs({
        event_type: eventType,
        status: statusFilter,
        payment_id: paymentId || undefined,
        order_id: orderId || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
      setLogs(res.results || []);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load webhook logs.'));
    } finally {
      setLoading(false);
    }
  }, [eventType, statusFilter, paymentId, orderId, dateFrom, dateTo]);

  useEffect(() => { load(); }, [load]);

  const handleRetry = async (ev) => {
    setRetryingId(ev.id);
    setError('');
    setMsg('');
    try {
      const res = await paymentApi.retryWebhookEvent(ev.id);
      setMsg(`Event ${ev.event_id} retried — status: ${res.status} (retry #${res.retry_count}).`);
      load();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Webhook retry failed.'));
    } finally {
      setRetryingId(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2 rounded-lg border border-line bg-paper p-3 lg:grid-cols-6">
        <select value={eventType} onChange={(e) => setEventType(e.target.value)} className="rounded border border-line bg-linen px-2 py-1.5 text-xs">
          <option value="ALL">All Events</option>
          <option value="payment.captured">payment.captured</option>
          <option value="payment.authorized">payment.authorized</option>
          <option value="payment.failed">payment.failed</option>
          <option value="order.paid">order.paid</option>
          <option value="refund.created">refund.created</option>
          <option value="refund.processed">refund.processed</option>
          <option value="refund.failed">refund.failed</option>
          <option value="refund.speed_changed">refund.speed_changed</option>
          <option value="payment.dispute.created">payment.dispute.created</option>
          <option value="payment.dispute.action_required">payment.dispute.action_required</option>
          <option value="payment.downtime.started">payment.downtime.started</option>
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded border border-line bg-linen px-2 py-1.5 text-xs">
          <option value="ALL">All Statuses</option>
          <option value="PROCESSED">Processed</option>
          <option value="FAILED">Failed</option>
          <option value="IGNORED">Ignored</option>
          <option value="PROCESSING">Processing</option>
        </select>
        <input value={paymentId} onChange={(e) => setPaymentId(e.target.value)} placeholder="Payment ID" className="rounded border border-line bg-linen px-2 py-1.5 text-xs" />
        <input value={orderId} onChange={(e) => setOrderId(e.target.value)} placeholder="Order ID" className="rounded border border-line bg-linen px-2 py-1.5 text-xs" />
        <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="rounded border border-line bg-linen px-2 py-1.5 text-xs" />
        <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="rounded border border-line bg-linen px-2 py-1.5 text-xs" />
      </div>

      {msg && <div className="rounded border border-success/30 bg-success/10 p-3 text-xs text-success">{msg}</div>}
      {error && <div className="rounded border border-danger/30 bg-danger/10 p-3 text-xs text-danger">{error}</div>}

      <div className="rounded-lg border border-line bg-paper overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-line bg-linen/60 text-[11px] uppercase tracking-wider text-muted">
            <tr>
              <th className="px-4 py-2.5">Event ID / Name</th>
              <th className="px-4 py-2.5">Order / Payment</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">Retries</th>
              <th className="px-4 py-2.5">Received / Processed</th>
              <th className="px-4 py-2.5">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {loading ? (
              <tr><td colSpan={6} className="p-6 text-center text-muted">Loading webhook logs…</td></tr>
            ) : logs.length === 0 ? (
              <tr><td colSpan={6} className="p-6 text-center text-muted">No webhook events found.</td></tr>
            ) : logs.map((ev) => (
              <tr key={ev.id} className="hover:bg-linen/40">
                <td className="px-4 py-3">
                  <p className="font-mono text-[11px] font-semibold text-ink">{ev.event_type}</p>
                  <p className="font-mono text-[10px] text-muted">{ev.event_id}</p>
                  {ev.error_message && <p className="text-[10px] text-danger mt-0.5">{ev.error_message}</p>}
                </td>
                <td className="px-4 py-3 font-mono text-[11px] text-muted">
                  <p>{ev.razorpay_order_id || '—'}</p>
                  <p>{ev.razorpay_payment_id || '—'}</p>
                </td>
                <td className="px-4 py-3">
                  <Badge tone={ev.status === 'PROCESSED' ? 'success' : ev.status === 'FAILED' ? 'danger' : 'warning'}>
                    {ev.status === 'PROCESSING' && <Clock size={11} />}
                    {ev.status}
                  </Badge>
                </td>
                <td className="px-4 py-3 font-semibold text-ink">{ev.retry_count}</td>
                <td className="px-4 py-3 text-[11px] text-muted">
                  <p>{fmtTime(ev.received_at)}</p>
                  <p>{fmtTime(ev.processed_at)}</p>
                </td>
                <td className="px-4 py-3">
                  {ev.can_retry ? (
                    <button
                      type="button"
                      disabled={retryingId === ev.id}
                      onClick={() => handleRetry(ev)}
                      className="rounded border border-terracotta/40 bg-terracotta/10 px-2.5 py-1 text-[11px] font-semibold text-terracotta hover:bg-terracotta/20 disabled:opacity-50"
                    >
                      {retryingId === ev.id ? 'Retrying…' : 'Retry'}
                    </button>
                  ) : (
                    <span className="text-[11px] text-muted">—</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
