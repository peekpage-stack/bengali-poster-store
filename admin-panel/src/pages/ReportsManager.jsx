import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  BarChart3,
  Box,
  CheckCircle2,
  CreditCard,
  Download,
  FileSpreadsheet,
  FileText,
  IndianRupee,
  Package,
  Percent,
  Printer,
  RefreshCw,
  RotateCcw,
  Search,
  ShoppingBag,
  TrendingUp,
} from 'lucide-react';
import reportsApi from '../services/reportsApi';
import { getApiErrorMessage } from '../services/api';

const REPORT_TABS = [
  { id: 'sales', label: 'Sales', icon: TrendingUp },
  { id: 'products', label: 'Products', icon: Package },
  { id: 'orders', label: 'Orders', icon: ShoppingBag },
  { id: 'payments', label: 'Payments', icon: CreditCard },
  { id: 'refunds', label: 'Refunds', icon: RotateCcw },
  { id: 'inventory', label: 'Inventory', icon: Box },
  { id: 'revenue', label: 'Revenue', icon: IndianRupee },
  { id: 'discounts', label: 'Discounts', icon: Percent },
  { id: 'profit', label: 'Profit Estimates', icon: BarChart3, isEstimate: true },
];

const DATE_PRESETS = [
  ['today', 'Today'],
  ['last7', 'Last 7 days'],
  ['last30', 'Last 30 days'],
  ['month', 'Current month'],
  ['year', 'Current year'],
  ['all', 'All time'],
  ['custom', 'Custom range'],
];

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

function resolveRange(range, customStart, customEnd, today) {
  if (range === 'all') return { startDate: null, endDate: null, error: '' };
  if (range === 'custom') {
    if (!customStart || !customEnd) {
      return { startDate: null, endDate: null, error: 'Choose both dates for a custom range.' };
    }
    if (customStart > customEnd) {
      return { startDate: null, endDate: null, error: 'Start date must be on or before end date.' };
    }
    if (customEnd > today) {
      return { startDate: null, endDate: null, error: 'End date cannot be in the future.' };
    }
    return { startDate: customStart, endDate: customEnd, error: '' };
  }

  const start = {
    today,
    last7: addDays(today, -6),
    last30: addDays(today, -29),
    month: `${today.slice(0, 7)}-01`,
    year: `${today.slice(0, 4)}-01-01`,
  }[range];
  return { startDate: start, endDate: today, error: '' };
}

const TONE_BADGES = {
  actual: { label: 'Actual Verified', cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  estimate: { label: 'Estimate', cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  warning: { label: 'Attention', cls: 'bg-red-50 text-red-700 border-red-200' },
};

export default function ReportsManager() {
  const [reportType, setReportType] = useState('sales');
  const [range, setRange] = useState('last30');
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');
  const [tableSearch, setTableSearch] = useState('');

  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [exporting, setExporting] = useState('');

  const today = kolkataToday();
  const rangeState = resolveRange(range, customStart, customEnd, today);

  const loadReport = useCallback(async (signal) => {
    if (rangeState.error) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const data = await reportsApi.getReport(
        {
          type: reportType,
          startDate: rangeState.startDate,
          endDate: rangeState.endDate,
        },
        signal,
      );
      setReport(data);
    } catch (err) {
      if (!signal?.aborted) {
        setError(getApiErrorMessage(err, 'Could not load report data.'));
        setReport(null);
      }
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [reportType, rangeState.startDate, rangeState.endDate, rangeState.error]);

  useEffect(() => {
    const controller = new AbortController();
    loadReport(controller.signal);
    return () => controller.abort();
  }, [loadReport]);

  const handleExport = async (format) => {
    if (rangeState.error) return;
    setExporting(format);
    setError('');
    try {
      await reportsApi.downloadExport({
        type: reportType,
        format,
        startDate: rangeState.startDate,
        endDate: rangeState.endDate,
      });
    } catch (err) {
      setError(getApiErrorMessage(err, `Failed to export ${format.toUpperCase()} report.`));
    } finally {
      setExporting('');
    }
  };

  const handlePrint = () => {
    window.print();
  };

  const filteredRows = useMemo(() => {
    const rows = report?.rows || [];
    if (!tableSearch.trim()) return rows;
    const q = tableSearch.toLowerCase().trim();
    return rows.filter((row) =>
      Object.values(row).some((val) => String(val ?? '').toLowerCase().includes(q))
    );
  }, [report, tableSearch]);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 print:hidden">
        <div>
          <p className="font-bangla text-terracotta">রিপোর্ট ও বিশ্লেষণ · PeekPage Studio</p>
          <h1 className="text-4xl md:text-5xl">Reports &amp; Analytics</h1>
          <p className="mt-1 text-sm text-muted">
            Financial, operational, and inventory reports calculated from PostgreSQL with CSV, Excel, PDF &amp; Print exports.
          </p>
        </div>

        {/* Export & Print Toolbar */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => loadReport()}
            disabled={loading}
            className="btn btn-outline btn-sm"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => handleExport('csv')}
            disabled={loading || !!exporting || !!rangeState.error}
            className="btn btn-outline btn-sm"
          >
            <Download size={14} />
            {exporting === 'csv' ? 'Exporting…' : 'CSV'}
          </button>
          <button
            type="button"
            onClick={() => handleExport('xlsx')}
            disabled={loading || !!exporting || !!rangeState.error}
            className="btn btn-outline btn-sm"
          >
            <FileSpreadsheet size={14} />
            {exporting === 'xlsx' ? 'Exporting…' : 'Excel'}
          </button>
          <button
            type="button"
            onClick={() => handleExport('pdf')}
            disabled={loading || !!exporting || !!rangeState.error}
            className="btn btn-outline btn-sm"
          >
            <FileText size={14} />
            {exporting === 'pdf' ? 'Exporting…' : 'PDF'}
          </button>
          <button
            type="button"
            onClick={handlePrint}
            disabled={loading || !report}
            className="btn btn-primary btn-sm"
          >
            <Printer size={14} />
            Print
          </button>
        </div>
      </div>

      {/* Report Type Tabs */}
      <section className="card p-3 print:hidden" aria-label="Report type selection">
        <div className="flex flex-wrap gap-1.5">
          {REPORT_TABS.map((tab) => {
            const Icon = tab.icon;
            const active = reportType === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setReportType(tab.id);
                  setTableSearch('');
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition-colors ${
                  active
                    ? 'bg-ink text-linen shadow-xs'
                    : 'bg-paper text-muted hover:bg-sand hover:text-ink'
                }`}
              >
                <Icon size={14} />
                <span>{tab.label}</span>
                {tab.isEstimate && (
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                      active ? 'bg-amber-400/20 text-amber-200' : 'bg-amber-100 text-amber-800'
                    }`}
                  >
                    Est.
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </section>

      {/* Date Filter Bar */}
      <section className="card flex flex-col gap-3 p-4 md:flex-row md:items-end md:justify-between print:hidden" aria-label="Report date range">
        <div className="w-full md:max-w-xs">
          <label className="label" htmlFor="report-range">Date range (Asia/Kolkata)</label>
          <select
            id="report-range"
            className="field"
            value={range}
            onChange={(e) => setRange(e.target.value)}
          >
            {DATE_PRESETS.map(([val, label]) => (
              <option key={val} value={val}>{label}</option>
            ))}
          </select>
        </div>

        {range === 'custom' && (
          <div className="grid w-full gap-3 sm:grid-cols-2 md:max-w-xl">
            <div>
              <label className="label" htmlFor="report-start">Start date</label>
              <input
                id="report-start"
                type="date"
                max={today}
                className="field"
                value={customStart}
                onChange={(e) => setCustomStart(e.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="report-end">End date (inclusive)</label>
              <input
                id="report-end"
                type="date"
                max={today}
                className="field"
                value={customEnd}
                onChange={(e) => setCustomEnd(e.target.value)}
              />
            </div>
          </div>
        )}
      </section>

      {rangeState.error && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900" role="status">
          {rangeState.error}
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800" role="alert">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* Printable Report Header */}
      {report && (
        <div className="hidden print:block border-b border-line pb-4 mb-4">
          <p className="text-xs uppercase tracking-wider text-muted">PeekPage Atelier · Bengali Poster Store</p>
          <h1 className="text-2xl font-bold text-ink">{report.title}</h1>
          <p className="text-xs text-muted mt-1">{report.subtitle}</p>
        </div>
      )}

      {/* Report Content */}
      {loading ? (
        <div className="card grid min-h-48 place-items-center p-8 text-sm text-muted">
          Generating verified backend report…
        </div>
      ) : report ? (
        <>
          {/* Actual vs Estimate Disclaimer */}
          {report.disclaimer && (
            <div
              className={`flex items-start gap-2.5 rounded-xl border p-4 text-xs leading-relaxed ${
                report.is_estimate
                  ? 'border-amber-300 bg-amber-50 text-amber-900'
                  : 'border-emerald-200 bg-emerald-50/70 text-emerald-900'
              }`}
              role="note"
            >
              {report.is_estimate ? (
                <AlertTriangle size={16} className="shrink-0 mt-0.5 text-amber-700" />
              ) : (
                <CheckCircle2 size={16} className="shrink-0 mt-0.5 text-emerald-700" />
              )}
              <div>
                <p className="font-semibold">
                  {report.is_estimate ? 'Estimated Valuation / Profit Notice' : 'Verified Backend Accounting Note'}
                </p>
                <p className="mt-0.5">{report.disclaimer}</p>
              </div>
            </div>
          )}

          {/* Summary Cards */}
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5" aria-label="Report summary metrics">
            {report.summary_cards.map((card) => {
              const badge = TONE_BADGES[card.tone];
              return (
                <article key={card.label} className="card min-w-0 p-4">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-xs font-semibold text-muted">{card.label}</p>
                    {badge && (
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                        {badge.label}
                      </span>
                    )}
                  </div>
                  <p className="mt-2 break-words font-serif text-2xl leading-tight text-ink">{card.value}</p>
                  {card.note && <p className="mt-1.5 text-[11px] text-muted">{card.note}</p>}
                </article>
              );
            })}
          </section>

          {/* Report Table */}
          <section className="card overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-5">
              <div>
                <h2 className="text-2xl">{report.title}</h2>
                <p className="mt-0.5 text-xs text-muted">
                  {report.subtitle} · {filteredRows.length} record{filteredRows.length === 1 ? '' : 's'}
                </p>
              </div>

              <div className="relative w-full sm:w-64 print:hidden">
                <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
                <input
                  type="text"
                  value={tableSearch}
                  onChange={(e) => setTableSearch(e.target.value)}
                  placeholder="Filter rows…"
                  className="field pl-9 py-1.5 text-xs"
                />
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="bg-paper text-xs text-muted">
                  <tr>
                    {report.columns.map((col) => (
                      <th
                        key={col.key}
                        className={`px-4 py-3 font-semibold ${col.align === 'right' ? 'text-right' : 'text-left'}`}
                      >
                        {col.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filteredRows.map((row, idx) => (
                    <tr key={idx} className="border-t border-line/70 hover:bg-linen/40">
                      {report.columns.map((col) => (
                        <td
                          key={col.key}
                          className={`px-4 py-2.5 text-xs ${
                            col.align === 'right' ? 'text-right font-mono' : 'text-left'
                          }`}
                        >
                          {row[col.key] ?? '-'}
                        </td>
                      ))}
                    </tr>
                  ))}
                  {filteredRows.length === 0 && (
                    <tr>
                      <td colSpan={report.columns.length} className="px-4 py-10 text-center text-sm text-muted">
                        No records match this report criteria.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
