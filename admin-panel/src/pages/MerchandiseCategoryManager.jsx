import { useCallback, useEffect, useState } from 'react';
import { Pencil, Plus, Search, Trash2, X, FolderTree } from 'lucide-react';
import { adminMerchandiseApi } from '../services/merchandiseApi';
import { getApiErrorMessage } from '../services/api';

const EMPTY_FORM = {
  name: '',
  slug: '',
  parent: '',
  description: '',
  display_order: 0,
  is_active: true,
  is_featured: false,
  seo_title: '',
  seo_description: '',
  imageFile: null,
};

export default function MerchandiseCategoryManager() {
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [error, setError] = useState('');
  const [modalError, setModalError] = useState('');
  const [notice, setNotice] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const list = await adminMerchandiseApi.getCategories({ search: search.trim() || undefined });
      setCategories(list);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not load merchandise categories.'));
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    load();
  }, [load]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setModalError('');
    setModalOpen(true);
  };

  const openEdit = (cat) => {
    setEditing(cat);
    setModalError('');
    setForm({
      name: cat.name || '',
      slug: cat.slug || '',
      parent: cat.parent ? String(cat.parent) : '',
      description: cat.description || '',
      display_order: cat.display_order ?? 0,
      is_active: Boolean(cat.is_active),
      is_featured: Boolean(cat.is_featured),
      seo_title: cat.seo_title || '',
      seo_description: cat.seo_description || '',
      imageFile: null,
    });
    setModalOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!form.name.trim()) {
      setError('Category name is required.');
      return;
    }
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const fd = new FormData();
      fd.append('name', form.name.trim());
      if (form.slug.trim()) fd.append('slug', form.slug.trim());
      if (form.parent) fd.append('parent', form.parent);
      fd.append('description', form.description || '');
      fd.append('display_order', String(Number(form.display_order) || 0));
      fd.append('is_active', String(Boolean(form.is_active)));
      fd.append('is_featured', String(Boolean(form.is_featured)));
      fd.append('seo_title', form.seo_title || '');
      fd.append('seo_description', form.seo_description || '');
      if (form.imageFile) fd.append('image', form.imageFile);

      if (editing) {
        await adminMerchandiseApi.updateCategory(editing.id, fd);
        setNotice(`Updated category "${form.name}".`);
      } else {
        await adminMerchandiseApi.createCategory(fd);
        setNotice(`Created category "${form.name}".`);
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Could not save category.');
      console.error('Merchandise category save failed:', {
        status: err?.response?.status,
        url: err?.config?.url,
        data: err?.response?.data,
        message: msg,
      });
      setModalError(msg);
      setError(msg);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (cat) => {
    if (!window.confirm(`Move merchandise category "${cat.name}" to the Recycle Bin?`)) return;
    setError('');
    setNotice('');
    try {
      const res = await adminMerchandiseApi.deleteCategory(cat.id);
      setNotice(res?.message || `Moved "${cat.name}" to Recycle Bin.`);
      await load();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not delete category.'));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-ink">Merchandise Categories</h1>
          <p className="mt-1 text-sm text-muted">
            Create unlimited custom categories (T-Shirts, Hoodies, Mugs, Tote Bags, Stickers, etc.) with parent/child hierarchy and SEO.
          </p>
        </div>
        <button type="button" onClick={openCreate} className="btn btn-primary">
          <Plus size={16} /> New Category
        </button>
      </div>

      {notice && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs font-medium text-emerald-800">{notice}</div>}
      {error && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      <div className="flex items-center gap-2 rounded-xl border border-line bg-paper p-3">
        <Search size={16} className="text-muted" />
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search merchandise categories…"
          className="flex-1 bg-transparent text-sm outline-none"
        />
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-paper">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line bg-sand/40 text-xs uppercase text-muted">
            <tr>
              <th className="px-4 py-3">Category</th>
              <th className="px-4 py-3">Parent</th>
              <th className="px-4 py-3">Slug</th>
              <th className="px-4 py-3">Products</th>
              <th className="px-4 py-3">Order</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {loading ? (
              <tr><td colSpan={7} className="px-4 py-8 text-center text-muted">Loading categories…</td></tr>
            ) : categories.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-muted">
                  <FolderTree size={28} className="mx-auto mb-2 opacity-40" />
                  No merchandise categories yet. Click &ldquo;New Category&rdquo; to create your first one.
                </td>
              </tr>
            ) : categories.map((cat) => (
              <tr key={cat.id} className="hover:bg-sand/20">
                <td className="px-4 py-3">
                  <div className="flex items-center gap-3">
                    {cat.image_url ? (
                      <img src={cat.image_url} alt={cat.name} className="h-10 w-10 rounded-lg border border-line object-cover" />
                    ) : (
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-line bg-linen text-xs text-muted">Img</div>
                    )}
                    <div>
                      <p className="font-semibold text-ink">{cat.name}</p>
                      {cat.is_featured && <span className="text-[10px] font-bold text-terracotta uppercase">Featured</span>}
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3 text-xs text-muted">{cat.parent_name || '—'}</td>
                <td className="px-4 py-3 font-mono text-xs text-muted">{cat.slug}</td>
                <td className="px-4 py-3 text-xs font-semibold">{cat.product_count ?? 0}</td>
                <td className="px-4 py-3 text-xs">{cat.display_order}</td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${cat.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-stone-200 text-stone-700'}`}>
                    {cat.is_active ? 'Active' : 'Hidden'}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="inline-flex items-center gap-1.5">
                    <button type="button" onClick={() => openEdit(cat)} className="rounded p-1.5 hover:bg-sand" title="Edit">
                      <Pencil size={15} />
                    </button>
                    <button type="button" onClick={() => handleDelete(cat)} className="rounded p-1.5 text-danger hover:bg-red-50" title="Move to Recycle Bin">
                      <Trash2 size={15} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {modalOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center p-4 overflow-y-auto" role="dialog" aria-modal="true">
          <div className="fixed inset-0 bg-ink/50" onClick={() => !saving && setModalOpen(false)} />
          <form onSubmit={handleSubmit} className="relative w-full max-w-xl rounded-xl border border-line bg-linen p-6 shadow-float space-y-4 my-auto">
            <div className="flex items-center justify-between border-b border-line pb-3">
              <h2 className="font-serif text-2xl text-ink">{editing ? 'Edit Category' : 'New Merchandise Category'}</h2>
              <button type="button" onClick={() => setModalOpen(false)}><X size={20} /></button>
            </div>
            {modalError && (
              <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-xs font-medium text-red-800" role="alert">
                {modalError}
              </div>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label">Name *</label>
                <input className="field" value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} required />
              </div>
              <div>
                <label className="label">Slug (auto if blank)</label>
                <input className="field font-mono text-xs" value={form.slug} onChange={(e) => setForm((f) => ({ ...f, slug: e.target.value }))} />
              </div>
              <div>
                <label className="label">Parent Category</label>
                <select className="field" value={form.parent} onChange={(e) => setForm((f) => ({ ...f, parent: e.target.value }))}>
                  <option value="">None (Top-Level)</option>
                  {categories.filter((c) => !editing || c.id !== editing.id).map((c) => (
                    <option key={c.id} value={String(c.id)}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label">Display Order</label>
                <input type="number" min="0" className="field" value={form.display_order} onChange={(e) => setForm((f) => ({ ...f, display_order: e.target.value }))} />
              </div>
            </div>
            <div>
              <label className="label">Description</label>
              <textarea rows={2} className="field !h-auto py-2" value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} />
            </div>
            <div>
              <label className="label">Category Image (JPEG, PNG, or WebP)</label>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
                onChange={(e) => {
                  const file = e.target.files?.[0] || null;
                  if (file && ((file.name || '').toLowerCase().endsWith('.svg') || (file.type || '').toLowerCase().includes('svg'))) {
                    setModalError(`"${file.name}" is an SVG file. SVG uploads are blocked for security; please upload JPEG, PNG, or WebP.`);
                    e.target.value = '';
                    setForm((f) => ({ ...f, imageFile: null }));
                    return;
                  }
                  setModalError('');
                  setForm((f) => ({ ...f, imageFile: file }));
                }}
                className="text-xs"
              />
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="label">SEO Title</label>
                <input className="field text-xs" value={form.seo_title} onChange={(e) => setForm((f) => ({ ...f, seo_title: e.target.value }))} />
              </div>
              <div>
                <label className="label">SEO Description</label>
                <input className="field text-xs" value={form.seo_description} onChange={(e) => setForm((f) => ({ ...f, seo_description: e.target.value }))} />
              </div>
            </div>
            <div className="flex flex-wrap gap-5 text-xs font-medium">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" className="accent-terracotta" checked={form.is_active} onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))} /> Active
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input type="checkbox" className="accent-terracotta" checked={form.is_featured} onChange={(e) => setForm((f) => ({ ...f, is_featured: e.target.checked }))} /> Featured
              </label>
            </div>
            <div className="flex justify-end gap-2 border-t border-line pt-3">
              <button type="button" onClick={() => setModalOpen(false)} className="btn btn-outline">Cancel</button>
              <button type="submit" disabled={saving} className="btn btn-primary">{saving ? 'Saving…' : 'Save Category'}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
