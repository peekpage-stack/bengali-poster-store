import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Award,
  ChevronRight,
  LogOut,
  MapPin,
  Package,
  RefreshCw,
  Sparkles,
  MessageSquare,
  Mail,
  ShieldCheck,
  CheckCircle2,
  AlertCircle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWishlist } from '../context/WishlistContext';
import { addressesApi, ordersApi } from '../services/api';
import { isValidEmail, isValidPhone } from '../utils/customerValidation';
import { formatOrderAmount, formatOrderDate, getOrderStatusInfo } from '../utils/orderStatus';
import CustomerPaymentHistory from '../components/CustomerPaymentHistory';

function getOrdersResponse(data) {
  if (Array.isArray(data)) return data;
  return Array.isArray(data?.results) ? data.results : [];
}

function getOrdersError(error) {
  if (error?.response?.status === 401 || error?.response?.status === 403) {
    return 'Please sign in again to view your account orders.';
  }
  if (!error?.response) return 'Unable to reach the order service. Check your connection and retry.';
  return 'Your recent orders could not be loaded.';
}

export default function Account() {
  const navigate = useNavigate();
  const { user, logout, updateProfile } = useAuth();
  const { count: wishlistCount } = useWishlist();
  const customerId = String(user?.id ?? '');
  const [retryVersion, setRetryVersion] = useState(0);
  const [prefLoading, setPrefLoading] = useState(false);
  const [prefMsg, setPrefMsg] = useState('');
  const [editingGuardian, setEditingGuardian] = useState(false);
  const [savingGuardian, setSavingGuardian] = useState(false);
  const [guardianMsg, setGuardianMsg] = useState('');
  const [guardianError, setGuardianError] = useState('');
  const [guardianForm, setGuardianForm] = useState({
    guardian_name: '',
    guardian_email: '',
    guardian_phone: '',
    relationship: '',
    notify_order_placed: true,
    notify_order_status: true,
    notify_payment: true,
  });
  const [result, setResult] = useState({
    customerId: '',
    loading: true,
    orders: [],
    error: '',
  });

  // Saved Addresses Book (max 3 per customer)
  const [savedAddresses, setSavedAddresses] = useState([]);
  const [addrMaxLimit, setAddrMaxLimit] = useState(3);
  const [addrLoading, setAddrLoading] = useState(true);
  const [addrError, setAddrError] = useState('');
  const [addrMsg, setAddrMsg] = useState('');
  const [showAddrForm, setShowAddrForm] = useState(false);
  const [editingAddrId, setEditingAddrId] = useState(null);
  const [addrSaving, setAddrSaving] = useState(false);
  const emptyAddr = {
    full_name: '', phone: '', alternate_phone: '', house_flat: '',
    street_area: '', landmark: '', city: '', district: '', state: '',
    pincode: '', country: 'India', address_type: 'HOME', is_default: false,
  };
  const [addrForm, setAddrForm] = useState(emptyAddr);

  const loadAddresses = async () => {
    setAddrLoading(true);
    setAddrError('');
    try {
      const data = await addressesApi.list();
      setSavedAddresses(Array.isArray(data?.results) ? data.results : []);
      if (data?.max_limit) setAddrMaxLimit(data.max_limit);
    } catch {
      setAddrError('Could not load saved addresses.');
    } finally {
      setAddrLoading(false);
    }
  };

  useEffect(() => {
    if (!customerId) return undefined;
    let active = true;
    addressesApi.list()
      .then((data) => {
        if (!active) return;
        setSavedAddresses(Array.isArray(data?.results) ? data.results : []);
        if (data?.max_limit) setAddrMaxLimit(data.max_limit);
        setAddrError('');
      })
      .catch(() => {
        if (active) setAddrError('Could not load saved addresses.');
      })
      .finally(() => {
        if (active) setAddrLoading(false);
      });
    return () => { active = false; };
  }, [customerId]);

  const handleSaveAddress = async (e) => {
    e.preventDefault();
    setAddrError('');
    setAddrMsg('');
    setAddrSaving(true);
    try {
      if (editingAddrId) {
        await addressesApi.update(editingAddrId, addrForm);
        setAddrMsg('Address updated. Existing orders remain unchanged.');
      } else {
        await addressesApi.create(addrForm);
        setAddrMsg('Address saved to your address book.');
      }
      setShowAddrForm(false);
      setEditingAddrId(null);
      setAddrForm(emptyAddr);
      await loadAddresses();
      setTimeout(() => setAddrMsg(''), 4000);
    } catch (err) {
      const data = err?.response?.data;
      const msg = data?.error || (data && typeof data === 'object' ? Object.values(data).flat().join(' ') : '') || 'Could not save address.';
      setAddrError(msg);
    } finally {
      setAddrSaving(false);
    }
  };

  const handleDeleteAddress = async (addrId) => {
    if (!window.confirm('Delete this saved address? Existing orders will NOT be affected.')) return;
    setAddrError('');
    try {
      await addressesApi.remove(addrId);
      setAddrMsg('Address deleted.');
      await loadAddresses();
      setTimeout(() => setAddrMsg(''), 3000);
    } catch {
      setAddrError('Could not delete address.');
    }
  };

  const handleSetDefaultAddress = async (addrId) => {
    setAddrError('');
    try {
      await addressesApi.setDefault(addrId);
      await loadAddresses();
    } catch {
      setAddrError('Could not update default address.');
    }
  };

  const openGuardianEdit = () => {
    const g = user?.guardian || {};
    setGuardianForm({
      guardian_name: g.guardian_name || '',
      guardian_email: g.guardian_email || '',
      guardian_phone: g.guardian_phone || '',
      relationship: g.relationship || '',
      notify_order_placed: g.notify_order_placed ?? true,
      notify_order_status: g.notify_order_status ?? true,
      notify_payment: g.notify_payment ?? true,
    });
    setGuardianError('');
    setGuardianMsg('');
    setEditingGuardian(true);
  };

  const handleSaveGuardian = async (e) => {
    e.preventDefault();
    if (!updateProfile || savingGuardian) return;
    setGuardianError('');
    setGuardianMsg('');

    const gName = guardianForm.guardian_name.trim();
    const gEmail = guardianForm.guardian_email.trim();
    const gPhone = guardianForm.guardian_phone.trim();
    if (!gName) {
      setGuardianError('Parent or legal guardian full name is required.');
      return;
    }
    if (!isValidEmail(gEmail)) {
      setGuardianError('Please enter a valid guardian email address.');
      return;
    }
    if (!isValidPhone(gPhone)) {
      setGuardianError('Please enter a valid guardian phone / WhatsApp number.');
      return;
    }
    if (!guardianForm.relationship) {
      setGuardianError('Please select the relationship with the customer.');
      return;
    }

    setSavingGuardian(true);
    const res = await updateProfile({
      guardian: {
        guardian_name: gName,
        guardian_email: gEmail,
        guardian_phone: gPhone,
        relationship: guardianForm.relationship,
        notify_order_placed: guardianForm.notify_order_placed,
        notify_order_status: guardianForm.notify_order_status,
        notify_payment: guardianForm.notify_payment,
      },
    });
    setSavingGuardian(false);
    if (res?.success) {
      setEditingGuardian(false);
      setGuardianMsg('Guardian details saved successfully.');
      setTimeout(() => setGuardianMsg(''), 4000);
    } else {
      setGuardianError(res?.error || 'Could not update guardian details.');
    }
  };

  const handleTogglePreference = async (field, currentValue) => {
    if (!updateProfile || prefLoading) return;
    setPrefLoading(true);
    setPrefMsg('');
    const res = await updateProfile({ [field]: !currentValue });
    setPrefLoading(false);
    if (res?.success) {
      setPrefMsg('Preferences updated');
      setTimeout(() => setPrefMsg(''), 3000);
    }
  };

  useEffect(() => {
    let active = true;
    ordersApi.getMyOrders()
      .then((data) => {
        if (active) {
          setResult({
            customerId,
            loading: false,
            orders: getOrdersResponse(data),
            error: '',
          });
        }
      })
      .catch((error) => {
        if (active) {
          setResult({
            customerId,
            loading: false,
            orders: [],
            error: getOrdersError(error),
          });
        }
      });

    return () => {
      active = false;
    };
  }, [customerId, retryVersion]);

  const isLoading = result.customerId !== customerId || result.loading;
  const orders = result.customerId === customerId ? result.orders : [];
  const posterUnits = orders.reduce(
    (total, order) => total + (order.items || []).reduce((sum, item) => sum + Number(item.quantity || 0), 0),
    0,
  );
  const recentOrders = orders.slice(0, 3);

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  const retryOrders = () => {
    setResult((previous) => ({ ...previous, loading: true, error: '' }));
    setRetryVersion((version) => version + 1);
  };

  return (
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-surface pb-16 sm:pb-20">
      <div className="atelier-container">
        <div className="flex flex-col justify-between gap-4 border-b border-surface-container py-5 sm:flex-row sm:items-end sm:py-7">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-secondary-container/70 px-3 py-1 text-[11px] font-bold uppercase tracking-widest text-on-surface sm:text-xs">
              <span className="h-1.5 w-1.5 rounded-full bg-primary" />
              <span>Customer account</span>
            </div>
            <h1 className="font-headline text-2xl font-normal text-on-surface sm:text-4xl lg:text-5xl">
              Welcome back, <span className="italic text-primary">{user?.fullName || user?.name || 'Collector'}</span>
            </h1>
            <p className="font-bengali text-xs font-medium text-primary sm:text-sm">
              বাংলার সিনেমা, সাহিত্য ও স্থাপত্যের ব্যক্তিগত শিল্প সংগ্রহশালা
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            <Link
              to="/my-orders"
              className="flex items-center gap-2 rounded-xl border border-surface-container bg-surface-container px-4 py-2.5 text-xs font-medium tracking-wide text-on-surface transition-colors hover:bg-surface-container-high sm:px-5"
            >
              <Package className="h-4 w-4 text-primary" />
              <span>My Orders</span>
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="flex items-center gap-1.5 rounded-xl bg-surface-container-low px-3.5 py-2.5 text-xs text-on-surface-variant transition-colors hover:bg-surface-container hover:text-error sm:px-4"
            >
              <LogOut className="h-4 w-4" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>

        <div className="my-6 grid grid-cols-2 gap-3 sm:my-8 sm:gap-4 lg:grid-cols-4">
          <div className="atelier-card flex flex-col justify-between rounded-2xl p-4 sm:p-5 hover:-translate-y-0.5">
            <span className="font-label text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">Orders placed</span>
            <span className="mt-2 font-headline text-3xl font-semibold text-on-surface sm:text-4xl">
              {isLoading ? '—' : orders.length}
            </span>
          </div>
          <div className="atelier-card flex flex-col justify-between rounded-2xl p-4 sm:p-5 hover:-translate-y-0.5">
            <span className="font-label text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">Poster units ordered</span>
            <span className="mt-2 font-headline text-3xl font-semibold text-on-surface sm:text-4xl">
              {isLoading ? '—' : posterUnits}
            </span>
          </div>
          <div className="atelier-card flex flex-col justify-between rounded-2xl p-4 sm:p-5 hover:-translate-y-0.5">
            <span className="font-label text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">Saved in wishlist</span>
            <span className="mt-2 font-headline text-3xl font-semibold text-on-surface sm:text-4xl">{wishlistCount}</span>
          </div>
          <div className="flex flex-col justify-between rounded-2xl border border-primary/25 bg-gradient-to-br from-primary/10 to-surface-container-low p-4 shadow-subtle sm:p-5">
            <span className="font-label text-[10px] font-bold uppercase tracking-widest text-primary">Account email</span>
            <span className="mt-2 break-all text-xs font-semibold text-on-surface sm:text-sm">
              {user?.email || 'Not provided'}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12 lg:gap-10">
          <section className="w-full min-w-0 space-y-4 lg:col-span-8">
            <div className="flex items-center justify-between gap-3 border-b border-surface-container pb-2">
              <h2 className="font-headline text-lg font-medium text-on-surface sm:text-xl">Recent Orders</h2>
              <Link to="/my-orders" className="text-xs font-semibold text-primary hover:underline">View all</Link>
            </div>

            {isLoading && (
              <div className="rounded-2xl border border-surface-container bg-surface-container-low p-7 text-center" role="status">
                <div className="mx-auto h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
                <p className="mt-3 text-sm text-on-surface-variant">Loading your order history...</p>
              </div>
            )}

            {!isLoading && result.error && (
              <div className="rounded-2xl border border-error/20 bg-error/5 p-4" role="alert">
                <p className="text-sm text-error">{result.error}</p>
                <button
                  type="button"
                  onClick={retryOrders}
                  className="mt-3 inline-flex items-center gap-2 rounded-lg border border-surface-container px-3 py-2 text-xs font-semibold text-on-surface"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Retry
                </button>
              </div>
            )}

            {!isLoading && !result.error && recentOrders.length === 0 && (
              <div className="rounded-2xl border border-surface-container bg-surface-container-low p-6 text-center">
                <Package className="mx-auto h-8 w-8 text-primary" />
                <p className="mt-3 font-headline text-lg text-on-surface">You haven't placed any orders yet.</p>
                <Link to="/shop" className="mt-3 inline-flex text-xs font-semibold text-primary hover:underline">Explore the shop</Link>
              </div>
            )}

            {!isLoading && !result.error && recentOrders.map((order) => {
              const status = getOrderStatusInfo(order.status);
              const itemNames = (order.items || [])
                .map((item) => item.poster_title || item.poster_details?.title || 'Poster');
              return (
                <article
                  key={order.id}
                  className="flex min-w-0 flex-col justify-between gap-3 rounded-2xl border border-surface-container bg-surface-container-lowest p-4 shadow-subtle transition-shadow hover:shadow sm:flex-row sm:items-center sm:gap-4 sm:p-5"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-primary">Order #{order.id}</span>
                      <span className="text-xs text-on-surface-variant">·</span>
                      <span className="text-[11px] text-on-surface-variant">{formatOrderDate(order.created_at)}</span>
                    </div>
                    <p className="break-words text-sm font-medium text-on-surface">
                      {itemNames.length ? itemNames.join(', ') : 'No item details available'}
                    </p>
                    <span className={`inline-flex rounded-full px-2.5 py-1 text-[10px] font-semibold ${status.className}`}>
                      {status.label}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-3 border-t border-surface-container/60 pt-3 sm:flex-col sm:items-end sm:justify-center sm:border-0 sm:pt-0">
                    <span className="font-headline text-base font-bold text-on-surface sm:text-lg">
                      {formatOrderAmount(order.total_amount)}
                    </span>
                    <Link
                      to={`/my-orders/${order.id}`}
                      className="flex items-center gap-1 rounded-lg bg-surface-container px-3 py-1.5 text-xs font-semibold text-primary transition-colors hover:bg-surface-container-high"
                    >
                      <span>View details</span>
                      <ChevronRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </article>
              );
            })}
          </section>

          <aside className="w-full space-y-6 lg:col-span-4">
            <section className="space-y-3 rounded-3xl border border-surface-container bg-surface-container-low p-5 sm:p-6">
              <div className="flex items-center gap-2 font-headline text-base text-on-surface sm:text-lg">
                <MapPin className="h-4 w-4 text-primary" />
                <span>Account Profile</span>
              </div>
              <div className="space-y-2 break-words text-xs text-on-surface-variant">
                <p className="font-semibold text-on-surface">{user?.fullName || user?.name}</p>
                {user?.email && <p className="text-on-surface-variant">{user.email}</p>}
                <div className="flex items-center justify-between border-t border-surface-container/60 pt-2">
                  <span className="text-[11px] text-on-surface-variant">Mobile</span>
                  <span className="font-mono text-[11px] text-on-surface">{user?.phone || 'Not set'}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[11px] text-on-surface-variant">WhatsApp</span>
                  <span className="font-mono text-[11px] text-on-surface">
                    {user?.whatsappNumber ? `${user.whatsappCountryCode || '+91'} ${user.whatsappNumber}` : 'Not set'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[11px] text-on-surface-variant">Gender</span>
                  <span className="text-[11px] capitalize text-on-surface">
                    {user?.gender ? user.gender.toLowerCase().replace('_', ' ') : 'Not specified'}
                  </span>
                </div>
                {user?.age && (
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-on-surface-variant">Age</span>
                    <span className="text-[11px] text-on-surface">
                      {user.age} yrs {user.isUnder18 ? '(Minor · Under 18)' : '(Adult)'}
                    </span>
                  </div>
                )}
              </div>
            </section>

            {/* Parent / Legal Guardian Details (Under-18 customers only; no OTP verification) */}
            {(user?.isUnder18 || (user?.age !== null && user?.age !== undefined && user.age < 18)) && (
              <section className="space-y-3 rounded-3xl border border-surface-container bg-surface-container-low p-5 sm:p-6">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-headline text-base text-on-surface sm:text-lg">
                    <ShieldCheck className="h-4 w-4 text-primary" />
                    <span>Parent / Legal Guardian</span>
                  </div>
                  {!editingGuardian && (
                    <button
                      type="button"
                      onClick={openGuardianEdit}
                      className="text-xs font-semibold text-primary hover:underline"
                    >
                      {user?.guardian ? 'Edit' : 'Add Details'}
                    </button>
                  )}
                </div>

                {guardianMsg && (
                  <div className="flex items-center gap-1.5 text-[11px] text-emerald-600 dark:text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    <span>{guardianMsg}</span>
                  </div>
                )}

                {guardianError && (
                  <div className="flex items-start gap-1.5 rounded-xl bg-error/10 p-2.5 text-[11px] text-error" role="alert">
                    <AlertCircle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                    <span>{guardianError}</span>
                  </div>
                )}

                {editingGuardian ? (
                  <form onSubmit={handleSaveGuardian} className="space-y-2.5 text-xs">
                    <div>
                      <label htmlFor="account-guardian-name" className="block text-[10px] font-bold uppercase text-on-surface-variant mb-1">
                        Guardian Full Name *
                      </label>
                      <input
                        id="account-guardian-name"
                        type="text"
                        value={guardianForm.guardian_name}
                        onChange={(e) => setGuardianForm((p) => ({ ...p, guardian_name: e.target.value }))}
                        className="w-full rounded-xl border border-surface-container bg-surface-container-lowest px-3 py-2 text-xs outline-none focus:border-primary"
                        required
                      />
                    </div>
                    <div>
                      <label htmlFor="account-guardian-relationship" className="block text-[10px] font-bold uppercase text-on-surface-variant mb-1">
                        Relationship *
                      </label>
                      <select
                        id="account-guardian-relationship"
                        value={guardianForm.relationship}
                        onChange={(e) => setGuardianForm((p) => ({ ...p, relationship: e.target.value }))}
                        className="w-full rounded-xl border border-surface-container bg-surface-container-lowest px-3 py-2 text-xs outline-none focus:border-primary"
                        required
                      >
                        <option value="">Select Relationship</option>
                        <option value="FATHER">Father</option>
                        <option value="MOTHER">Mother</option>
                        <option value="LEGAL_GUARDIAN">Legal Guardian</option>
                        <option value="OTHER">Other</option>
                      </select>
                    </div>
                    <div>
                      <label htmlFor="account-guardian-email" className="block text-[10px] font-bold uppercase text-on-surface-variant mb-1">
                        Guardian Email *
                      </label>
                      <input
                        id="account-guardian-email"
                        type="email"
                        value={guardianForm.guardian_email}
                        onChange={(e) => setGuardianForm((p) => ({ ...p, guardian_email: e.target.value }))}
                        className="w-full rounded-xl border border-surface-container bg-surface-container-lowest px-3 py-2 text-xs outline-none focus:border-primary"
                        required
                      />
                    </div>
                    <div>
                      <label htmlFor="account-guardian-phone" className="block text-[10px] font-bold uppercase text-on-surface-variant mb-1">
                        Guardian WhatsApp / Phone *
                      </label>
                      <input
                        id="account-guardian-phone"
                        type="tel"
                        value={guardianForm.guardian_phone}
                        onChange={(e) => setGuardianForm((p) => ({ ...p, guardian_phone: e.target.value }))}
                        className="w-full rounded-xl border border-surface-container bg-surface-container-lowest px-3 py-2 text-xs outline-none focus:border-primary"
                        required
                      />
                    </div>
                    <div className="space-y-1.5 pt-1">
                      <label className="flex items-center gap-2 text-[11px] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={guardianForm.notify_order_placed}
                          onChange={(e) => setGuardianForm((p) => ({ ...p, notify_order_placed: e.target.checked }))}
                          className="rounded text-primary h-3.5 w-3.5"
                        />
                        <span>Order placed notifications</span>
                      </label>
                      <label className="flex items-center gap-2 text-[11px] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={guardianForm.notify_order_status}
                          onChange={(e) => setGuardianForm((p) => ({ ...p, notify_order_status: e.target.checked }))}
                          className="rounded text-primary h-3.5 w-3.5"
                        />
                        <span>Order status notifications</span>
                      </label>
                      <label className="flex items-center gap-2 text-[11px] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={guardianForm.notify_payment}
                          onChange={(e) => setGuardianForm((p) => ({ ...p, notify_payment: e.target.checked }))}
                          className="rounded text-primary h-3.5 w-3.5"
                        />
                        <span>Payment notifications</span>
                      </label>
                    </div>
                    <div className="flex gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => setEditingGuardian(false)}
                        disabled={savingGuardian}
                        className="flex-1 rounded-xl border border-surface-container py-2 text-xs font-semibold text-on-surface-variant hover:bg-surface-container"
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={savingGuardian}
                        className="flex-1 rounded-xl bg-primary py-2 text-xs font-semibold text-on-primary hover:bg-primary-hover disabled:opacity-50"
                      >
                        {savingGuardian ? 'Saving...' : 'Save Details'}
                      </button>
                    </div>
                  </form>
                ) : user?.guardian ? (
                  <div className="space-y-1.5 rounded-2xl bg-surface-container-lowest p-3 text-xs">
                    <div className="flex justify-between gap-2">
                      <span className="text-on-surface-variant text-[11px]">Guardian:</span>
                      <span className="font-semibold text-on-surface text-right">
                        {user.guardian.guardian_name} ({user.guardian.relationship_display || user.guardian.relationship})
                      </span>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span className="text-on-surface-variant text-[11px]">Email:</span>
                      <span className="text-on-surface text-[11px] font-mono break-all text-right">{user.guardian.guardian_email}</span>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span className="text-on-surface-variant text-[11px]">Phone:</span>
                      <span className="text-on-surface text-[11px] font-mono">{user.guardian.guardian_phone}</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5 pt-2 border-t border-surface-container/60">
                      <span className="rounded-full bg-surface-container px-2 py-0.5 text-[10px]">
                        Order: {user.guardian.notify_order_placed ? 'On' : 'Off'}
                      </span>
                      <span className="rounded-full bg-surface-container px-2 py-0.5 text-[10px]">
                        Status: {user.guardian.notify_order_status ? 'On' : 'Off'}
                      </span>
                      <span className="rounded-full bg-surface-container px-2 py-0.5 text-[10px]">
                        Payment: {user.guardian.notify_payment ? 'On' : 'Off'}
                      </span>
                    </div>
                  </div>
                ) : (
                  <p className="text-[11px] text-on-surface-variant leading-relaxed">
                    No parent or legal guardian details have been added yet. Click &ldquo;Add Details&rdquo; to provide them.
                  </p>
                )}
              </section>
            )}

            <section className="space-y-3 rounded-3xl border border-surface-container bg-surface-container-low p-5 sm:p-6">
              <div className="flex items-center gap-2 font-headline text-base text-on-surface sm:text-lg">
                <ShieldCheck className="h-4 w-4 text-primary" />
                <span>Communication Consents</span>
              </div>
              <p className="text-[11px] text-on-surface-variant">
                Manage notifications and channel preferences.
              </p>

              {prefMsg && (
                <div className="flex items-center gap-1.5 text-[11px] text-emerald-600 dark:text-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>{prefMsg}</span>
                </div>
              )}

              <div className="space-y-2 pt-1">
                <button
                  type="button"
                  role="switch"
                  aria-checked={user?.consentWhatsappTransactional !== false}
                  disabled={prefLoading}
                  onClick={() => handleTogglePreference('consentWhatsappTransactional', user?.consentWhatsappTransactional ?? true)}
                  className="flex w-full items-center justify-between rounded-xl border border-surface-container bg-surface-container-lowest p-2.5 text-left text-xs transition-colors hover:border-primary/40 hover:bg-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <div className="flex items-center gap-2">
                    <MessageSquare className="h-3.5 w-3.5 text-primary" />
                    <span>WhatsApp Order Updates</span>
                  </div>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${user?.consentWhatsappTransactional !== false ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300' : 'bg-surface-container-high text-on-surface-variant'}`}>
                    {user?.consentWhatsappTransactional !== false ? 'Active' : 'Disabled'}
                  </span>
                </button>

                <button
                  type="button"
                  role="switch"
                  aria-checked={user?.consentEmailTransactional !== false}
                  disabled={prefLoading}
                  onClick={() => handleTogglePreference('consentEmailTransactional', user?.consentEmailTransactional ?? true)}
                  className="flex w-full items-center justify-between rounded-xl border border-surface-container bg-surface-container-lowest p-2.5 text-left text-xs transition-colors hover:border-primary/40 hover:bg-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <div className="flex items-center gap-2">
                    <Mail className="h-3.5 w-3.5 text-primary" />
                    <span>Email Order Updates</span>
                  </div>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${user?.consentEmailTransactional !== false ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300' : 'bg-surface-container-high text-on-surface-variant'}`}>
                    {user?.consentEmailTransactional !== false ? 'Active' : 'Disabled'}
                  </span>
                </button>

                <button
                  type="button"
                  role="switch"
                  aria-checked={Boolean(user?.consentMarketing)}
                  disabled={prefLoading}
                  onClick={() => handleTogglePreference('consentMarketing', user?.consentMarketing ?? false)}
                  className="flex w-full items-center justify-between rounded-xl border border-surface-container bg-surface-container-lowest p-2.5 text-left text-xs transition-colors hover:border-primary/40 hover:bg-surface focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-3.5 w-3.5 text-primary" />
                    <span>Collector Previews</span>
                  </div>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${user?.consentMarketing ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300' : 'bg-surface-container-high text-on-surface-variant'}`}>
                    {user?.consentMarketing ? 'Active' : 'Disabled'}
                  </span>
                </button>
              </div>
            </section>

            <section className="space-y-3 rounded-3xl border border-surface-container bg-surface-container-low p-5 sm:p-6">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-headline text-base text-on-surface sm:text-lg">
                  <MapPin className="h-4 w-4 text-primary" />
                  <span>Saved Addresses ({savedAddresses.length}/{addrMaxLimit})</span>
                </div>
                {!showAddrForm && (
                  <button
                    type="button"
                    disabled={savedAddresses.length >= addrMaxLimit}
                    onClick={() => {
                      setEditingAddrId(null);
                      setAddrForm({
                        ...emptyAddr,
                        full_name: user?.fullName || '',
                        phone: user?.phone || '',
                      });
                      setAddrError('');
                      setShowAddrForm(true);
                    }}
                    className="text-xs font-semibold text-primary hover:underline disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    + Add New
                  </button>
                )}
              </div>

              {addrMsg && (
                <div className="flex items-center gap-1.5 text-[11px] text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" /><span>{addrMsg}</span>
                </div>
              )}
              {addrError && (
                <div className="rounded-xl bg-error/10 p-2.5 text-[11px] text-error" role="alert">
                  {addrError}
                </div>
              )}
              {savedAddresses.length >= addrMaxLimit && !showAddrForm && (
                <p className="text-[11px] text-on-surface-variant">
                  Maximum {addrMaxLimit} saved addresses reached. Edit or delete an address to add a new one.
                </p>
              )}

              {showAddrForm ? (
                <form onSubmit={handleSaveAddress} className="space-y-2 text-xs">
                  <div className="grid grid-cols-2 gap-2">
                    <input required placeholder="Full Name *" value={addrForm.full_name} onChange={(e) => setAddrForm((p) => ({ ...p, full_name: e.target.value }))} className="col-span-2 rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <input required placeholder="Phone *" value={addrForm.phone} onChange={(e) => setAddrForm((p) => ({ ...p, phone: e.target.value }))} className="rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <input placeholder="Alt. Phone" value={addrForm.alternate_phone} onChange={(e) => setAddrForm((p) => ({ ...p, alternate_phone: e.target.value }))} className="rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <input placeholder="House / Flat" value={addrForm.house_flat} onChange={(e) => setAddrForm((p) => ({ ...p, house_flat: e.target.value }))} className="rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <input placeholder="Landmark" value={addrForm.landmark} onChange={(e) => setAddrForm((p) => ({ ...p, landmark: e.target.value }))} className="rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <input required placeholder="Street / Area *" value={addrForm.street_area} onChange={(e) => setAddrForm((p) => ({ ...p, street_area: e.target.value }))} className="col-span-2 rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <input required placeholder="City *" value={addrForm.city} onChange={(e) => setAddrForm((p) => ({ ...p, city: e.target.value }))} className="rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <input required placeholder="State *" value={addrForm.state} onChange={(e) => setAddrForm((p) => ({ ...p, state: e.target.value }))} className="rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <input required placeholder="PIN Code *" value={addrForm.pincode} onChange={(e) => setAddrForm((p) => ({ ...p, pincode: e.target.value }))} className="rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5" />
                    <select value={addrForm.address_type} onChange={(e) => setAddrForm((p) => ({ ...p, address_type: e.target.value }))} className="rounded-lg border border-surface-container bg-surface-container-lowest px-2.5 py-1.5">
                      <option value="HOME">Home</option>
                      <option value="WORK">Work</option>
                      <option value="OTHER">Other</option>
                    </select>
                  </div>
                  <label className="flex items-center gap-2 text-[11px] cursor-pointer pt-1">
                    <input type="checkbox" checked={addrForm.is_default} onChange={(e) => setAddrForm((p) => ({ ...p, is_default: e.target.checked }))} className="accent-primary" />
                    <span>Set as default shipping address</span>
                  </label>
                  <div className="flex gap-2 pt-1">
                    <button type="button" onClick={() => { setShowAddrForm(false); setEditingAddrId(null); }} className="flex-1 rounded-xl border border-surface-container py-1.5 text-xs font-semibold">Cancel</button>
                    <button type="submit" disabled={addrSaving} className="flex-1 rounded-xl bg-primary py-1.5 text-xs font-semibold text-on-primary disabled:opacity-50">{addrSaving ? 'Saving…' : 'Save Address'}</button>
                  </div>
                </form>
              ) : addrLoading ? (
                <p className="text-xs text-on-surface-variant">Loading saved addresses…</p>
              ) : savedAddresses.length === 0 ? (
                <p className="text-[11px] text-on-surface-variant">No saved addresses yet. Save up to {addrMaxLimit} for faster checkout.</p>
              ) : (
                <div className="space-y-2.5">
                  {savedAddresses.map((addr) => (
                    <div key={addr.id} className="rounded-xl border border-surface-container bg-surface-container-lowest p-3 text-xs space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-on-surface">
                          {addr.full_name}
                          <span className="ml-1.5 rounded bg-surface-container px-1.5 py-0.5 text-[9px] font-bold uppercase">{addr.address_type}</span>
                        </span>
                        {addr.is_default && (
                          <span className="rounded bg-primary/12 px-1.5 py-0.5 text-[9px] font-bold text-primary">Default</span>
                        )}
                      </div>
                      <p className="text-[11px] text-on-surface-variant">{addr.formatted_address || addr.street_area}</p>
                      <p className="text-[11px] text-on-surface-variant">{addr.city}, {addr.state} - {addr.pincode} · {addr.phone}</p>
                      <div className="flex flex-wrap gap-2 pt-1.5 border-t border-surface-container/60 text-[10px] font-semibold">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingAddrId(addr.id);
                            setAddrForm({
                              full_name: addr.full_name, phone: addr.phone, alternate_phone: addr.alternate_phone || '',
                              house_flat: addr.house_flat || '', street_area: addr.street_area, landmark: addr.landmark || '',
                              city: addr.city, district: addr.district || '', state: addr.state,
                              pincode: addr.pincode, country: addr.country || 'India', address_type: addr.address_type || 'HOME',
                              is_default: Boolean(addr.is_default),
                            });
                            setShowAddrForm(true);
                          }}
                          className="text-primary hover:underline"
                        >
                          Edit
                        </button>
                        {!addr.is_default && (
                          <button type="button" onClick={() => handleSetDefaultAddress(addr.id)} className="text-on-surface-variant hover:text-primary hover:underline">
                            Set Default
                          </button>
                        )}
                        <button type="button" onClick={() => handleDeleteAddress(addr.id)} className="text-error hover:underline ml-auto">
                          Delete
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <CustomerPaymentHistory />

            <section className="space-y-2.5 rounded-3xl border border-surface-container bg-secondary-container/60 p-5 sm:p-6">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
                <Sparkles className="h-4 w-4" />
                <span>Customer support</span>
              </div>
              <p className="text-xs leading-relaxed text-on-surface-variant">
                Contact our team for questions about your order or the posters in our catalog.
              </p>
              <Link to="/contact-us" className="inline-flex items-center gap-2 text-xs font-bold text-primary hover:underline">
                <span>Contact the team</span>
                <Award className="h-3.5 w-3.5" />
              </Link>
            </section>
          </aside>
        </div>
      </div>
    </div>
  );
}
