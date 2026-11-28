import { useEffect, useRef, useState } from 'react';
import { ImagePlus, X } from 'lucide-react';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';

const CATEGORIES = [
  'Classic Cinema',
  'Literature & Poetry',
  'Vintage Kolkata',
  'Theatre & Culture',
  'Modern Bangla',
];
const MAX_IMAGE_SIZE = 20 * 1024 * 1024;
const IMAGE_TYPES = ['image/jpeg', 'image/png'];

export default function ProductModal({ product, onSave, onClose }) {
  const [form, setForm] = useState(() => ({
    title: product?.title || '',
    bengaliTitle: product?.bengaliTitle || '',
    description: product?.description || '',
    category: product?.category || CATEGORIES[0],
    basePrice: product?.basePrice ?? '',
    stock: product?.stock ?? '',
    isActive: product?.isActive ?? true,
  }));
  const [preview, setPreview] = useState(product?.image || '');
  const [imageFile, setImageFile] = useState(null);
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
      if (preview.startsWith('blob:')) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  const set = (key) => (event) => {
    const value = event.target.value;
    setForm((current) => ({ ...current, [key]: value }));
    setFieldErrors((current) => ({ ...current, [key]: undefined }));
  };

  const pickImage = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError('');
    if (!IMAGE_TYPES.includes(file.type)) {
      setError('Choose a JPG or PNG image.');
      event.target.value = '';
      return;
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setError('The image must be 20 MB or smaller.');
      event.target.value = '';
      return;
    }
    setImageFile(file);
    setPreview(URL.createObjectURL(file));
    setFieldErrors((current) => ({ ...current, image: undefined }));
  };

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setFieldErrors({});

    const price = Number(form.basePrice);
    const stock = Number(form.stock);
    const validationErrors = {};
    if (!Number.isFinite(price) || price <= 0) validationErrors.base_price = 'Enter a price greater than zero.';
    if (!Number.isInteger(stock) || stock < 0) validationErrors.stock = 'Stock must be a non-negative whole number.';
    if (!product && !imageFile) validationErrors.image = 'Upload a product image.';
    if (Object.keys(validationErrors).length) {
      setFieldErrors(validationErrors);
      return;
    }

    setSaving(true);
    try {
      await onSave({
        title: form.title.trim(),
        bengaliTitle: form.bengaliTitle,
        description: form.description,
        category: form.category,
        basePrice: form.basePrice,
        stock: form.stock,
        isActive: form.isActive,
        imageFile,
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
    <div className="fixed inset-0 z-50 grid place-items-center p-4" role="dialog" aria-modal="true" aria-label={product ? 'Edit poster' : 'Add poster'}>
      <div className="absolute inset-0 animate-fadeIn bg-ink/50" onClick={() => !saving && onClose()} />
      <form onSubmit={submit} className="relative max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-line bg-linen p-6 shadow-float sm:p-8">
        <div className="mb-6 flex items-center justify-between">
          <h2 className="text-3xl">{product ? 'Edit poster' : 'Add a new poster'}</h2>
          <button type="button" onClick={onClose} aria-label="Close" disabled={saving}><X size={22} /></button>
        </div>

        {error && (
          <div className="mb-5 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
            {error}
          </div>
        )}

        <div className="grid gap-6 sm:grid-cols-[200px_1fr]">
          <div>
            <span className="label">Poster image</span>
            <button type="button" onClick={() => fileRef.current?.click()} className="relative grid aspect-[3/4] w-full place-items-center overflow-hidden rounded-lg border-2 border-dashed border-line bg-white text-center text-muted hover:border-terracotta">
              {preview ? <img src={preview} alt="Poster preview" className="h-full w-full object-cover" /> : (
                <span className="px-3 text-xs"><ImagePlus className="mx-auto mb-2" size={26} />Click to upload one image<br />JPG or PNG, up to 20 MB</span>
              )}
            </button>
            <input ref={fileRef} type="file" accept="image/png,image/jpeg" className="sr-only" onChange={pickImage} aria-label="Upload poster image" />
            {fieldError('image')}
          </div>

          <div className="grid content-start gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="label" htmlFor="title">Poster title (English / Transliterated)</label>
              <input id="title" required className="field" value={form.title} onChange={set('title')} placeholder="e.g. Feluda" />
              {fieldError('title')}
            </div>
            <div className="sm:col-span-2">
              <label className="label" htmlFor="bengaliTitle">Bengali title</label>
              <input id="bengaliTitle" className="field" value={form.bengaliTitle} onChange={set('bengaliTitle')} placeholder="e.g. প্রদোষ চন্দ্র মিত্র" />
              {fieldError('bengali_title')}
            </div>
            <div className="sm:col-span-2">
              <label className="label" htmlFor="description">Description</label>
              <textarea id="description" rows="3" className="field" value={form.description} onChange={set('description')} />
              {fieldError('description')}
            </div>
            <div className="sm:col-span-2">
              <label className="label" htmlFor="category">Category</label>
              <select id="category" className="field" value={form.category} onChange={set('category')}>
                {CATEGORIES.map((category) => <option key={category} value={category}>{category}</option>)}
              </select>
              {fieldError('category')}
            </div>
            <div>
              <label className="label" htmlFor="basePrice">Base price (₹)</label>
              <input id="basePrice" type="number" min="0.01" step="0.01" required className="field" value={form.basePrice} onChange={set('basePrice')} />
              {fieldError('base_price')}
            </div>
            <div>
              <label className="label" htmlFor="stock">Available stock</label>
              <input id="stock" type="number" min="0" step="1" required className="field" value={form.stock} onChange={set('stock')} />
              {fieldError('stock')}
            </div>
            <div className="sm:col-span-2">
              <label className="label" htmlFor="isActive">Storefront status</label>
              <select id="isActive" className="field" value={String(form.isActive)} onChange={(event) => {
                setForm((current) => ({ ...current, isActive: event.target.value === 'true' }));
              }}>
                <option value="true">Active — visible in store</option>
                <option value="false">Inactive — hidden from store</option>
              </select>
              {fieldError('is_active')}
            </div>
          </div>
        </div>

        <div className="mt-8 flex justify-end gap-3">
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={saving}>Cancel</button>
          <button className="btn btn-primary" disabled={saving}>
            {saving ? 'Saving…' : product ? 'Save changes' : 'Add poster'}
          </button>
        </div>
      </form>
    </div>
  );
}
