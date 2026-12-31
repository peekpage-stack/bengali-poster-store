import { useEffect, useState } from 'react';
import {
  Calendar,
  Check,
  FolderTree,
  Package,
  Percent,
  Search,
  Sparkles,
  Truck,
  X,
} from 'lucide-react';
import couponApi from '../services/couponApi';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';

const DISCOUNT_TYPES = [
  { value: 'PERCENTAGE', label: 'Percentage (%)', desc: 'Deduct percentage off eligible items' },
  { value: 'FIXED', label: 'Fixed Amount (₹)', desc: 'Deduct a flat rupee amount off cart total' },
  { value: 'FREE_SHIPPING', label: 'Free Shipping', desc: 'Waives standard delivery charges' },
];

export default function CouponModal({ coupon, onSave, onClose }) {
  // Convert ISO date strings to datetime-local values (YYYY-MM-DDTHH:mm)
  const formatDatetimeLocal = (isoString) => {
    if (!isoString) return '';
    try {
      const d = new Date(isoString);
      return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
        .toISOString()
        .slice(0, 16);
    } catch {
      return '';
    }
  };

  const defaultStart = () => {
    const now = new Date();
    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  };

  const defaultExpiry = () => {
    const now = new Date();
    now.setDate(now.getDate() + 30);
    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  };

  const [form, setForm] = useState(() => ({
    code: coupon?.code || '',
    description: coupon?.description || '',
    discount_type: coupon?.discount_type || 'PERCENTAGE',
    discount_value: coupon?.discount_value ?? '10.00',
    min_order_amount: coupon?.min_order_amount ?? '0.00',
    min_quantity: coupon?.min_quantity ?? 0,
    max_discount_amount: coupon?.max_discount_amount ?? '',
    first_order_only: Boolean(coupon?.first_order_only),
    product_type_scope: coupon?.product_type_scope || 'ALL',
    start_date: formatDatetimeLocal(coupon?.start_date) || defaultStart(),
    expiry_date: formatDatetimeLocal(coupon?.expiry_date) || defaultExpiry(),
    usage_limit: coupon?.usage_limit ?? '',
    per_customer_limit: coupon?.per_customer_limit ?? 1,
    is_active: coupon?.is_active ?? true,
    product_ids: coupon?.product_ids || [],
    category_ids: coupon?.category_ids || [],
    merchandise_ids: coupon?.merchandise_ids || [],
    merchandise_category_ids: coupon?.merchandise_category_ids || [],
  }));

  const [catalogOptions, setCatalogOptions] = useState({
    products: [], categories: [], merchandise: [], merchandiseCategories: [],
  });
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [productSearch, setProductSearch] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape' && !saving) onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose, saving]);

  useEffect(() => {
    let isMounted = true;
    async function loadOptions() {
      setLoadingOptions(true);
      try {
        const opts = await couponApi.getCatalogOptions();
        if (isMounted) setCatalogOptions(opts);
      } catch {
        // Continue without options
      } finally {
        if (isMounted) setLoadingOptions(false);
      }
    }
    loadOptions();
    return () => {
      isMounted = false;
    };
  }, []);

  const set = (key) => (e) => {
    const val = e.target.value;
    setForm((curr) => ({ ...curr, [key]: val }));
    setFieldErrors((curr) => ({ ...curr, [key]: undefined }));
  };

  const setCode = (e) => {
    const val = e.target.value.toUpperCase().replace(/\s+/g, '');
    setForm((curr) => ({ ...curr, code: val }));
    setFieldErrors((curr) => ({ ...curr, code: undefined }));
  };

  const toggleCategory = (catId) => {
    setForm((curr) => {
      const exists = curr.category_ids.includes(catId);
      return {
        ...curr,
        category_ids: exists
          ? curr.category_ids.filter((id) => id !== catId)
          : [...curr.category_ids, catId],
      };
    });
  };

  const toggleProduct = (prodId) => {
    setForm((curr) => {
      const exists = curr.product_ids.includes(prodId);
      return {
        ...curr,
        product_ids: exists
          ? curr.product_ids.filter((id) => id !== prodId)
          : [...curr.product_ids, prodId],
      };
    });
  };

  const toggleMerchCategory = (catId) => {
    setForm((curr) => {
      const exists = curr.merchandise_category_ids.includes(catId);
      return {
        ...curr,
        merchandise_category_ids: exists
          ? curr.merchandise_category_ids.filter((id) => id !== catId)
          : [...curr.merchandise_category_ids, catId],
      };
    });
  };

  const toggleMerch = (merchId) => {
    setForm((curr) => {
      const exists = curr.merchandise_ids.includes(merchId);
      return {
        ...curr,
        merchandise_ids: exists
          ? curr.merchandise_ids.filter((id) => id !== merchId)
          : [...curr.merchandise_ids, merchId],
      };
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setFieldErrors({});

    if (!form.code.trim()) {
      setFieldErrors({ code: 'Coupon code is required.' });
      return;
    }

    if (form.discount_type !== 'FREE_SHIPPING' && (!form.discount_value || Number(form.discount_value) <= 0)) {
      setFieldErrors({ discount_value: 'Discount value must be greater than zero.' });
      return;
    }

    if (new Date(form.start_date) >= new Date(form.expiry_date)) {
      setFieldErrors({ expiry_date: 'Expiry date must be after start date.' });
      return;
    }

    setSaving(true);
    try {
      const payload = {
        code: form.code.trim(),
        description: form.description.trim(),
        discount_type: form.discount_type,
        discount_value: form.discount_type === 'FREE_SHIPPING' ? '0.00' : String(form.discount_value),
        min_order_amount: String(form.min_order_amount || '0.00'),
        min_quantity: Math.max(0, Number(form.min_quantity) || 0),
        max_discount_amount: form.max_discount_amount ? String(form.max_discount_amount) : null,
        first_order_only: Boolean(form.first_order_only),
        product_type_scope: form.product_type_scope || 'ALL',
        start_date: new Date(form.start_date).toISOString(),
        expiry_date: new Date(form.expiry_date).toISOString(),
        usage_limit: form.usage_limit ? Number(form.usage_limit) : null,
        per_customer_limit: Number(form.per_customer_limit) || 1,
        is_active: form.is_active,
        product_ids: form.product_ids,
        category_ids: form.category_ids,
        merchandise_ids: form.merchandise_ids,
        merchandise_category_ids: form.merchandise_category_ids,
      };

      await onSave(payload, coupon?.id || coupon?.code);
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to save coupon.'));
      setFieldErrors(getApiFieldErrors(err));
    } finally {
      setSaving(false);
    }
  };

  const filteredProducts = catalogOptions.products.filter((p) => {
    if (!productSearch.trim()) return true;
    const q = productSearch.toLowerCase();
    return (
      (p.title || '').toLowerCase().includes(q) ||
      (p.bengali_title || '').includes(q) ||
      (p.sku || '').toLowerCase().includes(q)
    );
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
      <div className="relative w-full max-w-3xl rounded-2xl border border-line bg-linen shadow-2xl flex flex-col max-h-[92vh]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-line px-6 py-4 flex-shrink-0">
          <div>
            <h2 className="text-xl font-bold font-serif text-ink">
              {coupon ? 'Edit Coupon' : 'Create New Coupon'}
            </h2>
            <p className="text-xs text-muted font-bangla">
              {coupon ? 'কুপন কোড ও ছাড়ের শর্তাবলী সম্পাদনা' : 'নতুন প্রোমো কোড ও ডিসকাউন্ট পলিসি তৈরি করুন'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-muted hover:bg-paper hover:text-ink transition-colors"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="p-6 space-y-6 overflow-y-auto flex-1 min-h-0">
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">
              {error}
            </div>
          )}

          {/* Section 1: Code and Discount Type */}
          <div className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-muted flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-terracotta" /> Core Coupon Details
            </h3>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Coupon Code <span className="text-terracotta">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={form.code}
                  onChange={setCode}
                  placeholder="e.g. PUJA25, BENGAL10"
                  className="w-full font-mono uppercase font-bold tracking-wider rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                />
                {fieldErrors.code && <p className="mt-1 text-xs text-red-600">{fieldErrors.code}</p>}
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Discount Type <span className="text-terracotta">*</span>
                </label>
                <select
                  value={form.discount_type}
                  onChange={set('discount_type')}
                  className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                >
                  {DISCOUNT_TYPES.map((dt) => (
                    <option key={dt.value} value={dt.value}>
                      {dt.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Discount Value and Max Cap */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {form.discount_type !== 'FREE_SHIPPING' ? (
                <div>
                  <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                    {form.discount_type === 'PERCENTAGE' ? 'Discount Percentage (%)' : 'Discount Amount (₹)'}{' '}
                    <span className="text-terracotta">*</span>
                  </label>
                  <div className="relative">
                    <input
                      type="number"
                      step="0.01"
                      min="0.01"
                      max={form.discount_type === 'PERCENTAGE' ? '100' : '99999'}
                      required
                      value={form.discount_value}
                      onChange={set('discount_value')}
                      placeholder={form.discount_type === 'PERCENTAGE' ? '10' : '100'}
                      className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                    />
                    <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-bold text-muted">
                      {form.discount_type === 'PERCENTAGE' ? '%' : '₹'}
                    </span>
                  </div>
                  {fieldErrors.discount_value && (
                    <p className="mt-1 text-xs text-red-600">{fieldErrors.discount_value}</p>
                  )}
                </div>
              ) : (
                <div className="p-3 rounded-lg border border-line bg-paper flex items-center gap-2 text-xs text-muted">
                  <Truck className="h-4 w-4 text-emerald-600 flex-shrink-0" />
                  <span>Free shipping will automatically waive the delivery fee.</span>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Min. Order Amount (₹)
                </label>
                <div className="relative">
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={form.min_order_amount}
                    onChange={set('min_order_amount')}
                    placeholder="0.00"
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                  />
                  <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-bold text-muted">₹</span>
                </div>
                {fieldErrors.min_order_amount && (
                  <p className="mt-1 text-xs text-red-600">{fieldErrors.min_order_amount}</p>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Max. Discount Cap (₹)
                </label>
                <div className="relative">
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    value={form.max_discount_amount}
                    onChange={set('max_discount_amount')}
                    placeholder="Optional cap (e.g. 200)"
                    className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                  />
                  <span className="absolute right-3 top-1/2 -translate-y-1/2 text-xs font-bold text-muted">₹</span>
                </div>
                {fieldErrors.max_discount_amount && (
                  <p className="mt-1 text-xs text-red-600">{fieldErrors.max_discount_amount}</p>
                )}
              </div>
            </div>
          </div>

          {/* Section 2: Validity and Limits */}
          <div className="space-y-4 pt-4 border-t border-line/60">
            <h3 className="text-xs font-bold uppercase tracking-wider text-muted flex items-center gap-2">
              <Calendar className="h-4 w-4 text-emerald-600" /> Validity Period & Limits
            </h3>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Start Date & Time <span className="text-terracotta">*</span>
                </label>
                <input
                  type="datetime-local"
                  required
                  value={form.start_date}
                  onChange={set('start_date')}
                  className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                />
                {fieldErrors.start_date && (
                  <p className="mt-1 text-xs text-red-600">{fieldErrors.start_date}</p>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Expiry Date & Time <span className="text-terracotta">*</span>
                </label>
                <input
                  type="datetime-local"
                  required
                  value={form.expiry_date}
                  onChange={set('expiry_date')}
                  className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                />
                {fieldErrors.expiry_date && (
                  <p className="mt-1 text-xs text-red-600">{fieldErrors.expiry_date}</p>
                )}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Total Usage Limit
                </label>
                <input
                  type="number"
                  min="1"
                  value={form.usage_limit}
                  onChange={set('usage_limit')}
                  placeholder="Unlimited if empty"
                  className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                />
                <p className="text-[11px] text-muted mt-0.5">Maximum total times this coupon can be redeemed.</p>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Per-Customer Limit <span className="text-terracotta">*</span>
                </label>
                <input
                  type="number"
                  min="1"
                  required
                  value={form.per_customer_limit}
                  onChange={set('per_customer_limit')}
                  className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                />
                <p className="text-[11px] text-muted mt-0.5">Max redemptions allowed per customer account.</p>
              </div>
            </div>
          </div>

          {/* Section 3: Restrictions */}
          <div className="space-y-4 pt-4 border-t border-line/60">
            <h3 className="text-xs font-bold uppercase tracking-wider text-muted flex items-center gap-2">
              <FolderTree className="h-4 w-4 text-amber-600" /> Category & Product Restrictions
            </h3>
            <p className="text-xs text-muted">
              Leave empty to apply coupon to <strong>all store products</strong>. If selected, discount applies only to eligible items.
            </p>

            {/* Category Restrictions */}
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                Eligible Categories ({form.category_ids.length} selected)
              </label>
              <div className="flex flex-wrap gap-2">
                {catalogOptions.categories.map((cat) => {
                  const isSelected = form.category_ids.includes(cat.id);
                  return (
                    <button
                      key={cat.id}
                      type="button"
                      onClick={() => toggleCategory(cat.id)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                        isSelected
                          ? 'border-terracotta bg-terracotta text-white shadow-xs'
                          : 'border-line bg-paper text-ink hover:bg-linen'
                      }`}
                    >
                      {isSelected && <Check className="h-3 w-3" />}
                      <span>{cat.name_en}</span>
                      <span className="font-bangla opacity-80">({cat.name_bn})</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Product Restrictions */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted">
                  Eligible Posters ({form.product_ids.length} selected)
                </label>
                <div className="relative w-48">
                  <Search className="absolute left-2 top-1/2 -translate-y-1/2 h-3 w-3 text-muted" />
                  <input
                    type="text"
                    value={productSearch}
                    onChange={(e) => setProductSearch(e.target.value)}
                    placeholder="Filter catalog..."
                    className="w-full pl-7 pr-2 py-1 text-xs rounded-lg border border-line bg-paper placeholder:text-muted/60 focus:border-terracotta focus:outline-none"
                  />
                </div>
              </div>

              <div className="max-h-44 overflow-y-auto border border-line rounded-xl bg-paper p-2 space-y-1">
                {filteredProducts.slice(0, 50).map((prod) => {
                  const isSelected = form.product_ids.includes(prod.id);
                  return (
                    <div
                      key={prod.id}
                      onClick={() => toggleProduct(prod.id)}
                      className={`flex items-center justify-between p-2 rounded-lg text-xs cursor-pointer transition-colors ${
                        isSelected
                          ? 'bg-terracotta/10 border border-terracotta/30 text-ink'
                          : 'hover:bg-linen/60 text-muted hover:text-ink'
                      }`}
                    >
                      <div className="flex items-center gap-2 truncate">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => {}}
                          className="h-3.5 w-3.5 rounded border-line text-terracotta focus:ring-terracotta"
                        />
                        <span className="font-medium text-ink truncate">{prod.title}</span>
                        <span className="font-bangla text-[11px] text-muted truncate">
                          {prod.bengali_title}
                        </span>
                      </div>
                      <span className="font-mono text-[11px] text-muted flex-shrink-0">₹{prod.base_price}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Section 4: Product Scope, Description, First Order & Merchandise */}
          <div className="space-y-4 pt-4 border-t border-line/60">
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Description (shown at checkout)
                </label>
                <input
                  type="text"
                  value={form.description}
                  onChange={set('description')}
                  placeholder="e.g. Festive 10% off eligible prints"
                  className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Product Type Scope
                </label>
                <select
                  value={form.product_type_scope}
                  onChange={set('product_type_scope')}
                  className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none"
                >
                  <option value="ALL">All Products (Posters &amp; Merchandise)</option>
                  <option value="POSTER">Posters Only</option>
                  <option value="MERCHANDISE">Merchandise Only</option>
                </select>
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-3 items-center">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                  Minimum Eligible Quantity
                </label>
                <input
                  type="number"
                  min="0"
                  value={form.min_quantity}
                  onChange={set('min_quantity')}
                  className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none"
                />
              </div>
              <label className="inline-flex items-center gap-2 cursor-pointer text-sm text-ink pt-4">
                <input
                  type="checkbox"
                  checked={form.first_order_only}
                  onChange={(e) => setForm((c) => ({ ...c, first_order_only: e.target.checked }))}
                  className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                />
                <span>First-order-only coupon</span>
              </label>
            </div>

            {(catalogOptions.merchandiseCategories || []).length > 0 && (
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                  Eligible Merchandise Categories ({form.merchandise_category_ids.length} selected)
                </label>
                <div className="flex flex-wrap gap-2">
                  {catalogOptions.merchandiseCategories.map((mc) => {
                    const isSelected = form.merchandise_category_ids.includes(mc.id);
                    return (
                      <button
                        key={mc.id}
                        type="button"
                        onClick={() => toggleMerchCategory(mc.id)}
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                          isSelected
                            ? 'border-terracotta bg-terracotta text-white shadow-xs'
                            : 'border-line bg-paper text-ink hover:bg-linen'
                        }`}
                      >
                        {isSelected && <Check className="h-3 w-3" />}
                        <span>{mc.name}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {(catalogOptions.merchandise || []).length > 0 && (
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-2">
                  Eligible Merchandise Products ({form.merchandise_ids.length} selected)
                </label>
                <div className="max-h-36 overflow-y-auto border border-line rounded-xl bg-paper p-2 space-y-1">
                  {catalogOptions.merchandise.slice(0, 50).map((m) => {
                    const isSelected = form.merchandise_ids.includes(m.id);
                    return (
                      <div
                        key={m.id}
                        onClick={() => toggleMerch(m.id)}
                        className={`flex items-center justify-between p-2 rounded-lg text-xs cursor-pointer transition-colors ${
                          isSelected
                            ? 'bg-terracotta/10 border border-terracotta/30 text-ink'
                            : 'hover:bg-linen/60 text-muted hover:text-ink'
                        }`}
                      >
                        <div className="flex items-center gap-2 truncate">
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => {}}
                            className="h-3.5 w-3.5 rounded border-line text-terracotta focus:ring-terracotta"
                          />
                          <span className="font-medium text-ink truncate">{m.title}</span>
                          <span className="text-[10px] font-mono text-muted">{m.sku}</span>
                        </div>
                        <span className="font-mono text-[11px] text-muted flex-shrink-0">₹{m.selling_price}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {/* Section 5: Active Toggle */}
          <div className="pt-4 border-t border-line/60">
            <label className="inline-flex items-center gap-2 cursor-pointer text-sm text-ink">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm((c) => ({ ...c, is_active: e.target.checked }))}
                className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
              />
              <span className="font-medium">Active (Coupon can be redeemed during checkout)</span>
            </label>
          </div>

          {/* Actions */}
          <div className="flex items-center justify-end gap-3 pt-4 border-t border-line">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="px-4 py-2 text-sm font-medium rounded-lg border border-line text-muted hover:bg-paper hover:text-ink transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2 text-sm font-medium rounded-lg bg-terracotta text-white hover:bg-terracotta-dark shadow-sm transition-colors disabled:opacity-50"
            >
              {saving ? 'Saving...' : coupon ? 'Save Changes' : 'Create Coupon'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
