import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Box,
  CheckCircle2,
  Clock,
  Download,
  Filter,
  History,
  Package,
  PackagePlus,
  RefreshCw,
  Search,
  SlidersHorizontal,
} from 'lucide-react';
import { inventoryApi } from '../services/inventoryApi';
import { getApiErrorMessage } from '../services/api';
import { useBulkSelection } from '../hooks/useBulkSelection.js';
import {
  BulkActionToolbar,
  BulkResultSummary,
  SelectAllCheckbox,
} from '../components/BulkActionToolbar.jsx';
import StockAdjustModal from '../components/StockAdjustModal.jsx';

const formatDateTime = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? '—'
    : `${date.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })} ${date.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}`;
};

export default function InventoryManager() {
  const [activeTab, setActiveTab] = useState('products'); // 'products' or 'movements'

  // Overview stats
  const [overview, setOverview] = useState(null);
  const [overviewLoading, setOverviewLoading] = useState(true);

  // Products table state
  const [products, setProducts] = useState([]);
  const [productsLoading, setProductsLoading] = useState(true);
  const [productSearch, setProductSearch] = useState('');
  const [stockStatusFilter, setStockStatusFilter] = useState('all'); // all, low, out, in_stock
  const [categoryFilter, setCategoryFilter] = useState('all');

  // Movements table state
  const [movements, setMovements] = useState([]);
  const [movementsLoading, setMovementsLoading] = useState(false);
  const [movementSearch, setMovementSearch] = useState('');
  const [movementTypeFilter, setMovementTypeFilter] = useState('all');

  // Modal state
  const [adjustModalOpen, setAdjustModalOpen] = useState(false);
  const [selectedPosterForAdjust, setSelectedPosterForAdjust] = useState(null);
  const [notice, setNotice] = useState(null);
  const [exportingCsv, setExportingCsv] = useState(false);

  // Bulk selection & stock adjustment/correction
  const {
    selectedIds,
    selectedItems: selectedProducts,
    selectedCount,
    isSelected,
    toggleOne,
    allOnPageSelected,
    someOnPageSelected,
    toggleSelectAllOnPage,
    clearSelection,
  } = useBulkSelection(products);
  const [bulkModalMode, setBulkModalMode] = useState(null); // null | 'adjustment' | 'correction'
  const [bulkMovementType, setBulkMovementType] = useState('ADJUSTMENT');
  const [bulkReason, setBulkReason] = useState('');
  const [bulkNote, setBulkNote] = useState('');
  const [bulkQuantities, setBulkQuantities] = useState({});
  const [bulkSubmitting, setBulkSubmitting] = useState(false);
  const [bulkResult, setBulkResult] = useState(null);

  // Load Overview Data
  const loadOverview = useCallback(async () => {
    setOverviewLoading(true);
    try {
      const data = await inventoryApi.getOverview();
      setOverview(data);
    } catch {
      // overview error handled gracefully
    } finally {
      setOverviewLoading(false);
    }
  }, []);

  // Load Products List
  const loadProducts = useCallback(async () => {
    setProductsLoading(true);
    try {
      const params = {};
      if (stockStatusFilter !== 'all') params.status = stockStatusFilter;
      if (categoryFilter !== 'all') params.category = categoryFilter;
      if (productSearch) params.search = productSearch;

      const res = await inventoryApi.getProducts(params);
      setProducts(res.products);
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to load stock levels.') });
    } finally {
      setProductsLoading(false);
    }
  }, [stockStatusFilter, categoryFilter, productSearch]);

  // Load Movements History
  const loadMovements = useCallback(async () => {
    setMovementsLoading(true);
    try {
      const params = {};
      if (movementTypeFilter !== 'all') params.type = movementTypeFilter;
      if (movementSearch) params.search = movementSearch;

      const res = await inventoryApi.getMovements(params);
      setMovements(res.movements);
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to load stock movements.') });
    } finally {
      setMovementsLoading(false);
    }
  }, [movementTypeFilter, movementSearch]);

  // Initial load
  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (activeTab === 'products') {
      loadProducts();
    } else {
      loadMovements();
    }
  }, [activeTab, loadProducts, loadMovements]);

  useEffect(() => {
    const refreshAfterUndo = () => {
      loadOverview();
      loadProducts();
      if (activeTab === 'movements') loadMovements();
    };
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [activeTab, loadMovements, loadOverview, loadProducts]);

  const handleOpenAdjust = (poster = null) => {
    setSelectedPosterForAdjust(poster);
    setAdjustModalOpen(true);
  };

  const handleSaveAdjustment = async (adjustmentData) => {
    await inventoryApi.adjustStock(adjustmentData);
    setAdjustModalOpen(false);
    setSelectedPosterForAdjust(null);

    loadOverview();
    loadProducts();
    if (activeTab === 'movements') loadMovements();
  };

  const handleExportCsv = async (type = 'stock') => {
    setExportingCsv(true);
    try {
      await inventoryApi.downloadCsv(type);
      setNotice({ type: 'success', text: `Inventory ${type === 'stock' ? 'levels' : 'movements'} exported.` });
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'CSV export failed.') });
    } finally {
      setExportingCsv(false);
    }
  };

  const exportSelectedCsv = async () => {
    if (!selectedIds.length) return;
    setExportingCsv(true);
    try {
      await inventoryApi.downloadCsv('stock', selectedIds);
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Could not export selected inventory.') });
    } finally {
      setExportingCsv(false);
    }
  };

  const openBulkModal = (mode) => {
    if (!selectedProducts.length) return;
    const initialQuantities = {};
    selectedProducts.forEach((p) => {
      initialQuantities[p.id] = mode === 'correction' ? String(p.stock) : '';
    });
    setBulkQuantities(initialQuantities);
    setBulkMovementType(mode === 'correction' ? 'CORRECTION' : 'ADJUSTMENT');
    setBulkReason('');
    setBulkNote('');
    setBulkModalMode(mode);
  };

  const handleBulkAdjustSubmit = async (e) => {
    e.preventDefault();
    if (!selectedProducts.length) return;
    if (!bulkReason.trim()) {
      setNotice({ type: 'error', text: 'A stock adjustment reason is required.' });
      return;
    }

    const itemsPayload = selectedProducts.map((p) => {
      const rawVal = bulkQuantities[p.id];
      const numVal = Number(rawVal);
      return bulkModalMode === 'correction'
        ? { poster_id: p.id, target_stock: numVal }
        : { poster_id: p.id, quantity_change: numVal };
    });

    setBulkSubmitting(true);
    setBulkResult(null);
    setNotice(null);
    try {
      const resp = await inventoryApi.bulkAdjustStock({
        movement_type: bulkMovementType,
        reason: bulkReason.trim(),
        note: bulkNote.trim(),
        items: itemsPayload,
      });
      setBulkResult(resp);
      setBulkModalMode(null);
      clearSelection();
      refreshAll();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Bulk stock adjustment failed.') });
    } finally {
      setBulkSubmitting(false);
    }
  };

  // Distinct categories for product filter
  const categoriesList = useMemo(() => {
    const set = new Set();
    products.forEach((p) => {
      const categoryName = p.category_fk_name || p.category;
      if (categoryName) set.add(categoryName);
    });
    return Array.from(set);
  }, [products]);

  return (
    <div className="mx-auto max-w-7xl">
      {/* Top Header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl md:text-4xl font-serif">Inventory Management</h1>
          <p className="mt-1 text-sm text-muted">
            Track stock levels, monitor low-stock alerts, record movements, and audit inventory consistency.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="dropdown relative group">
            <button
              className="btn btn-outline btn-sm !h-10 text-xs font-semibold"
              disabled={exportingCsv}
              title="Download CSV"
            >
              <Download size={15} /> {exportingCsv ? 'Exporting…' : 'Export CSV'}
            </button>
            <div className="hidden group-hover:block group-focus-within:block absolute right-0 top-full pt-1 z-30">
              <div className="rounded-lg border border-line bg-white shadow-float py-1.5 w-48 text-xs">
                <button
                  type="button"
                  className="w-full text-left px-3.5 py-2 hover:bg-sand/70 font-medium text-ink"
                  onClick={() => handleExportCsv('stock')}
                >
                  Export Stock Levels
                </button>
                <button
                  type="button"
                  className="w-full text-left px-3.5 py-2 hover:bg-sand/70 font-medium text-ink"
                  onClick={() => handleExportCsv('movements')}
                >
                  Export Movement Log
                </button>
              </div>
            </div>
          </div>

          <button
            className="btn btn-primary btn-sm !h-10 text-xs font-semibold"
            onClick={() => handleOpenAdjust(null)}
          >
            <PackagePlus size={16} /> Adjust stock
          </button>
        </div>
      </div>

      {/* Alerts & Notices */}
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

      {/* METRIC OVERVIEW CARDS */}
      <div className="mt-6 grid grid-cols-2 lg:grid-cols-5 gap-3.5">
        {/* Total Stock */}
        <div className="card p-4">
          <div className="flex items-center justify-between text-muted mb-1.5">
            <span className="text-xs font-semibold tracking-wider uppercase">Total Stock</span>
            <Package size={17} className="text-terracotta" />
          </div>
          <p className="text-2xl font-bold text-ink">
            {overviewLoading ? '—' : Number(overview?.total_stock ?? 0).toLocaleString('en-IN')}
          </p>
          <span className="text-[11px] text-muted">across {overview?.total_products ?? 0} products</span>
        </div>

        {/* Available Products */}
        <div className="card p-4">
          <div className="flex items-center justify-between text-muted mb-1.5">
            <span className="text-xs font-semibold tracking-wider uppercase">Available</span>
            <CheckCircle2 size={17} className="text-emerald-600" />
          </div>
          <p className="text-2xl font-bold text-emerald-700">
            {overviewLoading ? '—' : overview?.available_products ?? 0}
          </p>
          <span className="text-[11px] text-muted">with stock &gt; 0</span>
        </div>

        {/* Low Stock Alerts */}
        <div className="card p-4 border-amber-200/80 bg-amber-50/20">
          <div className="flex items-center justify-between text-amber-800 mb-1.5">
            <span className="text-xs font-semibold tracking-wider uppercase">Low Stock</span>
            <AlertTriangle size={17} className="text-amber-600" />
          </div>
          <p className="text-2xl font-bold text-amber-800">
            {overviewLoading ? '—' : overview?.low_stock_products ?? 0}
          </p>
          <span className="text-[11px] text-amber-700">at or below threshold</span>
        </div>

        {/* Out of Stock */}
        <div className="card p-4 border-red-200/80 bg-red-50/20">
          <div className="flex items-center justify-between text-danger mb-1.5">
            <span className="text-xs font-semibold tracking-wider uppercase">Out of Stock</span>
            <AlertCircle size={17} className="text-danger" />
          </div>
          <p className="text-2xl font-bold text-danger">
            {overviewLoading ? '—' : overview?.out_of_stock_products ?? 0}
          </p>
          <span className="text-[11px] text-danger">zero units available</span>
        </div>

        {/* Estimated Stock Value */}
        <div className="card p-4 col-span-2 lg:col-span-1">
          <div className="flex items-center justify-between text-muted mb-1.5">
            <span className="text-xs font-semibold tracking-wider uppercase">Stock Value</span>
            <Box size={17} className="text-ink" />
          </div>
          <p className="text-2xl font-bold text-ink">
            {overviewLoading
              ? '—'
              : `₹${Number(overview?.estimated_stock_value ?? 0).toLocaleString('en-IN')}`}
          </p>
          <span className="text-[11px] text-muted">estimated cost basis</span>
        </div>
      </div>

      {/* LOW STOCK NOTIFICATION ALERT BANNER */}
      {overview?.low_stock_items?.length > 0 && (
        <div className="mt-5 rounded-xl border border-amber-300 bg-amber-50/70 p-4 shadow-xs">
          <div className="flex items-center justify-between mb-2.5">
            <div className="flex items-center gap-2 text-amber-900 font-semibold text-sm">
              <AlertTriangle size={17} className="text-amber-600" />
              <span>Low-Stock & Reorder Notifications ({overview.low_stock_items.length} items flagged)</span>
            </div>
            <button
              onClick={() => {
                setActiveTab('products');
                setStockStatusFilter('low');
              }}
              className="text-xs font-semibold text-amber-800 hover:underline"
            >
              View all low stock ➔
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5">
            {overview.low_stock_items.slice(0, 6).map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between bg-white/90 rounded-lg p-2.5 border border-amber-200 shadow-2xs"
              >
                <div className="min-w-0 pr-2">
                  <p className="font-semibold text-xs text-ink truncate">{item.title}</p>
                  <p className="text-[10px] text-muted font-mono">SKU: {item.sku || 'N/A'}</p>
                  <p className={`text-[11px] font-bold ${item.stock === 0 ? 'text-danger' : 'text-amber-800'}`}>
                    {item.stock === 0 ? 'Out of stock (0)' : `${item.stock} left (thresh: ${item.low_stock_threshold})`}
                  </p>
                </div>
                <button
                  onClick={() => handleOpenAdjust(item)}
                  className="rounded bg-terracotta text-white hover:bg-terracotta-dark px-2.5 py-1 text-xs font-semibold shrink-0 shadow-xs"
                >
                  Restock
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* MAIN VIEW CONTROLS & TABS */}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setActiveTab('products')}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold transition-colors ${
              activeTab === 'products'
                ? 'bg-ink text-linen'
                : 'text-muted hover:bg-sand hover:text-ink'
            }`}
          >
            <Package size={16} /> Stock Levels
          </button>
          <button
            onClick={() => setActiveTab('movements')}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold transition-colors ${
              activeTab === 'movements'
                ? 'bg-ink text-linen'
                : 'text-muted hover:bg-sand hover:text-ink'
            }`}
          >
            <History size={16} /> Movement History
          </button>
        </div>

        <span className="text-xs text-muted">
          {activeTab === 'products' ? `${products.length} products listed` : `${movements.length} movements logged`}
        </span>
      </div>

      {/* TAB 1: PRODUCT STOCK LEVELS */}
      {activeTab === 'products' && (
        <div className="mt-4 space-y-4">
          {/* Filters for Products */}
          <div className="card p-3.5">
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative flex-1 min-w-[220px]">
                <Search size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-faint" />
                <input
                  className="field pl-9 !h-9 text-xs"
                  placeholder="Search product title, Bengali name, SKU..."
                  value={productSearch}
                  onChange={(e) => setProductSearch(e.target.value)}
                />
              </div>

              {/* Status filter */}
              <div className="flex items-center gap-1">
                <span className="text-xs font-semibold text-muted mr-1 hidden sm:inline">Stock:</span>
                {[
                  { id: 'all', label: 'All' },
                  { id: 'low', label: 'Low Stock' },
                  { id: 'out', label: 'Out of Stock' },
                  { id: 'in_stock', label: 'Healthy' },
                ].map((s) => (
                  <button
                    key={s.id}
                    onClick={() => setStockStatusFilter(s.id)}
                    className={`px-3 py-1.5 rounded-full text-xs font-semibold transition-colors ${
                      stockStatusFilter === s.id
                        ? 'bg-ink text-linen'
                        : 'bg-sand/70 text-muted hover:bg-sand hover:text-ink'
                    }`}
                  >
                    {s.label}
                  </button>
                ))}
              </div>

              {/* Category filter */}
              {categoriesList.length > 0 && (
                <select
                  className="field !h-9 !w-auto text-xs py-0"
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                >
                  <option value="all">All Categories</option>
                  {categoriesList.map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
              )}
            </div>
          </div>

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
              onClick={() => openBulkModal('adjustment')}
              className="btn btn-primary btn-sm"
            >
              <SlidersHorizontal size={14} /> Bulk Stock Adjustment
            </button>
            <button
              type="button"
              onClick={() => openBulkModal('correction')}
              className="btn btn-outline btn-sm"
            >
              Bulk Stock Correction
            </button>
            <button
              type="button"
              onClick={exportSelectedCsv}
              disabled={exportingCsv}
              className="btn btn-outline btn-sm"
            >
              <Download size={14} /> Export Selected
            </button>
          </BulkActionToolbar>

          {/* Table */}
          <div className="card overflow-x-auto shadow-xs">
            <table className="w-full text-left text-sm">
              <thead className="bg-paper text-xs text-muted border-b border-line">
                <tr>
                  <th className="w-10 px-4 py-3">
                    <SelectAllCheckbox
                      checked={allOnPageSelected}
                      indeterminate={someOnPageSelected}
                      onChange={toggleSelectAllOnPage}
                      label="Select all displayed inventory products"
                    />
                  </th>
                  {['Product & Artwork', 'SKU', 'Category', 'Current Stock', 'Threshold', 'Stock Status', 'Valuation', 'Actions'].map(
                    (heading) => (
                      <th key={heading} className="px-4 py-3 font-semibold whitespace-nowrap">
                        {heading}
                      </th>
                    )
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {productsLoading ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-12 text-center text-muted">
                      Loading inventory stock levels…
                    </td>
                  </tr>
                ) : products.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-12 text-center text-muted">
                      No products match your current filters.
                    </td>
                  </tr>
                ) : (
                  products.map((p) => {
                    const isOut = p.stock_status === 'OUT_OF_STOCK';
                    const isLow = p.stock_status === 'LOW_STOCK';

                    return (
                      <tr
                        key={p.id}
                        className={`transition-colors ${
                          isSelected(p.id) ? 'bg-terracotta-tint/25' : 'hover:bg-sand/30'
                        }`}
                      >
                        <td className="w-10 px-4 py-3">
                          <input
                            type="checkbox"
                            checked={isSelected(p.id)}
                            onChange={() => toggleOne(p.id)}
                            aria-label={`Select inventory product ${p.title}`}
                            className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta cursor-pointer accent-terracotta"
                          />
                        </td>
                        {/* Artwork & Title */}
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-3">
                            <span className="grid h-12 w-9 shrink-0 place-items-center overflow-hidden rounded border border-line bg-terracotta-tint text-[9px] text-terracotta-dark shadow-xs">
                              {p.image_url ? (
                                <img src={p.image_url} alt={p.title} className="h-full w-full object-cover" />
                              ) : (
                                'No img'
                              )}
                            </span>
                            <div className="min-w-0 max-w-xs">
                              <p className="font-semibold text-xs text-ink truncate" title={p.title}>{p.title}</p>
                              {p.bengali_title && (
                                <p className="font-bangla text-[11px] text-terracotta truncate">{p.bengali_title}</p>
                              )}
                              <span className="text-[10px] text-muted font-mono">ID: #{p.id}</span>
                            </div>
                          </div>
                        </td>

                        {/* SKU */}
                        <td className="px-4 py-3 font-mono text-xs text-muted whitespace-nowrap">
                          {p.sku || '—'}
                        </td>

                        {/* Category */}
                        <td className="px-4 py-3 text-xs text-muted whitespace-nowrap">
                          {p.category_fk_name || p.category}
                        </td>

                        {/* Current Stock */}
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={`font-mono text-base font-bold ${
                              isOut ? 'text-danger' : isLow ? 'text-amber-700' : 'text-emerald-800'
                            }`}
                          >
                            {p.stock}
                          </span>
                          <span className="text-xs text-muted ml-1">units</span>
                        </td>

                        {/* Low Stock Threshold */}
                        <td className="px-4 py-3 font-mono text-xs text-muted whitespace-nowrap">
                          ≤ {p.low_stock_threshold ?? 5}
                        </td>

                        {/* Stock Status Badge */}
                        <td className="px-4 py-3 whitespace-nowrap">
                          {isOut ? (
                            <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold bg-red-100 text-danger">
                              <AlertCircle size={11} /> Out of Stock
                            </span>
                          ) : isLow ? (
                            <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold bg-amber-100 text-amber-800">
                              <AlertTriangle size={11} /> Low Stock
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold bg-emerald-100 text-emerald-800">
                              <CheckCircle2 size={11} /> In Stock
                            </span>
                          )}
                        </td>

                        {/* Valuation */}
                        <td className="px-4 py-3 whitespace-nowrap">
                          <p className="font-semibold text-xs text-ink">
                            ₹{Number(p.stock_value || 0).toLocaleString('en-IN')}
                          </p>
                          <span className="text-[10px] text-muted">
                            @ ₹{p.cost_price || p.base_price}/unit
                          </span>
                        </td>

                        {/* Actions */}
                        <td className="px-4 py-3 whitespace-nowrap">
                          <button
                            onClick={() => handleOpenAdjust(p)}
                            className="btn btn-outline btn-sm !h-7 text-xs font-semibold px-2.5 hover:border-terracotta hover:text-terracotta"
                          >
                            <PackagePlus size={13} /> Adjust
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 2: STOCK MOVEMENT HISTORY AUDIT LOG */}
      {activeTab === 'movements' && (
        <div className="mt-4 space-y-4">
          {/* Movement Filters */}
          <div className="card p-3.5">
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative flex-1 min-w-[220px]">
                <Search size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-faint" />
                <input
                  className="field pl-9 !h-9 text-xs"
                  placeholder="Search movement by product, reason, admin..."
                  value={movementSearch}
                  onChange={(e) => setMovementSearch(e.target.value)}
                />
              </div>

              {/* Movement Type Filter */}
              <select
                className="field !h-9 !w-auto text-xs py-0"
                value={movementTypeFilter}
                onChange={(e) => setMovementTypeFilter(e.target.value)}
              >
                <option value="all">All Movement Types</option>
                <option value="PURCHASE">Purchase / Restock (+)</option>
                <option value="RETURN">Customer Return (+)</option>
                <option value="DAMAGED">Damaged Goods (-)</option>
                <option value="SALE">Order Sale (-)</option>
                <option value="ADJUSTMENT">Manual Adjustment (±)</option>
                <option value="CORRECTION">Audit Correction (±)</option>
              </select>
            </div>
          </div>

          {/* Movements Table */}
          <div className="card overflow-x-auto shadow-xs">
            <table className="w-full text-left text-sm">
              <thead className="bg-paper text-xs text-muted border-b border-line">
                <tr>
                  {['Timestamp', 'Product', 'Movement Type', 'Change', 'Balance After', 'Reason / Note', 'Admin', 'Linked Order'].map(
                    (heading) => (
                      <th key={heading} className="px-4 py-3 font-semibold whitespace-nowrap">
                        {heading}
                      </th>
                    )
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {movementsLoading ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-12 text-center text-muted">
                      Loading stock movements audit log…
                    </td>
                  </tr>
                ) : movements.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-12 text-center text-muted">
                      No stock movements recorded yet.
                    </td>
                  </tr>
                ) : (
                  movements.map((m) => {
                    const isPositive = m.quantity_change > 0;
                    return (
                      <tr key={m.id} className="hover:bg-sand/30 transition-colors">
                        {/* Timestamp */}
                        <td className="px-4 py-3 whitespace-nowrap text-xs text-muted">
                          {formatDateTime(m.created_at)}
                        </td>

                        {/* Product */}
                        <td className="px-4 py-3 whitespace-nowrap">
                          <p className="font-semibold text-xs text-ink">{m.poster_title}</p>
                          {m.poster_sku && (
                            <span className="text-[10px] font-mono text-muted">SKU: {m.poster_sku}</span>
                          )}
                        </td>

                        {/* Type badge */}
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                              m.movement_type === 'PURCHASE' || m.movement_type === 'RETURN'
                                ? 'bg-emerald-100 text-emerald-800'
                                : m.movement_type === 'DAMAGED'
                                ? 'bg-red-100 text-red-800'
                                : m.movement_type === 'SALE'
                                ? 'bg-blue-100 text-blue-800'
                                : 'bg-sand text-muted'
                            }`}
                          >
                            {isPositive ? <ArrowUpRight size={11} /> : <ArrowDownRight size={11} />}
                            {m.movement_type_display || m.movement_type}
                          </span>
                        </td>

                        {/* Change */}
                        <td className="px-4 py-3 whitespace-nowrap font-mono text-sm font-bold">
                          <span className={isPositive ? 'text-emerald-700' : 'text-danger'}>
                            {isPositive ? `+${m.quantity_change}` : m.quantity_change}
                          </span>
                        </td>

                        {/* Running Balance */}
                        <td className="px-4 py-3 whitespace-nowrap font-mono text-xs font-semibold text-ink">
                          {m.running_balance} units
                        </td>

                        {/* Reason / Note */}
                        <td className="px-4 py-3 max-w-xs">
                          <p className="text-xs text-ink truncate" title={m.reason}>{m.reason || '—'}</p>
                          {m.note && (
                            <p className="text-[10px] text-muted italic truncate" title={m.note}>{m.note}</p>
                          )}
                        </td>

                        {/* Admin Identity */}
                        <td className="px-4 py-3 whitespace-nowrap text-xs text-muted font-medium">
                          {m.admin || 'System'}
                        </td>

                        {/* Linked Order */}
                        <td className="px-4 py-3 whitespace-nowrap text-xs">
                          {m.order_id ? (
                            <span className="font-mono text-terracotta font-semibold">
                              #{m.order_id}
                            </span>
                          ) : (
                            <span className="text-muted">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* STOCK ADJUSTMENT MODAL */}
      {adjustModalOpen && (
        <StockAdjustModal
          poster={selectedPosterForAdjust}
          allProducts={products}
          onSave={handleSaveAdjustment}
          onClose={() => {
            setAdjustModalOpen(false);
            setSelectedPosterForAdjust(null);
          }}
        />
      )}

      {/* BULK STOCK ADJUSTMENT / CORRECTION MODAL */}
      {bulkModalMode && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-labelledby="bulk-inventory-modal-title"
        >
          <form
            onSubmit={handleBulkAdjustSubmit}
            className="w-full max-w-2xl rounded-xl border border-line bg-paper p-6 shadow-xl space-y-4 max-h-[90vh] flex flex-col"
          >
            <div>
              <h3 id="bulk-inventory-modal-title" className="font-serif text-lg font-semibold text-ink">
                {bulkModalMode === 'correction' ? 'Bulk Stock Correction' : 'Bulk Stock Adjustment'} ({selectedCount} Product{selectedCount === 1 ? '' : 's'})
              </h3>
              <p className="mt-1 text-xs text-muted">
                {bulkModalMode === 'correction'
                  ? 'Set the exact target stock count for each selected product. Stock movement history will be recorded.'
                  : 'Enter a positive or negative quantity change for each selected product (e.g. +10 or -2).'}
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label htmlFor="bulk-movement-type" className="label">Movement Type</label>
                <select
                  id="bulk-movement-type"
                  className="field"
                  value={bulkMovementType}
                  onChange={(e) => setBulkMovementType(e.target.value)}
                >
                  <option value="ADJUSTMENT">Manual Adjustment</option>
                  <option value="PURCHASE">Purchase Receipt</option>
                  <option value="CORRECTION">Stock Correction</option>
                  <option value="DAMAGED">Damaged Goods</option>
                  <option value="RETURN">Customer Return</option>
                </select>
              </div>
              <div>
                <label htmlFor="bulk-inventory-reason" className="label">
                  Reason <span className="text-danger">*</span>
                </label>
                <input
                  id="bulk-inventory-reason"
                  type="text"
                  required
                  className="field"
                  value={bulkReason}
                  onChange={(e) => setBulkReason(e.target.value)}
                  placeholder="e.g. Monthly physical stock audit"
                />
              </div>
            </div>

            <div>
              <label htmlFor="bulk-inventory-note" className="label">Internal Note (optional)</label>
              <input
                id="bulk-inventory-note"
                type="text"
                className="field"
                value={bulkNote}
                onChange={(e) => setBulkNote(e.target.value)}
                placeholder="Optional audit note"
              />
            </div>

            <div className="overflow-y-auto rounded-lg border border-line bg-white flex-1">
              <table className="w-full text-left text-xs">
                <thead className="bg-sand/30 text-muted border-b border-line sticky top-0">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">Product</th>
                    <th className="px-3 py-2.5 font-semibold">Current</th>
                    <th className="px-3 py-2.5 font-semibold">
                      {bulkModalMode === 'correction' ? 'Target Stock' : 'Qty Change'}
                    </th>
                    <th className="px-3 py-2.5 font-semibold">Resulting</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {selectedProducts.map((p) => {
                    const rawVal = bulkQuantities[p.id] ?? '';
                    const parsed = rawVal === '' ? NaN : Number(rawVal);
                    const resulting = Number.isInteger(parsed)
                      ? (bulkModalMode === 'correction' ? parsed : p.stock + parsed)
                      : null;
                    const isInvalid = resulting !== null && resulting < 0;

                    return (
                      <tr key={p.id}>
                        <td className="px-3 py-2.5 font-medium text-ink max-w-[200px] truncate" title={p.title}>
                          {p.title}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-muted">{p.stock}</td>
                        <td className="px-3 py-2.5">
                          <input
                            type="number"
                            required
                            step="1"
                            min={bulkModalMode === 'correction' ? 0 : undefined}
                            className="field !h-8 !w-28 text-xs font-mono"
                            value={rawVal}
                            onChange={(e) =>
                              setBulkQuantities((prev) => ({ ...prev, [p.id]: e.target.value }))
                            }
                            placeholder={bulkModalMode === 'correction' ? String(p.stock) : '+/- qty'}
                          />
                        </td>
                        <td className={`px-3 py-2.5 font-mono font-semibold ${isInvalid ? 'text-danger' : 'text-ink'}`}>
                          {resulting === null ? '—' : isInvalid ? `${resulting} (Invalid)` : resulting}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setBulkModalMode(null)}
                disabled={bulkSubmitting}
                className="btn btn-outline btn-sm"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={bulkSubmitting}
                className="btn btn-primary btn-sm"
              >
                {bulkSubmitting ? 'Applying…' : `Confirm & Apply (${selectedCount})`}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
