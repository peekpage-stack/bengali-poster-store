import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Calendar,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Edit2,
  History,
  Layers,
  Percent,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Tag,
  ToggleLeft,
  ToggleRight,
  Trash2,
  Truck,
  X,
} from 'lucide-react';
import couponApi from '../services/couponApi';
import CouponModal from '../components/CouponModal.jsx';
import CouponUsagesModal from '../components/CouponUsagesModal.jsx';
import { getApiErrorMessage } from '../services/api';

const DISCOUNT_TYPE_BADGES = {
  PERCENTAGE: { label: 'Percentage', icon: Percent, color: 'bg-purple-50 text-purple-700 border-purple-200' },
  FIXED: { label: 'Fixed Amount', icon: Tag, color: 'bg-amber-50 text-amber-700 border-amber-200' },
  FREE_SHIPPING: { label: 'Free Delivery', icon: Truck, color: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
};

export default function CouponManager() {
  const [coupons, setCoupons] = useState([]);
  const [loading, setLoading] = useState(true);
  const [totalCount, setTotalCount] = useState(0);

  // Filters
  const [search, setSearch] = useState('');
  const [discountTypeFilter, setDiscountTypeFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');

  // Modals
  const [couponModalOpen, setCouponModalOpen] = useState(false);
  const [editingCoupon, setEditingCoupon] = useState(null);

  const [usagesModalOpen, setUsagesModalOpen] = useState(false);
  const [selectedCouponForUsages, setSelectedCouponForUsages] = useState(null);

  // Confirm dialog and alerts
  const [confirmDialog, setConfirmDialog] = useState(null);
  const [notice, setNotice] = useState(null);
  const [copiedCode, setCopiedCode] = useState('');
  const [togglingId, setTogglingId] = useState(null);

  // Load Coupons
  const loadCoupons = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (search.trim()) params.search = search.trim();
      if (discountTypeFilter !== 'ALL') params.discount_type = discountTypeFilter;
      if (statusFilter !== 'ALL') params.status = statusFilter;

      const res = await couponApi.getCoupons(params);
      setCoupons(res.coupons);
      setTotalCount(res.count);
    } catch (err) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(err, 'Failed to fetch coupons.'),
      });
    } finally {
      setLoading(false);
    }
  }, [search, discountTypeFilter, statusFilter]);

  useEffect(() => {
    loadCoupons();
  }, [loadCoupons]);

  useEffect(() => {
    const refreshAfterUndo = () => loadCoupons();
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [loadCoupons]);

  // Metrics
  const metrics = useMemo(() => {
    const total = coupons.length;
    const now = new Date();
    const active = coupons.filter((c) => c.is_active && new Date(c.expiry_date) > now).length;
    const totalUsages = coupons.reduce((sum, c) => sum + (c.usage_count || 0), 0);
    const freeShipping = coupons.filter((c) => c.discount_type === 'FREE_SHIPPING').length;
    return { total, active, totalUsages, freeShipping };
  }, [coupons]);

  // Copy code helper
  const handleCopyCode = (code) => {
    navigator.clipboard.writeText(code);
    setCopiedCode(code);
    setTimeout(() => setCopiedCode(''), 2000);
  };

  // Toggle active
  const handleToggleActive = async (coupon) => {
    setTogglingId(coupon.id);
    try {
      await couponApi.toggleCouponActive(coupon.id || coupon.code);
      loadCoupons();
    } catch (err) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(err, 'Failed to update coupon status.'),
      });
    } finally {
      setTogglingId(null);
    }
  };

  // Save Coupon (Create or Update)
  const handleSaveCoupon = async (payload, idOrCode) => {
    if (idOrCode) {
      await couponApi.updateCoupon(idOrCode, payload);
      setNotice({ type: 'success', text: `Coupon '${payload.code}' updated successfully.` });
    } else {
      await couponApi.createCoupon(payload);
      setNotice({ type: 'success', text: `Coupon '${payload.code}' created successfully.` });
    }
    loadCoupons();
  };

  // Delete Coupon
  const handleDeleteCoupon = (coupon) => {
    setConfirmDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete coupon code "${coupon.code}"? Customers will no longer be able to use it. It will be moved to the Recycle Bin where you can restore it anytime.`,
      confirmLabel: 'Yes, Delete',
      onConfirm: async () => {
        setConfirmDialog(null);
        try {
          await couponApi.deleteCoupon(coupon.id || coupon.code);
          loadCoupons();
        } catch (err) {
          setNotice({
            type: 'error',
            text: getApiErrorMessage(err, 'Failed to delete coupon.'),
          });
        }
      },
    });
  };

  return (
    <div className="space-y-6">
      {/* Notice Message */}
      {notice && (
        <div
          className={`flex items-center justify-between rounded-xl border p-4 text-xs font-medium ${
            notice.type === 'error'
              ? 'border-red-200 bg-red-50 text-red-800'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          }`}
        >
          <div className="flex items-center gap-2">
            {notice.type === 'error' ? (
              <AlertCircle className="h-4 w-4 text-red-600" />
            ) : (
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            )}
            <span>{notice.text}</span>
          </div>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="p-1 rounded hover:bg-black/5 transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-3xl font-bold font-serif text-ink">Coupons & Discounts</h1>
            <span className="text-sm font-bangla text-terracotta bg-terracotta/10 px-2.5 py-0.5 rounded-full border border-terracotta/20 font-medium">
              কুপন ও ছাড়
            </span>
          </div>
          <p className="mt-1 text-xs text-muted">
            Configure promotional promo codes, percentage or fixed discounts, free shipping, and checkout restrictions.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={loadCoupons}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-line bg-paper text-ink hover:bg-linen transition-colors"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          <button
            type="button"
            onClick={() => {
              setEditingCoupon(null);
              setCouponModalOpen(true);
            }}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-terracotta text-white hover:bg-terracotta-dark shadow-sm transition-colors"
          >
            <Plus className="h-4 w-4" /> New Coupon
          </button>
        </div>
      </div>

      {/* Metrics Banner */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-line bg-paper p-4">
          <div className="flex items-center justify-between text-muted mb-1">
            <span className="text-xs font-bold uppercase tracking-wider">Total Coupons</span>
            <Tag className="h-4 w-4 text-terracotta" />
          </div>
          <p className="text-2xl font-bold text-ink">{metrics.total}</p>
          <p className="text-[11px] text-muted font-bangla mt-0.5">{metrics.active} টি সক্রিয় প্রোমো কোড</p>
        </div>

        <div className="rounded-xl border border-line bg-paper p-4">
          <div className="flex items-center justify-between text-muted mb-1">
            <span className="text-xs font-bold uppercase tracking-wider">Active Promos</span>
            <Sparkles className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="text-2xl font-bold text-emerald-700">{metrics.active}</p>
          <p className="text-[11px] text-muted mt-0.5">Ready for checkout</p>
        </div>

        <div className="rounded-xl border border-line bg-paper p-4">
          <div className="flex items-center justify-between text-muted mb-1">
            <span className="text-xs font-bold uppercase tracking-wider">Total Redemptions</span>
            <History className="h-4 w-4 text-purple-600" />
          </div>
          <p className="text-2xl font-bold text-purple-700">{metrics.totalUsages}</p>
          <p className="text-[11px] text-muted mt-0.5">Orders with discounts</p>
        </div>

        <div className="rounded-xl border border-line bg-paper p-4">
          <div className="flex items-center justify-between text-muted mb-1">
            <span className="text-xs font-bold uppercase tracking-wider">Free Delivery Promos</span>
            <Truck className="h-4 w-4 text-blue-600" />
          </div>
          <p className="text-2xl font-bold text-ink">{metrics.freeShipping}</p>
          <p className="text-[11px] text-muted mt-0.5">Shipping fee waivers</p>
        </div>
      </div>

      {/* Filter and Table Container */}
      <div className="rounded-2xl border border-line bg-paper p-4 space-y-4">
        {/* Filter Bar */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-line pb-4">
          <div className="relative min-w-[260px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search coupon by code (e.g. PUJA25)..."
              className="w-full pl-9 pr-3 py-1.5 text-xs rounded-lg border border-line bg-white placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta font-mono"
            />
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              value={discountTypeFilter}
              onChange={(e) => setDiscountTypeFilter(e.target.value)}
              className="px-3 py-1.5 text-xs rounded-lg border border-line bg-white text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
            >
              <option value="ALL">All Discount Types</option>
              <option value="PERCENTAGE">Percentage (%)</option>
              <option value="FIXED">Fixed Amount (₹)</option>
              <option value="FREE_SHIPPING">Free Shipping</option>
            </select>

            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-1.5 text-xs rounded-lg border border-line bg-white text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
            >
              <option value="ALL">All Statuses</option>
              <option value="active">Active Only</option>
              <option value="inactive">Inactive Only</option>
              <option value="expired">Expired Only</option>
            </select>
          </div>
        </div>

        {/* Coupon Table */}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-linen/50 text-muted uppercase tracking-wider font-semibold">
              <tr>
                <th className="py-3 px-4">Coupon Code</th>
                <th className="py-3 px-4">Discount Value</th>
                <th className="py-3 px-4">Order Conditions</th>
                <th className="py-3 px-4">Validity</th>
                <th className="py-3 px-4 text-center">Usages</th>
                <th className="py-3 px-4 text-center">Status</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line/60">
              {loading ? (
                <tr>
                  <td colSpan="7" className="py-12 text-center text-muted">
                    Loading promotional coupons...
                  </td>
                </tr>
              ) : coupons.length === 0 ? (
                <tr>
                  <td colSpan="7" className="py-12 text-center text-muted">
                    <Tag className="h-8 w-8 mx-auto mb-2 opacity-40" />
                    <p className="font-semibold text-ink">No coupons found</p>
                    <p className="text-[11px] mt-0.5">Click "New Coupon" to configure your first promotional discount.</p>
                  </td>
                </tr>
              ) : (
                coupons.map((coupon) => {
                  const badge = DISCOUNT_TYPE_BADGES[coupon.discount_type] || DISCOUNT_TYPE_BADGES.PERCENTAGE;
                  const BadgeIcon = badge.icon;
                  const isExpired = new Date(coupon.expiry_date) < new Date();
                  const isUpcoming = new Date(coupon.start_date) > new Date();

                  return (
                    <tr key={coupon.id} className="hover:bg-linen/30 transition-colors">
                      {/* Code */}
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-bold text-sm text-ink bg-linen px-2.5 py-1 rounded-lg border border-line">
                            {coupon.code}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleCopyCode(coupon.code)}
                            title="Copy Code"
                            className="p-1 rounded text-muted hover:text-terracotta hover:bg-paper transition-colors"
                          >
                            {copiedCode === coupon.code ? (
                              <Check className="h-3.5 w-3.5 text-emerald-600" />
                            ) : (
                              <Copy className="h-3.5 w-3.5" />
                            )}
                          </button>
                        </div>
                        {coupon.product_ids?.length > 0 || coupon.category_ids?.length > 0 ? (
                          <div className="text-[10px] text-terracotta mt-1">
                            Restricted: {coupon.product_ids?.length || 0} posters, {coupon.category_ids?.length || 0} categories
                          </div>
                        ) : (
                          <div className="text-[10px] text-muted mt-1">Applies to all store products</div>
                        )}
                      </td>

                      {/* Discount Value */}
                      <td className="py-3 px-4">
                        <div className="inline-flex items-center gap-1.5">
                          <span
                            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full font-bold text-[11px] border ${badge.color}`}
                          >
                            <BadgeIcon className="h-3 w-3" />
                            {coupon.discount_type === 'PERCENTAGE'
                              ? `${coupon.discount_value}% OFF`
                              : coupon.discount_type === 'FIXED'
                              ? `₹${coupon.discount_value} OFF`
                              : 'Free Delivery'}
                          </span>
                        </div>
                        {coupon.max_discount_amount && coupon.discount_type === 'PERCENTAGE' && (
                          <div className="text-[10px] text-muted mt-0.5">
                            Capped at ₹{coupon.max_discount_amount}
                          </div>
                        )}
                      </td>

                      {/* Order Conditions */}
                      <td className="py-3 px-4">
                        <div className="text-xs text-ink font-medium">
                          Min. Order: ₹{coupon.min_order_amount}
                        </div>
                        <div className="text-[11px] text-muted">
                          Per customer: {coupon.per_customer_limit} time{coupon.per_customer_limit > 1 ? 's' : ''}
                        </div>
                      </td>

                      {/* Validity */}
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-1.5 text-xs text-ink">
                          <Calendar className="h-3 w-3 text-muted flex-shrink-0" />
                          <span>{new Date(coupon.expiry_date).toLocaleDateString()}</span>
                        </div>
                        <div className="text-[10px] mt-0.5">
                          {isExpired ? (
                            <span className="text-red-600 font-semibold">Expired</span>
                          ) : isUpcoming ? (
                            <span className="text-amber-600 font-semibold">Upcoming</span>
                          ) : (
                            <span className="text-emerald-600 font-medium">Active now</span>
                          )}
                        </div>
                      </td>

                      {/* Usages */}
                      <td className="py-3 px-4 text-center">
                        <div className="inline-flex flex-col items-center">
                          <span className="font-semibold text-xs text-ink">
                            {coupon.usage_count || 0}
                            {coupon.usage_limit ? ` / ${coupon.usage_limit}` : ''}
                          </span>
                          <span className="text-[10px] text-muted">redemptions</span>
                        </div>
                      </td>

                      {/* Status & Quick Toggle */}
                      <td className="py-3 px-4 text-center">
                        <button
                          type="button"
                          onClick={() => handleToggleActive(coupon)}
                          disabled={togglingId === coupon.id}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-all hover:scale-105"
                          title="Click to toggle coupon active status"
                        >
                          <span
                            className={`h-2 w-2 rounded-full ${
                              coupon.is_active ? 'bg-emerald-500' : 'bg-stone-400'
                            }`}
                          />
                          <span className={coupon.is_active ? 'text-emerald-700' : 'text-stone-600'}>
                            {coupon.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </button>
                      </td>

                      {/* Actions */}
                      <td className="py-3 px-4 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {/* Usage history */}
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedCouponForUsages(coupon);
                              setUsagesModalOpen(true);
                            }}
                            title="View Usage History"
                            className="p-1.5 rounded-lg border border-line bg-paper text-muted hover:text-ink hover:bg-linen transition-colors"
                          >
                            <History className="h-3.5 w-3.5" />
                          </button>

                          {/* Edit */}
                          <button
                            type="button"
                            onClick={() => {
                              setEditingCoupon(coupon);
                              setCouponModalOpen(true);
                            }}
                            title="Edit Coupon"
                            className="p-1.5 rounded-lg border border-line bg-paper text-muted hover:text-ink hover:bg-linen transition-colors"
                          >
                            <Edit2 className="h-3.5 w-3.5" />
                          </button>

                          {/* Delete */}
                          <button
                            type="button"
                            onClick={() => handleDeleteCoupon(coupon)}
                            title="Delete Coupon"
                            className="p-1.5 rounded-lg border border-line bg-paper text-muted hover:text-red-600 hover:bg-red-50 transition-colors"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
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
      </div>

      {/* Coupon Modal */}
      {couponModalOpen && (
        <CouponModal
          coupon={editingCoupon}
          onSave={handleSaveCoupon}
          onClose={() => {
            setCouponModalOpen(false);
            setEditingCoupon(null);
          }}
        />
      )}

      {/* Usage History Modal */}
      {usagesModalOpen && selectedCouponForUsages && (
        <CouponUsagesModal
          coupon={selectedCouponForUsages}
          onClose={() => {
            setUsagesModalOpen(false);
            setSelectedCouponForUsages(null);
          }}
        />
      )}

      {/* Confirmation Dialog */}
      {confirmDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
          <div className="relative w-full max-w-md rounded-2xl border border-line bg-linen p-6 shadow-2xl">
            <div className="flex items-center gap-3 mb-4">
              <div className="p-2.5 rounded-xl bg-red-100 text-red-700">
                <AlertTriangle className="h-6 w-6" />
              </div>
              <div>
                <h3 className="text-lg font-bold font-serif text-ink">{confirmDialog.title}</h3>
                <p className="text-xs text-muted">Destructive action</p>
              </div>
            </div>
            <p className="text-xs text-muted leading-relaxed mb-6">
              {confirmDialog.message}
            </p>
            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => setConfirmDialog(null)}
                className="px-4 py-2 text-xs font-semibold rounded-lg border border-line text-muted hover:bg-paper hover:text-ink transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDialog.onConfirm}
                className="px-4 py-2 text-xs font-semibold rounded-lg bg-red-600 text-white hover:bg-red-700 transition-colors shadow-sm"
              >
                {confirmDialog.confirmLabel || 'Confirm Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
