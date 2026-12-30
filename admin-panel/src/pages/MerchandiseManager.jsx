import { useCallback, useEffect, useState } from 'react';
import { Package, Pencil, Plus, Search, Trash2, X } from 'lucide-react';
import { adminMerchandiseApi } from '../services/merchandiseApi';
import { getApiErrorMessage } from '../services/api';

const EMPTY_FORM = {
  title: '',
  slug: '',
  description: '',
  sku: '',
  categories: [],
  selling_price: '',
  original_price: '',
  cost_price: '',
  stock_quantity: 0,
  low_stock_threshold: 5,
  is_active: true,
  is_featured: false,
  is_new_arrival: false,
  is_best_seller: false,
  is_promotional: false,
  display_order: 0,
  badgesText: '',
  seo_title: '',
  seo_description: '',
  has_variants: false,
  schemaText: 'Size, Colour',
  variants: [],
  imageFiles: [],
};

export default function MerchandiseManager() {
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('');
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
      const [prodData, catList] = await Promise.all([
        adminMerchandiseApi.getProducts({
          status: statusFilter,
          category: categoryFilter || undefined,
          search: search.trim() || undefined,
          page_size: 50,
        }),
        adminMerchandiseApi.getCategories(),
      ]);
      const list = Array.isArray(prodData) ? prodData : (prodData?.results || []);
      setProducts(list);
      setCategories(catList);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not load merchandise products.'));
    } finally {
      setLoading(false);
    }
  }, [statusFilter, categoryFilter, search]);

  useEffect(() => {
    load();
  }, [load]);

  const openCreate = () => {
    setEditing(null);
    setForm(EMPTY_FORM);
    setModalError('');
    setModalOpen(true);
  };

  const openEdit = (p) => {
    setEditing(p);
    setModalError('');
    setForm({
      title: p.title || '',
      slug: p.slug || '',
      description: p.description || '',
      sku: p.sku || '',
      categories: Array.isArray(p.categories) ? p.categories.map(Number) : [],
      selling_price: p.selling_price ?? '',
      original_price: p.original_price ?? '',
      cost_price: p.cost_price ?? '',
      stock_quantity: p.stock_quantity ?? 0,
      low_stock_threshold: p.low_stock_threshold ?? 5,
      is_active: Boolean(p.is_active),
      is_featured: Boolean(p.is_featured),
      is_new_arrival: Boolean(p.is_new_arrival),
      is_best_seller: Boolean(p.is_best_seller),
      is_promotional: Boolean(p.is_promotional),
      display_order: p.display_order ?? 0,
      badgesText: Array.isArray(p.badges) ? p.badges.join(', ') : '',
      seo_title: p.seo_title || '',
      seo_description: p.seo_description || '',
      has_variants: Boolean(p.has_variants),
      schemaText: Array.isArray(p.variant_options_schema) && p.variant_options_schema.length > 0
        ? p.variant_options_schema.join(', ')
        : 'Size, Colour',
      variants: Array.isArray(p.variants) ? p.variants.map((v) => ({
        id: v.id,
        sku: v.sku || '',
        options: v.options || {},
        price: v.price ?? '',
        original_price: v.original_price ?? '',
        cost_price: v.cost_price ?? '',
        stock_quantity: v.stock_quantity ?? 0,
        is_active: v.is_active !== false,
      })) : [],
      imageFiles: [],
    });
    setModalOpen(true);
  };

  const schemaKeys = form.schemaText
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);

  const addVariantRow = () => {
    const emptyOpts = {};
    schemaKeys.forEach((k) => { emptyOpts[k] = ''; });
    setForm((f) => ({
      ...f,
      has_variants: true,
      variants: [...f.variants, { sku: '', options: emptyOpts, price: '', original_price: '', cost_price: '', stock_quantity: 0, is_active: true }],
    }));
  };

  const updateVariant = (idx, patch) => {
    setForm((f) => ({
      ...f,
      variants: f.variants.map((v, i) => (i === idx ? { ...v, ...patch } : v)),
    }));
  };

  const updateVariantOption = (idx, key, val) => {
    setForm((f) => ({
      ...f,
      variants: f.variants.map((v, i) => (i === idx ? { ...v, options: { ...(v.options || {}), [key]: val } } : v)),
    }));
  };

  const removeVariant = (idx) => {
    setForm((f) => ({ ...f, variants: f.variants.filter((_, i) => i !== idx) }));
  };

  const toggleCategory = (id) => {
    setForm((f) => ({
      ...f,
      categories: f.categories.includes(id) ? f.categories.filter((x) => x !== id) : [...f.categories, id],
    }));
  };

  const handleSelectImages = (event) => {
    const selected = Array.from(event.target.files || []);
    const allowedMimes = new Set(['image/jpeg', 'image/png', 'image/webp']);
    const allowedExts = ['.jpg', '.jpeg', '.png', '.webp'];
    const rejected = [];
    const accepted = [];
    selected.forEach((file) => {
      const lower = (file.name || '').toLowerCase();
      const isSvg = lower.endsWith('.svg') || lower.endsWith('.svgz') || (file.type || '').toLowerCase().includes('svg');
      const hasValidExt = allowedExts.some((ext) => lower.endsWith(ext));
      if (isSvg) {
        rejected.push(`"${file.name}" is an SVG file. SVG uploads are blocked for security reasons; upload JPEG, PNG, or WebP.`);
      } else if (!allowedMimes.has(file.type) && !hasValidExt) {
        rejected.push(`"${file.name}" is unsupported. Only JPEG, PNG, and WebP images are allowed.`);
      } else if (file.size > 10 * 1024 * 1024) {
        rejected.push(`"${file.name}" exceeds the 10MB image size limit.`);
      } else {
        accepted.push(file);
      }
    });
    if (rejected.length > 0) {
      setModalError(rejected.join(' | '));
      event.target.value = '';
    } else {
      setModalError('');
    }
    setForm((f) => ({ ...f, imageFiles: accepted }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setModalError('');
    setNotice('');
    try {
      const fd = new FormData();
      fd.append('title', form.title.trim());
      if (form.slug.trim()) fd.append('slug', form.slug.trim());
      fd.append('description', form.description || '');
      fd.append('sku', form.sku.trim().toUpperCase());
      fd.append('categories', JSON.stringify(form.categories));
      fd.append('selling_price', String(form.selling_price));
      fd.append('original_price', form.original_price === '' ? '' : String(form.original_price));
      fd.append('cost_price', form.cost_price === '' ? '' : String(form.cost_price));
      fd.append('stock_quantity', String(Math.max(0, Number(form.stock_quantity) || 0)));
      fd.append('low_stock_threshold', String(Math.max(0, Number(form.low_stock_threshold) || 5)));
      fd.append('is_active', String(Boolean(form.is_active)));
      fd.append('is_featured', String(Boolean(form.is_featured)));
      fd.append('is_new_arrival', String(Boolean(form.is_new_arrival)));
      fd.append('is_best_seller', String(Boolean(form.is_best_seller)));
      fd.append('is_promotional', String(Boolean(form.is_promotional)));
      fd.append('display_order', String(Number(form.display_order) || 0));
      fd.append('badges', JSON.stringify(form.badgesText.split(',').map((b) => b.trim()).filter(Boolean)));
      fd.append('seo_title', form.seo_title || '');
      fd.append('seo_description', form.seo_description || '');
      fd.append('has_variants', String(Boolean(form.has_variants)));
      fd.append('variant_options_schema', JSON.stringify(schemaKeys));
      if (form.has_variants) {
        fd.append('variants_data', JSON.stringify(form.variants));
      }
      (form.imageFiles || []).forEach((file) => fd.append('uploaded_images', file));

      if (editing) {
        await adminMerchandiseApi.updateProduct(editing.id, fd);
        setNotice(`Updated merchandise "${form.title}".`);
      } else {
        await adminMerchandiseApi.createProduct(fd);
        setNotice(`Created merchandise "${form.title}".`);
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      const detailedMsg = getApiErrorMessage(err, 'Could not save merchandise product.');
      console.error('Merchandise save failed:', {
        status: err?.response?.status,
        url: err?.config?.url,
        data: err?.response?.data,
        message: detailedMsg,
      });
      setModalError(detailedMsg);
      setError(detailedMsg);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (p) => {
    if (!window.confirm(`Move "${p.title}" to the Recycle Bin?`)) return;
    try {
      const res = await adminMerchandiseApi.deleteProduct(p.id);
      setNotice(res?.message || `Moved "${p.title}" to Recycle Bin.`);
      await load();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not delete merchandise product.'));
    }
  };

  const handleDeleteImage = async (productId, imgId) => {
    try {
      await adminMerchandiseApi.deleteImage(productId, imgId);
      setEditing((cur) => cur ? { ...cur, images: (cur.images || []).filter((i) => i.id !== imgId) } : cur);
      await load();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not remove image.'));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-serif text-3xl font-semibold text-ink">Merchandise Products</h1>
          <p className="mt-1 text-sm text-muted">
            Manage apparel, mugs, tote bags, stickers, and custom merchandise with independent fixed pricing, variations, and stock tracking.
          </p>
        </div>
        <button type="button" onClick={openCreate} className="btn btn-primary">
          <Plus size={16} /> Add Merchandise
        </button>
      </div>

      {notice && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs font-medium text-emerald-800">{notice}</div>}
      {error && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-paper p-3">
        <div className="flex flex-1 min-w-[200px] items-center gap-2">
          <Search size={16} className="text-muted" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by title or SKU…"
            className="flex-1 bg-transparent text-sm outline-none"
          />
        </div>
        <select className="field !h-9 !w-auto text-xs" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="all">All Active/Hidden</option>
          <option value="active">Active Only</option>
          <option value="inactive">Hidden Only</option>
          <option value="archived">Archived</option>
        </select>
        <select className="field !h-9 !w-auto text-xs" value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)}>
          <option value="">All Categories</option>
          {categories.map((c) => <option key={c.id} value={String(c.id)}>{c.name}</option>)}
        </select>
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-paper">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line bg-sand/40 text-xs uppercase text-muted">
            <tr>
              <th className="px-4 py-3">Product</th>
              <th className="px-4 py-3">SKU</th>
              <th className="px-4 py-3">Price</th>
              <th className="px-4 py-3">Cost (Admin)</th>
              <th className="px-4 py-3">Stock</th>
              <th className="px-4 py-3">Variants</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {loading ? (
              <tr><td colSpan={8} className="px-4 py-8 text-center text-muted">Loading merchandise…</td></tr>
            ) : products.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-muted">
                  <Package size={28} className="mx-auto mb-2 opacity-40" />
                  No merchandise products yet. Click &ldquo;Add Merchandise&rdquo; to launch your first item.
                </td>
              </tr>
            ) : products.map((p) => (
              <tr key={p.id} className="hover:bg-sand/20">
                <td className="px-4 py-3">
                  <div className="flex items-center gap-3">
                    {p.primary_image_url ? (
                      <img src={p.primary_image_url} alt={p.title} className="h-11 w-11 rounded-lg border border-line object-cover" />
                    ) : (
                      <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-line bg-linen text-xs text-muted">Img</div>
                    )}
                    <div>
                      <p className="font-semibold text-ink">{p.title}</p>
                      <p className="text-[11px] text-muted">
                        {(p.category_details || []).map((c) => c.name).join(', ') || 'Uncategorized'}
                      </p>
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3 font-mono text-xs">{p.sku}</td>
                <td className="px-4 py-3 text-xs">
                  <span className="font-bold text-ink">₹{p.selling_price}</span>
                  {p.original_price && Number(p.original_price) > Number(p.selling_price) && (
                    <span className="ml-1 text-muted line-through">₹{p.original_price}</span>
                  )}
                </td>
                <td className="px-4 py-3 text-xs text-muted">{p.cost_price ? `₹${p.cost_price}` : '—'}</td>
                <td className="px-4 py-3 text-xs">
                  <span className={`font-semibold ${p.effective_stock <= 0 ? 'text-danger' : p.is_low_stock ? 'text-amber-700' : 'text-emerald-700'}`}>
                    {p.effective_stock}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs text-muted">{p.has_variants ? `${p.variants?.length || 0} variants` : 'Single'}</td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${p.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-stone-200 text-stone-700'}`}>
                    {p.is_active ? 'Active' : 'Hidden'}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  <div className="inline-flex items-center gap-1.5">
                    <button type="button" onClick={() => openEdit(p)} className="rounded p-1.5 hover:bg-sand" title="Edit">
                      <Pencil size={15} />
                    </button>
                    <button type="button" onClick={() => handleDelete(p)} className="rounded p-1.5 text-danger hover:bg-red-50" title="Move to Recycle Bin">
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
          <form onSubmit={handleSubmit} className="relative max-h-[94vh] w-full max-w-4xl overflow-y-auto rounded-xl border border-line bg-linen p-6 shadow-float space-y-4 my-auto">
            <div className="flex items-center justify-between border-b border-line pb-3">
              <h2 className="font-serif text-2xl text-ink">{editing ? 'Edit Merchandise' : 'Add Merchandise Product'}</h2>
              <button type="button" onClick={() => setModalOpen(false)}><X size={20} /></button>
            </div>

            {modalError && (
              <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-xs font-medium text-red-800" role="alert">
                {modalError}
              </div>
            )}

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="label">Product Title *</label>
                <input className="field" value={form.title} onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))} required />
              </div>
              <div>
                <label className="label">SKU *</label>
                <input className="field font-mono text-xs uppercase" value={form.sku} onChange={(e) => setForm((f) => ({ ...f, sku: e.target.value }))} required />
              </div>
              <div>
                <label className="label">Selling Price (₹) *</label>
                <input type="number" step="0.01" min="0.01" className="field" value={form.selling_price} onChange={(e) => setForm((f) => ({ ...f, selling_price: e.target.value }))} required />
              </div>
              <div>
                <label className="label">Original / MRP Price (₹)</label>
                <input type="number" step="0.01" min="0" className="field" value={form.original_price} onChange={(e) => setForm((f) => ({ ...f, original_price: e.target.value }))} />
              </div>
              <div>
                <label className="label">Cost Price (₹, Admin-Only)</label>
                <input type="number" step="0.01" min="0" className="field" value={form.cost_price} onChange={(e) => setForm((f) => ({ ...f, cost_price: e.target.value }))} />
              </div>
              <div>
                <label className="label">Base Stock Quantity</label>
                <input type="number" min="0" className="field" value={form.stock_quantity} onChange={(e) => setForm((f) => ({ ...f, stock_quantity: e.target.value }))} />
              </div>
              <div>
                <label className="label">Low-Stock Threshold</label>
                <input type="number" min="0" className="field" value={form.low_stock_threshold} onChange={(e) => setForm((f) => ({ ...f, low_stock_threshold: e.target.value }))} />
              </div>
              <div>
                <label className="label">Display Order</label>
                <input type="number" min="0" className="field" value={form.display_order} onChange={(e) => setForm((f) => ({ ...f, display_order: e.target.value }))} />
              </div>
            </div>

            <div>
              <label className="label">Description</label>
              <textarea rows={3} className="field !h-auto py-2" value={form.description} onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))} />
            </div>

            <div>
              <label className="label">Assign Categories</label>
              <div className="flex flex-wrap gap-2 rounded-lg border border-line bg-white p-3">
                {categories.length === 0 ? (
                  <span className="text-xs text-muted">Create merchandise categories first.</span>
                ) : categories.map((c) => (
                  <label key={c.id} className="inline-flex items-center gap-1.5 rounded border border-line bg-linen px-2.5 py-1 text-xs cursor-pointer">
                    <input type="checkbox" className="accent-terracotta" checked={form.categories.includes(c.id)} onChange={() => toggleCategory(c.id)} />
                    <span>{c.name}</span>
                  </label>
                ))}
              </div>
            </div>

            {/* Gallery Images */}
            <div className="space-y-2 rounded-lg border border-line bg-white p-3">
              <label className="label">Product Gallery Images</label>
              {editing?.images?.length > 0 && (
                <div className="flex flex-wrap gap-2 mb-2">
                  {editing.images.map((img) => (
                    <div key={img.id} className="relative h-16 w-16 rounded-lg overflow-hidden border border-line">
                      <img src={img.image_url} alt={img.alt_text} className="h-full w-full object-cover" />
                      <button
                        type="button"
                        onClick={() => handleDeleteImage(editing.id, img.id)}
                        className="absolute right-0.5 top-0.5 rounded-full bg-danger p-0.5 text-white"
                      >
                        <X size={11} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <input
                type="file"
                multiple
                accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
                onChange={handleSelectImages}
                className="text-xs"
              />
              <p className="text-[11px] text-muted">
                Supported formats: JPEG, PNG, WebP (max 10MB each). SVG uploads are blocked for security.
                {form.imageFiles?.length > 0 && ` • Selected: ${form.imageFiles.map((f) => f.name).join(', ')}`}
              </p>
            </div>

            {/* Flexible Variations Builder */}
            <div className="space-y-3 rounded-lg border border-line bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="inline-flex items-center gap-2 text-xs font-semibold cursor-pointer">
                  <input type="checkbox" className="accent-terracotta" checked={form.has_variants} onChange={(e) => setForm((f) => ({ ...f, has_variants: e.target.checked }))} />
                  <span>Enable Variations (Sizes, Colours, Capacity, etc.)</span>
                </label>
                {form.has_variants && (
                  <button type="button" onClick={addVariantRow} className="btn btn-outline btn-sm">
                    <Plus size={13} /> Add Variation
                  </button>
                )}
              </div>
              {form.has_variants && (
                <>
                  <div>
                    <label className="label">Variation Attributes (comma-separated, e.g. Size, Colour)</label>
                    <input className="field !h-8 text-xs" value={form.schemaText} onChange={(e) => setForm((f) => ({ ...f, schemaText: e.target.value }))} />
                  </div>
                  <div className="space-y-2">
                    {form.variants.map((v, idx) => (
                      <div key={idx} className="flex flex-wrap items-center gap-2 rounded border border-line bg-linen/60 p-2 text-xs">
                        {schemaKeys.map((k) => (
                          <input
                            key={k}
                            placeholder={k}
                            className="field !h-8 !w-24 text-xs"
                            value={v.options?.[k] || ''}
                            onChange={(e) => updateVariantOption(idx, k, e.target.value)}
                          />
                        ))}
                        <input placeholder="SKU" className="field !h-8 !w-28 text-xs font-mono" value={v.sku} onChange={(e) => updateVariant(idx, { sku: e.target.value })} />
                        <input type="number" step="0.01" placeholder="Price ₹" className="field !h-8 !w-24 text-xs" value={v.price} onChange={(e) => updateVariant(idx, { price: e.target.value })} />
                        <input type="number" min="0" placeholder="Stock" className="field !h-8 !w-20 text-xs" value={v.stock_quantity} onChange={(e) => updateVariant(idx, { stock_quantity: Number(e.target.value) || 0 })} />
                        <label className="inline-flex items-center gap-1 cursor-pointer">
                          <input type="checkbox" className="accent-terracotta" checked={v.is_active !== false} onChange={(e) => updateVariant(idx, { is_active: e.target.checked })} /> On
                        </label>
                        <button type="button" onClick={() => removeVariant(idx)} className="ml-auto text-danger"><Trash2 size={14} /></button>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="label">Badges (comma-separated)</label>
                <input className="field text-xs" placeholder="Limited, Bestseller" value={form.badgesText} onChange={(e) => setForm((f) => ({ ...f, badgesText: e.target.value }))} />
              </div>
              <div>
                <label className="label">SEO Title</label>
                <input className="field text-xs" value={form.seo_title} onChange={(e) => setForm((f) => ({ ...f, seo_title: e.target.value }))} />
              </div>
              <div>
                <label className="label">SEO Description</label>
                <input className="field text-xs" value={form.seo_description} onChange={(e) => setForm((f) => ({ ...f, seo_description: e.target.value }))} />
              </div>
            </div>

            <div className="flex flex-wrap gap-5 text-xs font-medium pt-1">
              {[
                ['is_active', 'Published / Active'],
                ['is_featured', 'Featured'],
                ['is_new_arrival', 'New Arrival'],
                ['is_best_seller', 'Best Seller'],
                ['is_promotional', 'Promotional'],
              ].map(([field, label]) => (
                <label key={field} className="inline-flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" className="accent-terracotta" checked={Boolean(form[field])} onChange={(e) => setForm((f) => ({ ...f, [field]: e.target.checked }))} />
                  <span>{label}</span>
                </label>
              ))}
            </div>

            <div className="flex justify-end gap-2 border-t border-line pt-3">
              <button type="button" onClick={() => setModalOpen(false)} className="btn btn-outline">Cancel</button>
              <button type="submit" disabled={saving} className="btn btn-primary">{saving ? 'Saving…' : 'Save Merchandise'}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
