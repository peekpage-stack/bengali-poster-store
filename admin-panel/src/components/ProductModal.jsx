import { useEffect, useMemo, useRef, useState } from 'react';
import { ImagePlus, RefreshCw, Trash2, X } from 'lucide-react';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';
import { adminProductsApi } from '../services/productManagementApi';
import PricingConfigEditor, {
  normalizePricingPayloadForSubmit,
  validatePricingClient,
} from './PricingConfigEditor';

const DEFAULT_CATEGORIES = [
  'Classic Cinema',
  'Literature & Poetry',
  'Vintage Kolkata',
  'Theatre & Culture',
  'Modern Bangla',
];
const MAX_IMAGE_SIZE = 10 * 1024 * 1024;
const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

export default function ProductModal({ product, categories = DEFAULT_CATEGORIES, onSave, onClose }) {
  const [form, setForm] = useState(() => ({
    title: product?.title || '',
    bengaliTitle: product?.bengaliTitle || '',
    description: product?.description || '',
    descriptionBn: product?.descriptionBn || '',
    sku: product?.sku || '',
    tags: product?.tags || '',
    category: product?.category || (typeof categories[0] === 'string' ? categories[0] : categories[0]?.name_en) || 'Classic Cinema',
    categories: Array.isArray(product?.categories)
      ? product.categories.map(Number)
      : (product?.categoryFk ? [Number(product.categoryFk)] : []),
    basePrice: product?.basePrice ?? '',
    mrp: product?.mrp ?? '',
    costPrice: product?.costPrice ?? '',
    stock: product?.stock ?? '',
    lowStockThreshold: product?.lowStockThreshold ?? 5,
    isActive: product?.isActive ?? true,
    isFeatured: product?.isFeatured ?? false,
    isNewArrival: product?.isNewArrival ?? false,
    isBestSeller: product?.isBestSeller ?? false,
    isTrending: product?.isTrending ?? false,
    isLimitedEdition: product?.isLimitedEdition ?? false,
    isOnSale: product?.isOnSale ?? false,
    customBadgesText: Array.isArray(product?.customBadges) ? product.customBadges.join(', ') : '',
    pricingProfile: product?.pricingProfile ?? '',
    allowFramed: product?.allowFramed ?? true,
    allowUnframed: product?.allowUnframed ?? true,
    framePricingMode: product?.framePricingMode || '',
    materials: Array.isArray(product?.materials) ? product.materials.map(Number) : [],
    materialNotes: product?.materialNotes || '',
    imageAlt: product?.imageAlt || '',
  }));

  // Dynamic Pricing Profiles, Materials & Custom Options
  const [pricingProfiles, setPricingProfiles] = useState([]);
  const [allMaterials, setAllMaterials] = useState([]);
  const [newMaterialName, setNewMaterialName] = useState('');
  const [addingMaterial, setAddingMaterial] = useState(false);
  const [customOptions, setCustomOptions] = useState(() => (
    Array.isArray(product?.customPricingOptions) ? product.customPricingOptions : []
  ));
  const [newOption, setNewOption] = useState({ name: '', size: 'A4', dimensions: '', is_framed: false, price: '' });

  // Single normal poster image + single optional framed poster image
  const [preview, setPreview] = useState(product?.image || '');
  const [imageFile, setImageFile] = useState(null);
  const [imageRemoved, setImageRemoved] = useState(false);
  const [framedPreview, setFramedPreview] = useState(product?.framedImage || '');
  const [framedImageFile, setFramedImageFile] = useState(null);
  const [framedImageRemoved, setFramedImageRemoved] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const draftKey = `peekpage_draft_poster_${product?.id ?? 'new'}`;
  const [draftDirty, setDraftDirty] = useState(false);
  const [availableDraft, setAvailableDraft] = useState(() => {
    try {
      const raw = sessionStorage.getItem(`peekpage_draft_poster_${product?.id ?? 'new'}`);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const fileRef = useRef(null);
  const framedFileRef = useRef(null);

  // Persist unsaved text edits safely inside sessionStorage so a timeout never discards work
  useEffect(() => {
    if (!draftDirty) return;
    try {
      sessionStorage.setItem(draftKey, JSON.stringify({
        form,
        savedAt: new Date().toISOString(),
      }));
    } catch {
      // Storage may be unavailable or full.
    }
  }, [draftKey, draftDirty, form]);

  // Dynamic size & bulk pricing configuration (loaded from backend, never hardcoded)
  const [pricingMode, setPricingMode] = useState(product?.pricingMode || 'STANDARD');
  const [globalPricingTable, setGlobalPricingTable] = useState([]);
  const [sizePricings, setSizePricings] = useState(() => (
    Array.isArray(product?.sizePricings) ? product.sizePricings : []
  ));
  const [bulkDiscountEnabled, setBulkDiscountEnabled] = useState(product?.bulkDiscountEnabled ?? true);
  const [allowIndividualPurchase, setAllowIndividualPurchase] = useState(product?.allowIndividualPurchase ?? true);
  const [allowBulkPurchase, setAllowBulkPurchase] = useState(product?.allowBulkPurchase ?? true);
  const [confirmUnusualPricing, setConfirmUnusualPricing] = useState(false);
  const [pricingLoading, setPricingLoading] = useState(false);
  const [pricingError, setPricingError] = useState('');
  const [pricingWarnings, setPricingWarnings] = useState([]);

  useEffect(() => {
    let active = true;
    adminProductsApi.getGlobalPricing()
      .then((data) => {
        if (active && Array.isArray(data?.size_pricings)) {
          setGlobalPricingTable(data.size_pricings);
        }
      })
      .catch(() => {});

    adminProductsApi.getPricingProfiles()
      .then((data) => {
        if (active && Array.isArray(data?.profiles)) setPricingProfiles(data.profiles);
      })
      .catch(() => {});

    adminProductsApi.getMaterials()
      .then((data) => {
        if (active && Array.isArray(data?.materials)) setAllMaterials(data.materials);
      })
      .catch(() => {});

    if (product?.id) {
      adminProductsApi.getCustomOptions(product.id)
        .then((data) => {
          if (active && Array.isArray(data?.options)) setCustomOptions(data.options);
        })
        .catch(() => {});
    }

    const hasExisting = Array.isArray(product?.sizePricings) && product.sizePricings.length > 0;
    if (hasExisting) {
      setSizePricings(product.sizePricings);
      return () => { active = false; };
    }
    setPricingLoading(true);
    adminProductsApi.getPricingDefaults()
      .then((data) => {
        if (!active) return;
        const defaults = data.size_pricings || [];
        setSizePricings(defaults);
        // Prefill regular basePrice from enabled A4 default for new posters
        if (!product && !form.basePrice) {
          const a4 = defaults.find((entry) => entry.size === 'A4') || defaults[0];
          if (a4?.base_price) {
            setForm((current) => (current.basePrice ? current : { ...current, basePrice: a4.base_price }));
          }
        }
      })
      .catch(() => {
        if (active) setPricingError('Could not load default pricing from server.');
      })
      .finally(() => {
        if (active) setPricingLoading(false);
      });
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [product?.id]);

  const handleLoadDefaultPricing = async () => {
    setPricingError('');
    setPricingWarnings([]);
    setConfirmUnusualPricing(false);
    try {
      const data = await adminProductsApi.getPricingDefaults();
      setSizePricings(data.size_pricings || []);
    } catch {
      setPricingError('Could not load default pricing from server.');
    }
  };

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

  useEffect(() => {
    return () => {
      if (framedPreview && framedPreview.startsWith('blob:')) URL.revokeObjectURL(framedPreview);
    };
  }, [framedPreview]);

  const pickFramedImage = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError('');
    if (!IMAGE_TYPES.includes(file.type)) {
      setError('Framed image must be JPG, PNG, or WebP.');
      event.target.value = '';
      return;
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setError('Framed image must be 10 MB or smaller.');
      event.target.value = '';
      return;
    }
    if (framedPreview && framedPreview.startsWith('blob:')) {
      URL.revokeObjectURL(framedPreview);
    }
    setFramedImageFile(file);
    setFramedImageRemoved(false);
    setFramedPreview(URL.createObjectURL(file));
  };

  const handleRemoveFramedImage = () => {
    if (framedPreview && framedPreview.startsWith('blob:')) {
      URL.revokeObjectURL(framedPreview);
    }
    setFramedImageFile(null);
    setFramedPreview('');
    setFramedImageRemoved(true);
    if (framedFileRef.current) framedFileRef.current.value = '';
  };

  const set = (key) => (event) => {
    const value = event.target.value;
    setDraftDirty(true);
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
      setError('The image must be 10 MB or smaller.');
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

    const stock = Number(form.stock);
    const threshold = Number(form.lowStockThreshold);
    const validationErrors = {};

    const pricingCheck = validatePricingClient(sizePricings, {
      allowIndividualPurchase,
      allowBulkPurchase,
      bulkDiscountEnabled,
      pricingMode,
    });
    const enabledA4 = sizePricings.find((entry) => entry.size === 'A4' && entry.is_enabled);
    const firstEnabled = sizePricings.find((entry) => entry.is_enabled);
    const derivedBasePrice = Number(form.basePrice || enabledA4?.base_price || firstEnabled?.base_price || 0);

    if (!form.title.trim()) validationErrors.title = 'English title is required.';
    if (!Number.isFinite(derivedBasePrice) || derivedBasePrice <= 0) validationErrors.base_price = 'Enter a selling price greater than zero.';
    if (!Number.isInteger(stock) || stock < 0) validationErrors.stock = 'Stock must be a non-negative whole number.';
    if (!Number.isInteger(threshold) || threshold < 0) validationErrors.low_stock_threshold = 'Threshold must be 0 or more.';
    if (!product && !imageFile && !preview) validationErrors.image = 'Upload a product image (exactly one required).';

    if (pricingCheck.errors.length > 0) {
      setPricingError(pricingCheck.errors[0]);
      validationErrors.size_pricings = pricingCheck.errors[0];
    } else {
      setPricingError('');
    }
    if (pricingCheck.warnings.length > 0 && !confirmUnusualPricing) {
      setPricingWarnings(pricingCheck.warnings);
      setPricingError('Review and confirm the unusual pricing warning before saving.');
      validationErrors.size_pricings = 'Confirm unusual pricing to continue.';
    } else {
      setPricingWarnings([]);
    }

    if (form.mrp) {
      const mrpNum = Number(form.mrp);
      if (!Number.isFinite(mrpNum) || mrpNum <= 0) validationErrors.mrp = 'MRP must be greater than zero.';
    }
    if (form.costPrice) {
      const costNum = Number(form.costPrice);
      if (!Number.isFinite(costNum) || costNum <= 0) validationErrors.cost_price = 'Cost price must be greater than zero.';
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
        categories: Array.isArray(form.categories) ? form.categories : [],
        basePrice: form.basePrice || String(derivedBasePrice),
        mrp: form.mrp === '' ? null : form.mrp,
        costPrice: form.costPrice === '' ? null : form.costPrice,
        pricingMode,
        bulkDiscountEnabled,
        allowIndividualPurchase,
        allowBulkPurchase,
        sizePricings: normalizePricingPayloadForSubmit(sizePricings, pricingMode),
        confirmUnusualPricing,
        stock: form.stock,
        lowStockThreshold: form.lowStockThreshold,
        isActive: form.isActive,
        isFeatured: form.isFeatured,
        isNewArrival: form.isNewArrival,
        isBestSeller: form.isBestSeller,
        isTrending: form.isTrending,
        isLimitedEdition: form.isLimitedEdition,
        isOnSale: form.isOnSale,
        customBadges: String(form.customBadgesText || '')
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        pricingProfile: form.pricingProfile || null,
        allowFramed: form.allowFramed,
        allowUnframed: form.allowUnframed,
        framePricingMode: form.framePricingMode || '',
        materials: Array.isArray(form.materials) ? form.materials : [],
        materialNotes: form.materialNotes || '',
        imageAlt: form.imageAlt.trim(),
        imageFile: imageFile || undefined,
        imageRemoved,
        framedImageFile: framedImageFile || undefined,
        framedImageRemoved,
      });
      try {
        sessionStorage.removeItem(draftKey);
      } catch {
        // Ignore storage cleanup errors.
      }
      setDraftDirty(false);
    } catch (saveError) {
      const respWarnings = saveError?.response?.data?.warnings;
      if (Array.isArray(respWarnings)) {
        setPricingWarnings(respWarnings);
      }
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
      <form onSubmit={submit} className="relative max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-xl border border-line bg-linen p-6 shadow-float sm:p-8 my-auto">
        <div className="mb-6 flex items-center justify-between border-b border-line pb-4">
          <div>
            <h2 className="text-2xl sm:text-3xl">{product ? 'Edit poster' : 'Add a new poster'}</h2>
            <p className="text-xs text-muted mt-0.5">Manage poster details, pricing, inventory, and unframed/framed images.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" disabled={saving} className="text-muted hover:text-ink"><X size={22} /></button>
        </div>

        {availableDraft?.form && !draftDirty && (
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950" role="status">
            <span>A local unsaved draft was preserved in this browser tab.</span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => {
                  setForm((curr) => ({ ...curr, ...availableDraft.form }));
                  setDraftDirty(true);
                  setAvailableDraft(null);
                }}
                className="btn btn-primary btn-sm !h-7 text-[11px]"
              >
                Restore Draft
              </button>
              <button
                type="button"
                onClick={() => {
                  try { sessionStorage.removeItem(draftKey); } catch { /* ignore */ }
                  setAvailableDraft(null);
                }}
                className="btn btn-outline btn-sm !h-7 text-[11px]"
              >
                Discard
              </button>
            </div>
          </div>
        )}

        {error && (
          <div className="mb-5 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
            {error}
          </div>
        )}

        <div className="grid gap-6 md:grid-cols-[220px_1fr]">
          {/* CRITICAL IMAGE COLUMN: Exactly ONE image */}
          <div className="flex flex-col gap-3">
            <div>
              <span className="label">Image 1 — Unframed Poster Image</span>
              <p className="text-[11px] text-muted mb-2">Shown when customers select Unframed. Max 10 MB (JPG, PNG, WebP).</p>

              {preview ? (
                <div className="relative aspect-[3/4] w-full overflow-hidden rounded-lg border border-line bg-white shadow-xs group">
                  <img src={preview} alt={form.imageAlt || form.title || 'Poster preview'} className="h-full w-full object-contain" />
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

            {/* IMAGE 2: OPTIONAL FRAMED PRODUCT IMAGE */}
            <div className="pt-3 border-t border-line/60">
              <span className="label">Framed Product Image</span>
              <p className="text-[11px] text-muted mb-2">Optional. Upload the actual photo showing the poster with its frame. No artificial frame border is generated. Shown when a customer selects Framed.</p>

              {framedPreview ? (
                <div className="relative aspect-[3/4] w-full overflow-hidden rounded-lg border border-line bg-white shadow-xs group">
                  <img src={framedPreview} alt="Framed product preview" className="h-full w-full object-contain" />
                  <div className="absolute inset-0 bg-ink/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center gap-2 p-2">
                    <button
                      type="button"
                      onClick={() => framedFileRef.current?.click()}
                      className="rounded bg-white/90 p-1.5 text-ink hover:bg-white text-[11px] font-semibold flex items-center gap-1 shadow"
                    >
                      <RefreshCw size={12} /> Replace
                    </button>
                    <button
                      type="button"
                      onClick={handleRemoveFramedImage}
                      className="rounded bg-red-600/90 p-1.5 text-white hover:bg-red-600 text-[11px] font-semibold flex items-center gap-1 shadow"
                    >
                      <Trash2 size={12} /> Remove
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => framedFileRef.current?.click()}
                  className="relative grid aspect-[4/3] w-full place-items-center overflow-hidden rounded-lg border-2 border-dashed border-line bg-white text-center text-muted hover:border-terracotta transition-colors"
                >
                  <span className="px-3 text-[11px]">
                    <ImagePlus className="mx-auto mb-1 text-terracotta" size={22} />
                    Upload framed image<br />
                    (optional)
                  </span>
                </button>
              )}

              <input
                ref={framedFileRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="sr-only"
                onChange={pickFramedImage}
                aria-label="Upload framed poster image"
              />
              {framedPreview && (
                <div className="flex gap-2 text-xs mt-2">
                  <button
                    type="button"
                    onClick={() => framedFileRef.current?.click()}
                    className="btn btn-outline btn-sm flex-1 !h-8 text-xs"
                  >
                    <RefreshCw size={12} /> Replace
                  </button>
                  <button
                    type="button"
                    onClick={handleRemoveFramedImage}
                    className="btn btn-outline btn-sm !h-8 text-xs text-danger hover:border-danger"
                  >
                    <Trash2 size={12} />
                  </button>
                </div>
              )}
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
              <label className="label" htmlFor="category">Primary Category *</label>
              <select
                id="category"
                className="field"
                value={form.category}
                onChange={(event) => {
                  const chosenName = event.target.value;
                  const match = categories.find((c) => (typeof c === 'string' ? c : c.name_en) === chosenName);
                  setForm((current) => {
                    const nextIds = Array.isArray(current.categories) ? [...current.categories] : [];
                    if (match && typeof match === 'object' && match.id && !nextIds.includes(Number(match.id))) {
                      nextIds.unshift(Number(match.id));
                    }
                    return { ...current, category: chosenName, categories: nextIds };
                  });
                }}
              >
                {categories.map((cat) => {
                  const val = typeof cat === 'string' ? cat : cat.name_en;
                  return <option key={val} value={val}>{val}</option>;
                })}
              </select>
              {fieldError('category')}
            </div>

            {/* Multi-Category Assignment Checkboxes */}
            {categories.some((c) => typeof c === 'object' && c.id) && (
              <div className="sm:col-span-2">
                <span className="label">Assigned Categories (Select one or more)</span>
                <div className="flex flex-wrap gap-2 mt-1">
                  {categories
                    .filter((c) => typeof c === 'object' && c.id)
                    .map((cat) => {
                      const cid = Number(cat.id);
                      const checked = (form.categories || []).includes(cid);
                      return (
                        <label
                          key={cid}
                          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium cursor-pointer transition-colors ${
                            checked
                              ? 'border-terracotta bg-terracotta-tint/50 text-ink font-semibold'
                              : 'border-line bg-white text-muted hover:border-terracotta/50 hover:text-ink'
                          }`}
                        >
                          <input
                            type="checkbox"
                            className="h-3.5 w-3.5 accent-terracotta"
                            checked={checked}
                            onChange={(e) => {
                              setForm((current) => {
                                const prev = Array.isArray(current.categories) ? current.categories : [];
                                const next = e.target.checked
                                  ? [...new Set([...prev, cid])]
                                  : prev.filter((id) => id !== cid);
                                return { ...current, categories: next };
                              });
                            }}
                          />
                          <span>{cat.name_en}</span>
                          {!cat.is_active && (
                            <span className="text-[9px] text-muted">(Inactive)</span>
                          )}
                        </label>
                      );
                    })}
                </div>
                {fieldError('categories')}
              </div>
            )}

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

              {/* Pricing Profile & Framing Controls */}
              <div className="mt-4 pt-3 border-t border-line/60 space-y-3">
                <p className="text-xs font-bold uppercase tracking-wider text-muted">
                  Pricing Profile &amp; Frame Options
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="label" htmlFor="pricingProfile">Global Pricing Profile</label>
                    <select
                      id="pricingProfile"
                      className="field !h-9 text-xs"
                      value={form.pricingProfile}
                      onChange={set('pricingProfile')}
                    >
                      <option value="">Use Default Profile</option>
                      {pricingProfiles.map((p) => (
                        <option key={p.id} value={String(p.id)}>
                          {p.name}{p.is_default ? ' (Default)' : ''}{!p.is_active ? ' (Inactive)' : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="label" htmlFor="framePricingMode">Frame Pricing Mode</label>
                    <select
                      id="framePricingMode"
                      className="field !h-9 text-xs"
                      value={form.framePricingMode}
                      onChange={set('framePricingMode')}
                    >
                      <option value="">Use Profile Default</option>
                      <option value="ADDITIONAL">Additional Frame Price (Base + Frame)</option>
                      <option value="TOTAL">Total Framed Price (Frame = Final)</option>
                    </select>
                  </div>
                </div>
                <div className="flex flex-wrap gap-4 text-xs">
                  <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-ink">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-terracotta"
                      checked={form.allowUnframed}
                      onChange={setCheckbox('allowUnframed')}
                    />
                    <span>Allow Unframed Purchase</span>
                  </label>
                  <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-ink">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-terracotta"
                      checked={form.allowFramed}
                      onChange={setCheckbox('allowFramed')}
                    />
                    <span>Allow Framed Purchase</span>
                  </label>
                </div>

                {/* Product Custom Pricing Options (available when editing saved product) */}
                {product?.id && (
                  <div className="rounded-lg border border-line bg-white p-3 space-y-2">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-muted">
                      Custom Pricing Options (Overrides Profile)
                    </p>
                    {customOptions.length > 0 && (
                      <div className="space-y-1">
                        {customOptions.map((opt) => (
                          <div key={opt.id} className="flex items-center justify-between rounded bg-linen px-2.5 py-1.5 text-xs">
                            <span>
                              <strong>{opt.name}</strong> · {opt.size}{opt.is_framed ? ' · Framed' : ' · Unframed'} · ₹{opt.price}
                            </span>
                            <button
                              type="button"
                              onClick={async () => {
                                await adminProductsApi.deleteCustomOption(product.id, opt.id);
                                setCustomOptions((c) => c.filter((x) => x.id !== opt.id));
                              }}
                              className="text-red-600 hover:underline text-[11px]"
                            >
                              Delete
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                    <div className="grid grid-cols-2 sm:grid-cols-[1.2fr_70px_80px_90px_auto] gap-1.5 items-center">
                      <input
                        className="field !h-8 text-xs"
                        placeholder="Option name (e.g. Collector Edition)"
                        value={newOption.name}
                        onChange={(e) => setNewOption((c) => ({ ...c, name: e.target.value }))}
                      />
                      <input
                        className="field !h-8 text-xs uppercase"
                        placeholder="Size"
                        value={newOption.size}
                        onChange={(e) => setNewOption((c) => ({ ...c, size: e.target.value.toUpperCase() }))}
                      />
                      <select
                        className="field !h-8 text-xs"
                        value={newOption.is_framed ? 'framed' : 'unframed'}
                        onChange={(e) => setNewOption((c) => ({ ...c, is_framed: e.target.value === 'framed' }))}
                      >
                        <option value="unframed">Unframed</option>
                        <option value="framed">Framed</option>
                      </select>
                      <input
                        type="number"
                        step="0.01"
                        min="1"
                        className="field !h-8 text-xs"
                        placeholder="₹ Price"
                        value={newOption.price}
                        onChange={(e) => setNewOption((c) => ({ ...c, price: e.target.value }))}
                      />
                      <button
                        type="button"
                        onClick={async () => {
                          if (!newOption.name.trim() || !newOption.price) return;
                          try {
                            const created = await adminProductsApi.createCustomOption(product.id, newOption);
                            setCustomOptions((c) => [...c, created]);
                            setNewOption({ name: '', size: 'A4', dimensions: '', is_framed: false, price: '' });
                          } catch (err) {
                            setError(getApiErrorMessage(err, 'Could not add custom pricing option.'));
                          }
                        }}
                        className="btn btn-outline btn-sm !h-8 text-xs"
                      >
                        Add
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Dynamic Size & Bulk Tier Pricing Configuration */}
              <div className="mt-4 pt-3 border-t border-line/60">
                <p className="text-xs font-bold uppercase tracking-wider text-muted mb-2">
                  Dynamic Size & Bulk Discount Pricing (A5 / A4 / A3)
                </p>
                <PricingConfigEditor
                  pricingMode={pricingMode}
                  onChangePricingMode={setPricingMode}
                  globalPricingTable={globalPricingTable}
                  sizePricings={sizePricings}
                  onChangeSizePricings={setSizePricings}
                  bulkDiscountEnabled={bulkDiscountEnabled}
                  onToggleBulkDiscount={setBulkDiscountEnabled}
                  allowIndividualPurchase={allowIndividualPurchase}
                  onToggleIndividualPurchase={setAllowIndividualPurchase}
                  allowBulkPurchase={allowBulkPurchase}
                  onToggleBulkPurchase={setAllowBulkPurchase}
                  confirmUnusualPricing={confirmUnusualPricing}
                  onToggleConfirmUnusual={setConfirmUnusualPricing}
                  loading={pricingLoading}
                  errorText={pricingError}
                  serverWarnings={pricingWarnings}
                  onResetDefaults={handleLoadDefaultPricing}
                />
              </div>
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

            {/* MATERIALS SECTION */}
            <div className="sm:col-span-2 pt-2 border-t border-line/60 space-y-2.5">
              <p className="text-xs font-bold uppercase tracking-wider text-muted">Product Materials (Dynamic)</p>
              <div className="flex flex-wrap gap-2">
                {allMaterials.map((mat) => {
                  const checked = (form.materials || []).includes(Number(mat.id));
                  return (
                    <label
                      key={mat.id}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium cursor-pointer transition-colors ${
                        checked
                          ? 'border-terracotta bg-terracotta-tint/50 text-ink font-semibold'
                          : 'border-line bg-white text-muted hover:border-terracotta/50 hover:text-ink'
                      }`}
                    >
                      <input
                        type="checkbox"
                        className="h-3.5 w-3.5 accent-terracotta"
                        checked={checked}
                        onChange={(e) => {
                          const mid = Number(mat.id);
                          setForm((cur) => ({
                            ...cur,
                            materials: e.target.checked
                              ? [...new Set([...(cur.materials || []), mid])]
                              : (cur.materials || []).filter((id) => id !== mid),
                          }));
                        }}
                      />
                      <span>{mat.name}</span>
                    </label>
                  );
                })}
              </div>
              <div className="flex gap-2">
                <input
                  className="field !h-8 text-xs flex-1"
                  placeholder="Add new custom material (e.g. Textured Archival Cotton)"
                  value={newMaterialName}
                  onChange={(e) => setNewMaterialName(e.target.value)}
                />
                <button
                  type="button"
                  disabled={addingMaterial || !newMaterialName.trim()}
                  onClick={async () => {
                    setAddingMaterial(true);
                    try {
                      const created = await adminProductsApi.createMaterial({ name: newMaterialName.trim() });
                      setAllMaterials((c) => [...c, created]);
                      setForm((cur) => ({ ...cur, materials: [...new Set([...(cur.materials || []), Number(created.id)])] }));
                      setNewMaterialName('');
                    } catch (err) {
                      setError(getApiErrorMessage(err, 'Could not add material.'));
                    } finally {
                      setAddingMaterial(false);
                    }
                  }}
                  className="btn btn-outline btn-sm !h-8 text-xs"
                >
                  {addingMaterial ? 'Adding…' : '+ Add Material'}
                </button>
              </div>
              <div>
                <label className="label" htmlFor="materialNotes">Material Notes (optional, shown on product page)</label>
                <input
                  id="materialNotes"
                  className="field !h-8 text-xs"
                  value={form.materialNotes}
                  onChange={set('materialNotes')}
                  placeholder="e.g. Printed on 300 GSM acid-free archival matte stock"
                />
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
                <label className="inline-flex items-center gap-2 text-sm text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                    checked={form.isTrending}
                    onChange={setCheckbox('isTrending')}
                  />
                  <span className="font-medium">Trending</span>
                </label>
                <label className="inline-flex items-center gap-2 text-sm text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                    checked={form.isLimitedEdition}
                    onChange={setCheckbox('isLimitedEdition')}
                  />
                  <span className="font-medium">Limited Edition</span>
                </label>
                <label className="inline-flex items-center gap-2 text-sm text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
                    checked={form.isOnSale}
                    onChange={setCheckbox('isOnSale')}
                  />
                  <span className="font-medium">On Sale</span>
                </label>
              </div>
              <div className="mt-3">
                <label className="label" htmlFor="customBadgesText">Custom Badges (comma-separated)</label>
                <input
                  id="customBadgesText"
                  className="field !h-8 text-xs"
                  value={form.customBadgesText}
                  onChange={set('customBadgesText')}
                  placeholder="e.g. Artist Signed, Puja Special"
                />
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
