import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Ban,
  Bell,
  BellOff,
  Check,
  CheckCheck,
  CheckCircle2,
  CreditCard,
  Mail,
  Package,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  ShoppingBag,
  Trash2,
  Truck,
  UserPlus,
  X,
  XCircle,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import DeleteConfirmationModal from '../components/DeleteConfirmationModal.jsx';
import notificationApi from '../services/notificationApi';
import { getApiErrorMessage } from '../services/api';

const TYPE_FILTERS = [
  { id: 'ALL', label: 'All Types' },
  { id: 'NEW_ORDER', label: 'New Orders' },
  { id: 'NEW_CUSTOMER', label: 'New Customers' },
  { id: 'PAYMENT_SUCCESS', label: 'Payment Success' },
  { id: 'PAYMENT_FAILED', label: 'Payment Failed' },
  { id: 'LOW_STOCK', label: 'Low Stock' },
  { id: 'OUT_OF_STOCK', label: 'Out of Stock' },
  { id: 'REFUND_REQUEST,PAYMENT_REFUND', label: 'Refunds' },
  { id: 'ORDER_CANCELLED', label: 'Cancellations' },
  { id: 'FAILED_DELIVERY', label: 'Failed Delivery' },
];

const TYPE_STYLES = {
  NEW_ORDER: { icon: ShoppingBag, cls: 'bg-terracotta/10 text-terracotta border-terracotta/20' },
  NEW_CUSTOMER: { icon: UserPlus, cls: 'bg-purple-50 text-purple-700 border-purple-200' },
  ORDER_STATUS: { icon: Truck, cls: 'bg-sky-50 text-sky-700 border-sky-200' },
  ORDER_CANCELLED: { icon: XCircle, cls: 'bg-red-50 text-red-700 border-red-200' },
  FAILED_DELIVERY: { icon: AlertTriangle, cls: 'bg-rose-50 text-rose-700 border-rose-200' },
  PAYMENT_SUCCESS: { icon: CheckCircle2, cls: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
  PAYMENT_FAILED: { icon: CreditCard, cls: 'bg-red-50 text-red-700 border-red-200' },
  LOW_STOCK: { icon: AlertTriangle, cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  OUT_OF_STOCK: { icon: Package, cls: 'bg-red-50 text-red-700 border-red-200' },
  REFUND_REQUEST: { icon: RotateCcw, cls: 'bg-amber-50 text-amber-800 border-amber-200' },
  PAYMENT_REFUND: { icon: RotateCcw, cls: 'bg-slate-100 text-slate-700 border-slate-200' },
  CUSTOMER_BAN: { icon: Ban, cls: 'bg-red-50 text-red-700 border-red-200' },
  SYSTEM_ERROR: { icon: AlertCircle, cls: 'bg-red-50 text-red-700 border-red-200' },
  USER_ACTION: { icon: Mail, cls: 'bg-stone-100 text-stone-700 border-stone-200' },
};

function formatDate(value) {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

export default function NotificationCenter() {
  const [notifications, setNotifications] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);

  // Filters
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [readFilter, setReadFilter] = useState('all'); // 'all' | 'false' | 'true'
  const [search, setSearch] = useState('');

  // Feedback & actions
  const [notice, setNotice] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [markingAll, setMarkingAll] = useState(false);

  // Customer email modal
  const [emailModalOpen, setEmailModalOpen] = useState(false);
  const [emailForm, setEmailForm] = useState({ email: '', subject: '', message: '', order_id: '' });
  const [sendingEmail, setSendingEmail] = useState(false);
  const [emailError, setEmailError] = useState('');

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    try {
      const params = { page, page_size: 20 };
      if (typeFilter !== 'ALL') params.type = typeFilter;
      if (readFilter !== 'all') params.is_read = readFilter;
      if (search.trim()) params.search = search.trim();

      const res = await notificationApi.getNotifications(params);
      setNotifications(res.notifications);
      setTotalCount(res.count);
      setUnreadCount(res.unreadCount);
    } catch (err) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(err, 'Failed to load notifications.'),
      });
    } finally {
      setLoading(false);
    }
  }, [page, typeFilter, readFilter, search]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const handleToggleRead = async (notif) => {
    setBusyId(notif.id);
    try {
      await notificationApi.markReadUnread(notif.id, !notif.is_read);
      setNotifications((curr) =>
        curr.map((item) => (item.id === notif.id ? { ...item, is_read: !notif.is_read } : item))
      );
      setUnreadCount((c) => Math.max(0, notif.is_read ? c + 1 : c - 1));
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not update notification status.') });
    } finally {
      setBusyId(null);
    }
  };

  const handleMarkAllRead = async () => {
    setMarkingAll(true);
    try {
      const res = await notificationApi.markAllRead();
      setNotice({
        type: 'success',
        text: `Marked ${res.updated_count ?? 0} notification(s) as read.`,
      });
      loadNotifications();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not mark all notifications as read.') });
    } finally {
      setMarkingAll(false);
    }
  };

  const [deleteTarget, setDeleteTarget] = useState(null);

  useEffect(() => {
    const refreshAfterUndo = () => loadNotifications();
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [loadNotifications]);

  const handleDelete = (notif) => {
    setDeleteTarget(notif);
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setBusyId(deleteTarget.id);
    try {
      await notificationApi.deleteNotification(deleteTarget.id);
      setNotice({ type: 'success', text: 'Notification deleted.' });
      setDeleteTarget(null);
      loadNotifications();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not delete notification.') });
      setDeleteTarget(null);
    } finally {
      setBusyId(null);
    }
  };

  const handleSendCustomerEmail = async (e) => {
    e.preventDefault();
    setEmailError('');
    setSendingEmail(true);
    try {
      const payload = {
        email: emailForm.email.trim(),
        subject: emailForm.subject.trim(),
        message: emailForm.message.trim(),
        channel: 'email',
      };
      if (emailForm.order_id.trim()) {
        payload.order_id = Number(emailForm.order_id.trim());
      }
      const res = await notificationApi.sendCustomerEmail(payload);
      setEmailModalOpen(false);
      setEmailForm({ email: '', subject: '', message: '', order_id: '' });
      setNotice({
        type: 'success',
        text: res.message || `Email confirmed delivered to ${payload.email}.`,
      });
      loadNotifications();
    } catch (err) {
      setEmailError(getApiErrorMessage(err, 'Email provider could not confirm delivery.'));
    } finally {
      setSendingEmail(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(totalCount / 20));

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-bangla text-terracotta">বিজ্ঞপ্তি ও সতর্কতা কেন্দ্র · PeekPage Studio</p>
          <div className="flex items-center gap-3">
            <h1 className="text-4xl md:text-5xl">Notifications</h1>
            {unreadCount > 0 && (
              <span className="rounded-full bg-terracotta px-3 py-1 text-xs font-bold text-white shadow-xs">
                {unreadCount} Unread
              </span>
            )}
          </div>
          <p className="mt-1 text-sm text-muted">
            Real-time alerts for orders, customers, payments, refunds, deliveries, and stock thresholds.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={loadNotifications}
            disabled={loading}
            className="btn btn-outline btn-sm"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
          <button
            type="button"
            onClick={handleMarkAllRead}
            disabled={markingAll || unreadCount === 0}
            className="btn btn-outline btn-sm"
          >
            <CheckCheck size={14} />
            {markingAll ? 'Marking…' : 'Mark all as read'}
          </button>
          <button
            type="button"
            onClick={() => {
              setEmailError('');
              setEmailModalOpen(true);
            }}
            className="btn btn-primary btn-sm"
          >
            <Send size={14} />
            Notify Customer
          </button>
        </div>
      </div>

      {/* Notice */}
      {notice && (
        <div
          className={`flex items-center justify-between rounded-xl border p-4 text-xs font-medium ${
            notice.type === 'error'
              ? 'border-red-200 bg-red-50 text-red-800'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          }`}
          role="status"
        >
          <div className="flex items-center gap-2">
            {notice.type === 'error' ? <AlertCircle size={16} /> : <CheckCircle2 size={16} />}
            <span>{notice.text}</span>
          </div>
          <button type="button" onClick={() => setNotice(null)} className="p-1 hover:opacity-70">
            <X size={15} />
          </button>
        </div>
      )}

      {/* Filters */}
      <section className="card p-4 space-y-3" aria-label="Notification filters">
        <div className="flex flex-wrap gap-1.5">
          {TYPE_FILTERS.map((t) => {
            const active = typeFilter === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => {
                  setTypeFilter(t.id);
                  setPage(1);
                }}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                  active ? 'bg-ink text-linen' : 'bg-paper text-muted hover:bg-sand hover:text-ink'
                }`}
              >
                {t.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-2 border-t border-line/60">
          <div className="relative flex-1 max-w-md">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search notification title, message, or actor…"
              className="field pl-9 py-1.5 text-xs"
            />
          </div>

          <div className="flex items-center gap-2">
            <label className="text-xs font-semibold text-muted" htmlFor="read-filter">Status:</label>
            <select
              id="read-filter"
              value={readFilter}
              onChange={(e) => {
                setReadFilter(e.target.value);
                setPage(1);
              }}
              className="field py-1.5 text-xs w-40"
            >
              <option value="all">All Notifications</option>
              <option value="false">Unread Only</option>
              <option value="true">Read Only</option>
            </select>
          </div>
        </div>
      </section>

      {/* Notifications List */}
      <section className="card overflow-hidden">
        {loading ? (
          <div className="py-16 text-center text-sm text-muted">Loading notifications…</div>
        ) : notifications.length === 0 ? (
          <div className="py-16 text-center text-muted">
            <BellOff size={32} className="mx-auto mb-2 opacity-40" />
            <p className="text-sm font-semibold text-ink">No notifications found</p>
            <p className="text-xs mt-1">Adjust your filters or check back when new store activity occurs.</p>
          </div>
        ) : (
          <ul className="divide-y divide-line/70">
            {notifications.map((item) => {
              const style = TYPE_STYLES[item.notification_type] || {
                icon: Bell,
                cls: 'bg-stone-100 text-stone-700 border-stone-200',
              };
              const Icon = style.icon;
              const isBusy = busyId === item.id;

              return (
                <li
                  key={item.id}
                  className={`flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 transition-colors ${
                    item.is_read ? 'bg-paper/40' : 'bg-linen/70 border-l-4 border-l-terracotta'
                  }`}
                >
                  <div className="flex items-start gap-3.5 min-w-0">
                    <span className={`rounded-xl border p-2.5 shrink-0 ${style.cls}`}>
                      <Icon size={17} />
                    </span>
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        {!item.is_read && (
                          <span className="h-2 w-2 rounded-full bg-terracotta shrink-0" title="Unread" />
                        )}
                        <p className={`text-sm ${item.is_read ? 'font-medium text-ink' : 'font-bold text-ink'}`}>
                          {item.title}
                        </p>
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${style.cls}`}>
                          {item.notification_type_display || item.notification_type}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-muted leading-relaxed">{item.message}</p>
                      <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-muted">
                        <span>{formatDate(item.created_at)}</span>
                        {item.order_id && (
                          <Link to="/orders" state={{ openOrderId: item.order_id }} className="font-semibold text-terracotta hover:underline">
                            View Order #{item.order_id}
                          </Link>
                        )}
                        {item.product_id && (
                          <Link to="/inventory" className="font-semibold text-terracotta hover:underline">
                            Manage Inventory
                          </Link>
                        )}
                        {item.customer_id && (
                          <Link to="/customers" className="font-semibold text-terracotta hover:underline">
                            View Customer
                          </Link>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
                    <button
                      type="button"
                      onClick={() => handleToggleRead(item)}
                      disabled={isBusy}
                      className="btn btn-outline btn-sm text-xs"
                      title={item.is_read ? 'Mark as unread' : 'Mark as read'}
                    >
                      <Check size={13} />
                      {item.is_read ? 'Mark unread' : 'Mark read'}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(item)}
                      disabled={isBusy}
                      className="rounded-lg border border-line bg-paper p-2 text-muted hover:text-red-600 hover:bg-red-50 transition-colors"
                      title="Delete notification"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-line px-5 py-3 text-xs text-muted">
            <span>Page {page} of {totalPages} ({totalCount} total)</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="btn btn-outline btn-sm"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="btn btn-outline btn-sm"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Send Verified Customer Email Modal */}
      {emailModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
          <div className="relative w-full max-w-lg rounded-2xl border border-line bg-linen shadow-2xl">
            <div className="flex items-center justify-between border-b border-line px-6 py-4">
              <div>
                <h2 className="text-xl font-bold font-serif text-ink">Notify Customer via Email</h2>
                <p className="text-xs text-muted">
                  Uses the configured backend email provider. Delivery is confirmed only when accepted by the provider.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setEmailModalOpen(false)}
                className="rounded-lg p-1 text-muted hover:bg-paper hover:text-ink"
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleSendCustomerEmail} className="p-6 space-y-4">
              {emailError && (
                <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
                  {emailError}
                </div>
              )}

              <div>
                <label className="label" htmlFor="cust-email">Customer Email *</label>
                <input
                  id="cust-email"
                  type="email"
                  required
                  className="field"
                  value={emailForm.email}
                  onChange={(e) => setEmailForm((f) => ({ ...f, email: e.target.value }))}
                  placeholder="customer@example.com"
                />
              </div>

              <div>
                <label className="label" htmlFor="cust-order-id">Related Order ID (Optional)</label>
                <input
                  id="cust-order-id"
                  type="number"
                  min="1"
                  className="field"
                  value={emailForm.order_id}
                  onChange={(e) => setEmailForm((f) => ({ ...f, order_id: e.target.value }))}
                  placeholder="e.g. 104"
                />
              </div>

              <div>
                <label className="label" htmlFor="cust-subject">Subject *</label>
                <input
                  id="cust-subject"
                  type="text"
                  required
                  className="field"
                  value={emailForm.subject}
                  onChange={(e) => setEmailForm((f) => ({ ...f, subject: e.target.value }))}
                  placeholder="Update regarding your PeekPage Atelier order"
                />
              </div>

              <div>
                <label className="label" htmlFor="cust-message">Message *</label>
                <textarea
                  id="cust-message"
                  rows="4"
                  required
                  className="field"
                  value={emailForm.message}
                  onChange={(e) => setEmailForm((f) => ({ ...f, message: e.target.value }))}
                  placeholder="Write your message to the customer…"
                />
              </div>

              <div className="rounded-lg border border-line bg-paper p-3 text-[11px] text-muted">
                SMS and WhatsApp gateways are not configured in this environment. Only verified Email delivery is enabled.
              </div>

              <div className="flex items-center justify-end gap-3 pt-2 border-t border-line">
                <button
                  type="button"
                  onClick={() => setEmailModalOpen(false)}
                  disabled={sendingEmail}
                  className="btn btn-outline btn-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={sendingEmail}
                  className="btn btn-primary btn-sm"
                >
                  <Send size={14} />
                  {sendingEmail ? 'Sending…' : 'Send Email'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {deleteTarget && (
        <DeleteConfirmationModal
          title="Confirm Deletion"
          message={`Are you sure you want to delete this notification ("${deleteTarget.title}")? You will have 30 seconds to undo this operation after confirmation.`}
          confirmText="Yes, Delete"
          cancelText="Cancel"
          loading={busyId === deleteTarget.id}
          onConfirm={confirmDelete}
          onCancel={() => setDeleteTarget(null)}
        />
      )}
    </div>
  );
}
