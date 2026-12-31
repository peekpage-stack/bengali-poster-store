import { useEffect, useState } from 'react';
import { Bell, Clock, Menu, Plus, Store } from 'lucide-react';
import { Link } from 'react-router-dom';
import notificationApi from '../services/notificationApi';
import { formatSessionDuration, useAdminAuth } from '../context/AdminAuthContext';

export default function Header({ onMenu }) {
  const { admin, remainingSeconds, warningLevel } = useAdminAuth();
  const [unreadCount, setUnreadCount] = useState(0);
  const customerFrontendUrl = import.meta.env.VITE_CUSTOMER_FRONTEND_URL
    || (import.meta.env.DEV ? 'http://localhost:5173' : null);

  useEffect(() => {
    if (admin?.admin_role !== 'super_admin' && !admin?.permissions?.includes('notifications')) return undefined;
    let active = true;
    const fetchUnread = async () => {
      try {
        const count = await notificationApi.getUnreadCount();
        if (active) setUnreadCount(count);
      } catch {
        // Ignore silent polling error
      }
    };

    fetchUnread();
    const interval = setInterval(fetchUnread, 30000);
    window.addEventListener('notifications:updated', fetchUnread);

    return () => {
      active = false;
      clearInterval(interval);
      window.removeEventListener('notifications:updated', fetchUnread);
    };
  }, [admin?.admin_role, admin?.permissions]);

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-line bg-linen/90 px-5 backdrop-blur-xl md:px-8 print:hidden">
      <button onClick={onMenu} className="lg:hidden" aria-label="Open menu"><Menu size={22} /></button>
      <p className="hidden text-sm text-muted lg:block">Kolkata studio · {new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}</p>
      <div className="flex items-center gap-2">
        {remainingSeconds !== null && (
          <div
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold tabular-nums transition-colors ${
              warningLevel === '1m'
                ? 'border-red-300 bg-red-50 text-red-800'
                : warningLevel === '5m'
                  ? 'border-orange-300 bg-orange-50 text-orange-800'
                  : warningLevel === '15m'
                    ? 'border-amber-300 bg-amber-50 text-amber-800'
                    : 'border-line bg-paper text-ink'
            }`}
            title="Time remaining before automatic logout due to inactivity"
            aria-live="off"
          >
            <Clock size={13} className="shrink-0 opacity-80" />
            <span className="hidden sm:inline">Admin Session:</span>
            <span className="font-mono">{formatSessionDuration(remainingSeconds)}</span>
          </div>
        )}
        {admin?.admin_role === 'super_admin' || admin?.permissions?.includes('notifications') ? <Link
          to="/notifications"
          className="relative inline-flex items-center justify-center rounded-lg border border-line bg-paper p-2 text-ink hover:bg-sand transition-colors"
          title="Notifications & Alerts"
          aria-label={`Notifications (${unreadCount} unread)`}
        >
          <Bell size={16} />
          {unreadCount > 0 && (
            <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-terracotta px-1 text-[10px] font-bold text-white">
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          )}
        </Link> : null}
        {customerFrontendUrl && (
          <a href={customerFrontendUrl} target="_blank" rel="noreferrer" className="btn btn-outline btn-sm"><Store size={15} /> Live store</a>
        )}
        {admin?.admin_role === 'super_admin' || admin?.permissions?.includes('products')
          ? <Link to="/products" state={{ add: true }} className="btn btn-primary btn-sm"><Plus size={15} /> New poster</Link>
          : null}
      </div>
    </header>
  );
}
