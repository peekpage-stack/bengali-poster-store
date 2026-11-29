import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  Filter,
  RefreshCw,
  RotateCcw,
  Search,
  Shield,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  Trash2,
  UserCheck,
  UserX,
  Users,
  X,
} from 'lucide-react';
import { customerApi } from '../services/customerApi';
import CustomerProfileModal from '../components/CustomerProfileModal.jsx';
import CustomerBanModal from '../components/CustomerBanModal.jsx';

const STATUS_FILTERS = [
  { id: 'all', label: 'All Customers' },
  { id: 'active', label: 'Active' },
  { id: 'banned', label: 'Banned' },
  { id: 'inactive', label: 'Inactive' },
  { id: 'deleted', label: 'Deleted' },
];

export default function CustomerManager() {
  const [customers, setCustomers] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [page, setPage] = useState(1);
  const pageSize = 20;

  // Modals state
  const [selectedCustomerId, setSelectedCustomerId] = useState(null);
  const [profileModalOpen, setProfileModalOpen] = useState(false);
  const [banCustomerTarget, setBanCustomerTarget] = useState(null);
  const [banModalOpen, setBanModalOpen] = useState(false);
  const [banLoading, setBanLoading] = useState(false);

  // Generic Confirm Dialog State
  const [confirmDialog, setConfirmDialog] = useState(null);

  // Notices
  const [notice, setNotice] = useState(null);
  const [exportingCsv, setExportingCsv] = useState(false);

  // Load Customers
  const loadCustomers = useCallback(async () => {
    setLoading(true);
    try {
      const params = {
        page,
        page_size: pageSize,
      };
      if (statusFilter !== 'all') params.status = statusFilter;
      if (search.trim()) params.search = search.trim();
      if (statusFilter === 'deleted') params.include_deleted = 'true';

      const res = await customerApi.getCustomers(params);
      setCustomers(res.customers);
      setTotalCount(res.count);
    } catch (err) {
      setNotice({
        type: 'error',
        text: err.response?.data?.error || 'Failed to fetch customer accounts.',
      });
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, search]);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  useEffect(() => {
    const refreshAfterUndo = () => loadCustomers();
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [loadCustomers]);

  // Summary Metrics
  const summaryMetrics = useMemo(() => {
    let active = 0;
    let banned = 0;
    let inactive = 0;
    let deleted = 0;

    customers.forEach((c) => {
      if (c.is_deleted) deleted += 1;
      else if (c.is_banned) banned += 1;
      else if (!c.is_active) inactive += 1;
      else active += 1;
    });

    return { active, banned, inactive, deleted };
  }, [customers]);

  // Handlers
  const handleOpenProfile = (customerId) => {
    setSelectedCustomerId(customerId);
    setProfileModalOpen(true);
  };

  const handleOpenBanModal = (customer) => {
    setBanCustomerTarget(customer);
    setBanModalOpen(true);
  };

  const handleConfirmBan = async (banData) => {
    setBanLoading(true);
    try {
      const response = await customerApi.banCustomer(banData);
      setBanModalOpen(false);
      setBanCustomerTarget(null);
      if (!response.undo?.action_id) {
        setNotice({
          type: 'success',
          text: response.message || 'Customer account suspended successfully.',
        });
      }

      loadCustomers();
    } catch (err) {
      setNotice({
        type: 'error',
        text: err.response?.data?.error || err.response?.data?.reason?.[0] || 'Failed to ban customer.',
      });
    } finally {
      setBanLoading(false);
    }
  };

  const handlePromptUnban = (customer) => {
    setConfirmDialog({
      title: 'Unban Customer Account',
      message: `Are you sure you want to lift the suspension for "${customer.full_name || customer.email}"? The customer will regain instant access to login and checkout.`,
      confirmText: 'Lift Suspension',
      confirmVariant: 'emerald',
      onConfirm: async () => {
        try {
          const resp = await customerApi.unbanCustomer(customer.id);
          setNotice({ type: 'success', text: resp.message || 'Customer unbanned successfully.' });
          loadCustomers();
        } catch (err) {
          setNotice({ type: 'error', text: err.response?.data?.error || 'Failed to unban customer.' });
        } finally {
          setConfirmDialog(null);
        }
      },
    });
  };

  const handlePromptDelete = (customer) => {
    setConfirmDialog({
      title: 'Soft-Delete Customer Account',
      message: `Are you sure you want to delete "${customer.full_name || customer.email}"? Their profile and login will be disabled, but all historical orders, invoices, and payment records will be safely preserved.`,
      confirmText: 'Delete Customer',
      confirmVariant: 'danger',
      onConfirm: async () => {
        try {
          const resp = await customerApi.deleteCustomer(customer.id);
          if (!resp.undo?.action_id) {
            setNotice({ type: 'success', text: resp.message || 'Customer deleted successfully.' });
          }

          loadCustomers();
          if (profileModalOpen && selectedCustomerId === customer.id) {
            setProfileModalOpen(false);
          }
        } catch (err) {
          setNotice({ type: 'error', text: err.response?.data?.error || 'Failed to delete customer.' });
        } finally {
          setConfirmDialog(null);
        }
      },
    });
  };

  const handlePromptRestore = (customer) => {
    setConfirmDialog({
      title: 'Restore Customer Account',
      message: `Restore "${customer.full_name || customer.email}"? The account will be reactivated and login access will be restored.`,
      confirmText: 'Restore Account',
      confirmVariant: 'ink',
      onConfirm: async () => {
        try {
          const resp = await customerApi.restoreCustomer(customer.id);
          setNotice({ type: 'success', text: resp.message || 'Customer account restored.' });
          loadCustomers();
        } catch (err) {
          setNotice({ type: 'error', text: err.response?.data?.error || 'Failed to restore customer.' });
        } finally {
          setConfirmDialog(null);
        }
      },
    });
  };

  const handleDownloadCsv = async () => {
    setExportingCsv(true);
    try {
      const params = {};
      if (statusFilter !== 'all') params.status = statusFilter;
      if (search.trim()) params.search = search.trim();
      if (statusFilter === 'deleted') params.include_deleted = 'true';

      await customerApi.downloadCsv(params);
      setNotice({ type: 'success', text: 'Customer CSV export downloaded successfully.' });
    } catch {
      setNotice({ type: 'error', text: 'Failed to download customers CSV.' });
    } finally {
      setExportingCsv(false);
    }
  };

  return (
    <div className="mx-auto max-w-[1400px] space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-ink">Customer Management</h1>
          <p className="mt-1 font-bangla text-xs text-terracotta">
            গ্রাহক তথ্য ও অ্যাকাউন্ট নিয়ন্ত্রণ • Profiles, order history, bans, and access control
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={handleDownloadCsv}
            disabled={exportingCsv}
            className="btn btn-outline btn-sm flex items-center gap-1.5"
            title="Download CSV"
          >
            <Download size={15} />
            {exportingCsv ? 'Exporting...' : 'Export CSV'}
          </button>
          <button
            onClick={() => loadCustomers()}
            disabled={loading}
            className="btn btn-outline btn-sm flex items-center gap-1.5"
            title="Refresh List"
          >
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>
      </div>

      {/* Notice Banner */}
      {notice && (
        <div
          className={`flex items-center justify-between rounded-xl border p-4 text-xs font-medium animate-in fade-in duration-200 ${
            notice.type === 'success'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : 'border-danger/20 bg-danger/10 text-danger'
          }`}
        >
          <div className="flex items-center gap-2">
            {notice.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
            <span>{notice.text}</span>
          </div>
          <button onClick={() => setNotice(null)} className="rounded p-1 hover:bg-black/5" aria-label="Dismiss">
            <X size={14} />
          </button>
        </div>
      )}

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-line/70 bg-white p-4">
          <div className="flex items-center justify-between text-muted">
            <span className="text-xs font-semibold uppercase tracking-wider">Total Registered</span>
            <Users size={18} className="text-terracotta" />
          </div>
          <p className="mt-2 text-2xl font-bold text-ink">{totalCount}</p>
          <p className="mt-0.5 text-xs text-muted">Customer accounts database</p>
        </div>

        <div className="rounded-xl border border-line/70 bg-white p-4">
          <div className="flex items-center justify-between text-muted">
            <span className="text-xs font-semibold uppercase tracking-wider">Active Customers</span>
            <UserCheck size={18} className="text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-emerald-800">{summaryMetrics.active}</p>
          <p className="mt-0.5 text-xs text-muted">In current view page</p>
        </div>

        <div className="rounded-xl border border-line/70 bg-white p-4">
          <div className="flex items-center justify-between text-muted">
            <span className="text-xs font-semibold uppercase tracking-wider">Banned Accounts</span>
            <ShieldAlert size={18} className="text-danger" />
          </div>
          <p className="mt-2 text-2xl font-bold text-danger">{summaryMetrics.banned}</p>
          <p className="mt-0.5 text-xs text-muted">Login & checkout suspended</p>
        </div>

        <div className="rounded-xl border border-line/70 bg-white p-4">
          <div className="flex items-center justify-between text-muted">
            <span className="text-xs font-semibold uppercase tracking-wider">Deleted / Inactive</span>
            <UserX size={18} className="text-muted" />
          </div>
          <p className="mt-2 text-2xl font-bold text-ink">
            {summaryMetrics.deleted + summaryMetrics.inactive}
          </p>
          <p className="mt-0.5 text-xs text-muted">Preserved order histories</p>
        </div>
      </div>

      {/* Filters and Search Bar */}
      <div className="flex flex-col gap-3 rounded-xl border border-line/70 bg-white p-4 sm:flex-row sm:items-center sm:justify-between">
        {/* Status Chips */}
        <div className="flex flex-wrap items-center gap-1.5 overflow-x-auto no-scrollbar">
          {STATUS_FILTERS.map((f) => (
            <button
              key={f.id}
              onClick={() => {
                setStatusFilter(f.id);
                setPage(1);
              }}
              className={`chip ${statusFilter === f.id ? 'chip-active' : ''}`}
            >
              {f.label}
            </button>
          ))}
        </div>

        {/* Search Input */}
        <div className="relative min-w-[280px] sm:w-80">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by name, email, phone..."
            className="field pl-9 pr-8"
          />
          {search && (
            <button
              onClick={() => setSearch('')}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink"
              aria-label="Clear search"
            >
              <X size={14} />
            </button>
          )}
        </div>
      </div>

      {/* Customers Table */}
      <div className="overflow-hidden rounded-xl border border-line/70 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-sand/30 font-semibold text-muted">
              <tr>
                <th className="px-5 py-3.5">Customer</th>
                <th className="px-4 py-3.5">Contact</th>
                <th className="px-4 py-3.5">Status</th>
                <th className="px-4 py-3.5">Orders & Spending</th>
                <th className="px-4 py-3.5">Registration</th>
                <th className="px-4 py-3.5">Last Order</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {loading ? (
                <tr>
                  <td colSpan={7} className="p-12 text-center">
                    <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-terracotta border-t-transparent" />
                    <p className="mt-2 text-xs text-muted">Loading customer records...</p>
                  </td>
                </tr>
              ) : customers.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-12 text-center text-muted">
                    <Users size={32} className="mx-auto mb-2 text-faint" />
                    <p className="text-sm font-semibold text-ink">No customers found</p>
                    <p className="mt-1 text-xs">Try adjusting your search criteria or status filter.</p>
                  </td>
                </tr>
              ) : (
                customers.map((c) => {
                  const isDeleted = c.is_deleted;
                  const isBanned = c.is_banned;
                  const isPermBan = c.account_status === 'BANNED_PERMANENT';

                  return (
                    <tr
                      key={c.id}
                      className={`transition-colors hover:bg-sand/30 ${isDeleted ? 'bg-sand/20 opacity-75' : ''}`}
                    >
                      {/* Customer Name & Avatar */}
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full font-serif text-xs font-bold ${
                            isDeleted
                              ? 'bg-sand text-muted'
                              : isBanned
                              ? 'bg-danger/10 text-danger'
                              : 'bg-terracotta/15 text-terracotta'
                          }`}>
                            {(c.full_name || c.email || 'C').charAt(0).toUpperCase()}
                          </div>
                          <div className="min-w-0">
                            <p className="truncate font-medium text-ink flex items-center gap-1.5">
                              {c.full_name || 'Anonymous Customer'}
                              <span className="font-mono text-[10px] text-muted">#{c.id}</span>
                            </p>
                            <p className="truncate text-[11px] text-muted">{c.email}</p>
                          </div>
                        </div>
                      </td>

                      {/* Contact Info */}
                      <td className="px-4 py-3.5 text-muted">
                        <p className="text-ink">{c.phone || '—'}</p>
                      </td>

                      {/* Status Badge */}
                      <td className="px-4 py-3.5">
                        {isDeleted ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-sand px-2.5 py-0.5 text-[11px] font-semibold text-muted border border-line">
                            Deleted
                          </span>
                        ) : isBanned ? (
                          <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                            isPermBan ? 'bg-danger/15 text-danger border border-danger/30' : 'bg-amber-100 text-amber-800 border border-amber-300'
                          }`}>
                            <ShieldAlert size={12} />
                            {isPermBan ? 'Permanent Ban' : 'Temporary Ban'}
                          </span>
                        ) : !c.is_active ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-sand px-2.5 py-0.5 text-[11px] font-semibold text-muted">
                            Inactive
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200 px-2.5 py-0.5 text-[11px] font-semibold">
                            <ShieldCheck size={12} /> Active
                          </span>
                        )}
                      </td>

                      {/* Orders & Spending */}
                      <td className="px-4 py-3.5">
                        <p className="font-semibold text-ink">
                          ৳{(c.total_spent || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </p>
                        <p className="text-[11px] text-muted">{c.total_orders || 0} orders</p>
                      </td>

                      {/* Registration Date */}
                      <td className="px-4 py-3.5 text-muted">
                        {c.created_at
                          ? new Date(c.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
                          : '—'}
                      </td>

                      {/* Last Order Date */}
                      <td className="px-4 py-3.5 text-muted">
                        {c.last_order_date
                          ? new Date(c.last_order_date).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
                          : 'No orders'}
                      </td>

                      {/* Actions */}
                      <td className="px-5 py-3.5 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          {/* View Profile */}
                          <button
                            onClick={() => handleOpenProfile(c.id)}
                            className="rounded p-1.5 text-muted hover:bg-sand hover:text-ink transition-colors"
                            title="View Full Customer Profile"
                          >
                            <Eye size={16} />
                          </button>

                          {/* Ban / Unban */}
                          {isBanned ? (
                            <button
                              onClick={() => handlePromptUnban(c)}
                              className="rounded p-1.5 text-emerald-700 hover:bg-emerald-50 transition-colors"
                              title="Unban Customer"
                            >
                              <ShieldCheck size={16} />
                            </button>
                          ) : (
                            !isDeleted && (
                              <button
                                onClick={() => handleOpenBanModal(c)}
                                className="rounded p-1.5 text-amber-700 hover:bg-amber-50 transition-colors"
                                title="Ban Customer"
                              >
                                <ShieldAlert size={16} />
                              </button>
                            )
                          )}

                          {/* Delete / Restore */}
                          {isDeleted ? (
                            <button
                              onClick={() => handlePromptRestore(c)}
                              className="rounded p-1.5 text-emerald-700 hover:bg-emerald-50 transition-colors"
                              title="Restore Soft-Deleted Customer"
                            >
                              <RotateCcw size={16} />
                            </button>
                          ) : (
                            <button
                              onClick={() => handlePromptDelete(c)}
                              className="rounded p-1.5 text-muted hover:bg-red-50 hover:text-danger transition-colors"
                              title="Delete Customer Account"
                            >
                              <Trash2 size={16} />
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

        {/* Pagination Bar */}
        <div className="flex items-center justify-between border-t border-line px-5 py-3.5 text-xs text-muted">
          <span>
            Showing {customers.length > 0 ? (page - 1) * pageSize + 1 : 0} to{' '}
            {Math.min(page * pageSize, totalCount)} of {totalCount} customers
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setPage((p) => Math.max(p - 1, 1))}
              disabled={page <= 1 || loading}
              className="btn btn-outline btn-sm px-3 text-xs"
            >
              Previous
            </button>
            <span className="font-semibold text-ink px-2">Page {page}</span>
            <button
              onClick={() => setPage((p) => p + 1)}
              disabled={page * pageSize >= totalCount || loading}
              className="btn btn-outline btn-sm px-3 text-xs"
            >
              Next
            </button>
          </div>
        </div>
      </div>

      {/* Customer Profile Modal */}
      <CustomerProfileModal
        customerId={selectedCustomerId}
        isOpen={profileModalOpen}
        onClose={() => {
          setProfileModalOpen(false);
          setSelectedCustomerId(null);
        }}
        onOpenBanModal={(customer) => {
          setProfileModalOpen(false);
          handleOpenBanModal(customer);
        }}
        onCustomerUpdated={loadCustomers}
        onDeleteCustomer={(customer) => {
          setProfileModalOpen(false);
          handlePromptDelete(customer);
        }}
        onRestoreCustomer={(customer) => {
          setProfileModalOpen(false);
          handlePromptRestore(customer);
        }}
      />

      {/* Customer Ban Modal */}
      <CustomerBanModal
        customer={banCustomerTarget}
        isOpen={banModalOpen}
        onClose={() => {
          setBanModalOpen(false);
          setBanCustomerTarget(null);
        }}
        onConfirm={handleConfirmBan}
        loading={banLoading}
      />

      {/* Confirmation Dialog Modal */}
      {confirmDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-xl animate-in fade-in zoom-in duration-150">
            <h3 className="font-serif text-lg font-semibold text-ink">{confirmDialog.title}</h3>
            <p className="mt-2 text-xs text-muted leading-relaxed">{confirmDialog.message}</p>
            <div className="mt-5 flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setConfirmDialog(null)}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDialog.onConfirm}
                className={`btn btn-sm ${
                  confirmDialog.confirmVariant === 'danger'
                    ? 'bg-danger text-white hover:bg-red-700'
                    : confirmDialog.confirmVariant === 'emerald'
                    ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                    : 'btn-ink'
                }`}
              >
                {confirmDialog.confirmText}
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
