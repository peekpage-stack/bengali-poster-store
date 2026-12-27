import { useEffect, useRef, useState } from 'react';
import { ImagePlus, Layers, Sparkles, Trash2, X } from 'lucide-react';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';
import { adminProductsApi } from '../services/productManagementApi';

const DEFAULT_BUNDLE_SIZES = ['A5', 'A4', 'A3'];

const RULE_TYPES = [
  { value: 'MANUAL', label: 'Manual Product Selection', bn: 'হাতে বাছাই করা পণ্য', desc: 'Handpick specific posters and reorder them manually.' },
  { value: 'BEST_SELLERS', label: 'Best Sellers (Automatic)', bn: 'সর্বোচ্চ বিক্রীত পোস্টার', desc: 'Automatically matches posters flagged as Best Sellers or highest sales.' },
  { value: 'NEW_ARRIVALS', label: 'New Arrivals (Automatic)', bn: 'নতুন আগমন', desc: 'Automatically matches newest poster additions.' },
  { value: 'TRENDING', label: 'Trending (Automatic)', bn: 'ট্রেন্ডিং কালেকশন', desc: 'Matches featured and trending tags.' },
  { value: 'FESTIVAL_SPECIAL', label: 'Festival Special (Automatic)', bn: 'উৎসব স্পেশাল', desc: 'Matches posters with festival tags (Durga Puja, Pohela Boishakh, etc.).' },
  { value: 'LIMITED_EDITION', label: 'Limited Edition (Automatic)', bn: 'সীমিত সংস্করণ', desc: 'Matches posters tagged as limited editions.' },
  { value: 'TAG_MATCH', label: 'Tag Match (Custom Rule)', bn: 'নির্দিষ্ট ট্যাগ ভিত্তিক', desc: 'Matches posters containing a specific custom tag keyword.' },
];

export default function CollectionModal({ collection, onSave, onClose }) {
  const [form, setForm] = useState(() => ({
    name_en: collection?.name_en || '',
    name_bn: collection?.name_bn || '',
    slug: collection?.slug || '',
    description: collection?.description || '',
    bundle_description: collection?.bundle_description || '',
    rule_type: collection?.rule_type || 'MANUAL',
    rule_value: collection?.rule_value || '',
    display_order: collection?.display_order ?? 0,
    discount_percent: collection?.discount_percent ?? '',
    is_active: collection?.is_active ?? true,
    is_featured: collection?.is_featured ?? false,
    show_on_home: collection?.show_on_home ?? true,
    is_bundle: collection?.is_bundle ?? true,
    bundle_price: collection?.bundle_price ?? '',
    allow_unframed: collection?.allow_unframed ?? true,
    allow_framed: collection?.allow_framed ?? true,
    bundle_materials: Array.isArray(collection?.bundle_materials) ? collection.bundle_materials.map(Number) : [],
    bundle_size_prices: collection?.bundle_size_prices && typeof collection.bundle_size_prices === 'object'
      ? { ...collection.bundle_size_prices }
      : {},
  }));

  const [allMaterials, setAllMaterials] = useState([]);
  const [newMaterialName, setNewMaterialName] = useState('');
  const [newSizeCode, setNewSizeCode] = useState('');
  const [thumbPreview, setThumbPreview] = useState(collection?.thumbnail_url || '');
  const [thumbFile, setThumbFile] = useState(null);
  const [thumbRemoved, setThumbRemoved] = useState(false);
  const [bannerPreview, setBannerPreview] = useState(collection?.banner_url || '');
  const [bannerFile, setBannerFile] = useState(null);
  const [bannerRemoved, setBannerRemoved] = useState(false);
  const thumbRef = useRef(null);
  const bannerRef = useRef(null);

  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    adminProductsApi.getMaterials()
      .then((res) => {
        if (active && Array.isArray(res?.materials)) setAllMaterials(res.materials);
      })
      .catch(() => {});
    return () => { active = false; };
  }, []);

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === 'Escape' && !saving) onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose, saving]);

  const set = (key) => (event) => {
    const value = event.target.value;
    setForm((curr) => ({ ...curr, [key]: value }));
    setFieldErrors((curr) => ({ ...curr, [key]: undefined }));
  };

  const setCheckbox = (key) => (event) => {
    const checked = event.target.checked;
    setForm((curr) => ({ ...curr, [key]: checked }));
  };

  const updateBundleSize = (sizeCode, patch) => {
    setForm((curr) => {
      const prevMap = curr.bundle_size_prices || {};
      const prevEntry = prevMap[sizeCode] && typeof prevMap[sizeCode] === 'object'
        ? prevMap[sizeCode]
        : { is_enabled: true, allow_unframed: true, allow_framed: true };
      return {
        ...curr,
        bundle_size_prices: {
          ...prevMap,
          [sizeCode]: { ...prevEntry, ...patch },
        },
      };
    });
  };

  const handleAddMaterial = async () => {
    const trimmed = newMaterialName.trim();
    if (!trimmed) return;
    try {
      const created = await adminProductsApi.createMaterial({ name: trimmed });
      setAllMaterials((curr) => [...curr, created]);
      setForm((curr) => ({
        ...curr,
        bundle_materials: [...new Set([...(curr.bundle_materials || []), Number(created.id)])],
      }));
      setNewMaterialName('');
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not add material.'));
    }
  };

  const selectedRule = RULE_TYPES.find((r) => r.value === form.rule_type) || RULE_TYPES[0];
  const bundleSizeKeys = [...new Set([...DEFAULT_BUNDLE_SIZES, ...Object.keys(form.bundle_size_prices || {})])];

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setFieldErrors({});

    if (!form.name_en.trim()) {
      setFieldErrors({ name_en: 'English collection name is required.' });
      return;
    }
    if (!form.name_bn.trim()) {
      setFieldErrors({ name_bn: 'Bengali collection name is required.' });
      return;
    }
    if (form.rule_type === 'TAG_MATCH' && !form.rule_value.trim()) {
      setFieldErrors({ rule_value: 'Tag name is required for Tag Match rule.' });
      return;
    }
    if (form.is_bundle && form.bundle_price !== '' && Number(form.bundle_price) <= 0) {
      setFieldErrors({ bundle_price: 'Bundle price must be greater than zero.' });
      return;
    }

    setSaving(true);
    try {
      const payload = {
        name_en: form.name_en.trim(),
        name_bn: form.name_bn.trim(),
        slug: form.slug.trim(),
        description: form.description.trim(),
        bundle_description: form.bundle_description.trim(),
        rule_type: form.rule_type,
        rule_value: form.rule_type === 'TAG_MATCH' ? form.rule_value.trim() : '',
        display_order: Number(form.display_order) || 0,
        discount_percent: form.discount_percent === '' ? '' : String(form.discount_percent),
        is_active: form.is_active,
        is_featured: Boolean(form.is_featured),
        show_on_home: Boolean(form.show_on_home),
        is_bundle: Boolean(form.is_bundle),
        bundle_price: form.bundle_price === '' ? '' : String(form.bundle_price),
        allow_unframed: Boolean(form.allow_unframed),
        allow_framed: Boolean(form.allow_framed),
        bundle_materials: Array.isArray(form.bundle_materials) ? form.bundle_materials.map(Number) : [],
        bundle_size_prices: form.bundle_size_prices || {},
      };
      if (thumbFile) payload.thumbnail = thumbFile;
      else if (thumbRemoved && collection?.thumbnail_url) payload.remove_thumbnail = true;
      if (bannerFile) payload.banner = bannerFile;
      else if (bannerRemoved && collection?.banner_url) payload.remove_banner = true;

      await onSave(payload, collection?.id);
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to save collection.'));
      setFieldErrors(getApiFieldErrors(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
      <div className="relative w-full max-w-2xl max-h-[92vh] overflow-y-auto rounded-2xl border border-line bg-linen shadow-2xl my-auto">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-line px-6 py-4">
          <div>
            <h2 className="text-xl font-bold font-serif text-ink">
              {collection ? 'Edit Collection' : 'New Collection'}
            </h2>
            <p className="text-xs text-muted font-bangla">
              {collection ? 'কালেকশন সম্পাদনা করুন' : 'নতুন কিউরেটেড পোস্টার কালেকশন তৈরি করুন'}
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
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              {error}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {/* English Name */}
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                English Name <span className="text-terracotta">*</span>
              </label>
              <input
                type="text"
                required
                value={form.name_en}
                onChange={set('name_en')}
                placeholder="e.g. Puja Highlights"
                className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
              />
              {fieldErrors.name_en && (
                <p className="mt-1 text-xs text-red-600">{fieldErrors.name_en}</p>
              )}
            </div>

            {/* Bengali Name */}
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                Bengali Name <span className="text-terracotta">*</span>
              </label>
              <input
                type="text"
                required
                value={form.name_bn}
                onChange={set('name_bn')}
                placeholder="যেমন: পুজো স্পেশাল"
                className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink font-bangla placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
              />
              {fieldErrors.name_bn && (
                <p className="mt-1 text-xs text-red-600 font-bangla">{fieldErrors.name_bn}</p>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {/* Slug */}
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                Slug (Optional)
              </label>
              <input
                type="text"
                value={form.slug}
                onChange={set('slug')}
                placeholder="auto-generated-if-empty"
                className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink font-mono placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
              />
              {fieldErrors.slug && (
                <p className="mt-1 text-xs text-red-600">{fieldErrors.slug}</p>
              )}
            </div>

            {/* Display Order */}
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                Display Order
              </label>
              <input
                type="number"
                min="0"
                value={form.display_order}
                onChange={set('display_order')}
                className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
              />
            </div>
          </div>

          {/* Rule Type */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
              Assignment Rule <span className="text-terracotta">*</span>
            </label>
            <select
              value={form.rule_type}
              onChange={set('rule_type')}
              className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
            >
              {RULE_TYPES.map((rule) => (
                <option key={rule.value} value={rule.value}>
                  {rule.label} — {rule.bn}
                </option>
              ))}
            </select>
            <div className="mt-1.5 flex items-start gap-1.5 text-xs text-muted bg-paper/80 p-2.5 rounded-lg border border-line/60">
              <Sparkles className="h-4 w-4 text-terracotta flex-shrink-0 mt-0.5" />
              <span>{selectedRule.desc}</span>
            </div>
          </div>

          {/* Rule Value if TAG_MATCH */}
          {form.rule_type === 'TAG_MATCH' && (
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                Tag Keyword <span className="text-terracotta">*</span>
              </label>
              <input
                type="text"
                required
                value={form.rule_value}
                onChange={set('rule_value')}
                placeholder="e.g. satyajit, vintage, boi-mela"
                className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
              />
              {fieldErrors.rule_value && (
                <p className="mt-1 text-xs text-red-600">{fieldErrors.rule_value}</p>
              )}
            </div>
          )}

          {/* Description & Discount */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
              Description
            </label>
            <textarea
              rows="2"
              value={form.description}
              onChange={set('description')}
              placeholder="Short curation context or marketing subtitle..."
              className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                Collection Discount (%)
              </label>
              <input
                type="number"
                min="0"
                max="100"
                step="0.01"
                value={form.discount_percent}
                onChange={set('discount_percent')}
                placeholder="e.g. 15"
                className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                Thumbnail Image
              </label>
              <input
                ref={thumbRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  setThumbFile(file);
                  setThumbRemoved(false);
                  setThumbPreview(URL.createObjectURL(file));
                }}
              />
              {thumbPreview ? (
                <div className="flex items-center gap-2 rounded-lg border border-line bg-paper p-1.5">
                  <img src={thumbPreview} alt="Thumbnail" className="h-9 w-9 rounded object-cover" />
                  <button
                    type="button"
                    onClick={() => { setThumbFile(null); setThumbPreview(''); setThumbRemoved(true); }}
                    className="ml-auto p-1 text-red-600 hover:bg-red-50 rounded"
                    title="Remove thumbnail"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => thumbRef.current?.click()}
                  className="w-full h-[38px] rounded-lg border border-dashed border-line bg-paper text-xs text-muted hover:border-terracotta flex items-center justify-center gap-1"
                >
                  <ImagePlus className="h-3.5 w-3.5" /> Upload
                </button>
              )}
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
                Banner Image
              </label>
              <input
                ref={bannerRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  setBannerFile(file);
                  setBannerRemoved(false);
                  setBannerPreview(URL.createObjectURL(file));
                }}
              />
              {bannerPreview ? (
                <div className="flex items-center gap-2 rounded-lg border border-line bg-paper p-1.5">
                  <img src={bannerPreview} alt="Banner" className="h-9 w-16 rounded object-cover" />
                  <button
                    type="button"
                    onClick={() => { setBannerFile(null); setBannerPreview(''); setBannerRemoved(true); }}
                    className="ml-auto p-1 text-red-600 hover:bg-red-50 rounded"
                    title="Remove banner"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => bannerRef.current?.click()}
                  className="w-full h-[38px] rounded-lg border border-dashed border-line bg-paper text-xs text-muted hover:border-terracotta flex items-center justify-center gap-1"
                >
                  <ImagePlus className="h-3.5 w-3.5" /> Upload
                </button>
              )}
            </div>
          </div>

          {/* Independent Collection Bundle Configuration */}
          <div className="rounded-xl border border-terracotta/30 bg-paper p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-terracotta shrink-0" />
                <div>
                  <p className="text-xs font-bold uppercase tracking-wider text-ink">Independent Purchasable Bundle</p>
                  <p className="text-[11px] text-muted">Customers buy all selected posters together at this separate bundle price. Individual product prices remain completely unchanged.</p>
                </div>
              </div>
              <label className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink cursor-pointer shrink-0">
                <input
                  type="checkbox"
                  checked={Boolean(form.is_bundle)}
                  onChange={setCheckbox('is_bundle')}
                  className="h-4 w-4 rounded border-line accent-terracotta"
                />
                Enable
              </label>
            </div>

            {form.is_bundle && (
              <div className="space-y-3 pt-2 border-t border-line/60">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[11px] font-semibold uppercase tracking-wider text-muted mb-1">
                      Default Fixed Bundle Price (₹)
                    </label>
                    <input
                      type="number"
                      min="1"
                      step="0.01"
                      value={form.bundle_price}
                      onChange={set('bundle_price')}
                      placeholder="e.g. 699"
                      className="w-full rounded-lg border border-line bg-linen/40 px-3 py-1.5 text-sm text-ink focus:border-terracotta focus:outline-none"
                    />
                    {fieldErrors.bundle_price && (
                      <p className="mt-1 text-xs text-red-600">{fieldErrors.bundle_price}</p>
                    )}
                  </div>
                  <div className="flex flex-col justify-end gap-1.5 pb-1">
                    <label className="inline-flex items-center gap-2 text-xs text-ink cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(form.allow_unframed)}
                        onChange={setCheckbox('allow_unframed')}
                        className="h-3.5 w-3.5 accent-terracotta"
                      />
                      Allow Unframed Bundle Purchase
                    </label>
                    <label className="inline-flex items-center gap-2 text-xs text-ink cursor-pointer">
                      <input
                        type="checkbox"
                        checked={Boolean(form.allow_framed)}
                        onChange={setCheckbox('allow_framed')}
                        className="h-3.5 w-3.5 accent-terracotta"
                      />
                      Allow Framed Bundle Purchase
                    </label>
                  </div>
                </div>

                <div>
                  <label className="block text-[11px] font-semibold uppercase tracking-wider text-muted mb-1">
                    Extended Bundle Description (Optional)
                  </label>
                  <textarea
                    rows="2"
                    value={form.bundle_description}
                    onChange={set('bundle_description')}
                    placeholder="Shown on the bundle purchase page (paper quality, curation story, gift suitability)..."
                    className="w-full rounded-lg border border-line bg-linen/40 px-3 py-1.5 text-xs text-ink focus:border-terracotta focus:outline-none"
                  />
                </div>

                {/* Per-size bundle pricing */}
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-muted">
                      Optional Size-Specific Bundle Prices (₹)
                    </span>
                    <div className="flex items-center gap-1">
                      <input
                        type="text"
                        value={newSizeCode}
                        onChange={(e) => setNewSizeCode(e.target.value.toUpperCase())}
                        placeholder="Add size (e.g. A2)"
                        className="w-28 rounded border border-line bg-white px-2 py-0.5 text-[11px] uppercase"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          const code = newSizeCode.trim().toUpperCase();
                          if (!code) return;
                          updateBundleSize(code, { is_enabled: true, allow_unframed: true, allow_framed: true, unframed: '', framed: '' });
                          setNewSizeCode('');
                        }}
                        className="rounded border border-line bg-white px-2 py-0.5 text-[11px] font-semibold hover:border-terracotta"
                      >
                        + Size
                      </button>
                    </div>
                  </div>
                  <div className="space-y-1">
                    {bundleSizeKeys.map((sz) => {
                      const entry = (form.bundle_size_prices || {})[sz] || {};
                      return (
                        <div key={sz} className="grid grid-cols-2 sm:grid-cols-[54px_88px_88px_1fr_auto] gap-1.5 items-center rounded border border-line/60 bg-linen/30 px-2 py-1 text-[11px]">
                          <label className="inline-flex items-center gap-1 font-bold text-ink">
                            <input
                              type="checkbox"
                              checked={entry.is_enabled !== false}
                              onChange={(e) => updateBundleSize(sz, { is_enabled: e.target.checked })}
                              className="accent-terracotta"
                            />
                            {sz}
                          </label>
                          <input
                            type="number"
                            min="0"
                            step="0.01"
                            placeholder="Unframed ₹"
                            value={entry.unframed ?? ''}
                            onChange={(e) => updateBundleSize(sz, { unframed: e.target.value })}
                            className="rounded border border-line bg-white px-1.5 py-0.5 text-[11px]"
                          />
                          <input
                            type="number"
                            min="0"
                            step="0.01"
                            placeholder="Framed ₹"
                            value={entry.framed ?? ''}
                            onChange={(e) => updateBundleSize(sz, { framed: e.target.value })}
                            className="rounded border border-line bg-white px-1.5 py-0.5 text-[11px]"
                          />
                          <input
                            type="text"
                            placeholder="Dimensions (optional)"
                            value={entry.dimensions ?? ''}
                            onChange={(e) => updateBundleSize(sz, { dimensions: e.target.value })}
                            className="rounded border border-line bg-white px-1.5 py-0.5 text-[11px]"
                          />
                          <div className="flex items-center gap-1.5 text-[10px] font-semibold text-muted">
                            <label className="inline-flex items-center gap-0.5 cursor-pointer" title="Allow unframed">
                              <input type="checkbox" className="accent-terracotta" checked={entry.allow_unframed !== false} onChange={(e) => updateBundleSize(sz, { allow_unframed: e.target.checked })} />
                              U
                            </label>
                            <label className="inline-flex items-center gap-0.5 cursor-pointer" title="Allow framed">
                              <input type="checkbox" className="accent-terracotta" checked={entry.allow_framed !== false} onChange={(e) => updateBundleSize(sz, { allow_framed: e.target.checked })} />
                              F
                            </label>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Bundle Materials */}
                <div className="space-y-1.5">
                  <span className="block text-[11px] font-semibold uppercase tracking-wider text-muted">
                    Bundle Materials
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {allMaterials.map((mat) => {
                      const mid = Number(mat.id);
                      const checked = (form.bundle_materials || []).includes(mid);
                      return (
                        <label
                          key={mid}
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] cursor-pointer ${
                            checked ? 'border-terracotta bg-terracotta/10 text-ink font-semibold' : 'border-line bg-white text-muted'
                          }`}
                        >
                          <input
                            type="checkbox"
                            className="accent-terracotta"
                            checked={checked}
                            onChange={(e) => {
                              setForm((curr) => {
                                const prev = curr.bundle_materials || [];
                                return {
                                  ...curr,
                                  bundle_materials: e.target.checked ? [...new Set([...prev, mid])] : prev.filter((x) => x !== mid),
                                };
                              });
                            }}
                          />
                          {mat.name}
                        </label>
                      );
                    })}
                  </div>
                  <div className="flex gap-1.5">
                    <input
                      type="text"
                      value={newMaterialName}
                      onChange={(e) => setNewMaterialName(e.target.value)}
                      placeholder="Add new material name..."
                      className="flex-1 rounded border border-line bg-white px-2.5 py-1 text-[11px]"
                    />
                    <button
                      type="button"
                      onClick={handleAddMaterial}
                      className="rounded border border-line bg-white px-2.5 py-1 text-[11px] font-semibold hover:border-terracotta"
                    >
                      + Add Material
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Active, Featured & Home visibility */}
          <div className="pt-2 border-t border-line/60 flex flex-wrap gap-x-5 gap-y-2">
            <label className="inline-flex items-center gap-2 cursor-pointer text-sm text-ink">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={setCheckbox('is_active')}
                className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
              />
              <span className="font-medium">Active (Visible on storefront)</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer text-sm text-ink">
              <input
                type="checkbox"
                checked={Boolean(form.is_featured)}
                onChange={setCheckbox('is_featured')}
                className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
              />
              <span className="font-medium">Featured Collection</span>
            </label>
            <label className="inline-flex items-center gap-2 cursor-pointer text-sm text-ink">
              <input
                type="checkbox"
                checked={Boolean(form.show_on_home)}
                onChange={setCheckbox('show_on_home')}
                className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
              />
              <span className="font-medium">Show on Home Page</span>
            </label>
          </div>

          {/* Footer Actions */}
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
              {saving ? 'Saving...' : collection ? 'Save Changes' : 'Create Collection'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
