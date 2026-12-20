import { useEffect, useMemo, useRef, useState } from 'react';
import { ImagePlus, RefreshCw, Trash2, X } from 'lucide-react';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';

const DEFAULT_CATEGORIES = [
  'Classic Cinema',
  'Literature & Poetry',
  'Vintage Kolkata',
  'Theatre & Culture',
  'Modern Bangla',
];
const MAX_IMAGE_SIZE = 20 * 1024 * 1024;
const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

export default function ProductModal({ product, categories = DEFAULT_CATEGORIES, onSave, onClose }) {
  const hasDynamicCategories = categories.some(
    (category) => typeof category !== 'string' && category?.id != null,
  );
  const dynamicCategories = hasDynamicCategories
    ? categories.filter((category) => typeof category !== 'string' && category?.id != null)
    : [];
  const legacyCategories = categories.length > 0 && !hasDynamicCategories ? categories : DEFAULT_CATEGORIES;
  const [form, setForm] = useState(() => ({
    title: product?.title || '',
    bengaliTitle: product?.bengaliTitle || '',
    description: product?.description || '',
    descriptionBn: product?.descriptionBn || '',
    sku: product?.sku || '',
    tags: product?.tags || '',
    category: product?.category || DEFAULT_CATEGORIES[0],
    categoryFk: product?.categoryFk ?? (product ? '' : dynamicCategories[0]?.id ?? ''),
    basePrice: product?.basePrice ?? '',
    mrp: product?.mrp ?? '',
    costPrice: product?.costPrice ?? '',
    stock: product?.stock ?? '',
    lowStockThreshold: product?.lowStockThreshold ?? 5,
    isActive: product?.isActive ?? true,
    isFeatured: product?.isFeatured ?? false,
    isNewArrival: product?.isNewArrival ?? false,
    isBestSeller: product?.isBestSeller ?? false,
    imageAlt: product?.imageAlt || '',
  }));

  // EXACTLY ONE IMAGE management: upload, preview, replacement, removal
  const [preview, setPreview] = useState(product?.image || '');
  const [imageFile, setImageFile] = useState(null);
  const [imageRemoved, setImageRemoved] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const fileRef = useRef(null);

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape' && !saving) onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose, saving]);

  useEffect(() => {
    return () => {
      if (preview && preview.startsWith('blob:')) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  const set = (key) => (event) => {
    const value = event.target.value;
    setForm((current) => ({ ...current, [key]: value }));
    setFieldErrors((current) => ({ ...current, [key]: undefined }));
  };

  const setCheckbox = (key) => (event) => {
    const checked = event.target.checked;
    setForm((current) => ({ ...current, [key]: checked }));
  };

  const pickImage = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError('');
    if (!IMAGE_TYPES.includes(file.type)) {
      setError('Choose a JPG, PNG, or WebP image.');
      event.target.value = '';
      return;
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setError('The image must be 20 MB or smaller.');
      event.target.value = '';
      return;
    }
    if (preview && preview.startsWith('blob:')) {
      URL.revokeObjectURL(preview);
    }
    setImageFile(file);
    setImageRemoved(false);
    setPreview(URL.createObjectURL(file));
    setFieldErrors((current) => ({ ...current, image: undefined }));
  };

  const handleRemoveImage = () => {
    if (preview && preview.startsWith('blob:')) {
      URL.revokeObjectURL(preview);
    }
    setImageFile(null);
    setPreview('');
    setImageRemoved(true);
    if (fileRef.current) fileRef.current.value = '';
  };

  // Discount and Profit calculations
  const { discountPct, profitMargin } = useMemo(() => {
    const price = Number(form.basePrice);
    const mrp = Number(form.mrp);
    const cost = Number(form.costPrice);

    let discount = null;
    if (Number.isFinite(price) && Number.isFinite(mrp) && mrp > 0 && price < mrp) {
      discount = Math.round(((mrp - price) / mrp) * 100);
    }

    let profit = null;
    if (Number.isFinite(price) && Number.isFinite(cost) && cost > 0) {
      profit = price - cost;
    }

    return { discountPct: discount, profitMargin: profit };
  }, [form.basePrice, form.mrp, form.costPrice]);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setFieldErrors({});

    const price = Number(form.basePrice);
    const stock = Number(form.stock);
    const threshold = Number(form.lowStockThreshold);
    const validationErrors = {};

    if (!form.title.trim()) validationErrors.title = 'English title is required.';
    if (!Number.isFinite(price) || price <= 0) validationErrors.base_price = 'Enter a selling price greater than zero.';
    if (!Number.isInteger(stock) || stock < 0) validationErrors.stock = 'Stock must be a non-negative whole number.';
    if (!Number.isInteger(threshold) || threshold < 0) validationErrors.low_stock_threshold = 'Threshold must be 0 or more.';
    if (!product && !imageFile && !preview) validationErrors.image = 'Upload a product image (exactly one required).';

    if (form.mrp) {
      const mrpNum = Number(form.mrp);
      if (!Number.isFinite(mrpNum) || mrpNum <= 0) validationErrors.mrp = 'MRP must be greater than zero.';
    }
    if (form.costPrice) {
      const costNum = Number(form.costPrice);
      if (!Number.isFinite(costNum) || costNum <= 0) validationErrors.cost_price = 'Cost price must be greater than zero.';
    }
    if (hasDynamicCategories && !form.categoryFk) {
      validationErrors.category_fk = 'Choose a category.';
    }

    if (Object.keys(validationErrors).length) {
      setFieldErrors(validationErrors);
      return;
    }

    setSaving(true);
    try {
      await onSave({
        title: form.title.trim(),
        bengaliTitle: form.bengaliTitle.trim(),
        description: form.description.trim(),
        descriptionBn: form.descriptionBn.trim(),
        sku: form.sku.trim(),
        tags: form.tags.trim(),
        category: form.category,
        categoryFk: form.categoryFk,
        basePrice: form.basePrice,
        mrp: form.mrp === '' ? null : form.mrp,
        costPrice: form.costPrice === '' ? null : form.costPrice,
        stock: form.stock,
        lowStockThreshold: form.lowStockThreshold,
        isActive: form.isActive,
        isFeatured: form.isFeatured,
        isNewArrival: form.isNewArrival,
        isBestSeller: form.isBestSeller,
        imageAlt: form.imageAlt.trim(),
        imageFile: imageFile || undefined,
        imageRemoved,
      });
    } catch (saveError) {
      setFieldErrors(getApiFieldErrors(saveError));
      setError(getApiErrorMessage(saveError, 'Could not save this product.'));
    } finally {
      setSaving(false);
    }
  };

  const fieldError = (key) => fieldErrors[key] && (
    <p className="mt-1 text-xs text-danger" role="alert">{fieldErrors[key]}</p>
  );

  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4 overflow-y-auto" role="dialog" aria-modal="true" aria-label={product ? 'Edit poster' : 'Add poster'}>
      <div className="fixed inset-0 animate-fadeIn bg-ink/50" onClick={() => !saving && onClose()} />
      <form onSubmit={submit} className="relative max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-line bg-linen p-6 shadow-float sm:p-8 my-auto">
        <div className="mb-6 flex items-center justify-between border-b border-line pb-4">
          <div>
            <h2 className="text-2xl sm:text-3xl">{product ? 'Edit poster' : 'Add a new poster'}</h2>
            <p className="text-xs text-muted mt-0.5">Manage poster details, pricing, inventory, and single image.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" disabled={saving} className="text-muted hover:text-ink"><X size={22} /></button>
        </div>

        {error && (
          <div className="mb-5 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
            {error}
          </div>
        )}

        <div className="grid gap-6 md:grid-cols-[220px_1fr]">
          {/* CRITICAL IMAGE COLUMN: Exactly ONE image */}
          <div className="flex flex-col gap-3">
            <div>
              <span className="label">Poster Image (Single)</span>
              <p className="text-[11px] text-muted mb-2">Each poster has exactly one image. Max 20 MB (JPG, PNG, WebP).</p>

              {preview ? (
                <div className="relative aspect-[3/4] w-full overflow-hidden rounded-lg border border-line bg-white shadow-xs group">
                  <img src={preview} alt={form.imageAlt || form.title || 'Poster preview'} className="h-full w-full object-cover" />
                  <div className="absolute inset-0 bg-ink/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center gap-2 p-2">
                    <button
                      type="button"
                      onClick={() => fileRef.current?.click()}
                      className="rounded bg-white/90 p-2 text-ink hover:bg-white text-xs font-semibold flex items-center gap-1 shadow"
                      title="Replace image"
                    >
                      <RefreshCw size={14} /> Replace
                    </button>
                    <button
                      type="button"
                      onClick={handleRemoveImage}
                      className="rounded bg-red-600/90 p-2 text-white hover:bg-red-600 text-xs font-semibold flex items-center gap-1 shadow"
                      title="Remove image"
                    >
                      <Trash2 size={14} /> Remove
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => fileRef.current?.click()}
                  className="relative grid aspect-[3/4] w-full place-items-center overflow-hidden rounded-lg border-2 border-dashed border-line bg-white text-center text-muted hover:border-terracotta transition-colors"
                >
                  <span className="px-3 text-xs">
                    <ImagePlus className="mx-auto mb-2 text-terracotta" size={28} />
                    Click to upload single image<br />
                    JPG, PNG, or WebP
                  </span>
                </button>
              )}

              <input
                ref={fileRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="sr-only"
                onChange={pickImage}
                aria-label="Upload poster image"
              />
              {fieldError('image')}
            </div>

            {preview && (
              <div className="flex gap-2 text-xs">
                <button
                  type="button"
                  onClick={() => fileRef.current?.click()}
                  className="btn btn-outline btn-sm flex-1 !h-8 text-xs"
                >
                  <RefreshCw size={13} /> Replace
                </button>
                <button
                  type="button"
                  onClick={handleRemoveImage}
                  className="btn btn-outline btn-sm !h-8 text-xs text-danger hover:border-danger"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            )}

            <div>
              <label className="label" htmlFor="imageAlt">Image Alt Text</label>
              <input
                id="imageAlt"
                className="field text-xs !h-9"
                value={form.imageAlt}
                onChange={set('imageAlt')}
                placeholder="Accessibility description"
              />
            </div>
          </div>

          {/* MAIN FORM FIELDS */}
          <div className="grid content-start gap-4 sm:grid-cols-2">
            {/* Titles */}
            <div>
              <label className="label" htmlFor="title">English Name / Title *</label>
              <input
                id="title"
                required
                className="field"
                value={form.title}
                onChange={set('title')}
                placeholder="e.g. Nayak - The Hero"
              />
              {fieldError('title')}
            </div>
            <div>
              <label className="label" htmlFor="bengaliTitle">Bengali Name / Title</label>
              <input
                id="bengaliTitle"
                className="field font-bangla"
                value={form.bengaliTitle}
                onChange={set('bengaliTitle')}
                placeholder="e.g. নায়ক"
              />
              {fieldError('bengali_title')}
            </div>

            {/* SKU and Category */}
            <div>
              <label className="label" htmlFor="sku">SKU</label>
              <input
                id="sku"
                className="field font-mono text-xs uppercase"
                value={form.sku}
                onChange={set('sku')}
                placeholder="e.g. PST-CIN-001"
              />
              {fieldError('sku')}
            </div>
            <div>
              <label className="label" htmlFor="category">Category *</label>
              <select
                id="category"
                className="field"
                value={hasDynamicCategories ? String(form.categoryFk || '') : form.category}
                onChange={hasDynamicCategories
                  ? (event) => {
                    setForm((current) => ({ ...current, categoryFk: event.target.value }));
                    setFieldErrors((current) => ({ ...current, category_fk: undefined }));
                  }
                  : set('category')}
              >
                {hasDynamicCategories
                  ? (
                    <>
                      <option value="">Select a category</option>
                      {dynamicCategories.map((category) => (
                        <option key={category.id} value={String(category.id)}>{category.name_en}</option>
                      ))}
                    </>
                  )
                  : legacyCategories.map((category) => (
                    <option key={category} value={category}>{category}</option>
                  ))}
              </select>
              {fieldError(hasDynamicCategories ? 'category_fk' : 'category')}
            </div>

            {/* Tags */}
            <div className="sm:col-span-2">
              <label className="label" htmlFor="tags">Tags (comma separated)</label>
              <input
                id="tags"
                className="field"
                value={form.tags}
                onChange={set('tags')}
                placeholder="e.g. satyajit ray, uttams kumar, vintage cinema, black and white"
              />
              {fieldError('tags')}
            </div>

            {/* PRICING SECTION */}
            <div className="sm:col-span-2 pt-2 border-t border-line/60">
              <p className="text-xs font-bold uppercase tracking-wider text-muted mb-2">Pricing & Margins (₹ INR)</p>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="label" htmlFor="basePrice">Selling Price *</label>
                  <input
                    id="basePrice"
                    type="number"
                    min="0.01"
                    step="0.01"
                    required
                    className="field"
                    value={form.basePrice}
                    onChange={set('basePrice')}
                    placeholder="499.00"
                  />
                  {fieldError('base_price')}
                </div>
                <div>
                  <label className="label" htmlFor="mrp">MRP (Original)</label>
                  <input
                    id="mrp"
                    type="number"
                    min="0.01"
                    step="0.01"
                    className="field"
                    value={form.mrp}
                    onChange={set('mrp')}
                    placeholder="799.00"
                  />
                  {fieldError('mrp')}
                </div>
                <div>
                  <label className="label" htmlFor="costPrice">Cost Price (Internal)</label>
                  <input
                    id="costPrice"
                    type="number"
                    min="0.01"
                    step="0.01"
                    className="field"
                    value={form.costPrice}
                    onChange={set('costPrice')}
                    placeholder="180.00"
                  />
                  {fieldError('cost_price')}
                </div>
              </div>

              {/* Real-time Discount & Profit preview */}
              {(discountPct !== null || profitMargin !== null) && (
                <div className="mt-2.5 flex flex-wrap gap-2 text-xs">
                  {discountPct !== null && (
                    <span className="inline-flex items-center gap-1 rounded bg-emerald-100 text-emerald-800 px-2.5 py-1 font-semibold">
                      Discount: {discountPct}% OFF
                    </span>
                  )}
                  {profitMargin !== null && (
                    <span className={`inline-flex items-center gap-1 rounded px-2.5 py-1 font-semibold ${profitMargin >= 0 ? 'bg-blue-100 text-blue-800' : 'bg-red-100 text-red-800'}`}>
                      Estimated Profit: ₹{profitMargin.toFixed(2)}
                    </span>
                  )}
                </div>
              )}
            </div>

            {/* INVENTORY SECTION */}
            <div className="sm:col-span-2 pt-2 border-t border-line/60">
              <p className="text-xs font-bold uppercase tracking-wider text-muted mb-2">Inventory</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="label" htmlFor="stock">Stock Quantity *</label>
                  <input
                    id="stock"
                    type="number"
                    min="0"
                    step="1"
                    required
                    className="field"
                    value={form.stock}
                    onChange={set('stock')}
                    placeholder="25"
                  />
                  {fieldError('stock')}
                </div>
                <div>
                  <label className="label" htmlFor="lowStockThreshold">Low-Stock Alert Threshold</label>
                  <input
                    id="lowStockThreshold"
                    type="number"
                    min="0"
                    step="1"
                    className="field"
                    value={form.lowStockThreshold}
                    onChange={set('lowStockThreshold')}
                    placeholder="5"
                  />
                  {fieldError('low_stock_threshold')}
                </div>
              </div>
            </div>

            {/* STATUS & MERCHANDISING OPTIONS */}
            <div className="sm:col-span-2 pt-2 border-t border-line/60">
              <p className="text-xs font-bold uppercase tracking-wider text-muted mb-2">Visibility & Badges</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-3">
                <div>
                  <label className="label" htmlFor="isActive">Storefront Status</label>
                  <select
                    id="isActive"
                    className="field"
                    value={String(form.isActive)}
                    onChange={(event) => {
                      setForm((current) => ({ ...current, isActive: event.target.value === 'true' }));
                    }}
                  >
                    <option value="true">Active — visible in store</option>
                    <option value="false">Inactive — hidden from store</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap gap-4 pt-1">
                <label className="inline-flex items-center gap-2 text-sm text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                    checked={form.isFeatured}
                    onChange={setCheckbox('isFeatured')}
                  />
                  <span className="font-medium">Featured Product</span>
                </label>
                <label className="inline-flex items-center gap-2 text-sm text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                    checked={form.isNewArrival}
                    onChange={setCheckbox('isNewArrival')}
                  />
                  <span className="font-medium">New Arrival</span>
                </label>
                <label className="inline-flex items-center gap-2 text-sm text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                    checked={form.isBestSeller}
                    onChange={setCheckbox('isBestSeller')}
                  />
                  <span className="font-medium">Best Seller</span>
                </label>
              </div>
            </div>

            {/* DESCRIPTIONS */}
            <div className="sm:col-span-2 pt-2 border-t border-line/60">
              <p className="text-xs font-bold uppercase tracking-wider text-muted mb-2">Descriptions</p>
              <div className="space-y-3">
                <div>
                  <label className="label" htmlFor="description">English Description</label>
                  <textarea
                    id="description"
                    rows="3"
                    className="field"
                    value={form.description}
                    onChange={set('description')}
                    placeholder="Story, printing details, paper texture..."
                  />
                  {fieldError('description')}
                </div>
                <div>
                  <label className="label" htmlFor="descriptionBn">Bengali Description</label>
                  <textarea
                    id="descriptionBn"
                    rows="2"
                    className="field font-bangla"
                    value={form.descriptionBn}
                    onChange={set('descriptionBn')}
                    placeholder="পোস্টারটির প্রেক্ষাপট, শিল্পীর ভাবনা..."
                  />
                  {fieldError('description_bn')}
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="mt-8 flex items-center justify-end gap-3 border-t border-line pt-4">
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? 'Saving…' : product ? 'Save changes' : 'Add poster'}
          </button>
        </div>
      </form>
    </div>
  );
}
