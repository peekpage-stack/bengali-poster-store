import { useEffect, useRef, useState } from 'react';
import { ImagePlus, RefreshCw, Trash2, X } from 'lucide-react';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';

const MAX_IMAGE_SIZE = 10 * 1024 * 1024;
const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];

export default function CategoryModal({ category, onSave, onClose }) {
  const [form, setForm] = useState(() => ({
    name_en: category?.name_en || '',
    name_bn: category?.name_bn || '',
    slug: category?.slug || '',
    description: category?.description || '',
    display_order: category?.display_order ?? 0,
    is_active: category?.is_active ?? true,
  }));

  // Single thumbnail handling
  const [preview, setPreview] = useState(category?.thumbnail_url || '');
  const [thumbnailFile, setThumbnailFile] = useState(null);
  const [thumbnailRemoved, setThumbnailRemoved] = useState(false);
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
    setForm((curr) => ({ ...curr, [key]: value }));
    setFieldErrors((curr) => ({ ...curr, [key]: undefined }));
  };

  const setCheckbox = (key) => (event) => {
    const checked = event.target.checked;
    setForm((curr) => ({ ...curr, [key]: checked }));
  };

  const pickImage = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;

    if (!IMAGE_TYPES.includes(file.type)) {
      setError('Thumbnail must be a JPEG, PNG, or WebP image.');
      return;
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setError('Thumbnail must be under 10 MB.');
      return;
    }

    setError('');
    setFieldErrors((curr) => ({ ...curr, thumbnail: undefined }));
    setThumbnailFile(file);
    setThumbnailRemoved(false);
    setPreview(URL.createObjectURL(file));
  };

  const removeThumbnail = () => {
    setThumbnailFile(null);
    setThumbnailRemoved(true);
    setPreview('');
    if (fileRef.current) fileRef.current.value = '';
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setFieldErrors({});

    if (!form.name_en.trim()) {
      setFieldErrors({ name_en: 'English category name is required.' });
      return;
    }
    if (!form.name_bn.trim()) {
      setFieldErrors({ name_bn: 'Bengali category name is required.' });
      return;
    }

    setSaving(true);
    try {
      const payload = {
        name_en: form.name_en.trim(),
        name_bn: form.name_bn.trim(),
        slug: form.slug.trim(),
        description: form.description.trim(),
        display_order: Number(form.display_order) || 0,
        is_active: form.is_active,
      };

      if (thumbnailFile) {
        payload.thumbnail = thumbnailFile;
      } else if (thumbnailRemoved && category?.thumbnail_url) {
        payload.remove_thumbnail = true;
      }

      await onSave(payload, category?.id);
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to save category.'));
      setFieldErrors(getApiFieldErrors(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
      <div className="relative w-full max-w-xl rounded-2xl border border-line bg-linen shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-line px-6 py-4">
          <div>
            <h2 className="text-xl font-bold font-serif text-ink">
              {category ? 'Edit Category' : 'New Category'}
            </h2>
            <p className="text-xs text-muted font-bangla">
              {category ? 'ক্যাটাগরি সম্পাদনা করুন' : 'নতুন পোস্টার ক্যাটাগরি তৈরি করুন'}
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
                placeholder="e.g. Classic Cinema"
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
                placeholder="যেমন: ক্লাসিক সিনেমা"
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

          {/* Description */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
              Description
            </label>
            <textarea
              rows="3"
              value={form.description}
              onChange={set('description')}
              placeholder="Short description for storefront category browsing..."
              className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
            />
          </div>

          {/* Single Thumbnail Upload */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
              Category Thumbnail (Single Image)
            </label>
            <input
              ref={fileRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={pickImage}
              className="hidden"
            />
            {preview ? (
              <div className="flex items-center gap-4 rounded-xl border border-line bg-paper p-3">
                <img
                  src={preview}
                  alt="Category preview"
                  className="h-16 w-16 rounded-lg object-cover border border-line/60"
                />
                <div className="flex-1 min-w-0">
                  <p className="text-xs text-ink font-medium truncate">
                    {thumbnailFile ? thumbnailFile.name : 'Current thumbnail'}
                  </p>
                  <p className="text-[11px] text-muted">JPEG, PNG, WebP up to 10MB</p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => fileRef.current?.click()}
                    className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg border border-line text-ink hover:bg-linen transition-colors"
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Replace
                  </button>
                  <button
                    type="button"
                    onClick={removeThumbnail}
                    className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-lg text-red-600 hover:bg-red-50 transition-colors"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Remove
                  </button>
                </div>
              </div>
            ) : (
              <div
                onClick={() => fileRef.current?.click()}
                className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-line bg-paper/60 p-5 cursor-pointer hover:border-terracotta/60 hover:bg-terracotta/5 transition-all text-center"
              >
                <ImagePlus className="h-7 w-7 text-muted mb-1" />
                <span className="text-xs font-semibold text-ink">Upload Category Thumbnail</span>
                <span className="text-[11px] text-muted mt-0.5">Recommended square ratio (400x400)</span>
              </div>
            )}
            {fieldErrors.thumbnail && (
              <p className="mt-1 text-xs text-red-600">{fieldErrors.thumbnail}</p>
            )}
          </div>

          {/* Active status */}
          <div className="pt-2 border-t border-line/60">
            <label className="inline-flex items-center gap-2 cursor-pointer text-sm text-ink">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={setCheckbox('is_active')}
                className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta"
              />
              <span className="font-medium">Active (Visible in storefront and filters)</span>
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
              {saving ? 'Saving...' : category ? 'Save Changes' : 'Create Category'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
