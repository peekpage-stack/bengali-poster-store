import { useCallback, useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { AlertTriangle, Pencil, Plus, Search, Trash2 } from 'lucide-react';
import { adminProductsApi } from '../services/productManagementApi';
import { getApiErrorMessage } from '../services/api';
import ProductModal from '../components/ProductModal.jsx';

const formatUpdatedAt = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString('en-IN');
};

export default function ProductManager() {
  const location = useLocation();
  const [products, setProducts] = useState([]);
  const [lowStockThreshold, setLowStockThreshold] = useState(null);
  const [q, setQ] = useState('');
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [modalOpen, setModalOpen] = useState(Boolean(location.state?.add));
  const [editingProduct, setEditingProduct] = useState(null);
  const [editLoading, setEditLoading] = useState(false);
  const [failedEditId, setFailedEditId] = useState(null);
  const [editError, setEditError] = useState('');
  const [notice, setNotice] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  const loadProducts = useCallback(async () => {
    setListLoading(true);
    setListError('');
    try {
      const result = await adminProductsApi.getAllWithMetadata();
      setProducts(result.products);
      setLowStockThreshold(result.lowStockThreshold);
      return true;
    } catch (error) {
      setListError(getApiErrorMessage(error, 'Could not load products.'));
      return false;
    } finally {
      setListLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProducts();
  }, [loadProducts]);

  const filtered = products.filter((product) => {
    const query = q.toLowerCase();
    return product.title.toLowerCase().includes(query)
      || product.bengaliTitle.includes(q)
      || product.category.toLowerCase().includes(query);
  });

  const openNew = () => {
    setEditingProduct(null);
    setNotice(null);
    setModalOpen(true);
  };

  const openEdit = async (id) => {
    setEditLoading(true);
    setEditError('');
    setFailedEditId(null);
    try {
      setEditingProduct(await adminProductsApi.getById(id));
      setModalOpen(true);
    } catch (error) {
      setEditError(getApiErrorMessage(error, 'Could not load the latest product data.'));
      setFailedEditId(id);
    } finally {
      setEditLoading(false);
    }
  };

  const save = async (product) => {
    if (editingProduct) {
      await adminProductsApi.update(editingProduct.id, product);
    } else {
      await adminProductsApi.create(product);
    }
    setModalOpen(false);
    setEditingProduct(null);
    setNotice({ type: 'success', text: `Product ${editingProduct ? 'updated' : 'created'} successfully.` });
    if (!await loadProducts()) {
      setNotice({ type: 'error', text: 'Product saved, but the list could not be refreshed. Use Retry to reload it.' });
    }
  };

  const remove = async (product) => {
    if (!window.confirm(`Delete "${product.title}"? This cannot be undone.`)) return;
    setNotice(null);
    setDeletingId(product.id);
    try {
      await adminProductsApi.delete(product.id);
      setNotice({ type: 'success', text: `"${product.title}" was deleted.` });
      if (!await loadProducts()) {
        setNotice({ type: 'error', text: 'Product deleted, but the list could not be refreshed. Use Retry to reload it.' });
      }
    } catch (error) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(error, 'Could not delete this product.'),
      });
    } finally {
      setDeletingId(null);
    }
  };

  const activeCount = products.filter((product) => product.isActive).length;
  const lowStockCount = lowStockThreshold === null
    ? null
    : products.filter((product) => product.isActive && product.stock > 0 && product.stock <= lowStockThreshold).length;

  return (
    <div className="mx-auto max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-4xl md:text-5xl">Products</h1>
          <p className="mt-1 text-muted">
            {products.length} products · {activeCount} active in storefront ·{' '}
            <span className="font-medium text-amber-700">
              {lowStockCount === null ? 'Low-stock threshold unavailable' : `${lowStockCount} low stock (≤ ${lowStockThreshold})`}
            </span>
          </p>
        </div>
        <button className="btn btn-primary" onClick={openNew}><Plus size={17} /> Add poster</button>
      </div>

      {notice && (
        <div className={`mt-4 rounded-lg border p-3 text-sm ${notice.type === 'success' ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-red-200 bg-red-50 text-red-700'}`} role="status">
          {notice.text}
        </div>
      )}

      {editError && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
          <span>{editError}</span>
          {failedEditId !== null && <button className="font-semibold underline" onClick={() => openEdit(failedEditId)}>Retry loading product</button>}
        </div>
      )}

      <div className="relative mt-6 max-w-sm">
        <Search size={17} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-faint" />
        <input
          className="field pl-10"
          placeholder="Search by title, Bengali name, or category..."
          aria-label="Search posters"
          value={q}
          onChange={(event) => setQ(event.target.value)}
        />
      </div>

      <div className="card mt-4 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-paper text-xs text-muted">
            <tr>{['Poster', 'Category', 'Base price', 'Stock', 'Status', 'Updated', ''].map((heading) => <th key={heading} className="px-4 py-2.5 font-semibold">{heading}</th>)}</tr>
          </thead>
          <tbody>
            {listLoading ? (
              <tr><td colSpan={7} className="px-4 py-10 text-center text-muted">Loading products…</td></tr>
            ) : listError ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center">
                  <p className="text-danger">{listError}</p>
                  <button className="mt-2 font-semibold text-terracotta underline" onClick={loadProducts}>Retry</button>
                </td>
              </tr>
            ) : filtered.map((product) => (
              <tr key={product.id} className="border-t border-line/70">
                <td className="px-4 py-3">
                  <div className="flex items-center gap-3">
                    <span className="grid h-14 w-10 shrink-0 place-items-center overflow-hidden rounded-md border border-line bg-terracotta-tint text-[10px] text-terracotta-dark shadow-xs">
                      {product.image ? <img src={product.image} alt={product.title} className="h-full w-full object-cover" /> : 'No img'}
                    </span>
                    <div>
                      <p className="font-semibold leading-tight text-ink">{product.title}</p>
                      {product.bengaliTitle && <p className="mt-0.5 font-bangla text-xs text-terracotta">{product.bengaliTitle}</p>}
                      <p className="mt-0.5 text-[10px] font-mono text-muted">ID: {product.id}</p>
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3 text-xs font-medium text-muted">{product.category}</td>
                <td className="px-4 py-3 font-semibold text-ink">₹{Number(product.basePrice).toLocaleString('en-IN')}</td>
                <td className={`px-4 py-3 ${product.stock > 0 && lowStockThreshold !== null && product.stock <= lowStockThreshold && product.isActive ? 'font-semibold text-amber-700' : ''} ${product.stock === 0 && product.isActive ? '!text-danger' : ''}`}>
                  <div className="flex items-center gap-1.5">
                    {product.stock === 0 && product.isActive && (
                      <AlertTriangle size={13} className="text-danger" />
                    )}
                    {product.stock > 0 && lowStockThreshold !== null && product.stock <= lowStockThreshold && product.isActive && (
                      <AlertTriangle size={13} className="text-amber-500" />
                    )}
                    <p className="font-medium">{product.stock} in stock</p>
                  </div>
                </td>
                <td className="px-4 py-3">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${product.isActive ? 'bg-emerald-100 text-emerald-800' : 'bg-sand text-muted'}`}>
                    {product.isActive ? 'Active' : 'Inactive'}
                  </span>
                </td>
                <td className="whitespace-nowrap px-4 py-3 text-xs text-muted">{formatUpdatedAt(product.updatedAt)}</td>
                <td className="px-4 py-3">
                  <div className="flex justify-end gap-1">
                    <button className="rounded p-2 hover:bg-sand" aria-label={`Edit ${product.title}`} onClick={() => openEdit(product.id)} disabled={editLoading || deletingId === product.id}><Pencil size={16} /></button>
                    <button className="rounded p-2 text-danger hover:bg-sand" aria-label={`Delete ${product.title}`} onClick={() => remove(product)} disabled={deletingId === product.id}><Trash2 size={16} /></button>
                  </div>
                </td>
              </tr>
            ))}
            {!listLoading && !listError && filtered.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-muted">
                  {products.length === 0 ? 'No products yet. Add a poster to get started.' : `No products match "${q}".`}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {editLoading && <p className="mt-3 text-sm text-muted" role="status">Loading the latest product details…</p>}
      {modalOpen && <ProductModal product={editingProduct} onSave={save} onClose={() => {
        setModalOpen(false);
        setEditingProduct(null);
      }} />}
    </div>
  );
}
