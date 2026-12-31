import { useState } from 'react';
import { Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { useAdminAuth } from './context/AdminAuthContext';
import { OrderDeletionProvider } from './context/OrderDeletionContext.jsx';
import Sidebar from './components/Sidebar.jsx';
import Header from './components/Header.jsx';
import AdminSessionWarning from './components/AdminSessionWarning.jsx';
import AdminLogin from './pages/AdminLogin.jsx';
import Dashboard from './pages/Dashboard.jsx';
import ProductManager from './pages/ProductManager.jsx';
import MerchandiseManager from './pages/MerchandiseManager.jsx';
import MerchandiseCategoryManager from './pages/MerchandiseCategoryManager.jsx';
import HomepageManager from './pages/HomepageManager.jsx';
import OrderFulfillment from './pages/OrderFulfillment.jsx';
import InventoryManager from './pages/InventoryManager.jsx';
import CustomerManager from './pages/CustomerManager.jsx';
import ShippingManager from './pages/ShippingManager.jsx';
import PaymentManager from './pages/PaymentManager.jsx';
import CategoryCollectionManager from './pages/CategoryCollectionManager.jsx';
import CouponManager from './pages/CouponManager.jsx';
import ReportsManager from './pages/ReportsManager.jsx';
import NotificationCenter from './pages/NotificationCenter.jsx';
import AdminUsers from './pages/AdminUsers.jsx';
import SettingsManager from './pages/SettingsManager.jsx';
import ActivityLogsManager from './pages/ActivityLogsManager.jsx';
import ContentManager from './pages/ContentManager.jsx';
import BackupRecoveryManager from './pages/BackupRecoveryManager.jsx';
import RecycleBinManager from './pages/RecycleBinManager.jsx';
import MonitoringDashboard from './pages/MonitoringDashboard.jsx';

function Protected() {
  const { admin, loading } = useAdminAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  if (loading) return null;
  if (!admin) return <Navigate to="/login" replace />;

  return (
    <OrderDeletionProvider>
      <div className="min-h-screen lg:grid lg:grid-cols-[260px_1fr]">
        <Sidebar open={menuOpen} onClose={() => setMenuOpen(false)} />
        <div className="flex min-w-0 flex-col">
          <Header onMenu={() => setMenuOpen(true)} />
          <AdminSessionWarning />
          <main className="flex-1 px-5 py-8 md:px-8"><Outlet /></main>
        </div>
      </div>
    </OrderDeletionProvider>
  );
}

function RequirePermission({ permission, children }) {
  const { admin } = useAdminAuth();
  const canAccess = admin?.admin_role === 'super_admin'
    || admin?.permissions?.includes(permission);
  if (canAccess) return children;
  const fallbacks = [
    ['orders', '/'],
    ['products', '/products'],
    ['inventory', '/inventory'],
    ['delivery', '/shipping'],
    ['customers', '/customers'],
    ['accounting', '/payments'],
    ['reports', '/reports'],
    ['promotions', '/coupons'],
    ['content', '/content'],
    ['notifications', '/notifications'],
    ['admin_users', '/admin'],
    ['backups', '/backups'],
    ['activity_logs', '/logs'],
  ];
  const fallback = fallbacks.find(([access]) => admin?.permissions?.includes(access))?.[1] || '/profile';
  return <Navigate to={fallback} replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<AdminLogin />} />
      <Route element={<Protected />}>
        <Route index element={<RequirePermission permission="orders"><Dashboard /></RequirePermission>} />
        <Route path="/products" element={<RequirePermission permission="products"><ProductManager /></RequirePermission>} />
        <Route path="/merchandise" element={<RequirePermission permission="products"><MerchandiseManager /></RequirePermission>} />
        <Route path="/merchandise-categories" element={<RequirePermission permission="products"><MerchandiseCategoryManager /></RequirePermission>} />
        <Route path="/homepage-manager" element={<RequirePermission permission="products"><HomepageManager /></RequirePermission>} />
        <Route path="/inventory" element={<RequirePermission permission="inventory"><InventoryManager /></RequirePermission>} />
        <Route path="/categories" element={<RequirePermission permission="products"><CategoryCollectionManager /></RequirePermission>} />
        <Route path="/orders" element={<RequirePermission permission="orders"><OrderFulfillment /></RequirePermission>} />
        <Route path="/customers" element={<RequirePermission permission="customers"><CustomerManager /></RequirePermission>} />
        <Route path="/payments" element={<RequirePermission permission="accounting"><PaymentManager /></RequirePermission>} />
        <Route path="/shipping" element={<RequirePermission permission="delivery"><ShippingManager /></RequirePermission>} />
        <Route path="/coupons" element={<RequirePermission permission="promotions"><CouponManager /></RequirePermission>} />
        <Route path="/content" element={<RequirePermission permission="content"><ContentManager /></RequirePermission>} />
        <Route path="/reports" element={<RequirePermission permission="reports"><ReportsManager /></RequirePermission>} />
        <Route path="/monitoring" element={<RequirePermission permission="reports"><MonitoringDashboard /></RequirePermission>} />
        <Route path="/notifications" element={<RequirePermission permission="notifications"><NotificationCenter /></RequirePermission>} />
        <Route path="/admin" element={<RequirePermission permission="admin_users"><AdminUsers /></RequirePermission>} />
        <Route path="/recycle-bin" element={<RequirePermission permission="orders"><RecycleBinManager /></RequirePermission>} />
        <Route path="/backups" element={<RequirePermission permission="backups"><BackupRecoveryManager /></RequirePermission>} />
        <Route path="/profile" element={<AdminUsers />} />
        <Route path="/settings" element={<RequirePermission permission="admin_users"><SettingsManager /></RequirePermission>} />
        <Route path="/logs" element={<RequirePermission permission="activity_logs"><ActivityLogsManager /></RequirePermission>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
