import { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation } from 'react-router-dom';
import {
  AlertTriangle,
  Archive,
  Copy,
  Download,
  Eye,
  EyeOff,
  Filter,
  Globe,
  Layers,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  Sparkles,
  Tag,
  Trash2,
} from 'lucide-react';
import { adminProductsApi } from '../services/productManagementApi';
import { getApiErrorMessage } from '../services/api';
import { useBulkSelection } from '../hooks/useBulkSelection.js';
import {
  BulkActionToolbar,
  BulkResultSummary,
  SelectAllCheckbox,
} from '../components/BulkActionToolbar.jsx';
import ProductModal from '../components/ProductModal.jsx';
import PricingModal from '../components/PricingModal.jsx';
import GlobalPricingModal from '../components/GlobalPricingModal.jsx';
import DeleteConfirmationModal from '../components/DeleteConfirmationModal.jsx';
import BulkPricingModal from '../components/BulkPricingModal.jsx';

const formatUpdatedAt = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString('en-IN');
};

export default function ProductManager() {
  const location = useLocation();
  const [products, setProducts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [categoryObjects, setCategoryObjects] = useState([]);
  const [lowStockThreshold, setLowStockThreshold] = useState(null);
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('all'); // all, active, inactive, archived
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [stockFilter, setStockFilter] = useState('all'); // all, low, out
  const [badgeFilter, setBadgeFilter] = useState('all'); // all, featured, new, bestseller
  const [pricingModeFilter, setPricingModeFilter] = useState('all'); // all, STANDARD, SPECIAL

  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState('');
  const [modalOpen, setModalOpen] = useState(Boolean(location.state?.add));
  const [editingProduct, setEditingProduct] = useState(null);
  const [pricingProduct, setPricingProduct] = useState(null);
  const [globalPricingOpen, setGlobalPricingOpen] = useState(false);
  const [bulkPricingOpen, setBulkPricingOpen] = useState(false);
  const [editLoading, setEditLoading] = useState(false);
  const [failedEditId, setFailedEditId] = useState(null);
  const [editError, setEditError] = useState('');
  const [notice, setNotice] = useState(null);
  const [actionLoadingId, setActionLoadingId] = useState(null);
  const [exportingCsv, setExportingCsv] = useState(false);

  const loadProducts = useCallback(async () => {
    setListLoading(true);
    setListError('');
    try {
      const [productRes, categoryRes] = await Promise.all([
        adminProductsApi.getAllWithMetadata({ status: statusFilter === 'archived' ? 'archived' : 'all' }),
        adminProductsApi.getCategories(),
      ]);
      setProducts(productRes.products);
      setLowStockThreshold(productRes.lowStockThreshold);
      if (categoryRes && categoryRes.length > 0) {
        setCategoryObjects(categoryRes);
        setCategories(categoryRes.map((c) => c.name_en || c));
      }
      return true;
    } catch (error) {
      setListError(getApiErrorMessage(error, 'Could not load products.'));
      return false;
    } finally {
      setListLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadProducts();
  }, [loadProducts]);

  useEffect(() => {
    const refreshAfterUndo = () => loadProducts();
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [loadProducts]);

  // Filtered list
  const filtered = useMemo(() => {
    return products.filter((product) => {
      const query = q.toLowerCase();
      const matchesSearch =
        !q ||
        product.title.toLowerCase().includes(query) ||
        product.bengaliTitle.includes(q) ||
        product.sku.toLowerCase().includes(query) ||
        product.tags.toLowerCase().includes(query) ||
        product.category.toLowerCase().includes(query);

      if (!matchesSearch) return false;

      // Status filter
      if (statusFilter === 'active' && (!product.isActive || product.isArchived)) return false;
      if (statusFilter === 'inactive' && (product.isActive || product.isArchived)) return false;
      if (statusFilter === 'archived' && !product.isArchived) return false;
      if (statusFilter === 'all' && product.isArchived) return false; // Hide archived in 'all' view

      // Category filter (checks primary category + multi-category assignments)
      if (categoryFilter !== 'all') {
        const matchesPrimary = product.category === categoryFilter;
        const matchesM2M = Array.isArray(product.categoryDetails)
          && product.categoryDetails.some((c) => c.name_en === categoryFilter || c.slug === categoryFilter);
        if (!matchesPrimary && !matchesM2M) return false;
      }

      // Stock filter
      const threshold = product.lowStockThreshold ?? lowStockThreshold ?? 5;
      if (stockFilter === 'low' && (product.stock <= 0 || product.stock > threshold)) return false;
      if (stockFilter === 'out' && product.stock > 0) return false;

      // Badge filter
      if (badgeFilter === 'featured' && !product.isFeatured) return false;
      if (badgeFilter === 'new' && !product.isNewArrival) return false;
      if (badgeFilter === 'bestseller' && !product.isBestSeller) return false;

      // Pricing mode filter
      if (pricingModeFilter !== 'all' && (product.pricingMode || 'STANDARD') !== pricingModeFilter) return false;

      return true;
    });
  }, [products, q, statusFilter, categoryFilter, stockFilter, badgeFilter, pricingModeFilter, lowStockThreshold]);

  const {
    selectedIds,
    selectedCount,
    isSelected,
    toggleOne,
    allOnPageSelected,
    someOnPageSelected,
    toggleSelectAllOnPage,
    clearSelection,
  } = useBulkSelection(filtered);

  const [bulkResult, setBulkResult] = useState(null);
  const [bulkConfirm, setBulkConfirm] = useState(null);
  const [bulkLoading, setBulkLoading] = useState(false);
  const [bulkCategoryModalOpen, setBulkCategoryModalOpen] = useState(false);
  const [bulkCategoryAction, setBulkCategoryAction] = useState('assign_category'); // assign_category | replace_category | add_category | remove_category | clear_categories
  const [bulkCategoryValue, setBulkCategoryValue] = useState('');
  const [bulkCategoryConfirmStep, setBulkCategoryConfirmStep] = useState(false);
  const [bulkFlagsModalOpen, setBulkFlagsModalOpen] = useState(false);
  const [bulkFlags, setBulkFlags] = useState({
    is_featured: null,
    is_new_arrival: null,
    is_best_seller: null,
  });

  const runBulkProductAction = async (payload) => {
    setBulkLoading(true);
    setBulkResult(null);
    setNotice(null);
    try {
      const resp = await adminProductsApi.bulkAction(payload);
      setBulkResult(resp);
      clearSelection();
      await loadProducts();
    } catch (error) {
      setNotice({ type: 'error', text: getApiErrorMessage(error, 'Bulk product action failed.') });
    } finally {
      setBulkLoading(false);
      setBulkConfirm(null);
      setBulkCategoryModalOpen(false);
      setBulkFlagsModalOpen(false);
    }
  };

  const promptBulkStatus = (action, label) => {
    if (!selectedIds.length) return;
    setBulkConfirm({
      action,
      title: action === 'archive' ? 'Confirm Deletion' : `${label} ${selectedCount} Product${selectedCount === 1 ? '' : 's'}`,
      message: action === 'archive'
        ? `Are you sure you want to delete/archive ${selectedCount} selected product${selectedCount === 1 ? '' : 's'}? Historical order items will remain safe, and they will be moved to the Recycle Bin where you can restore them anytime.`
        : `Apply "${label}" to ${selectedCount} selected product${selectedCount === 1 ? '' : 's'}? Existing images, prices, and stock levels will not be altered.`,
      confirmText: action === 'archive' ? 'Yes, Delete' : label,
      variant: action === 'archive' ? 'danger' : 'primary',
    });
  };

  const exportSelectedCsv = async () => {
    if (!selectedIds.length) return;
    setExportingCsv(true);
    try {
      await adminProductsApi.downloadCsv({ ids: selectedIds.join(',') });
    } catch (error) {
      setNotice({ type: 'error', text: getApiErrorMessage(error, 'Could not export selected products.') });
    } finally {
      setExportingCsv(false);
    }
  };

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

  const save = async (productData) => {
    if (editingProduct) {
      await adminProductsApi.update(editingProduct.id, productData);
      if (productData.imageRemoved && !productData.imageFile) {
        try {
          await adminProductsApi.removeImage(editingProduct.id);
        } catch {
          // Non-critical
        }
      }
    } else {
      await adminProductsApi.create(productData);
    }
    setModalOpen(false);
    setEditingProduct(null);
    setNotice({
      type: 'success',
      text: `Product "${productData.title}" ${editingProduct ? 'updated' : 'created'} successfully.`,
    });
    loadProducts();
  };

  const [deleteTarget, setDeleteTarget] = useState(null);

  const remove = (product) => {
    setDeleteTarget(product);
  };

  const confirmRemove = async () => {
    if (!deleteTarget) return;
    setNotice(null);
    setActionLoadingId(deleteTarget.id);
    try {
      await adminProductsApi.delete(deleteTarget.id);
      setDeleteTarget(null);
      loadProducts();
    } catch (error) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(error, 'Could not delete this product.'),
      });
      setDeleteTarget(null);
    } finally {
      setActionLoadingId(null);
    }
  };

  const duplicate = async (product) => {
    setActionLoadingId(product.id);
    try {
      const copy = await adminProductsApi.duplicate(product.id);
      setNotice({ type: 'success', text: `Duplicated "${product.title}" as "${copy.title}".` });
      loadProducts();
    } catch (error) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(error, 'Failed to duplicate product.'),
      });
    } finally {
      setActionLoadingId(null);
    }
  };

  const toggleArchive = async (product) => {
    setActionLoadingId(product.id);
    try {
      if (product.isArchived) {
        await adminProductsApi.activate(product.id);
      } else {
        await adminProductsApi.archive(product.id);
      }
      loadProducts();
    } catch (error) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(error, 'Could not change archive status.'),
      });
    } finally {
      setActionLoadingId(null);
    }
  };

  const exportCsv = async () => {
    setExportingCsv(true);
    try {
      await adminProductsApi.downloadCsv();
      setNotice({ type: 'success', text: 'Products CSV exported successfully.' });
    } catch (error) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(error, 'Could not export products to CSV.'),
      });
    } finally {
      setExportingCsv(false);
    }
  };

  const activeCount = products.filter((p) => p.isActive && !p.isArchived).length;
  const archivedCount = products.filter((p) => p.isArchived).length;
  const lowStockCount = products.filter((p) => {
    const thresh = p.lowStockThreshold ?? lowStockThreshold ?? 5;
    return p.isActive && !p.isArchived && p.stock > 0 && p.stock <= thresh;
  }).length;
  const outOfStockCount = products.filter((p) => p.isActive && !p.isArchived && p.stock === 0).length;

  return (
    <div className="mx-auto max-w-7xl">
      {/* Top Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl md:text-4xl font-serif">Product Management</h1>
          <p className="mt-1 text-sm text-muted">
            {products.length} total posters · {activeCount} active ·{' '}
            <span className="font-medium text-amber-700">{lowStockCount} low stock</span> ·{' '}
            <span className="font-medium text-danger">{outOfStockCount} out of stock</span>
            {archivedCount > 0 && ` · ${archivedCount} archived`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            className="btn btn-outline btn-sm !h-10 text-xs font-semibold"
            onClick={() => setGlobalPricingOpen(true)}
            title="Edit global mixed-design pricing table"
          >
            <Globe size={15} /> Global Pricing
          </button>
          <button
            className="btn btn-outline btn-sm !h-10 text-xs font-semibold"
            onClick={exportCsv}
            disabled={exportingCsv || listLoading}
            title="Download CSV export"
          >
            <Download size={15} /> {exportingCsv ? 'Exporting…' : 'Export CSV'}
          </button>
          <button className="btn btn-primary btn-sm !h-10 text-xs font-semibold" onClick={openNew}>
            <Plus size={16} /> Add poster
          </button>
        </div>
      </div>

      {/* General Notices */}
      {notice && (
        <div
          className={`mt-4 rounded-lg border p-3 text-sm flex items-center justify-between ${
            notice.type === 'success'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
              : 'border-red-200 bg-red-50 text-red-700'
          }`}
          role="status"
        >
          <span>{notice.text}</span>
          <button onClick={() => setNotice(null)} className="text-xs font-semibold opacity-70 hover:opacity-100">
            Dismiss
          </button>
        </div>
      )}

      {editError && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
          <span>{editError}</span>
          {failedEditId !== null && (
            <button className="font-semibold underline" onClick={() => openEdit(failedEditId)}>
              Retry loading product
            </button>
          )}
        </div>
      )}

      {/* SEARCH AND FILTER BAR */}
      <div className="card mt-6 p-4">
        <div className="flex flex-wrap items-center gap-3">
          {/* Search box */}
          <div className="relative flex-1 min-w-[240px]">
            <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-faint" />
            <input
              className="field pl-9 !h-10 text-xs"
              placeholder="Search by title, Bengali name, SKU, category, tags..."
              aria-label="Search posters"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>

          {/* Status selector */}
          <div className="flex items-center gap-1">
            <span className="text-xs font-semibold text-muted mr-1 hidden sm:inline">Status:</span>
            {['all', 'active', 'inactive', 'archived'].map((st) => (
              <button
                key={st}
                onClick={() => setStatusFilter(st)}
                className={`px-3 py-1.5 rounded-full text-xs font-semibold transition-colors capitalize ${
                  statusFilter === st ? 'bg-ink text-linen' : 'bg-sand/70 text-muted hover:bg-sand hover:text-ink'
                }`}
              >
                {st}
              </button>
            ))}
          </div>

          {/* Category dropdown */}
          <select
            className="field !h-10 !w-auto text-xs py-0"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          >
            <option value="all">All Categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>

          {/* Stock dropdown */}
          <select
            className="field !h-10 !w-auto text-xs py-0"
            value={stockFilter}
            onChange={(e) => setStockFilter(e.target.value)}
          >
            <option value="all">All Stock Levels</option>
            <option value="low">Low Stock Only</option>
            <option value="out">Out of Stock Only</option>
          </select>

          {/* Badges dropdown */}
          <select
            className="field !h-10 !w-auto text-xs py-0"
            value={badgeFilter}
            onChange={(e) => setBadgeFilter(e.target.value)}
          >
            <option value="all">All Badges</option>
            <option value="featured">Featured Only</option>
            <option value="new">New Arrivals Only</option>
            <option value="bestseller">Best Sellers Only</option>
          </select>

          {/* Pricing mode dropdown */}
          <select
            className="field !h-10 !w-auto text-xs py-0"
            aria-label="Filter by pricing type"
            value={pricingModeFilter}
            onChange={(e) => setPricingModeFilter(e.target.value)}
          >
            <option value="all">All Pricing Types</option>
            <option value="STANDARD">Standard Global</option>
            <option value="SPECIAL">Special Pricing</option>
          </select>
        </div>
      </div>

      <div className="mt-4 space-y-3">
        <BulkResultSummary
          result={bulkResult}
          itemLabel="product"
          onDismiss={() => setBulkResult(null)}
        />

        <BulkActionToolbar
          selectedCount={selectedCount}
          onClear={clearSelection}
          itemLabel="product"
        >
          <button
            type="button"
            onClick={() => promptBulkStatus('activate', 'Activate')}
            className="btn btn-outline btn-sm border-emerald-400 text-emerald-800 hover:bg-emerald-50"
          >
            Activate
          </button>
          <button
            type="button"
            onClick={() => promptBulkStatus('deactivate', 'Deactivate')}
            className="btn btn-outline btn-sm"
          >
            Deactivate
          </button>
          <button
            type="button"
            onClick={() => setBulkPricingOpen(true)}
            className="btn btn-outline btn-sm border-terracotta text-terracotta hover:bg-terracotta-tint/40"
          >
            <Layers size={14} /> Bulk Pricing
          </button>
          <button
            type="button"
            onClick={() => {
              setBulkCategoryAction('assign_category');
              setBulkCategoryValue(categoryObjects[0]?.id ? String(categoryObjects[0].id) : (categories[0] || ''));
              setBulkCategoryConfirmStep(false);
              setBulkCategoryModalOpen(true);
            }}
            className="btn btn-outline btn-sm"
          >
            Manage Categories
          </button>
          <button
            type="button"
            onClick={() => {
              setBulkFlags({ is_featured: null, is_new_arrival: null, is_best_seller: null });
              setBulkFlagsModalOpen(true);
            }}
            className="btn btn-outline btn-sm"
          >
            Update Flags
          </button>
          <button
            type="button"
            onClick={exportSelectedCsv}
            disabled={exportingCsv}
            className="btn btn-outline btn-sm"
          >
            <Download size={14} /> Export Selected
          </button>
          <button
            type="button"
            onClick={() => promptBulkStatus('archive', 'Archive')}
            className="btn btn-sm bg-danger text-white hover:bg-red-700"
          >
            <Archive size={14} /> Archive
          </button>
        </BulkActionToolbar>
      </div>

      {/* PRODUCTS TABLE */}
      <div className="card mt-4 overflow-x-auto shadow-xs">
        <table className="w-full text-left text-sm">
          <thead className="bg-paper text-xs text-muted border-b border-line">
            <tr>
              <th className="w-10 px-4 py-3">
                <SelectAllCheckbox
                  checked={allOnPageSelected}
                  indeterminate={someOnPageSelected}
                  onChange={toggleSelectAllOnPage}
                  label="Select all displayed products"
                />
              </th>
              {['Poster & Details', 'SKU', 'Category', 'Price & Margins', 'Stock', 'Status', 'Updated', 'Actions'].map(
                (heading) => (
                  <th key={heading} className="px-4 py-3 font-semibold whitespace-nowrap">
                    {heading}
                  </th>
                )
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-line/70">
            {listLoading ? (
              <tr>
                <td colSpan={9} className="px-4 py-12 text-center text-muted">
                  Loading catalog products…
                </td>
              </tr>
            ) : listError ? (
              <tr>
                <td colSpan={8} className="px-4 py-12 text-center">
                  <p className="text-danger">{listError}</p>
                  <button className="mt-2 font-semibold text-terracotta underline" onClick={loadProducts}>
                    Retry
                  </button>
                </td>
              </tr>
            ) : filtered.map((product) => {
              const thresh = product.lowStockThreshold ?? lowStockThreshold ?? 5;
              const isLow = product.stock > 0 && product.stock <= thresh;
              const isOut = product.stock === 0;

              return (
                <tr
                  key={product.id}
                  className={`transition-colors ${
                    isSelected(product.id) ? 'bg-terracotta-tint/25' : 'hover:bg-sand/30'
                  } ${product.isArchived ? 'opacity-65 bg-sand/15' : ''}`}
                >
                  <td className="w-10 px-4 py-3.5">
                    <input
                      type="checkbox"
                      checked={isSelected(product.id)}
                      onChange={() => toggleOne(product.id)}
                      aria-label={`Select product ${product.title}`}
                      className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta cursor-pointer accent-terracotta"
                    />
                  </td>
                  {/* Poster details with EXACTLY ONE image */}
                  <td className="px-4 py-3.5">
                    <div className="flex items-center gap-3">
                      <div className="grid h-16 w-12 shrink-0 place-items-center overflow-hidden rounded-md border border-line bg-terracotta-tint text-[10px] text-terracotta-dark shadow-xs relative">
                        {product.image ? (
                          <img
                            src={product.image}
                            alt={product.imageAlt || product.title}
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <span className="text-[10px] text-muted text-center px-1">No img</span>
                        )}
                      </div>
                      <div className="min-w-0 max-w-xs">
                        <p className="font-semibold leading-tight text-ink truncate" title={product.title}>
                          {product.title}
                        </p>
                        {product.bengaliTitle && (
                          <p className="mt-0.5 font-bangla text-xs text-terracotta truncate">
                            {product.bengaliTitle}
                          </p>
                        )}
                        <div className="mt-1 flex flex-wrap items-center gap-1.5">
                          <span className="text-[10px] font-mono text-muted">ID: {product.id}</span>
                          {product.isFeatured && (
                            <span className="rounded bg-amber-100 text-amber-800 text-[10px] px-1.5 py-0.2 font-semibold">
                              Featured
                            </span>
                          )}
                          {product.isNewArrival && (
                            <span className="rounded bg-blue-100 text-blue-800 text-[10px] px-1.5 py-0.2 font-semibold">
                              New
                            </span>
                          )}
                          {product.isBestSeller && (
                            <span className="rounded bg-purple-100 text-purple-800 text-[10px] px-1.5 py-0.2 font-semibold">
                              Best Seller
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                  </td>

                  {/* SKU */}
                  <td className="px-4 py-3.5 font-mono text-xs text-muted whitespace-nowrap">
                    {product.sku || '—'}
                  </td>

                  {/* Category */}
                  <td className="px-4 py-3.5 text-xs font-medium text-muted">
                    {Array.isArray(product.categoryDetails) && product.categoryDetails.length > 0 ? (
                      <div className="flex flex-wrap gap-1 max-w-[180px]">
                        {product.categoryDetails.map((cat) => (
                          <span
                            key={cat.id}
                            className="inline-block rounded-full bg-sand/80 px-2 py-0.5 text-[10px] font-semibold text-ink whitespace-nowrap"
                          >
                            {cat.name_en}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <span className="whitespace-nowrap">{product.category}</span>
                    )}
                  </td>

                  {/* Price & Margins */}
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    <div className="flex items-baseline gap-1.5">
                      <span className="font-semibold text-ink">
                        ₹{Number(product.basePrice).toLocaleString('en-IN')}
                      </span>
                      {product.mrp && Number(product.mrp) > Number(product.basePrice) && (
                        <span className="text-xs line-through text-muted">
                          ₹{Number(product.mrp).toLocaleString('en-IN')}
                        </span>
                      )}
                    </div>
                    {product.discountPct && (
                      <p className="text-[10px] font-bold text-emerald-700">
                        {product.discountPct}% OFF
                      </p>
                    )}
                    {Array.isArray(product.sizePricings) && product.sizePricings.length > 0 && (
                      <p className="text-[10px] text-muted mt-0.5">
                        {product.sizePricings
                          .filter((sp) => sp.is_enabled)
                          .map((sp) => `${sp.size} ₹${Number(sp.base_price).toLocaleString('en-IN')}`)
                          .join(' · ')}
                      </p>
                    )}
                    {product.pricingMode === 'SPECIAL' ? (
                      <span className="inline-flex items-center gap-1 mt-0.5 rounded bg-amber-100 px-1.5 py-0.2 text-[9px] font-bold text-amber-900">
                        <Tag size={9} /> Special Price
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 mt-0.5 rounded bg-terracotta-tint px-1.5 py-0.2 text-[9px] font-semibold text-terracotta-dark">
                        <Globe size={9} /> Global Bulk
                      </span>
                    )}
                    {product.costPrice && (
                      <p className="text-[10px] text-muted">
                        Cost: ₹{Number(product.costPrice).toLocaleString('en-IN')}
                      </p>
                    )}
                  </td>

                  {/* Stock */}
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    <div className="flex items-center gap-1.5">
                      {isOut && <AlertTriangle size={13} className="text-danger" />}
                      {isLow && <AlertTriangle size={13} className="text-amber-500" />}
                      <span
                        className={`font-medium ${
                          isOut ? 'text-danger font-semibold' : isLow ? 'text-amber-700 font-semibold' : 'text-ink'
                        }`}
                      >
                        {product.stock} in stock
                      </span>
                    </div>
                    {isLow && (
                      <p className="text-[10px] text-amber-600">Low (≤ {thresh})</p>
                    )}
                  </td>

                  {/* Status */}
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    {product.isArchived ? (
                      <span className="rounded-full px-2.5 py-0.5 text-xs font-semibold bg-gray-200 text-gray-700">
                        Archived
                      </span>
                    ) : product.isActive ? (
                      <span className="rounded-full px-2.5 py-0.5 text-xs font-semibold bg-emerald-100 text-emerald-800">
                        Active
                      </span>
                    ) : (
                      <span className="rounded-full px-2.5 py-0.5 text-xs font-semibold bg-sand text-muted">
                        Inactive
                      </span>
                    )}
                  </td>

                  {/* Updated date */}
                  <td className="whitespace-nowrap px-4 py-3.5 text-xs text-muted">
                    {formatUpdatedAt(product.updatedAt)}
                  </td>

                  {/* Action buttons */}
                  <td className="px-4 py-3.5 whitespace-nowrap">
                    <div className="flex items-center justify-end gap-1">
                      {/* Quick Pricing Management */}
                      <button
                        className="rounded p-1.5 text-muted hover:text-terracotta hover:bg-terracotta-tint/50 transition-colors"
                        aria-label={`Manage pricing for ${product.title}`}
                        onClick={() => setPricingProduct(product)}
                        disabled={actionLoadingId === product.id}
                        title="Manage sizes & bulk pricing"
                      >
                        <Tag size={15} />
                      </button>

                      {/* Edit */}
                      <button
                        className="rounded p-1.5 text-muted hover:text-ink hover:bg-sand transition-colors"
                        aria-label={`Edit ${product.title}`}
                        onClick={() => openEdit(product.id)}
                        disabled={actionLoadingId === product.id}
                        title="Edit poster"
                      >
                        <Pencil size={15} />
                      </button>

                      {/* Duplicate */}
                      <button
                        className="rounded p-1.5 text-muted hover:text-ink hover:bg-sand transition-colors"
                        aria-label={`Duplicate ${product.title}`}
                        onClick={() => duplicate(product)}
                        disabled={actionLoadingId === product.id}
                        title="Duplicate product"
                      >
                        <Copy size={15} />
                      </button>

                      {/* Archive / Activate */}
                      <button
                        className={`rounded p-1.5 transition-colors ${
                          product.isArchived ? 'text-amber-700 hover:bg-amber-100' : 'text-muted hover:text-ink hover:bg-sand'
                        }`}
                        aria-label={product.isArchived ? `Activate ${product.title}` : `Archive ${product.title}`}
                        onClick={() => toggleArchive(product)}
                        disabled={actionLoadingId === product.id}
                        title={product.isArchived ? 'Restore from archive' : 'Archive product'}
                      >
                        {product.isArchived ? <RotateCcw size={15} /> : <Archive size={15} />}
                      </button>

                      {/* Delete */}
                      <button
                        className="rounded p-1.5 text-danger hover:bg-red-50 transition-colors"
                        aria-label={`Delete ${product.title}`}
                        onClick={() => remove(product)}
                        disabled={actionLoadingId === product.id}
                        title="Delete product (5s undo)"
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
            {!listLoading && !listError && filtered.length === 0 && (
              <tr>
                <td colSpan={9} className="px-4 py-12 text-center text-muted">
                  {products.length === 0
                    ? 'No products yet. Click "Add poster" to get started.'
                    : `No products match your current filters.`}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {editLoading && (
        <p className="mt-3 text-sm text-muted" role="status">
          Loading product details…
        </p>
      )}

      {/* PRODUCT MODAL */}
      {modalOpen && (
        <ProductModal
          product={editingProduct}
          categories={categoryObjects.length > 0 ? categoryObjects : categories}
          onSave={save}
          onClose={() => {
            setModalOpen(false);
            setEditingProduct(null);
          }}
        />
      )}

      {/* STANDALONE PRICING MODAL */}
      {pricingProduct && (
        <PricingModal
          product={pricingProduct}
          onClose={() => setPricingProduct(null)}
          onSaved={() => {
            const title = pricingProduct.title;
            setPricingProduct(null);
            setNotice({
              type: 'success',
              text: `Pricing configuration updated for "${title}". New prices apply to future orders.`,
            });
            loadProducts();
          }}
        />
      )}

      {/* GLOBAL MIXED-DESIGN PRICING MODAL */}
      {globalPricingOpen && (
        <GlobalPricingModal
          onClose={() => setGlobalPricingOpen(false)}
          onSaved={() => {
            setGlobalPricingOpen(false);
            setNotice({
              type: 'success',
              text: 'Global pricing table updated. All Standard Global posters now use the new tiers; Special posters remain untouched.',
            });
            loadProducts();
          }}
        />
      )}

      {/* BULK PRICING ACTION MODAL */}
      {bulkPricingOpen && (
        <BulkPricingModal
          selectedIds={selectedIds}
          selectedCount={selectedCount}
          onClose={() => setBulkPricingOpen(false)}
          onExecute={async (payload) => {
            const resp = await adminProductsApi.bulkPricingAction(payload);
            setBulkResult(resp);
            setBulkPricingOpen(false);
            clearSelection();
            await loadProducts();
          }}
        />
      )}

      {/* BULK CONFIRMATION MODAL */}
      {bulkConfirm && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-xl">
            <h3 className="font-serif text-lg font-semibold text-ink">{bulkConfirm.title}</h3>
            <p className="mt-2 text-xs leading-relaxed text-muted">{bulkConfirm.message}</p>
            <div className="mt-5 flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setBulkConfirm(null)}
                disabled={bulkLoading}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => runBulkProductAction({ action: bulkConfirm.action, ids: selectedIds })}
                disabled={bulkLoading}
                className={`btn btn-sm ${
                  bulkConfirm.variant === 'danger'
                    ? 'bg-danger text-white hover:bg-red-700'
                    : 'btn-primary'
                }`}
              >
                {bulkLoading ? 'Applying…' : bulkConfirm.confirmText}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* BULK CATEGORY MANAGEMENT MODAL (All 5 Actions + Confirmation) */}
      {bulkCategoryModalOpen && (() => {
        const selectedCatObj = categoryObjects.find((c) => String(c.id) === String(bulkCategoryValue));
        const selectedCatName = selectedCatObj?.name_en || bulkCategoryValue;
        const needsCategory = bulkCategoryAction !== 'clear_categories';
        const actionLabels = {
          assign_category: 'Assign Category',
          replace_category: 'Replace Category',
          add_category: 'Add Category',
          remove_category: 'Remove Category',
          clear_categories: 'Clear All Categories',
        };
        const actionDescriptions = {
          assign_category: `Assign "${selectedCatName}" to ${selectedCount} selected product${selectedCount === 1 ? '' : 's'}.`,
          replace_category: `Replace existing category assignments with "${selectedCatName}" on ${selectedCount} selected product${selectedCount === 1 ? '' : 's'}.`,
          add_category: `Add "${selectedCatName}" alongside existing categories on ${selectedCount} selected product${selectedCount === 1 ? '' : 's'}.`,
          remove_category: `Remove "${selectedCatName}" from ${selectedCount} selected product${selectedCount === 1 ? '' : 's'}.`,
          clear_categories: `Remove ALL category assignments from ${selectedCount} selected product${selectedCount === 1 ? '' : 's'}. Products themselves will not be deleted.`,
        };
        return (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs"
            role="dialog"
            aria-modal="true"
            aria-label="Bulk Category Management"
          >
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!bulkCategoryConfirmStep) {
                  setBulkCategoryConfirmStep(true);
                  return;
                }
                const payload = {
                  action: bulkCategoryAction,
                  ids: selectedIds,
                };
                if (needsCategory) {
                  if (selectedCatObj?.id) payload.category_id = selectedCatObj.id;
                  else payload.category = bulkCategoryValue;
                }
                runBulkProductAction(payload);
              }}
              className="w-full max-w-lg rounded-xl border border-line bg-paper p-6 shadow-xl space-y-4"
            >
              <div>
                <h3 className="font-serif text-lg font-semibold text-ink">
                  Bulk Category Management ({selectedCount} Product{selectedCount === 1 ? '' : 's'})
                </h3>
                <p className="mt-1 text-xs text-muted">
                  Images, prices, and stock quantities will remain untouched.
                </p>
              </div>

              {!bulkCategoryConfirmStep ? (
                <>
                  <div className="space-y-2 text-xs">
                    <span className="label">Choose Action</span>
                    {[
                      ['assign_category', 'Assign Category', 'Set the selected category on all chosen products.'],
                      ['replace_category', 'Replace Category', 'Replace existing category assignments with the new category.'],
                      ['add_category', 'Add Category', 'Add another category without removing existing categories.'],
                      ['remove_category', 'Remove Category', 'Remove the chosen category from selected products.'],
                      ['clear_categories', 'Clear Categories', 'Remove all category assignments from selected products.'],
                    ].map(([val, title, desc]) => (
                      <label
                        key={val}
                        className={`flex items-start gap-2.5 rounded-lg border p-2.5 cursor-pointer transition-colors ${
                          bulkCategoryAction === val ? 'border-terracotta bg-white' : 'border-line bg-linen/40'
                        }`}
                      >
                        <input
                          type="radio"
                          name="bulkCategoryAction"
                          checked={bulkCategoryAction === val}
                          onChange={() => setBulkCategoryAction(val)}
                          className="mt-0.5 accent-terracotta"
                        />
                        <span>
                          <strong className="text-ink block">{title}</strong>
                          <span className="text-muted text-[11px]">{desc}</span>
                        </span>
                      </label>
                    ))}
                  </div>

                  {needsCategory && (
                    <div>
                      <label htmlFor="bulk-product-category" className="label">Target Category</label>
                      <select
                        id="bulk-product-category"
                        className="field"
                        value={bulkCategoryValue}
                        onChange={(e) => setBulkCategoryValue(e.target.value)}
                        required
                      >
                        {categoryObjects.length > 0
                          ? categoryObjects.map((cat) => (
                              <option key={cat.id} value={String(cat.id)}>
                                {cat.name_en}{cat.name_bn ? ` (${cat.name_bn})` : ''}{!cat.is_active ? ' [Inactive]' : ''}
                              </option>
                            ))
                          : categories.map((cat) => (
                              <option key={cat} value={cat}>{cat}</option>
                            ))}
                      </select>
                    </div>
                  )}
                </>
              ) : (
                <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950 space-y-1.5">
                  <p className="font-bold text-sm">Confirm: {actionLabels[bulkCategoryAction]}</p>
                  <p className="leading-relaxed">{actionDescriptions[bulkCategoryAction]}</p>
                  <p className="text-[11px] text-amber-800">Changes are saved directly to PostgreSQL with per-product reporting.</p>
                </div>
              )}

              <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-line/60">
                <button
                  type="button"
                  onClick={() => {
                    if (bulkCategoryConfirmStep) setBulkCategoryConfirmStep(false);
                    else setBulkCategoryModalOpen(false);
                  }}
                  disabled={bulkLoading}
                  className="btn btn-outline btn-sm"
                >
                  {bulkCategoryConfirmStep ? 'Back' : 'Cancel'}
                </button>
                <button
                  type="submit"
                  disabled={bulkLoading || (needsCategory && !bulkCategoryValue)}
                  className={`btn btn-sm ${bulkCategoryAction === 'clear_categories' && bulkCategoryConfirmStep ? 'bg-danger text-white hover:bg-red-700' : 'btn-primary'}`}
                >
                  {bulkLoading
                    ? 'Updating…'
                    : bulkCategoryConfirmStep
                      ? `Confirm (${selectedCount})`
                      : 'Review Changes'}
                </button>
              </div>
            </form>
          </div>
        );
      })()}

      {/* BULK UPDATE FLAGS MODAL */}
      {bulkFlagsModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const payload = { action: 'update_flags', ids: selectedIds };
              Object.entries(bulkFlags).forEach(([k, v]) => {
                if (v !== null) payload[k] = v;
              });
              runBulkProductAction(payload);
            }}
            className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-xl space-y-4"
          >
            <div>
              <h3 className="font-serif text-lg font-semibold text-ink">
                Update Promotional Flags ({selectedCount})
              </h3>
              <p className="mt-1 text-xs text-muted">
                Choose which promotional flags to set or leave unchanged.
              </p>
            </div>
            <div className="space-y-3 text-xs">
              {[
                ['is_featured', 'Featured Product'],
                ['is_new_arrival', 'New Arrival'],
                ['is_best_seller', 'Best Seller'],
              ].map(([key, label]) => (
                <div key={key} className="flex items-center justify-between gap-3">
                  <span className="font-semibold text-ink">{label}</span>
                  <select
                    className="field !h-9 !w-40 text-xs"
                    value={bulkFlags[key] === null ? 'unchanged' : String(bulkFlags[key])}
                    onChange={(e) => {
                      const val = e.target.value;
                      setBulkFlags((prev) => ({
                        ...prev,
                        [key]: val === 'unchanged' ? null : val === 'true',
                      }));
                    }}
                  >
                    <option value="unchanged">Leave unchanged</option>
                    <option value="true">Enable</option>
                    <option value="false">Disable</option>
                  </select>
                </div>
              ))}
            </div>
            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setBulkFlagsModalOpen(false)}
                disabled={bulkLoading}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={bulkLoading || Object.values(bulkFlags).every((v) => v === null)}
                className="btn btn-primary btn-sm"
              >
                {bulkLoading ? 'Updating…' : 'Apply Flags'}
              </button>
            </div>
          </form>
        </div>
      )}

      {deleteTarget && (
        <DeleteConfirmationModal
          title="Confirm Deletion"
          itemLabel={deleteTarget.title}
          message={`Are you sure you want to delete "${deleteTarget.title}"? Historical order items will remain safe. It will be moved to the Recycle Bin where you can restore it anytime.`}
          confirmText="Yes, Delete"
          cancelText="Cancel"
          loading={actionLoadingId === deleteTarget.id}
          onConfirm={confirmRemove}
          onCancel={() => setDeleteTarget(null)}
        />
      )}
    </div>
  );
}
