import { useCallback, useEffect, useState } from 'react';
import {
  CheckSquare,
  RefreshCw,
  RotateCcw,
  Search,
  Square,
  Trash2,
  AlertTriangle,
} from 'lucide-react';
import { recycleBinApi } from '../services/recycleBinService';
import { getApiErrorMessage } from '../services/api';
import DeleteConfirmationModal from '../components/DeleteConfirmationModal.jsx';

const ITEM_TYPE_OPTIONS = [
  ['ALL', 'All Types'],
  ['PRODUCT', 'Products'],
  ['COLLECTION', 'Collections'],
  ['CATEGORY', 'Categories'],
  ['CUSTOMER', 'Customers'],
  ['ORDER', 'Orders'],
  ['COUPON', 'Coupons'],
  ['ANNOUNCEMENT', 'Announcements'],
  ['BANNER', 'Promotional Banners'],
];

const TYPE_BADGE_CLASSES = {
  PRODUCT: 'bg-terracotta/15 text-terracotta',
  COLLECTION: 'bg-amber-100 text-amber-800',
  CATEGORY: 'bg-sand text-ink',
  CUSTOMER: 'bg-blue-100 text-blue-800',
  ORDER: 'bg-purple-100 text-purple-800',
  COUPON: 'bg-emerald-100 text-emerald-800',
  ANNOUNCEMENT: 'bg-slate-200 text-slate-800',
  BANNER: 'bg-orange-100 text-orange-800',
};

function formatDate(iso) {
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
}

export default function RecycleBinManager() {
  const [entries, setEntries] = useState([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const [search, setSearch] = useState('');
  const [itemType, setItemType] = useState('ALL');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [ordering, setOrdering] = useState('newest');

  const [selectedIds, setSelectedIds] = useState([]);
  const [busyId, setBusyId] = useState(null);
  const [bulkBusy, setBulkBusy] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState(null); // single entry or { bulk: true, ids }

  const loadEntries = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await recycleBinApi.list({
        page,
        page_size: 20,
        search: search.trim() || undefined,
        item_type: itemType !== 'ALL' ? itemType : undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        ordering,
      });
      setEntries(Array.isArray(data?.results) ? data.results : []);
      setCount(Number(data?.count || 0));
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load Recycle Bin items.'));
    } finally {
      setLoading(false);
    }
  }, [page, search, itemType, dateFrom, dateTo, ordering]);

  useEffect(() => {
    loadEntries();
  }, [loadEntries]);

  useEffect(() => {
    setSelectedIds((prev) => prev.filter((id) => entries.some((e) => e.id === id)));
  }, [entries]);

  const allSelected = entries.length > 0 && selectedIds.length === entries.length;
  const toggleSelectAll = () => {
    setSelectedIds(allSelected ? [] : entries.map((e) => e.id));
  };
  const toggleSelect = (id) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleRestore = async (entry) => {
    setBusyId(entry.id);
    setError('');
    setNotice('');
    try {
      const res = await recycleBinApi.restore(entry.id);
      setNotice(res?.message || `"${entry.item_name}" restored.`);
      loadEntries();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not restore this item.'));
    } finally {
      setBusyId(null);
    }
  };

  const handleBulkRestore = async () => {
    if (!selectedIds.length) return;
    setBulkBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await recycleBinApi.bulkRestore(selectedIds);
      const summary = `Restored ${res.succeeded || 0} item(s).${res.failed ? ` ${res.failed} failed due to conflicts.` : ''}`;
      if (res.failed > 0 && res.succeeded === 0) {
        const firstMsg = res.results?.find((r) => r.status === 'failed')?.message;
        setError(firstMsg ? `${summary} ${firstMsg}` : summary);
      } else {
        setNotice(summary);
      }
      setSelectedIds([]);
      loadEntries();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Bulk restore failed.'));
    } finally {
      setBulkBusy(false);
    }
  };

  const confirmPermanentDelete = async () => {
    if (!deleteTarget) return;
    setError('');
    setNotice('');

    if (deleteTarget.bulk) {
      setBulkBusy(true);
      try {
        const res = await recycleBinApi.bulkPermanentDelete(deleteTarget.ids);
        const summary = `Permanently deleted ${res.succeeded || 0} item(s).${res.failed ? ` ${res.failed} protected/failed.` : ''}`;
        if (res.failed > 0 && res.succeeded === 0) {
          const firstMsg = res.results?.find((r) => r.status === 'failed')?.message;
          setError(firstMsg ? `${summary} ${firstMsg}` : summary);
        } else {
          setNotice(summary);
        }
        setSelectedIds([]);
        setDeleteTarget(null);
        loadEntries();
      } catch (err) {
        setError(getApiErrorMessage(err, 'Bulk permanent deletion failed.'));
      } finally {
        setBulkBusy(false);
      }
      return;
    }

    setBusyId(deleteTarget.id);
    try {
      const res = await recycleBinApi.permanentDelete(deleteTarget.id);
      setNotice(res?.message || `"${deleteTarget.item_name}" permanently deleted.`);
      setDeleteTarget(null);
      loadEntries();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not permanently delete this item.'));
      setDeleteTarget(null);
    } finally {
      setBusyId(null);
    }
  };

  const totalPages = Math.max(1, Math.ceil(count / 20));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-ink">Recycle Bin</h1>
          <p className="mt-1 text-sm text-muted">
            Centralized recovery for deleted products, collections, categories, customers, orders, coupons, announcements, and banners.
            No automatic countdown timers — items remain here until restored or permanently deleted.
          </p>
        </div>
        <button
          type="button"
          onClick={loadEntries}
          disabled={loading}
          className="btn btn-outline btn-sm inline-flex items-center gap-2"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-danger">
          {error}
        </div>
      )}

      {/* Filters */}
      <div className="rounded-xl border border-line bg-paper p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
          <div className="relative md:col-span-2">
            <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input
              type="text"
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              placeholder="Search item name, ID, section, admin..."
              className="w-full rounded-lg border border-line bg-linen/50 py-2 pl-9 pr-3 text-xs text-ink outline-none focus:border-terracotta"
            />
          </div>
          <select
            value={itemType}
            onChange={(e) => { setItemType(e.target.value); setPage(1); }}
            className="rounded-lg border border-line bg-linen/50 px-3 py-2 text-xs text-ink outline-none focus:border-terracotta"
          >
            {ITEM_TYPE_OPTIONS.map(([val, label]) => (
              <option key={val} value={val}>{label}</option>
            ))}
          </select>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => { setDateFrom(e.target.value); setPage(1); }}
            aria-label="Deleted from date"
            className="rounded-lg border border-line bg-linen/50 px-3 py-2 text-xs text-ink outline-none focus:border-terracotta"
          />
          <select
            value={ordering}
            onChange={(e) => { setOrdering(e.target.value); setPage(1); }}
            className="rounded-lg border border-line bg-linen/50 px-3 py-2 text-xs text-ink outline-none focus:border-terracotta"
          >
            <option value="newest">Newest deleted first</option>
            <option value="oldest">Oldest deleted first</option>
          </select>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
          <div className="flex items-center gap-3">
            <span>{count} item{count === 1 ? '' : 's'} in Recycle Bin</span>
            <label className="inline-flex items-center gap-1.5">
              <span>To:</span>
              <input
                type="date"
                value={dateTo}
                onChange={(e) => { setDateTo(e.target.value); setPage(1); }}
                className="rounded border border-line bg-linen/50 px-2 py-1 text-xs text-ink outline-none focus:border-terracotta"
              />
            </label>
          </div>

          {selectedIds.length > 0 && (
            <div className="flex items-center gap-2">
              <span className="font-medium text-ink">{selectedIds.length} selected</span>
              <button
                type="button"
                disabled={bulkBusy}
                onClick={handleBulkRestore}
                className="btn btn-sm inline-flex items-center gap-1.5 bg-ink text-linen hover:bg-ink/90 disabled:opacity-50"
              >
                <RotateCcw size={13} /> Restore Selected
              </button>
              <button
                type="button"
                disabled={bulkBusy}
                onClick={() => setDeleteTarget({ bulk: true, ids: selectedIds })}
                className="btn btn-sm inline-flex items-center gap-1.5 bg-danger text-white hover:bg-red-700 disabled:opacity-50"
              >
                <Trash2 size={13} /> Delete Permanently
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Table */}
      <div className="overflow-hidden rounded-xl border border-line bg-paper shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] text-left text-xs">
            <thead className="border-b border-line bg-sand/50 text-[11px] uppercase tracking-wider text-muted">
              <tr>
                <th className="w-10 px-4 py-3">
                  <button
                    type="button"
                    onClick={toggleSelectAll}
                    aria-label="Select all items"
                    className="text-muted hover:text-ink"
                  >
                    {allSelected ? <CheckSquare size={15} className="text-terracotta" /> : <Square size={15} />}
                  </button>
                </th>
                <th className="px-4 py-3">Item Name</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Original Section</th>
                <th className="px-4 py-3">Deleted By</th>
                <th className="px-4 py-3">Deleted Date</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-muted">
                    Loading Recycle Bin...
                  </td>
                </tr>
              ) : entries.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-16 text-center">
                    <Trash2 size={28} className="mx-auto text-muted/40" />
                    <p className="mt-3 font-serif text-lg text-ink">Recycle Bin is empty</p>
                    <p className="mt-1 text-xs text-muted">
                      Deleted items from Admin Panel sections will appear here for safe restoration or permanent cleanup.
                    </p>
                  </td>
                </tr>
              ) : (
                entries.map((entry) => {
                  const selected = selectedIds.includes(entry.id);
                  const badgeClass = TYPE_BADGE_CLASSES[entry.item_type] || 'bg-sand text-ink';
                  const isBusy = busyId === entry.id;
                  return (
                    <tr key={entry.id} className={selected ? 'bg-terracotta/5' : 'hover:bg-linen/40'}>
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          onClick={() => toggleSelect(entry.id)}
                          aria-label={`Select ${entry.item_name}`}
                          className="text-muted hover:text-ink"
                        >
                          {selected ? <CheckSquare size={15} className="text-terracotta" /> : <Square size={15} />}
                        </button>
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-ink">{entry.item_name}</p>
                        <p className="text-[11px] text-muted">Original ID: #{entry.original_id}</p>
                      </td>
                      <td className="px-4 py-3">
                        <span className={`inline-flex rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${badgeClass}`}>
                          {entry.item_type_display || entry.item_type}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-muted">{entry.original_section}</td>
                      <td className="px-4 py-3 text-muted">{entry.deleted_by || 'admin'}</td>
                      <td className="px-4 py-3 text-muted">{formatDate(entry.deleted_at)}</td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <button
                            type="button"
                            disabled={isBusy || bulkBusy}
                            onClick={() => handleRestore(entry)}
                            className="inline-flex items-center gap-1 rounded border border-line bg-linen px-2.5 py-1.5 text-[11px] font-medium text-ink transition-colors hover:border-terracotta hover:text-terracotta disabled:opacity-50"
                          >
                            <RotateCcw size={12} /> Restore
                          </button>
                          <button
                            type="button"
                            disabled={isBusy || bulkBusy}
                            onClick={() => setDeleteTarget(entry)}
                            className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] font-medium text-danger transition-colors hover:bg-red-100 disabled:opacity-50"
                          >
                            <Trash2 size={12} /> Delete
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

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-line px-4 py-3 text-xs text-muted">
            <span>Page {page} of {totalPages}</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="btn btn-outline btn-sm disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="btn btn-outline btn-sm disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Permanent Delete Warning Modal */}
      <DeleteConfirmationModal
        isOpen={Boolean(deleteTarget)}
        title="Permanently Delete Item?"
        reversible={false}
        confirmText="Delete Permanently"
        loading={bulkBusy || Boolean(busyId)}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={confirmPermanentDelete}
        message={
          deleteTarget?.bulk
            ? `Are you sure you want to permanently delete ${deleteTarget.ids.length} selected item(s)? Orders with payment history and customers with orders are automatically protected from physical erasure.`
            : `Are you sure you want to permanently delete "${deleteTarget?.item_name}"? This bypasses recovery and cannot be undone.`
        }
      >
        <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-amber-900">
          <AlertTriangle size={14} className="mt-0.5 shrink-0" />
          <span>Financial & payment transaction integrity is strictly safeguarded by the backend.</span>
        </div>
      </DeleteConfirmationModal>
    </div>
  );
}
