import { useEffect, useState } from 'react';
import { Sparkles, X } from 'lucide-react';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';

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
    rule_type: collection?.rule_type || 'MANUAL',
    rule_value: collection?.rule_value || '',
    display_order: collection?.display_order ?? 0,
    is_active: collection?.is_active ?? true,
  }));

  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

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

  const selectedRule = RULE_TYPES.find((r) => r.value === form.rule_type) || RULE_TYPES[0];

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

    setSaving(true);
    try {
      const payload = {
        name_en: form.name_en.trim(),
        name_bn: form.name_bn.trim(),
        slug: form.slug.trim(),
        description: form.description.trim(),
        rule_type: form.rule_type,
        rule_value: form.rule_type === 'TAG_MATCH' ? form.rule_value.trim() : '',
        display_order: Number(form.display_order) || 0,
        is_active: form.is_active,
      };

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
      <div className="relative w-full max-w-xl rounded-2xl border border-line bg-linen shadow-2xl">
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

          {/* Description */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wider text-muted mb-1">
              Description
            </label>
            <textarea
              rows="3"
              value={form.description}
              onChange={set('description')}
              placeholder="Short curation context or marketing subtitle..."
              className="w-full rounded-lg border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
            />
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
              <span className="font-medium">Active (Visible in homepage and collection carousels)</span>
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
