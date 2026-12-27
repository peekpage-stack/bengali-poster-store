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
import { getApiErrorMessage } from '../services/api';
import { useBulkSelection } from '../hooks/useBulkSelection.js';
import {
  BulkActionToolbar,
  BulkResultSummary,
  SelectAllCheckbox,
} from '../components/BulkActionToolbar.jsx';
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
  const [genderFilter, setGenderFilter] = useState('all');
  const [ageGroupFilter, setAgeGroupFilter] = useState('all');
  const [guardianFilter, setGuardianFilter] = useState('all');
  const [consentFilter, setConsentFilter] = useState('all');
  const [ordering, setOrdering] = useState('-created_at');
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
  const [confirmLoading, setConfirmLoading] = useState(false);

  // Notices
  const [notice, setNotice] = useState(null);
  const [exportingCsv, setExportingCsv] = useState(false);

  // Bulk selection & actions
  const {
    selectedIds,
    selectedCount,
    isSelected,
    toggleOne,
    allOnPageSelected,
    someOnPageSelected,
    toggleSelectAllOnPage,
    clearSelection,
  } = useBulkSelection(customers);
  const [bulkResult, setBulkResult] = useState(null);
  const [bulkBanOpen, setBulkBanOpen] = useState(false);
  const [bulkBanType, setBulkBanType] = useState('TEMPORARY');
  const [bulkBanDuration, setBulkBanDuration] = useState('24');
  const [bulkBanReason, setBulkBanReason] = useState('');
  const [bulkBanSubmitting, setBulkBanSubmitting] = useState(false);

  // Load Customers
  const loadCustomers = useCallback(async () => {
    setLoading(true);
    try {
      const params = {
        page,
        page_size: pageSize,
        ordering,
      };
      if (statusFilter !== 'all') params.status = statusFilter;
      if (genderFilter !== 'all') params.gender = genderFilter;
      if (ageGroupFilter !== 'all') params.age_group = ageGroupFilter;
      if (guardianFilter !== 'all') params.has_guardian = guardianFilter;
      if (consentFilter !== 'all') params.consent = consentFilter;
      if (search.trim()) params.search = search.trim();
      if (statusFilter === 'deleted') params.include_deleted = 'true';

      const res = await customerApi.getCustomers(params);
      setCustomers(res.customers);
      setTotalCount(res.count);
    } catch (err) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(err, 'Failed to fetch customer accounts.'),
      });
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter, genderFilter, ageGroupFilter, guardianFilter, consentFilter, ordering, search]);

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
        text: getApiErrorMessage(err, 'Failed to ban customer.'),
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
        setConfirmLoading(true);
        try {
          const resp = await customerApi.unbanCustomer(customer.id);
          setNotice({ type: 'success', text: resp.message || 'Customer unbanned successfully.' });
          await loadCustomers();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to unban customer.') });
        } finally {
          setConfirmLoading(false);
          setConfirmDialog(null);
        }
      },
    });
  };

  const handlePromptDelete = (customer) => {
    setConfirmDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete "${customer.full_name || customer.email}"? Historical orders and payments will be preserved. This account will be moved to the Recycle Bin where you can restore it anytime.`,
      confirmText: 'Yes, Delete',
      confirmVariant: 'danger',
      onConfirm: async () => {
        setConfirmLoading(true);
        try {
          const resp = await customerApi.deleteCustomer(customer.id);
          setNotice({ type: 'success', text: resp.message || 'Customer deleted successfully.' });

          await loadCustomers();
          if (profileModalOpen && selectedCustomerId === customer.id) {
            setProfileModalOpen(false);
          }
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to delete customer.') });
        } finally {
          setConfirmLoading(false);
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
        setConfirmLoading(true);
        try {
          const resp = await customerApi.restoreCustomer(customer.id);
          setNotice({ type: 'success', text: resp.message || 'Customer account restored.' });
          await loadCustomers();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to restore customer.') });
        } finally {
          setConfirmLoading(false);
          setConfirmDialog(null);
        }
      },
    });
  };

  const handleDownloadCsv = async () => {
    setExportingCsv(true);
    try {
      const params = { ordering };
      if (statusFilter !== 'all') params.status = statusFilter;
      if (genderFilter !== 'all') params.gender = genderFilter;
      if (ageGroupFilter !== 'all') params.age_group = ageGroupFilter;
      if (guardianFilter !== 'all') params.has_guardian = guardianFilter;
      if (consentFilter !== 'all') params.consent = consentFilter;
      if (search.trim()) params.search = search.trim();
      if (statusFilter === 'deleted') params.include_deleted = 'true';

      await customerApi.downloadCsv(params);
      setNotice({ type: 'success', text: 'Customer CSV export downloaded successfully.' });
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to download customers CSV.') });
    } finally {
      setExportingCsv(false);
    }
  };

  const handleExportSelectedCsv = async () => {
    if (!selectedIds.length) return;
    setExportingCsv(true);
    try {
      await customerApi.downloadCsv({
        ids: selectedIds.join(','),
        include_deleted: statusFilter === 'deleted' ? 'true' : 'false',
      });
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to export selected customers.') });
    } finally {
      setExportingCsv(false);
    }
  };

  const handlePromptBulkDelete = () => {
    if (!selectedIds.length) return;
    setConfirmDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete ${selectedCount} selected customer account${selectedCount === 1 ? '' : 's'}? Historical orders, payments, and invoices will be preserved. They will be moved to the Recycle Bin where you can restore them anytime.`,
      confirmText: 'Yes, Delete',
      confirmVariant: 'danger',
      onConfirm: async () => {
        setConfirmLoading(true);
        setBulkResult(null);
        try {
          const resp = await customerApi.bulkAction({ action: 'delete', ids: selectedIds });
          setBulkResult(resp);
          clearSelection();
          await loadCustomers();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Bulk delete failed.') });
        } finally {
          setConfirmLoading(false);
          setConfirmDialog(null);
        }
      },
    });
  };

  const handlePromptBulkUnban = () => {
    if (!selectedIds.length) return;
    setConfirmDialog({
      title: `Unban ${selectedCount} Selected Customer${selectedCount === 1 ? '' : 's'}`,
      message: `Lift active bans for ${selectedCount} selected customer account${selectedCount === 1 ? '' : 's'}?`,
      confirmText: `Unban ${selectedCount} Customer${selectedCount === 1 ? '' : 's'}`,
      confirmVariant: 'emerald',
      onConfirm: async () => {
        setConfirmLoading(true);
        setBulkResult(null);
        try {
          const resp = await customerApi.bulkAction({ action: 'unban', ids: selectedIds });
          setBulkResult(resp);
          clearSelection();
          await loadCustomers();
        } catch (err) {
          setNotice({ type: 'error', text: getApiErrorMessage(err, 'Bulk unban failed.') });
        } finally {
          setConfirmLoading(false);
          setConfirmDialog(null);
        }
      },
    });
  };

  const handleBulkBanSubmit = async (e) => {
    e.preventDefault();
    if (!selectedIds.length) return;
    if (!bulkBanReason.trim()) {
      setNotice({ type: 'error', text: 'A ban reason is required.' });
      return;
    }
    setBulkBanSubmitting(true);
    setBulkResult(null);
    try {
      const payload = {
        action: 'ban',
        ids: selectedIds,
        ban_type: bulkBanType,
        reason: bulkBanReason.trim(),
      };
      if (bulkBanType === 'TEMPORARY') {
        payload.duration_hours = Number(bulkBanDuration) || 24;
      }
      const resp = await customerApi.bulkAction(payload);
      setBulkResult(resp);
      setBulkBanOpen(false);
      setBulkBanReason('');
      clearSelection();
      await loadCustomers();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Bulk ban failed.') });
    } finally {
      setBulkBanSubmitting(false);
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
            {exportingCsv ? 'Exporting...' : 'Export Customers CSV'}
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

        {/* Extra Demographic & Consent Filters + Search */}
        <div className="flex flex-wrap items-center gap-2">
          <select
            className="field !h-9 !w-auto text-xs py-0"
            aria-label="Filter by gender"
            value={genderFilter}
            onChange={(e) => { setGenderFilter(e.target.value); setPage(1); }}
          >
            <option value="all">All Genders</option>
            <option value="MALE">Male</option>
            <option value="FEMALE">Female</option>
            <option value="NON_BINARY">Non-binary</option>
            <option value="PREFER_NOT_TO_SAY">Prefer not to say</option>
          </select>

          <select
            className="field !h-9 !w-auto text-xs py-0"
            aria-label="Filter by age group"
            value={ageGroupFilter}
            onChange={(e) => { setAgeGroupFilter(e.target.value); setPage(1); }}
          >
            <option value="all">All Ages</option>
            <option value="under_18">Under 18</option>
            <option value="adult">18+ Adults</option>
          </select>

          <select
            className="field !h-9 !w-auto text-xs py-0"
            aria-label="Filter by guardian details"
            value={guardianFilter}
            onChange={(e) => { setGuardianFilter(e.target.value); setPage(1); }}
          >
            <option value="all">All Guardian States</option>
            <option value="yes">With Guardian Details</option>
            <option value="no">Without Guardian Details</option>
          </select>

          <select
            className="field !h-9 !w-auto text-xs py-0"
            aria-label="Filter by consent"
            value={consentFilter}
            onChange={(e) => { setConsentFilter(e.target.value); setPage(1); }}
          >
            <option value="all">All Consents</option>
            <option value="email">Email Updates On</option>
            <option value="whatsapp">WhatsApp Updates On</option>
            <option value="marketing">Marketing Consent On</option>
          </select>

          <select
            className="field !h-9 !w-auto text-xs py-0"
            aria-label="Sort customers"
            value={ordering}
            onChange={(e) => { setOrdering(e.target.value); setPage(1); }}
          >
            <option value="-created_at">Newest Registered</option>
            <option value="created_at">Oldest Registered</option>
            <option value="full_name">Name A–Z</option>
            <option value="-full_name">Name Z–A</option>
          </select>

          <div className="relative min-w-[220px] sm:w-64">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search ID, name, email, phone..."
              className="field !h-9 pl-9 pr-8 text-xs"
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
      </div>

      <BulkResultSummary
        result={bulkResult}
        itemLabel="customer"
        onDismiss={() => setBulkResult(null)}
      />

      <BulkActionToolbar
        selectedCount={selectedCount}
        onClear={clearSelection}
        itemLabel="customer"
      >
        <button
          type="button"
          onClick={() => setBulkBanOpen(true)}
          className="btn btn-outline btn-sm border-amber-400 text-amber-800 hover:bg-amber-50"
        >
          <ShieldAlert size={14} /> Ban Selected
        </button>
        <button
          type="button"
          onClick={handlePromptBulkUnban}
          className="btn btn-outline btn-sm border-emerald-400 text-emerald-800 hover:bg-emerald-50"
        >
          <ShieldCheck size={14} /> Unban Selected
        </button>
        <button
          type="button"
          onClick={handleExportSelectedCsv}
          disabled={exportingCsv}
          className="btn btn-outline btn-sm"
        >
          <Download size={14} /> Export Selected
        </button>
        <button
          type="button"
          onClick={handlePromptBulkDelete}
          className="btn btn-sm bg-danger text-white hover:bg-red-700"
        >
          <Trash2 size={14} /> Delete Selected
        </button>
      </BulkActionToolbar>

      {/* Customers Table */}
      <div className="overflow-hidden rounded-xl border border-line/70 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-sand/30 font-semibold text-muted whitespace-nowrap">
              <tr>
                <th className="w-10 px-4 py-3.5">
                  <SelectAllCheckbox
                    checked={allOnPageSelected}
                    indeterminate={someOnPageSelected}
                    onChange={toggleSelectAllOnPage}
                    label="Select all customers on current page"
                  />
                </th>
                <th className="px-4 py-3.5">Customer ID &amp; Name</th>
                <th className="px-4 py-3.5">Email</th>
                <th className="px-4 py-3.5">Phone</th>
                <th className="px-4 py-3.5">WhatsApp</th>
                <th className="px-4 py-3.5">DOB / Age</th>
                <th className="px-4 py-3.5">Gender</th>
                <th className="px-4 py-3.5">Account Status</th>
                <th className="px-4 py-3.5">Orders &amp; Spending</th>
                <th className="px-4 py-3.5">Latest Address</th>
                <th className="px-4 py-3.5">City / PIN</th>
                <th className="px-4 py-3.5">Guardian Status</th>
                <th className="px-4 py-3.5">Guardian Details</th>
                <th className="px-4 py-3.5">Consents</th>
                <th className="px-4 py-3.5">Registered</th>
                <th className="px-4 py-3.5">Last Order</th>
                <th className="px-5 py-3.5 text-right sticky right-0 bg-sand/90 backdrop-blur-xs">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {loading ? (
                <tr>
                  <td colSpan={17} className="p-12 text-center">
                    <div className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-terracotta border-t-transparent" />
                    <p className="mt-2 text-xs text-muted">Loading customer records...</p>
                  </td>
                </tr>
              ) : customers.length === 0 ? (
                <tr>
                  <td colSpan={17} className="p-12 text-center text-muted">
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
                  const addr = c.primary_address;
                  const guardian = c.guardian;

                  return (
                    <tr
                      key={c.id}
                      className={`transition-colors ${
                        isSelected(c.id) ? 'bg-terracotta-tint/25' : 'hover:bg-sand/30'
                      } ${isDeleted ? 'bg-sand/20 opacity-75' : ''}`}
                    >
                      <td className="w-10 px-4 py-3.5">
                        <input
                          type="checkbox"
                          checked={isSelected(c.id)}
                          onChange={() => toggleOne(c.id)}
                          aria-label={`Select customer ${c.full_name || c.email}`}
                          className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta cursor-pointer accent-terracotta"
                        />
                      </td>
                      {/* Customer ID & Name */}
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <div className="flex items-center gap-2.5">
                          <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full font-serif text-xs font-bold ${
                            isDeleted
                              ? 'bg-sand text-muted'
                              : isBanned
                              ? 'bg-danger/10 text-danger'
                              : 'bg-terracotta/15 text-terracotta'
                          }`}>
                            {(c.full_name || c.email || 'C').charAt(0).toUpperCase()}
                          </div>
                          <div className="min-w-0">
                            <p className="font-medium text-ink">{c.full_name || 'Anonymous Customer'}</p>
                            <p className="font-mono text-[10px] text-muted">ID #{c.id}</p>
                          </div>
                        </div>
                      </td>

                      {/* Email */}
                      <td className="px-4 py-3.5 text-ink whitespace-nowrap">
                        {c.email || '—'}
                      </td>

                      {/* Phone */}
                      <td className="px-4 py-3.5 text-ink whitespace-nowrap font-mono text-[11px]">
                        {c.phone || '—'}
                      </td>

                      {/* WhatsApp */}
                      <td className="px-4 py-3.5 text-ink whitespace-nowrap font-mono text-[11px]">
                        {c.whatsapp_number ? `${c.whatsapp_country_code || '+91'} ${c.whatsapp_number}` : '—'}
                      </td>

                      {/* DOB / Age */}
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <p className="text-ink flex items-center gap-1">
                          <span>{c.age !== null && c.age !== undefined ? `${c.age} yrs` : '—'}</span>
                          {c.is_under_18 && (
                            <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[9px] font-bold text-amber-900">
                              &lt;18
                            </span>
                          )}
                        </p>
                        <p className="text-[11px] text-muted">{c.date_of_birth || '—'}</p>
                      </td>

                      {/* Gender */}
                      <td className="px-4 py-3.5 whitespace-nowrap text-muted">
                        {c.gender_display || '—'}
                      </td>

                      {/* Status Badge */}
                      <td className="px-4 py-3.5 whitespace-nowrap">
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
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <p className="font-semibold text-ink">
                          ₹{(c.total_spent || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </p>
                        <p className="text-[11px] text-muted">{c.total_orders || 0} orders</p>
                      </td>

                      {/* Latest Address */}
                      <td className="px-4 py-3.5 max-w-[220px]">
                        {addr ? (
                          <div>
                            <p className="truncate text-ink" title={addr.address}>{addr.address || '—'}</p>
                            {c.shipping_addresses_count > 1 && (
                              <span className="inline-block mt-0.5 rounded bg-sand px-1.5 py-0.5 text-[10px] font-semibold text-muted">
                                +{c.shipping_addresses_count - 1} more address{c.shipping_addresses_count - 1 > 1 ? 'es' : ''}
                              </span>
                            )}
                          </div>
                        ) : (
                          <span className="text-muted">—</span>
                        )}
                      </td>

                      {/* City / PIN */}
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        {addr ? (
                          <div>
                            <p className="text-ink">{addr.city || '—'}</p>
                            <p className="font-mono text-[11px] text-muted">{addr.pincode || '—'}</p>
                          </div>
                        ) : (
                          <span className="text-muted">—</span>
                        )}
                      </td>

                      {/* Guardian Status */}
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        {c.guardian_status === 'PROVIDED' ? (
                          <span className="inline-flex items-center rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200 px-2.5 py-0.5 text-[10px] font-bold">
                            Provided
                          </span>
                        ) : c.guardian_status === 'WITHDRAWN' ? (
                          <span className="inline-flex items-center rounded-full bg-rose-100 text-rose-800 border border-rose-200 px-2.5 py-0.5 text-[10px] font-bold">
                            Withdrawn
                          </span>
                        ) : c.guardian_status === 'MISSING' ? (
                          <span className="inline-flex items-center rounded-full bg-amber-100 text-amber-900 border border-amber-300 px-2.5 py-0.5 text-[10px] font-bold">
                            Missing (&lt;18)
                          </span>
                        ) : (
                          <span className="text-muted text-[11px]">N/A</span>
                        )}
                      </td>

                      {/* Guardian Details */}
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        {guardian ? (
                          <div className="space-y-0.5">
                            <p className="font-medium text-ink">
                              {guardian.guardian_name}{' '}
                              <span className="text-[10px] text-muted">({guardian.relationship_display || guardian.relationship})</span>
                            </p>
                            <p className="text-[11px] text-muted">{guardian.guardian_email}</p>
                            <p className="font-mono text-[10px] text-muted">{guardian.guardian_phone}</p>
                          </div>
                        ) : (
                          <span className="text-muted">—</span>
                        )}
                      </td>

                      {/* Consents */}
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <div className="flex flex-wrap gap-1">
                          <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${c.consent_email_transactional ? 'bg-emerald-100 text-emerald-800' : 'bg-sand text-muted'}`}>
                            Email
                          </span>
                          <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${c.consent_whatsapp_transactional ? 'bg-emerald-100 text-emerald-800' : 'bg-sand text-muted'}`}>
                            WA
                          </span>
                          <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${c.consent_marketing ? 'bg-emerald-100 text-emerald-800' : 'bg-sand text-muted'}`}>
                            Mkt
                          </span>
                        </div>
                      </td>

                      {/* Registration Date */}
                      <td className="px-4 py-3.5 text-muted whitespace-nowrap">
                        {c.created_at
                          ? new Date(c.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
                          : '—'}
                      </td>

                      {/* Last Order Date */}
                      <td className="px-4 py-3.5 text-muted whitespace-nowrap">
                        {c.last_order_date
                          ? new Date(c.last_order_date).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
                          : 'No orders'}
                      </td>

                      {/* Actions */}
                      <td className="px-5 py-3.5 text-right whitespace-nowrap sticky right-0 bg-white/95 backdrop-blur-xs">
                        <div className="flex items-center justify-end gap-1.5">
                          {/* View Full Details */}
                          <button
                            onClick={() => handleOpenProfile(c.id)}
                            className="inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-semibold text-terracotta hover:bg-sand transition-colors"
                            title="View Full Details"
                          >
                            <Eye size={14} />
                            <span>View Full Details</span>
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
                            <>
                              <button
                                onClick={() => handlePromptRestore(c)}
                                className="rounded p-1.5 text-emerald-700 hover:bg-emerald-50 transition-colors"
                                title="Restore Soft-Deleted Customer"
                              >
                                <RotateCcw size={16} />
                              </button>
                              <button
                                onClick={() => handlePromptDelete(c, true)}
                                className="rounded p-1.5 text-muted hover:bg-red-50 hover:text-danger transition-colors"
                                title="Permanently Delete Customer from Database"
                              >
                                <Trash2 size={16} />
                              </button>
                            </>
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
                disabled={confirmLoading}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDialog.onConfirm}
                disabled={confirmLoading}
                className={`btn btn-sm ${
                  confirmDialog.confirmVariant === 'danger'
                    ? 'bg-danger text-white hover:bg-red-700'
                    : confirmDialog.confirmVariant === 'emerald'
                    ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                    : 'btn-ink'
                }`}
              >
                {confirmLoading ? 'Processing...' : confirmDialog.confirmText}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Bulk Ban Modal */}
      {bulkBanOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-labelledby="bulk-customer-ban-title"
        >
          <form
            onSubmit={handleBulkBanSubmit}
            className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-xl space-y-4"
          >
            <div>
              <h3 id="bulk-customer-ban-title" className="font-serif text-lg font-semibold text-ink">
                Ban {selectedCount} Selected Customer{selectedCount === 1 ? '' : 's'}
              </h3>
              <p className="mt-1 text-xs text-muted">
                Deleted customers will be skipped and reported in the summary.
              </p>
            </div>

            <div>
              <label htmlFor="bulk-ban-type" className="label">Ban Type</label>
              <select
                id="bulk-ban-type"
                className="field"
                value={bulkBanType}
                onChange={(e) => setBulkBanType(e.target.value)}
              >
                <option value="TEMPORARY">Temporary Ban</option>
                <option value="PERMANENT">Permanent Ban</option>
              </select>
            </div>

            {bulkBanType === 'TEMPORARY' && (
              <div>
                <label htmlFor="bulk-ban-duration" className="label">Duration</label>
                <select
                  id="bulk-ban-duration"
                  className="field"
                  value={bulkBanDuration}
                  onChange={(e) => setBulkBanDuration(e.target.value)}
                >
                  <option value="24">24 Hours</option>
                  <option value="72">3 Days (72 Hours)</option>
                  <option value="168">7 Days</option>
                  <option value="720">30 Days</option>
                </select>
              </div>
            )}

            <div>
              <label htmlFor="bulk-ban-reason" className="label">
                Reason <span className="text-danger">*</span>
              </label>
              <textarea
                id="bulk-ban-reason"
                rows={3}
                required
                className="field"
                value={bulkBanReason}
                onChange={(e) => setBulkBanReason(e.target.value)}
                placeholder="Provide a mandatory reason for this ban..."
              />
            </div>

            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setBulkBanOpen(false)}
                disabled={bulkBanSubmitting}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={bulkBanSubmitting}
                className="btn btn-sm bg-danger text-white hover:bg-red-700"
              >
                {bulkBanSubmitting ? 'Applying Ban…' : `Apply Ban (${selectedCount})`}
              </button>
            </div>
          </form>
        </div>
      )}

    </div>
  );
}
