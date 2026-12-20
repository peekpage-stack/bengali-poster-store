import { NavLink } from 'react-router-dom';
import {
  LayoutGrid,
  LogOut,
  Palette,
  Truck,
  Box,
  Users,
  CreditCard,
  Tag,
  MapPin,
  FileText,
  BarChart3,
  Bell,
  Shield,
  Settings,
  History,
  Percent,
  X,
} from 'lucide-react';
import { useAdminAuth } from '../context/AdminAuthContext';

// Icon mapping for new modules - using standard icons that fit the design
const NavigationItems = [
  ['/', LayoutGrid, 'Dashboard', 'orders'],
  ['/products', Palette, 'Products', 'products'],
  ['/inventory', Box, 'Inventory', 'inventory'],
  ['/categories', Tag, 'Categories', 'products'],
  ['/orders', Truck, 'Orders', 'orders'],
  ['/customers', Users, 'Customers', 'customers'],
  ['/payments', CreditCard, 'Payments', 'accounting'],
  ['/shipping', MapPin, 'Shipping', 'delivery'],
  ['/coupons', Percent, 'Coupons', 'promotions'],
  ['/content', FileText, 'Content', 'content'],
  ['/reports', BarChart3, 'Reports', 'reports'],
  ['/notifications', Bell, 'Notifications', 'notifications'],
  ['/admin', Shield, 'Admin Users', 'admin_users'],
  ['/settings', Settings, 'Settings', 'admin_users'],
  ['/logs', History, 'Activity Logs', 'activity_logs'],
  ['/profile', Users, 'My Profile', 'profile'],
];

export default function Sidebar({ open, onClose }) {
  const { admin, logout } = useAdminAuth();
  const canAccess = (permission) => admin?.admin_role === 'super_admin'
    || admin?.permissions?.includes(permission)
    || permission === 'profile';
  return (
    <>
      {open && <div className="fixed inset-0 z-40 bg-ink/40 lg:hidden" onClick={onClose} />}
      <aside className={`fixed inset-y-0 left-0 z-50 flex h-screen min-h-0 w-[260px] max-w-[85vw] flex-col overflow-x-hidden border-r border-line bg-paper transition-transform admin-viewport lg:sticky lg:top-0 lg:z-0 lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex shrink-0 items-center justify-between px-6 py-6">
          <div>
            <p className="font-serif text-2xl font-semibold leading-none">PeekPage Atelier</p>
            <p className="mt-1 font-bangla text-xs text-terracotta">অ্যাডমিন কন্ট্রোল</p>
          </div>
          <button onClick={onClose} className="lg:hidden" aria-label="Close menu"><X size={20} /></button>
        </div>
        <nav className="min-h-0 flex-1 space-y-1 overflow-x-hidden overflow-y-auto overscroll-contain px-3 py-1 sidebar-scrollbar" aria-label="Admin">
          {NavigationItems.filter(([, , , permission]) => canAccess(permission)).map(([to, Icon, label]) => (
            <NavLink key={to} to={to} end={to === '/'} onClick={onClose}
              className={({ isActive }) => `flex items-center gap-3 rounded px-3 py-2.5 text-sm font-medium ${isActive ? 'bg-ink text-linen' : 'text-muted hover:bg-sand hover:text-ink'}`}>
              <Icon size={18} /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="shrink-0 border-t border-line p-4">
          <p className="truncate text-sm font-semibold">{admin?.name}</p>
          <p className="text-xs text-muted">{admin?.role}</p>
          <button onClick={logout} className="mt-3 flex items-center gap-2 text-sm text-danger hover:underline"><LogOut size={15} /> Sign out</button>
        </div>
      </aside>
    </>
  );
}
