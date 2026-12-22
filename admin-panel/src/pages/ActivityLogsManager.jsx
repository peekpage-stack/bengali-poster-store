import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  History,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
} from 'lucide-react';
import { adminDashboardApi } from '../services/adminService';
import { getApiErrorMessage } from '../services/api';

const MODULES = [
  'All',
  'Orders',
  'Customers',
  'Products',
  'Inventory',
  'Categories',
  'Promotions',
  'Payments',
  'Settings',
  'Content',
  'Notifications',
  'Admin & Auth',
  'Backups',
  'Undo',
  'System',
];

const INITIAL_FILTERS = {
  search: '',
  admin: '',
  module: 'All',
  action: '',
  record_id: '',
  result: 'all',
  date_from: '',
  date_to: '',
};

export default function ActivityLogsManager() {
  const [filters, setFilters] = useState(INITIAL_FILTERS);
  const [appliedFilters, setAppliedFilters] = useState(INITIAL_FILTERS);
  const [logs, setLogs] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState(false);

  const pageSize = 25;

  const buildQueryParams = useCallback((source, currentPage) => {
    const params = { page: currentPage, page_size: pageSize };
    if (source.search.trim()) params.search = source.search.trim();
    if (source.admin.trim()) params.admin = source.admin.trim();
    if (source.module && source.module !== 'All') params.module = source.module;
    if (source.action.trim()) params.action = source.action.trim();
    if (source.record_id.trim()) params.record_id = source.record_id.trim();
    if (source.result && source.result !== 'all') params.result = source.result;
    if (source.date_from) params.date_from = source.date_from;
    if (source.date_to) params.date_to = source.date_to;
    return params;
  }, []);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await adminDashboardApi.getActivityLogs(buildQueryParams(appliedFilters, page));
      setLogs(Array.isArray(data?.logs) ? data.logs : []);
      setCount(Number(data?.count ?? 0));
      setTotalPages(Math.max(1, Number(data?.total_pages ?? 1)));
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not load activity logs.'));
      setLogs([]);
    } finally {
      setLoading(false);
    }
  }, [appliedFilters, page, buildQueryParams]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  const handleApplyFilters = (e) => {
    e.preventDefault();
    setPage(1);
    setAppliedFilters({ ...filters });
  };

  const handleClearFilters = () => {
    setFilters(INITIAL_FILTERS);
    setAppliedFilters(INITIAL_FILTERS);
    setPage(1);
  };

  const handleExportCsv = async () => {
    setExporting(true);
    setError('');
    try {
      const params = buildQueryParams(appliedFilters, 1);
      delete params.page;
      delete params.page_size;
      await adminDashboardApi.exportActivityLogsCsv(params);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not export activity logs CSV.'));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1400px] space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl md:text-4xl text-ink">Activity Logs & Audit Trail</h1>
          <p className="mt-1 text-sm text-muted">
            Read-only MongoDB audit stream of administrative operations, security events, and rollbacks.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleExportCsv}
            disabled={exporting || loading}
            className="btn btn-outline btn-sm"
          >
            <Download size={14} /> {exporting ? 'Exporting…' : 'Export CSV'}
          </button>
          <button
            type="button"
            onClick={loadLogs}
            disabled={loading}
            className="btn btn-outline btn-sm"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
          </button>
        </div>
      </div>

      {/* Filters */}
      <form onSubmit={handleApplyFilters} className="card p-4 space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="relative">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input
              type="text"
              className="field !h-9 pl-8 text-xs"
              value={filters.search}
              onChange={(e) => setFilters((prev) => ({ ...prev, search: e.target.value }))}
              placeholder="Search description, action, admin..."
              aria-label="Search logs"
            />
          </div>

          <input
            type="text"
            className="field !h-9 text-xs"
            value={filters.admin}
            onChange={(e) => setFilters((prev) => ({ ...prev, admin: e.target.value }))}
            placeholder="Filter by admin username/ID"
            aria-label="Filter by admin"
          />

          <select
            className="field !h-9 text-xs py-0"
            value={filters.module}
            onChange={(e) => setFilters((prev) => ({ ...prev, module: e.target.value }))}
            aria-label="Filter by module"
          >
            {MODULES.map((m) => (
              <option key={m} value={m}>{m === 'All' ? 'All Modules' : m}</option>
            ))}
          </select>

          <input
            type="text"
            className="field !h-9 text-xs"
            value={filters.action}
            onChange={(e) => setFilters((prev) => ({ ...prev, action: e.target.value }))}
            placeholder="Action type (e.g. CUSTOMER_DELETED)"
            aria-label="Filter by action type"
          />

          <input
            type="text"
            className="field !h-9 text-xs"
            value={filters.record_id}
            onChange={(e) => setFilters((prev) => ({ ...prev, record_id: e.target.value }))}
            placeholder="Record ID (e.g. 42)"
            aria-label="Filter by record ID"
          />

          <select
            className="field !h-9 text-xs py-0"
            value={filters.result}
            onChange={(e) => setFilters((prev) => ({ ...prev, result: e.target.value }))}
            aria-label="Filter by result"
          >
            <option value="all">All Results</option>
            <option value="success">Success Only</option>
            <option value="failure">Failure Only</option>
          </select>

          <input
            type="date"
            className="field !h-9 text-xs"
            value={filters.date_from}
            onChange={(e) => setFilters((prev) => ({ ...prev, date_from: e.target.value }))}
            aria-label="Date from"
          />

          <input
            type="date"
            className="field !h-9 text-xs"
            value={filters.date_to}
            onChange={(e) => setFilters((prev) => ({ ...prev, date_to: e.target.value }))}
            aria-label="Date to"
          />
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2 pt-1">
          <button
            type="button"
            onClick={handleClearFilters}
            className="btn btn-outline btn-sm"
          >
            <RotateCcw size={13} /> Clear Filters
          </button>
          <button type="submit" className="btn btn-primary btn-sm">
            Apply Filters
          </button>
        </div>
      </form>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
          <AlertCircle size={17} />
          <span>{error}</span>
        </div>
      )}

      {/* Logs Table */}
      <div className="card overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-paper font-semibold text-muted">
              <tr>
                <th className="px-4 py-3 whitespace-nowrap">Date & Time (IST)</th>
                <th className="px-4 py-3 whitespace-nowrap">Admin</th>
                <th className="px-4 py-3 whitespace-nowrap">Module & Action</th>
                <th className="px-4 py-3 whitespace-nowrap">Record ID</th>
                <th className="px-4 py-3">Description</th>
                <th className="px-4 py-3 whitespace-nowrap">Previous → New</th>
                <th className="px-4 py-3 whitespace-nowrap">IP Address</th>
                <th className="px-4 py-3 whitespace-nowrap">Result</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-14 text-center text-muted">
                    <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-terracotta border-t-transparent" />
                    <p className="mt-2">Loading audit logs…</p>
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-14 text-center text-muted">
                    <History size={28} className="mx-auto mb-2 text-faint" />
                    <p className="font-semibold text-ink">No activity logs found</p>
                    <p className="mt-1">Try adjusting or clearing your filters.</p>
                  </td>
                </tr>
              ) : (
                logs.map((log, index) => {
                  const isFailure = log.result === 'failure';
                  const hasPrev = log.previous_value !== null && log.previous_value !== undefined && log.previous_value !== '';
                  const hasNew = log.new_value !== null && log.new_value !== undefined && log.new_value !== '';

                  return (
                    <tr key={`${log.timestamp}-${log.action}-${index}`} className="hover:bg-sand/25 transition-colors">
                      <td className="px-4 py-3 whitespace-nowrap text-muted font-mono text-[11px]">
                        {log.timestamp_ist || (log.timestamp ? new Date(log.timestamp).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) : '—')}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <p className="font-semibold text-ink">{log.admin || '—'}</p>
                        {log.admin_id && (
                          <p className="text-[10px] font-mono text-muted truncate max-w-[120px]" title={log.admin_id}>
                            {log.admin_id}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <span className="inline-flex rounded bg-sand px-2 py-0.5 text-[10px] font-semibold text-ink">
                          {log.module || 'System'}
                        </span>
                        <p className="mt-1 font-mono text-[11px] text-muted">{log.action}</p>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap font-mono text-ink">
                        {log.record_id ? `#${log.record_id}` : '—'}
                      </td>
                      <td className="px-4 py-3 max-w-xs text-ink">
                        {log.description || '—'}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap font-mono text-[11px]">
                        {hasPrev || hasNew ? (
                          <span>
                            <span className="text-muted">{hasPrev ? String(log.previous_value) : '—'}</span>
                            {' → '}
                            <span className="font-semibold text-ink">{hasNew ? String(log.new_value) : '—'}</span>
                          </span>
                        ) : (
                          <span className="text-faint">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap font-mono text-[11px] text-muted">
                        {log.ip_address || '—'}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        {isFailure ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-0.5 text-[11px] font-semibold text-red-800">
                            <ShieldAlert size={12} /> Failure
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800">
                            <CheckCircle2 size={12} /> Success
                          </span>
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
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3.5 text-xs text-muted">
          <span>
            Showing {logs.length} of {count} log entries (Page {page} of {totalPages})
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1 || loading}
              className="btn btn-outline btn-sm px-3 text-xs"
            >
              Previous
            </button>
            <button
              type="button"
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={page >= totalPages || loading}
              className="btn btn-outline btn-sm px-3 text-xs"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
