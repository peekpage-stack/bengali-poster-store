import { useState, useEffect } from 'react';
import {
  X,
  User,
  Mail,
  Phone,
  Calendar,
  ShoppingBag,
  CreditCard,
  MapPin,
  Clock,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  RotateCcw,
  Save,
  CheckCircle2,
  AlertCircle,
  FileText,
  Pencil,
} from 'lucide-react';
import { customerApi } from '../services/customerApi';
import { getApiErrorMessage } from '../services/api';

export default function CustomerProfileModal({
  customerId,
  isOpen,
  onClose,
  onOpenBanModal,
  onCustomerUpdated,
  onDeleteCustomer,
  onRestoreCustomer,
}) {
  const [customer, setCustomer] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [activeTab, setActiveTab] = useState('overview'); // 'overview', 'orders', 'addresses', 'bans'
  const [notes, setNotes] = useState('');
  const [savingNotes, setSavingNotes] = useState(false);
  const [notesSavedToast, setNotesSavedToast] = useState(false);
  const [unbanning, setUnbanning] = useState(false);
  const [editingProfile, setEditingProfile] = useState(false);
  const [profileForm, setProfileForm] = useState({ full_name: '', email: '', phone: '', is_active: true });
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileError, setProfileError] = useState('');
  const [profileSavedToast, setProfileSavedToast] = useState(false);
  const [addressToDelete, setAddressToDelete] = useState(null);
  const [deletingAddress, setDeletingAddress] = useState(false);
  const [addressNotice, setAddressNotice] = useState(null);

  const handleConfirmDeleteAddress = async () => {
    if (!addressToDelete || !customer) return;
    setDeletingAddress(true);
    setAddressNotice(null);
    try {
      const resp = await customerApi.deleteCustomerAddress(customer.id, addressToDelete.id);
      setCustomer((prev) => {
        if (!prev) return prev;
        const remaining = (prev.saved_addresses || [])
          .filter((a) => a.id !== addressToDelete.id)
          .map((a) => (
            resp?.new_default_address_id
              ? { ...a, is_default: a.id === resp.new_default_address_id }
              : a
          ));
        return { ...prev, saved_addresses: remaining };
      });
      setAddressNotice({
        type: 'success',
        text: resp?.message || 'Saved shipping address deleted successfully. Existing order records and invoices remain unchanged.',
      });
      setAddressToDelete(null);
      onCustomerUpdated?.();
    } catch (err) {
      setAddressNotice({
        type: 'error',
        text: getApiErrorMessage(err, 'Could not delete this shipping address.'),
      });
      setAddressToDelete(null);
    } finally {
      setDeletingAddress(false);
    }
  };

  useEffect(() => {
    if (!isOpen || !customerId) {
      setCustomer(null);
      return;
    }

    let isMounted = true;
    setLoading(true);
    setError('');

    customerApi
      .getCustomer(customerId)
      .then((data) => {
        if (!isMounted) return;
        setCustomer(data);
        setNotes(data.admin_notes || '');
        setProfileForm({
          full_name: data.full_name || '',
          email: data.email || '',
          phone: data.phone || '',
          is_active: Boolean(data.is_active),
        });
        setEditingProfile(false);
        setProfileError('');
      })
      .catch((err) => {
        if (!isMounted) return;
        setError(getApiErrorMessage(err, 'Failed to load customer profile details.'));
      })
      .finally(() => {
        if (isMounted) setLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [isOpen, customerId]);

  if (!isOpen) return null;

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    if (!customer) return;
    setSavingProfile(true);
    setProfileError('');
    try {
      const updated = await customerApi.updateCustomer(customer.id, {
        full_name: profileForm.full_name,
        email: profileForm.email,
        phone: profileForm.phone,
        is_active: profileForm.is_active,
      });
      setCustomer(updated);
      setEditingProfile(false);
      setProfileSavedToast(true);
      setTimeout(() => setProfileSavedToast(false), 3000);
      onCustomerUpdated?.();
    } catch (err) {
      setProfileError(getApiErrorMessage(err, 'Failed to update customer profile.'));
    } finally {
      setSavingProfile(false);
    }
  };

  const handleSaveNotes = async () => {
    if (!customer) return;
    setSavingNotes(true);
    try {
      const updated = await customerApi.updateCustomer(customer.id, { admin_notes: notes.trim() });
      setCustomer((prev) => ({ ...prev, admin_notes: updated.admin_notes }));
      setNotesSavedToast(true);
      setTimeout(() => setNotesSavedToast(false), 3000);
      onCustomerUpdated?.();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to save admin notes.');
    } finally {
      setSavingNotes(false);
    }
  };

  const handleDirectUnban = async () => {
    if (!customer) return;
    if (!window.confirm(`Are you sure you want to lift the ban for "${customer.full_name || customer.email}"?`)) {
      return;
    }
    setUnbanning(true);
    try {
      const response = await customerApi.unbanCustomer(customer.id);
      setCustomer(response.customer);
      onCustomerUpdated?.();
    } catch (err) {
      alert(err.response?.data?.error || 'Failed to unban customer.');
    } finally {
      setUnbanning(false);
    }
  };

  const getStatusBadge = () => {
    if (!customer) return null;
    if (customer.is_deleted) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-sand px-3 py-1 text-xs font-semibold text-muted border border-line">
          Deleted Account
        </span>
      );
    }
    if (customer.is_banned) {
      const isPerm = customer.account_status === 'BANNED_PERMANENT';
      return (
        <span className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-semibold ${
          isPerm ? 'bg-danger/15 text-danger border border-danger/30' : 'bg-amber-100 text-amber-800 border border-amber-300'
        }`}>
          <ShieldAlert size={13} />
          {isPerm ? 'Permanent Ban' : 'Temporary Ban'}
        </span>
      );
    }
    if (!customer.is_active) {
      return (
        <span className="inline-flex items-center gap-1 rounded-full bg-sand px-3 py-1 text-xs font-semibold text-muted">
          Inactive
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-200 px-3 py-1 text-xs font-semibold">
        <ShieldCheck size={13} /> Active
      </span>
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-3 md:p-6 backdrop-blur-xs">
      <div className="flex h-full max-h-[92vh] w-full max-w-4xl flex-col rounded-2xl border border-line bg-paper shadow-2xl animate-in fade-in duration-150 overflow-hidden">
        {/* Modal Header */}
        <div className="flex items-center justify-between border-b border-line px-6 py-4 bg-white/70">
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-terracotta/15 font-serif text-lg font-bold text-terracotta">
              {(customer?.full_name || customer?.email || 'C').charAt(0).toUpperCase()}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="font-serif text-xl font-semibold text-ink">
                  {customer?.full_name || 'Customer Details'}
                </h2>
                {getStatusBadge()}
              </div>
              <p className="text-xs text-muted flex items-center gap-2 mt-0.5">
                <span>Customer ID #{customer?.id}</span>
                {customer?.created_at && (
                  <span>• Joined {new Date(customer.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}</span>
                )}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-muted hover:bg-sand hover:text-ink transition-colors"
            aria-label="Close"
          >
            <X size={20} />
          </button>
        </div>

        {/* Content Body */}
        {loading ? (
          <div className="flex flex-1 items-center justify-center p-12">
            <div className="text-center">
              <div className="inline-block h-8 w-8 animate-spin rounded-full border-3 border-terracotta border-t-transparent" />
              <p className="mt-3 text-sm text-muted">Loading customer records...</p>
            </div>
          </div>
        ) : error ? (
          <div className="flex flex-1 items-center justify-center p-8">
            <div className="max-w-md rounded-xl border border-danger/20 bg-danger/5 p-6 text-center text-danger">
              <AlertCircle size={32} className="mx-auto mb-2" />
              <p className="font-semibold">{error}</p>
              <button onClick={onClose} className="btn btn-outline btn-sm mt-4">
                Close
              </button>
            </div>
          </div>
        ) : customer ? (
          <div className="flex flex-1 flex-col overflow-hidden">
            {/* Quick Metrics Bar */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 border-b border-line bg-sand/30 p-4">
              <div className="rounded-lg border border-line/60 bg-white p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-muted flex items-center gap-1.5">
                  <ShoppingBag size={13} className="text-terracotta" /> Total Orders
                </p>
                <p className="mt-1 text-lg font-bold text-ink">{customer.total_orders || 0}</p>
                <p className="text-[11px] text-muted">
                  {customer.delivered_orders_count || 0} delivered • {customer.cancelled_orders_count || 0} cancelled
                </p>
              </div>

              <div className="rounded-lg border border-line/60 bg-white p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-muted flex items-center gap-1.5">
                  <CreditCard size={13} className="text-terracotta" /> Total Spending
                </p>
                <p className="mt-1 text-lg font-bold text-ink">
                  ₹{(customer.total_spent || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                </p>
                <p className="text-[11px] text-muted">Excludes cancelled orders</p>
              </div>

              <div className="rounded-lg border border-line/60 bg-white p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-muted flex items-center gap-1.5">
                  <Mail size={13} className="text-terracotta" /> Contact Email
                </p>
                <p className="mt-1 truncate text-xs font-semibold text-ink" title={customer.email}>
                  {customer.email || 'N/A'}
                </p>
                <p className="text-[11px] text-muted truncate">{customer.phone || 'No phone registered'}</p>
              </div>

              <div className="rounded-lg border border-line/60 bg-white p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-muted flex items-center gap-1.5">
                  <Clock size={13} className="text-terracotta" /> Last Order
                </p>
                <p className="mt-1 text-xs font-semibold text-ink">
                  {customer.last_order_date
                    ? new Date(customer.last_order_date).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
                    : 'No orders yet'}
                </p>
                <p className="text-[11px] text-muted">
                  {customer.last_order_date ? new Date(customer.last_order_date).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—'}
                </p>
              </div>
            </div>

            {/* Navigation Tabs */}
            <div className="flex border-b border-line px-6 bg-white gap-6">
              {[
                { id: 'overview', label: 'Overview & Notes', icon: FileText },
                { id: 'orders', label: `Orders (${customer.recent_orders?.length || 0})`, icon: ShoppingBag },
                { id: 'addresses', label: `Shipping Addresses (${customer.saved_addresses?.length ?? customer.shipping_addresses?.length ?? 0})`, icon: MapPin },
                { id: 'bans', label: `Ban History (${customer.ban_history?.length || 0})`, icon: Shield },
              ].map((tab) => {
                const Icon = tab.icon;
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    onClick={() => setActiveTab(tab.id)}
                    className={`flex items-center gap-2 border-b-2 py-3 text-xs font-semibold transition-colors ${
                      isActive
                        ? 'border-terracotta text-terracotta'
                        : 'border-transparent text-muted hover:border-line hover:text-ink'
                    }`}
                  >
                    <Icon size={15} />
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {/* Tab Contents */}
            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {/* TAB 1: OVERVIEW & NOTES */}
              {activeTab === 'overview' && (
                <div className="space-y-6">
                  {/* Active Ban Warning Notice */}
                  {customer.is_banned && customer.active_ban && (
                    <div className="rounded-xl border border-red-200 bg-red-50/80 p-4 text-xs text-red-900">
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex items-start gap-2.5">
                          <ShieldAlert size={18} className="mt-0.5 text-danger shrink-0" />
                          <div>
                            <p className="font-semibold text-danger">
                              Account Suspended ({customer.active_ban.ban_type === 'PERMANENT' ? 'Permanent Ban' : 'Temporary Ban'})
                            </p>
                            <p className="mt-1 text-red-800">
                              <span className="font-medium">Reason:</span> {customer.active_ban.reason}
                            </p>
                            <p className="mt-1 text-[11px] text-red-700">
                              Banned by {customer.active_ban.banned_by} on{' '}
                              {new Date(customer.active_ban.banned_at).toLocaleString('en-GB')}
                              {customer.active_ban.expires_at && (
                                <> • Expires on {new Date(customer.active_ban.expires_at).toLocaleString('en-GB')}</>
                              )}
                            </p>
                          </div>
                        </div>
                        <button
                          onClick={handleDirectUnban}
                          disabled={unbanning}
                          className="btn btn-sm bg-white border border-red-300 text-danger hover:bg-red-100"
                        >
                          {unbanning ? 'Lifting Ban...' : 'Unban Account'}
                        </button>
                      </div>
                    </div>
                  )}

                  {/* Soft Deleted Notice */}
                  {customer.is_deleted && (
                    <div className="rounded-xl border border-sand bg-sand/50 p-4 text-xs text-muted flex items-center justify-between">
                      <div className="flex items-center gap-2.5">
                        <Trash2 size={16} />
                        <div>
                          <p className="font-semibold text-ink">Customer Account Soft-Deleted</p>
                          <p className="mt-0.5">
                            Deleted on {customer.deleted_at ? new Date(customer.deleted_at).toLocaleString('en-GB') : 'N/A'}. Historical orders and invoices remain preserved.
                          </p>
                        </div>
                      </div>
                      <button
                        onClick={() => onRestoreCustomer?.(customer)}
                        className="btn btn-sm btn-ink flex items-center gap-1.5"
                      >
                        <RotateCcw size={14} /> Restore Customer
                      </button>
                    </div>
                  )}

                  {/* Internal Admin Notes */}
                  <div className="rounded-xl border border-line bg-white p-5">
                    <div className="flex items-center justify-between pb-3 border-b border-line/60">
                      <div>
                        <h3 className="font-serif text-base font-semibold text-ink flex items-center gap-2">
                          <FileText size={16} className="text-terracotta" /> Internal Admin Notes
                        </h3>
                        <p className="text-xs text-muted">Private internal notes visible only to store administrators</p>
                      </div>
                      {notesSavedToast && (
                        <span className="flex items-center gap-1 text-xs font-semibold text-emerald-600 animate-in fade-in">
                          <CheckCircle2 size={14} /> Notes saved
                        </span>
                      )}
                    </div>
                    <div className="mt-4">
                      <textarea
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                        placeholder="Add notes about special customer preferences, order requests, phone conversations, or support history..."
                        rows={4}
                        className="field"
                      />
                      <div className="mt-3 flex justify-end">
                        <button
                          onClick={handleSaveNotes}
                          disabled={savingNotes}
                          className="btn btn-sm btn-ink flex items-center gap-1.5"
                        >
                          <Save size={14} />
                          {savingNotes ? 'Saving...' : 'Save Notes'}
                        </button>
                      </div>
                    </div>
                  </div>

                  {/* Customer Contact & Meta Details */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div className="rounded-xl border border-line bg-white p-4 space-y-3">
                      <div className="flex items-center justify-between">
                        <h4 className="text-xs font-semibold uppercase tracking-wider text-muted">Personal Information</h4>
                        <div className="flex items-center gap-2">
                          {profileSavedToast && (
                            <span className="flex items-center gap-1 text-[11px] font-semibold text-emerald-600">
                              <CheckCircle2 size={12} /> Saved
                            </span>
                          )}
                          {!customer.is_deleted && !editingProfile && (
                            <button
                              type="button"
                              onClick={() => {
                                setProfileForm({
                                  full_name: customer.full_name || '',
                                  email: customer.email || '',
                                  phone: customer.phone || '',
                                  is_active: Boolean(customer.is_active),
                                });
                                setProfileError('');
                                setEditingProfile(true);
                              }}
                              className="inline-flex items-center gap-1 text-xs font-semibold text-terracotta hover:underline"
                            >
                              <Pencil size={12} /> Edit
                            </button>
                          )}
                        </div>
                      </div>
                      {editingProfile ? (
                        <form onSubmit={handleSaveProfile} className="space-y-2.5 text-xs">
                          {profileError && (
                            <p className="rounded-lg border border-danger/20 bg-danger/10 p-2 text-danger">{profileError}</p>
                          )}
                          <div>
                            <label className="block text-[11px] font-medium text-muted mb-1">Full Name</label>
                            <input
                              type="text"
                              className="field"
                              value={profileForm.full_name}
                              onChange={(e) => setProfileForm((prev) => ({ ...prev, full_name: e.target.value }))}
                              required
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] font-medium text-muted mb-1">Email Address</label>
                            <input
                              type="email"
                              className="field"
                              value={profileForm.email}
                              onChange={(e) => setProfileForm((prev) => ({ ...prev, email: e.target.value }))}
                            />
                          </div>
                          <div>
                            <label className="block text-[11px] font-medium text-muted mb-1">Phone Number</label>
                            <input
                              type="text"
                              className="field"
                              value={profileForm.phone}
                              onChange={(e) => setProfileForm((prev) => ({ ...prev, phone: e.target.value }))}
                            />
                          </div>
                          <label className="flex items-center gap-2 pt-1 text-xs text-ink">
                            <input
                              type="checkbox"
                              checked={profileForm.is_active}
                              onChange={(e) => setProfileForm((prev) => ({ ...prev, is_active: e.target.checked }))}
                            />
                            Account active
                          </label>
                          <div className="flex justify-end gap-2 pt-1">
                            <button
                              type="button"
                              onClick={() => {
                                setEditingProfile(false);
                                setProfileError('');
                              }}
                              disabled={savingProfile}
                              className="btn btn-outline btn-sm"
                            >
                              Cancel
                            </button>
                            <button type="submit" disabled={savingProfile} className="btn btn-ink btn-sm">
                              {savingProfile ? 'Saving...' : 'Save Changes'}
                            </button>
                          </div>
                        </form>
                      ) : (
                        <div className="space-y-2 text-xs">
                          <div className="flex justify-between py-1 border-b border-line/40">
                            <span className="text-muted">Full Name</span>
                            <span className="font-semibold text-ink">{customer.full_name || 'N/A'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40">
                            <span className="text-muted">Email Address</span>
                            <span className="font-semibold text-ink">{customer.email || 'N/A'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40">
                            <span className="text-muted">Phone Number</span>
                            <span className="font-semibold text-ink">{customer.phone || 'N/A'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40">
                            <span className="text-muted">WhatsApp Number</span>
                            <span className="font-semibold text-ink">
                              {customer.whatsapp_number
                                ? `${customer.whatsapp_country_code || '+91'} ${customer.whatsapp_number}`
                                : 'Not provided'}
                            </span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40">
                            <span className="text-muted">Date of Birth</span>
                            <span className="font-semibold text-ink">
                              {customer.date_of_birth
                                ? new Date(customer.date_of_birth).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
                                : 'Not provided'}
                            </span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40">
                            <span className="text-muted">Age</span>
                            <span className="font-semibold text-ink flex items-center gap-1.5">
                              {customer.age !== null && customer.age !== undefined ? `${customer.age} years` : 'Unknown'}
                              {customer.is_under_18 && (
                                <span className="rounded-full bg-amber-100 border border-amber-300 px-2 py-0.5 text-[10px] font-bold text-amber-900">
                                  Under 18
                                </span>
                              )}
                            </span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40">
                            <span className="text-muted">Gender</span>
                            <span className="font-semibold text-ink">{customer.gender_display || customer.gender || 'Not specified'}</span>
                          </div>
                        </div>
                      )}
                    </div>

                    <div className="rounded-xl border border-line bg-white p-4 space-y-3">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-muted">Account Timestamps</h4>
                      <div className="space-y-2 text-xs">
                        <div className="flex justify-between py-1 border-b border-line/40">
                          <span className="text-muted">Registered On</span>
                          <span className="font-semibold text-ink">
                            {customer.created_at ? new Date(customer.created_at).toLocaleString('en-GB') : 'N/A'}
                          </span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-line/40">
                          <span className="text-muted">Last Updated</span>
                          <span className="font-semibold text-ink">
                            {customer.updated_at ? new Date(customer.updated_at).toLocaleString('en-GB') : 'N/A'}
                          </span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-line/40">
                          <span className="text-muted">Account Status</span>
                          <span className="font-semibold text-ink">{customer.account_status}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-line/40">
                          <span className="text-muted">Age Category</span>
                          <span className="font-semibold text-ink">{customer.is_under_18 ? 'Minor (Under 18)' : 'Adult (18+)'}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-line/40">
                          <span className="text-muted">Guardian Status</span>
                          <span className="font-semibold text-ink">{customer.guardian_status || 'NOT_APPLICABLE'}</span>
                        </div>
                        <div className="flex justify-between py-1 border-b border-line/40">
                          <span className="text-muted">Password</span>
                          <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                            <ShieldCheck size={12} /> Protected – Securely Hashed
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>

                  {/* Communication Preferences & Consents (Strictly separate, never inferred!) */}
                  <div className="rounded-xl border border-line bg-white p-5 space-y-3">
                    <div>
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-muted">
                        Communication Preferences &amp; Consents
                      </h4>
                      <p className="text-[11px] text-muted mt-0.5">
                        Transactional consent is kept strictly separate from promotional/marketing consent.
                      </p>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      {(Array.isArray(customer.communication_consents) && customer.communication_consents.length > 0
                        ? customer.communication_consents
                        : [
                          { purpose: 'TRANSACTIONAL_EMAIL', label: 'Transactional Email Updates', enabled: Boolean(customer.consent_email_transactional) },
                          { purpose: 'TRANSACTIONAL_WHATSAPP', label: 'Shopping WhatsApp Updates', enabled: Boolean(customer.consent_whatsapp_transactional) },
                          { purpose: 'MARKETING_EMAIL', label: 'Marketing Email Consent', enabled: Boolean(customer.consent_marketing) },
                        ]
                      ).map((c) => (
                        <div
                          key={c.purpose}
                          className={`rounded-lg border p-3 flex items-start justify-between gap-2 ${
                            c.enabled ? 'border-emerald-200 bg-emerald-50/50' : 'border-line bg-sand/20'
                          }`}
                        >
                          <div className="min-w-0">
                            <p className="font-semibold text-ink">{c.label}</p>
                            {c.recorded_at && (
                              <p className="text-[10px] text-muted mt-0.5">
                                Recorded: {new Date(c.recorded_at).toLocaleString('en-GB')}
                              </p>
                            )}
                            {c.withdrawn_at && (
                              <p className="text-[10px] text-danger mt-0.5">
                                Withdrawn: {new Date(c.withdrawn_at).toLocaleString('en-GB')}
                              </p>
                            )}
                          </div>
                          <span
                            className={`shrink-0 rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                              c.enabled
                                ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                                : 'bg-sand text-muted border border-line'
                            }`}
                          >
                            {c.enabled ? 'Enabled' : 'Disabled'}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Parent / Legal Guardian Information (Under-18 or whenever guardian record exists) */}
                  {(customer.is_under_18 || customer.guardian) && (
                    <div className={`rounded-xl border p-5 space-y-3 ${
                      customer.is_under_18 && !customer.guardian
                        ? 'border-amber-300 bg-amber-50/80'
                        : 'border-line bg-white'
                    }`}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h4 className="text-xs font-semibold uppercase tracking-wider text-muted flex items-center gap-1.5">
                            <Shield size={14} className="text-terracotta" /> Parent / Legal Guardian Information
                          </h4>
                          <p className="text-[11px] text-muted mt-0.5">
                            Recorded guardian contact, consent metadata, and notification preferences.
                          </p>
                        </div>
                        <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold border ${
                          customer.guardian_status === 'PROVIDED'
                            ? 'bg-emerald-100 text-emerald-800 border-emerald-200'
                            : customer.guardian_status === 'WITHDRAWN'
                            ? 'bg-rose-100 text-rose-800 border-rose-200'
                            : 'bg-amber-100 text-amber-900 border-amber-300'
                        }`}>
                          {customer.guardian_status || 'MISSING'}
                        </span>
                      </div>

                      {!customer.guardian ? (
                        <div className="rounded-lg border border-amber-300 bg-white/80 p-3 text-xs text-amber-900 flex items-start gap-2">
                          <AlertCircle size={16} className="shrink-0 mt-0.5 text-amber-700" />
                          <p>
                            <strong>Review Required:</strong> This customer is under 18 years old, but parent/guardian details are missing from the database.
                          </p>
                        </div>
                      ) : (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 text-xs pt-1">
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Guardian Name</span>
                            <span className="font-semibold text-ink text-right">{customer.guardian.guardian_name || 'N/A'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Relationship</span>
                            <span className="font-semibold text-ink text-right">{customer.guardian.relationship_display || customer.guardian.relationship || 'N/A'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Guardian Email</span>
                            <span className="font-semibold text-ink text-right break-all">{customer.guardian.guardian_email || 'N/A'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Guardian Phone / WhatsApp</span>
                            <span className="font-semibold text-ink text-right font-mono">{customer.guardian.guardian_phone || 'N/A'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Consent Version</span>
                            <span className="font-semibold text-ink text-right">{customer.guardian.consent_version || 'N/A'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Consent IP Address</span>
                            <span className="font-semibold text-ink text-right font-mono">{customer.guardian.consent_ip_address || '—'}</span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Consent Created Date</span>
                            <span className="font-semibold text-ink text-right">
                              {customer.guardian.created_at ? new Date(customer.guardian.created_at).toLocaleString('en-GB') : '—'}
                            </span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Last Updated</span>
                            <span className="font-semibold text-ink text-right">
                              {customer.guardian.updated_at ? new Date(customer.guardian.updated_at).toLocaleString('en-GB') : '—'}
                            </span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Consent Withdrawal Date</span>
                            <span className="font-semibold text-ink text-right">
                              {customer.guardian.withdrawn_at ? new Date(customer.guardian.withdrawn_at).toLocaleString('en-GB') : '—'}
                            </span>
                          </div>
                          <div className="flex justify-between py-1 border-b border-line/40 gap-2">
                            <span className="text-muted">Withdrawal Reason</span>
                            <span className="font-semibold text-ink text-right">{customer.guardian.withdrawal_reason || '—'}</span>
                          </div>
                          <div className="sm:col-span-2 py-1 border-b border-line/40">
                            <span className="text-muted block mb-0.5">Consent User Agent</span>
                            <span className="text-[11px] font-mono text-ink/80 break-all">{customer.guardian.consent_user_agent || '—'}</span>
                          </div>
                          <div className="sm:col-span-2 flex flex-wrap gap-2 pt-2">
                            {[
                              ['Order Placed Alerts', customer.guardian.notify_order_placed],
                              ['Order Status Alerts', customer.guardian.notify_order_status],
                              ['Payment Alerts', customer.guardian.notify_payment],
                            ].map(([label, enabled]) => (
                              <span
                                key={label}
                                className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold border ${
                                  enabled
                                    ? 'bg-emerald-100 text-emerald-800 border-emerald-200'
                                    : 'bg-sand text-muted border-line'
                                }`}
                              >
                                {label}: {enabled ? 'On' : 'Off'}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* TAB 2: ORDER HISTORY */}
              {activeTab === 'orders' && (
                <div className="space-y-4">
                  {customer.recent_orders && customer.recent_orders.length > 0 ? (
                    <div className="overflow-x-auto rounded-xl border border-line bg-white">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-line bg-sand/30 font-semibold text-muted">
                          <tr>
                            <th className="px-4 py-3">Order ID</th>
                            <th className="px-4 py-3">Date</th>
                            <th className="px-4 py-3">Items</th>
                            <th className="px-4 py-3">Total Amount</th>
                            <th className="px-4 py-3">Status</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-line/60">
                          {customer.recent_orders.map((o) => (
                            <tr key={o.id} className="hover:bg-sand/20">
                              <td className="px-4 py-3 font-mono font-medium text-ink">#{o.id}</td>
                              <td className="px-4 py-3 text-muted">
                                {new Date(o.created_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}
                              </td>
                              <td className="px-4 py-3 text-ink">{o.items_count} items</td>
                              <td className="px-4 py-3 font-semibold text-ink">
                                ₹{o.total_amount.toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                              </td>
                              <td className="px-4 py-3">
                                <span className={`inline-block rounded-full px-2.5 py-0.5 text-[10px] font-bold ${
                                  o.status === 'DELIVERED'
                                    ? 'bg-emerald-100 text-emerald-800'
                                    : o.status === 'CANCELLED'
                                    ? 'bg-rose-100 text-rose-800'
                                    : 'bg-amber-100 text-amber-800'
                                }`}>
                                  {o.status_display || o.status}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="rounded-xl border border-line bg-white p-8 text-center text-muted">
                      <ShoppingBag size={28} className="mx-auto mb-2 text-faint" />
                      <p className="text-xs">No orders placed by this customer yet.</p>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 3: SHIPPING ADDRESSES */}
              {activeTab === 'addresses' && (
                <div className="space-y-6">
                  {addressNotice && (
                    <div
                      role="status"
                      className={`rounded-xl border p-3 text-xs flex items-start gap-2 ${
                        addressNotice.type === 'success'
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                          : 'border-red-200 bg-red-50 text-red-900'
                      }`}
                    >
                      {addressNotice.type === 'success' ? (
                        <CheckCircle2 size={15} className="shrink-0 mt-0.5 text-emerald-600" />
                      ) : (
                        <AlertCircle size={15} className="shrink-0 mt-0.5 text-red-600" />
                      )}
                      <span>{addressNotice.text}</span>
                    </div>
                  )}

                  {/* SAVED ADDRESS BOOK (Deletable when not linked to ongoing orders) */}
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">
                        Saved Shipping Addresses ({customer.saved_addresses?.length || 0})
                      </h3>
                      <span className="text-[11px] text-muted">
                        Deleting a saved address never modifies historical orders or invoices.
                      </span>
                    </div>

                    {Array.isArray(customer.saved_addresses) && customer.saved_addresses.length > 0 ? (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {customer.saved_addresses.map((addr) => {
                          const hasOngoing = Number(addr.ongoing_orders_count || 0) > 0;
                          const completedCount = Number(addr.completed_orders_count || 0);
                          return (
                            <div key={`saved-${addr.id}`} className="rounded-xl border border-line bg-white p-4 space-y-2.5">
                              <div className="flex items-start justify-between gap-2">
                                <div className="min-w-0 space-y-1">
                                  <span className="text-xs font-semibold text-ink flex items-center gap-1.5 flex-wrap">
                                    <MapPin size={14} className="text-terracotta shrink-0" />
                                    <span>{addr.full_name || 'Recipient'}</span>
                                    <span className="rounded bg-sand px-1.5 py-0.5 text-[10px] font-medium uppercase text-ink/80">
                                      {addr.address_type || 'HOME'}
                                    </span>
                                    {addr.is_default && (
                                      <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800">
                                        Default
                                      </span>
                                    )}
                                  </span>
                                </div>

                                <button
                                  type="button"
                                  onClick={() => {
                                    if (hasOngoing) {
                                      setAddressNotice({
                                        type: 'error',
                                        text: `Cannot delete this address because it is used by ${addr.ongoing_orders_count} ongoing order(s)${addr.ongoing_order_numbers?.length ? `: ${addr.ongoing_order_numbers.join(', ')}` : ''}. Wait until those orders are completed or cancelled.`,
                                      });
                                      return;
                                    }
                                    setAddressNotice(null);
                                    setAddressToDelete(addr);
                                  }}
                                  className={`inline-flex shrink-0 items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-semibold transition-colors ${
                                    hasOngoing
                                      ? 'border-amber-200 bg-amber-50 text-amber-800 cursor-not-allowed opacity-80'
                                      : 'border-red-200 bg-white text-red-700 hover:bg-red-50'
                                  }`}
                                  title={hasOngoing ? 'Used by active/ongoing order(s)' : 'Delete saved shipping address'}
                                >
                                  <Trash2 size={12} />
                                  <span>Delete</span>
                                </button>
                              </div>

                              <p className="text-xs text-ink/80 leading-relaxed">{addr.formatted_address || addr.street_area}</p>
                              <p className="text-xs font-medium text-muted">
                                {addr.city}{addr.state ? `, ${addr.state}` : ''}{addr.pincode ? ` - ${addr.pincode}` : ''}
                              </p>
                              {addr.phone && (
                                <p className="text-[11px] text-muted flex items-center gap-1">
                                  <Phone size={11} /> {addr.phone}
                                  {addr.alternate_phone ? ` / ${addr.alternate_phone}` : ''}
                                </p>
                              )}

                              {(hasOngoing || completedCount > 0) && (
                                <div className="pt-1 flex flex-wrap gap-1.5 text-[10px]">
                                  {hasOngoing && (
                                    <span className="inline-flex items-center gap-1 rounded bg-amber-100 px-2 py-0.5 font-semibold text-amber-900">
                                      <AlertCircle size={10} />
                                      In use by {addr.ongoing_orders_count} ongoing order{addr.ongoing_orders_count === 1 ? '' : 's'}
                                    </span>
                                  )}
                                  {completedCount > 0 && (
                                    <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                                      <CheckCircle2 size={10} />
                                      {completedCount} completed order{completedCount === 1 ? '' : 's'} (snapshot preserved)
                                    </span>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <div className="rounded-xl border border-line bg-white p-6 text-center text-muted">
                        <MapPin size={24} className="mx-auto mb-1.5 text-faint" />
                        <p className="text-xs">No saved shipping addresses in this customer&rsquo;s address book.</p>
                      </div>
                    )}
                  </div>

                  {/* IMMUTABLE HISTORICAL ORDER ADDRESS SNAPSHOTS */}
                  <div className="space-y-3 pt-2 border-t border-line">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">
                      Historical Order Shipping Snapshots ({customer.shipping_addresses?.length || 0}) — Read-Only
                    </h3>
                    {customer.shipping_addresses && customer.shipping_addresses.length > 0 ? (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {customer.shipping_addresses.map((addr, idx) => (
                          <div key={idx} className="rounded-xl border border-line bg-paper/60 p-4 space-y-2">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-xs font-semibold text-ink flex items-center gap-1.5">
                                <MapPin size={14} className="text-muted" /> {addr.recipient_name || 'Recipient'}
                              </span>
                              <span className="text-[10px] text-muted">
                                {addr.order_id ? `Order #${addr.order_id} • ` : ''}
                                Last used: {new Date(addr.last_used_at).toLocaleDateString('en-GB')}
                              </span>
                            </div>
                            <p className="text-xs text-ink/80 leading-relaxed">{addr.address}</p>
                            {addr.billing_address && (
                              <p className="text-[11px] text-muted">
                                <span className="font-semibold">Billing:</span> {addr.billing_address}
                              </p>
                            )}
                            <p className="text-xs font-medium text-muted">
                              {addr.city}{addr.pincode ? ` - ${addr.pincode}` : ''}
                            </p>
                            {addr.phone && (
                              <p className="text-[11px] text-muted flex items-center gap-1">
                                <Phone size={11} /> {addr.phone}
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="rounded-xl border border-line bg-white p-6 text-center text-muted">
                        <MapPin size={24} className="mx-auto mb-1.5 text-faint" />
                        <p className="text-xs">No shipping addresses recorded from past orders.</p>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* TAB 4: BAN HISTORY */}
              {activeTab === 'bans' && (
                <div className="space-y-4">
                  {customer.ban_history && customer.ban_history.length > 0 ? (
                    <div className="divide-y divide-line rounded-xl border border-line bg-white">
                      {customer.ban_history.map((ban) => {
                        const isExpired = ban.expires_at && new Date(ban.expires_at) <= new Date();
                        const isManuallyUnbanned = Boolean(ban.unbanned_at);
                        const isActive = !isManuallyUnbanned && !isExpired;

                        return (
                          <div key={ban.id} className="p-4 space-y-2">
                            <div className="flex items-center justify-between">
                              <div className="flex items-center gap-2">
                                <span className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                                  ban.ban_type === 'PERMANENT'
                                    ? 'bg-rose-100 text-rose-800'
                                    : 'bg-amber-100 text-amber-800'
                                }`}>
                                  {ban.ban_type_display || ban.ban_type}
                                </span>
                                <span className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded ${
                                  isActive
                                    ? 'bg-danger text-white'
                                    : isManuallyUnbanned
                                    ? 'bg-emerald-100 text-emerald-800'
                                    : 'bg-sand text-muted'
                                }`}>
                                  {isActive ? 'Active Ban' : isManuallyUnbanned ? 'Unbanned' : 'Expired'}
                                </span>
                              </div>
                              <span className="text-[11px] text-muted">
                                Banned on {new Date(ban.banned_at).toLocaleString('en-GB')}
                              </span>
                            </div>

                            <p className="text-xs text-ink">
                              <span className="font-semibold text-muted">Reason:</span> {ban.reason}
                            </p>

                            <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted">
                              <span>By admin: <span className="font-medium text-ink">{ban.banned_by}</span></span>
                              {ban.expires_at && (
                                <span>• Expires: {new Date(ban.expires_at).toLocaleString('en-GB')}</span>
                              )}
                              {ban.unbanned_at && (
                                <span>
                                  • Lifted on {new Date(ban.unbanned_at).toLocaleString('en-GB')} by {ban.unbanned_by}
                                </span>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="rounded-xl border border-line bg-white p-8 text-center text-muted">
                      <ShieldCheck size={28} className="mx-auto mb-2 text-emerald-600" />
                      <p className="text-xs">No ban history recorded for this customer account.</p>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Modal Actions Footer */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-white px-6 py-4">
              <div className="flex items-center gap-2">
                {customer.is_deleted ? (
                  <button
                    onClick={() => onRestoreCustomer?.(customer)}
                    className="btn btn-sm btn-outline flex items-center gap-1.5 text-emerald-700 hover:border-emerald-500"
                  >
                    <RotateCcw size={14} /> Restore Account
                  </button>
                ) : (
                  <button
                    onClick={() => onDeleteCustomer?.(customer)}
                    className="btn btn-sm btn-outline flex items-center gap-1.5 text-danger hover:border-danger"
                  >
                    <Trash2 size={14} /> Delete Account
                  </button>
                )}

                {customer.is_banned ? (
                  <button
                    onClick={handleDirectUnban}
                    disabled={unbanning}
                    className="btn btn-sm btn-outline flex items-center gap-1.5 text-emerald-700 hover:border-emerald-500"
                  >
                    <ShieldCheck size={14} /> {unbanning ? 'Unbanning...' : 'Unban Customer'}
                  </button>
                ) : (
                  !customer.is_deleted && (
                    <button
                      onClick={() => onOpenBanModal?.(customer)}
                      className="btn btn-sm btn-outline flex items-center gap-1.5 text-amber-700 hover:border-amber-500"
                    >
                      <ShieldAlert size={14} /> Ban Customer
                    </button>
                  )
                )}
              </div>

              <button onClick={onClose} className="btn btn-ink btn-sm">
                Close
              </button>
            </div>
          </div>
        ) : null}
      </div>

      {/* Confirmation Dialog for Deleting Saved Shipping Address */}
      {addressToDelete && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs" role="alertdialog" aria-modal="true" aria-labelledby="delete-address-title">
          <div className="w-full max-w-md rounded-2xl border border-line bg-linen p-6 shadow-2xl space-y-4">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-red-100 text-red-700">
                <Trash2 size={16} />
              </div>
              <div className="space-y-1.5">
                <h3 id="delete-address-title" className="font-serif text-lg text-ink">
                  Delete Saved Shipping Address
                </h3>
                <p className="text-xs leading-relaxed text-muted">
                  Are you sure you want to delete this saved shipping address? This action will remove it from the customer&rsquo;s saved address list. Existing order records and invoices will remain unchanged.
                </p>
                <div className="mt-2 rounded-lg border border-line bg-white p-2.5 text-[11px] text-ink/85">
                  <p className="font-semibold text-ink">{addressToDelete.full_name}</p>
                  <p>{addressToDelete.formatted_address || addressToDelete.street_area}</p>
                  <p className="text-muted">
                    {addressToDelete.city}{addressToDelete.pincode ? ` - ${addressToDelete.pincode}` : ''}
                  </p>
                </div>
              </div>
            </div>
            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setAddressToDelete(null)}
                disabled={deletingAddress}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleConfirmDeleteAddress}
                disabled={deletingAddress}
                className="btn btn-sm bg-red-600 text-white hover:bg-red-700 disabled:opacity-50"
              >
                {deletingAddress ? 'Deleting…' : 'Delete Address'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
