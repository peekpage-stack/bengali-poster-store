import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowUpDown,
  CheckCircle2,
  Edit2,
  FolderTree,
  Image as ImageIcon,
  Layers,
  Package,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Tag,
  Trash2,
  X,
} from 'lucide-react';
import categoryApi from '../services/categoryApi';
import CategoryModal from '../components/CategoryModal.jsx';
import CollectionModal from '../components/CollectionModal.jsx';
import CollectionProductsModal from '../components/CollectionProductsModal.jsx';
import { getApiErrorMessage } from '../services/api';

const RULE_TYPE_LABELS = {
  MANUAL: { label: 'Manual Selection', bn: 'হাতে বাছাই করা', color: 'bg-stone-100 text-stone-700 border-stone-200' },
  BEST_SELLERS: { label: 'Best Sellers', bn: 'বেস্ট সেলার', color: 'bg-amber-100 text-amber-800 border-amber-200' },
  NEW_ARRIVALS: { label: 'New Arrivals', bn: 'নতুন আগমন', color: 'bg-emerald-100 text-emerald-800 border-emerald-200' },
  TRENDING: { label: 'Trending', bn: 'ট্রেন্ডিং', color: 'bg-purple-100 text-purple-800 border-purple-200' },
  FESTIVAL_SPECIAL: { label: 'Festival Special', bn: 'উৎসব স্পেশাল', color: 'bg-rose-100 text-rose-800 border-rose-200' },
  LIMITED_EDITION: { label: 'Limited Edition', bn: 'সীমিত সংস্করণ', color: 'bg-blue-100 text-blue-800 border-blue-200' },
  TAG_MATCH: { label: 'Tag Match', bn: 'ট্যাগ ভিত্তিক', color: 'bg-cyan-100 text-cyan-800 border-cyan-200' },
};

export default function CategoryCollectionManager() {
  const [activeTab, setActiveTab] = useState('categories'); // 'categories' | 'collections'

  // Data states
  const [categories, setCategories] = useState([]);
  const [collections, setCollections] = useState([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL'); // 'ALL' | 'true' | 'false'
  const [ruleFilter, setRuleFilter] = useState('ALL');

  // Modals
  const [categoryModalOpen, setCategoryModalOpen] = useState(false);
  const [editingCategory, setEditingCategory] = useState(null);

  const [collectionModalOpen, setCollectionModalOpen] = useState(false);
  const [editingCollection, setEditingCollection] = useState(null);

  const [productsModalOpen, setProductsModalOpen] = useState(false);
  const [selectedCollectionForProducts, setSelectedCollectionForProducts] = useState(null);

  // Category Products Assignment Modal
  const [catProductsTarget, setCatProductsTarget] = useState(null);
  const [catProductsData, setCatProductsData] = useState(null);
  const [catProductsSearch, setCatProductsSearch] = useState('');
  const [catProductsSelected, setCatProductsSelected] = useState([]);
  const [catProductsLoading, setCatProductsLoading] = useState(false);

  // Generic Confirm Dialog & Notifications
  const [confirmDialog, setConfirmDialog] = useState(null);
  const [deleteCategoryTarget, setDeleteCategoryTarget] = useState(null);
  const [deleteReassignId, setDeleteReassignId] = useState('');
  const [deleteMode, setDeleteMode] = useState('remove'); // 'remove' | 'reassign'
  const [deletingCategory, setDeletingCategory] = useState(false);
  const [notice, setNotice] = useState(null);
  const [syncingId, setSyncingId] = useState(null);

  // Load Data
  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [catRes, colRes] = await Promise.all([
        categoryApi.getCategories({ search: search.trim() || undefined, is_active: statusFilter !== 'ALL' ? statusFilter : undefined }),
        categoryApi.getCollections({
          search: search.trim() || undefined,
          is_active: statusFilter !== 'ALL' ? statusFilter : undefined,
          rule_type: ruleFilter !== 'ALL' ? ruleFilter : undefined,
        }),
      ]);
      setCategories(catRes.categories);
      setCollections(colRes.collections);
    } catch (err) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(err, 'Failed to fetch categories and collections.'),
      });
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, ruleFilter]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    const refreshAfterUndo = () => loadData();
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [loadData]);

  // Stats
  const stats = useMemo(() => {
    const totalCat = categories.length;
    const activeCat = categories.filter((c) => c.is_active).length;
    const totalCol = collections.length;
    const ruleCol = collections.filter((c) => c.rule_type && c.rule_type !== 'MANUAL').length;
    return { totalCat, activeCat, totalCol, ruleCol };
  }, [categories, collections]);

  // Category Actions
  const handleSaveCategory = async (payload, id) => {
    if (id) {
      await categoryApi.updateCategory(id, payload);
      setNotice({ type: 'success', text: 'Category updated successfully.' });
    } else {
      await categoryApi.createCategory(payload);
      setNotice({ type: 'success', text: 'Category created successfully.' });
    }
    loadData();
  };

  const handleDeleteCategory = (cat) => {
    setDeleteCategoryTarget(cat);
    const otherCats = categories.filter((c) => c.id !== cat.id);
    setDeleteMode(cat.product_count > 0 && otherCats.length > 0 ? 'reassign' : 'remove');
    setDeleteReassignId(otherCats[0]?.id ? String(otherCats[0].id) : '');
  };

  const confirmDeleteCategory = async () => {
    if (!deleteCategoryTarget) return;
    setDeletingCategory(true);
    try {
      const options = deleteMode === 'reassign' && deleteReassignId
        ? { reassign_to: deleteReassignId, mode: 'reassign' }
        : { mode: 'remove' };
      const res = await categoryApi.deleteCategory(deleteCategoryTarget.id, options);
      setNotice({
        type: 'success',
        text: res?.message || `Category "${deleteCategoryTarget.name_en}" deleted safely.`,
      });
      setDeleteCategoryTarget(null);
      loadData();
    } catch (err) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(err, 'Failed to delete category.'),
      });
    } finally {
      setDeletingCategory(false);
    }
  };

  // Collection Actions
  const handleSaveCollection = async (payload, id) => {
    if (id) {
      await categoryApi.updateCollection(id, payload);
      setNotice({ type: 'success', text: 'Collection updated successfully.' });
    } else {
      await categoryApi.createCollection(payload);
      setNotice({ type: 'success', text: 'Collection created successfully.' });
    }
    loadData();
  };

  const handleDeleteCollection = (col) => {
    setConfirmDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete collection "${col.name_en}" (${col.name_bn})? This will not delete the posters themselves. It will be moved to the Recycle Bin where you can restore it anytime.`,
      confirmLabel: 'Yes, Delete',
      onConfirm: async () => {
        setConfirmDialog(null);
        try {
          await categoryApi.deleteCollection(col.id);
          loadData();
        } catch (err) {
          setNotice({
            type: 'error',
            text: getApiErrorMessage(err, 'Failed to delete collection.'),
          });
        }
      },
    });
  };

  const handleSyncRule = async (col) => {
    setSyncingId(col.id);
    try {
      const res = await categoryApi.syncCollectionRule(col.id);
      setNotice({
        type: 'success',
        text: res.message || `Successfully synced ${res.synced_count} items for ${col.name_en}.`,
      });
      loadData();
    } catch (err) {
      setNotice({
        type: 'error',
        text: getApiErrorMessage(err, 'Failed to sync collection rule.'),
      });
    } finally {
      setSyncingId(null);
    }
  };

  const handleSaveCollectionProducts = async (collectionId, productIds, itemsPricing) => {
    const payload = Array.isArray(itemsPricing)
      ? { items_pricing: itemsPricing }
      : { product_ids: productIds };
    await categoryApi.updateCollection(collectionId, payload);
    setNotice({ type: 'success', text: 'Collection products & pricing updated successfully.' });
    loadData();
  };

  const openCategoryProductsModal = async (cat, searchTerm = '') => {
    setCatProductsTarget(cat);
    setCatProductsLoading(true);
    try {
      const data = await categoryApi.getCategoryProducts(cat.id, searchTerm);
      setCatProductsData(data);
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to load category products.') });
    } finally {
      setCatProductsLoading(false);
    }
  };

  const handleBulkCategoryProducts = async (action, idsOverride) => {
    if (!catProductsTarget) return;
    const ids = idsOverride || catProductsSelected;
    if (!ids.length) return;
    setCatProductsLoading(true);
    try {
      const res = await categoryApi.manageCategoryProducts(catProductsTarget.id, action, ids);
      setNotice({ type: 'success', text: res.message || 'Category products updated.' });
      setCatProductsSelected([]);
      await openCategoryProductsModal(catProductsTarget, catProductsSearch);
      loadData();
    } catch (err) {
      setNotice({ type: 'error', text: getApiErrorMessage(err, 'Failed to update category products.') });
    } finally {
      setCatProductsLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Notice Message */}
      {notice && (
        <div
          className={`flex items-center justify-between rounded-xl border p-4 text-xs font-medium ${
            notice.type === 'error'
              ? 'border-red-200 bg-red-50 text-red-800'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800'
          }`}
        >
          <div className="flex items-center gap-2">
            {notice.type === 'error' ? (
              <AlertCircle className="h-4 w-4 text-red-600" />
            ) : (
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            )}
            <span>{notice.text}</span>
          </div>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="p-1 rounded hover:bg-black/5 transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-3xl font-bold font-serif text-ink">Categories & Collections</h1>
            <span className="text-sm font-bangla text-terracotta bg-terracotta/10 px-2.5 py-0.5 rounded-full border border-terracotta/20 font-medium">
              ক্যাটাগরি ও কালেকশন
            </span>
          </div>
          <p className="mt-1 text-xs text-muted">
            Manage product taxonomy, Bengali genres, display order, and automated promotional collections.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={loadData}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-line bg-paper text-ink hover:bg-linen transition-colors"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          {activeTab === 'categories' ? (
            <button
              type="button"
              onClick={() => {
                setEditingCategory(null);
                setCategoryModalOpen(true);
              }}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-terracotta text-white hover:bg-terracotta-dark shadow-sm transition-colors"
            >
              <Plus className="h-4 w-4" /> New Category
            </button>
          ) : (
            <button
              type="button"
              onClick={() => {
                setEditingCollection(null);
                setCollectionModalOpen(true);
              }}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-terracotta text-white hover:bg-terracotta-dark shadow-sm transition-colors"
            >
              <Plus className="h-4 w-4" /> New Collection
            </button>
          )}
        </div>
      </div>

      {/* KPI Overview Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-line bg-paper p-4">
          <div className="flex items-center justify-between text-muted mb-1">
            <span className="text-xs font-bold uppercase tracking-wider">Total Categories</span>
            <FolderTree className="h-4 w-4 text-terracotta" />
          </div>
          <p className="text-2xl font-bold text-ink">{stats.totalCat}</p>
          <p className="text-[11px] text-muted font-bangla mt-0.5">{stats.activeCat} সক্রিয় ক্যাটাগরি</p>
        </div>

        <div className="rounded-xl border border-line bg-paper p-4">
          <div className="flex items-center justify-between text-muted mb-1">
            <span className="text-xs font-bold uppercase tracking-wider">Active Taxonomy</span>
            <Tag className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="text-2xl font-bold text-emerald-700">{stats.activeCat}</p>
          <p className="text-[11px] text-muted mt-0.5">Visible on storefront</p>
        </div>

        <div className="rounded-xl border border-line bg-paper p-4">
          <div className="flex items-center justify-between text-muted mb-1">
            <span className="text-xs font-bold uppercase tracking-wider">Collections</span>
            <Layers className="h-4 w-4 text-amber-600" />
          </div>
          <p className="text-2xl font-bold text-ink">{stats.totalCol}</p>
          <p className="text-[11px] text-muted font-bangla mt-0.5">কিউরেটেড কালেকশন</p>
        </div>

        <div className="rounded-xl border border-line bg-paper p-4">
          <div className="flex items-center justify-between text-muted mb-1">
            <span className="text-xs font-bold uppercase tracking-wider">Automated Rules</span>
            <Sparkles className="h-4 w-4 text-purple-600" />
          </div>
          <p className="text-2xl font-bold text-purple-700">{stats.ruleCol}</p>
          <p className="text-[11px] text-muted mt-0.5">Best Sellers, New, Trending</p>
        </div>
      </div>

      {/* Tab Switcher & Filter Bar */}
      <div className="rounded-2xl border border-line bg-paper p-4 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-line pb-4">
          {/* Tabs */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveTab('categories')}
              className={`inline-flex items-center gap-2 px-4 py-2 text-xs font-bold rounded-xl transition-all ${
                activeTab === 'categories'
                  ? 'bg-terracotta text-white shadow-sm'
                  : 'bg-linen text-muted hover:text-ink'
              }`}
            >
              <FolderTree className="h-4 w-4" />
              <span>Categories (ক্যাটাগরি)</span>
              <span className={`px-2 py-0.5 text-[10px] rounded-full ${
                activeTab === 'categories' ? 'bg-white/20 text-white' : 'bg-line text-muted'
              }`}>
                {categories.length}
              </span>
            </button>

            <button
              type="button"
              onClick={() => setActiveTab('collections')}
              className={`inline-flex items-center gap-2 px-4 py-2 text-xs font-bold rounded-xl transition-all ${
                activeTab === 'collections'
                  ? 'bg-terracotta text-white shadow-sm'
                  : 'bg-linen text-muted hover:text-ink'
              }`}
            >
              <Layers className="h-4 w-4" />
              <span>Collections (কালেকশন)</span>
              <span className={`px-2 py-0.5 text-[10px] rounded-full ${
                activeTab === 'collections' ? 'bg-white/20 text-white' : 'bg-line text-muted'
              }`}>
                {collections.length}
              </span>
            </button>
          </div>

          {/* Search & Status Filters */}
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative min-w-[220px]">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search by name, বাংলা or slug..."
                className="w-full pl-9 pr-3 py-1.5 text-xs rounded-lg border border-line bg-white placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
              />
            </div>

            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-1.5 text-xs rounded-lg border border-line bg-white text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
            >
              <option value="ALL">All Statuses</option>
              <option value="true">Active Only</option>
              <option value="false">Inactive Only</option>
            </select>

            {activeTab === 'collections' && (
              <select
                value={ruleFilter}
                onChange={(e) => setRuleFilter(e.target.value)}
                className="px-3 py-1.5 text-xs rounded-lg border border-line bg-white text-ink focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
              >
                <option value="ALL">All Rules</option>
                <option value="MANUAL">Manual</option>
                <option value="BEST_SELLERS">Best Sellers</option>
                <option value="NEW_ARRIVALS">New Arrivals</option>
                <option value="TRENDING">Trending</option>
                <option value="FESTIVAL_SPECIAL">Festival Special</option>
                <option value="LIMITED_EDITION">Limited Edition</option>
                <option value="TAG_MATCH">Tag Match</option>
              </select>
            )}
          </div>
        </div>

        {/* Categories Tab Content */}
        {activeTab === 'categories' && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-linen/50 text-muted uppercase tracking-wider font-semibold">
                <tr>
                  <th className="py-3 px-4">Thumbnail</th>
                  <th className="py-3 px-4">Category Name</th>
                  <th className="py-3 px-4">Slug</th>
                  <th className="py-3 px-4 text-center">Posters</th>
                  <th className="py-3 px-4 text-center">Display Order</th>
                  <th className="py-3 px-4 text-center">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {loading ? (
                  <tr>
                    <td colSpan="7" className="py-12 text-center text-muted">
                      Loading categories...
                    </td>
                  </tr>
                ) : categories.length === 0 ? (
                  <tr>
                    <td colSpan="7" className="py-12 text-center text-muted">
                      <FolderTree className="h-8 w-8 mx-auto mb-2 opacity-40" />
                      <p className="font-semibold text-ink">No categories found</p>
                      <p className="text-[11px] mt-0.5">Click "New Category" to create your first poster taxonomy.</p>
                    </td>
                  </tr>
                ) : (
                  categories.map((cat) => (
                    <tr key={cat.id} className="hover:bg-linen/30 transition-colors">
                      {/* Thumbnail */}
                      <td className="py-3 px-4">
                        {cat.thumbnail_url ? (
                          <img
                            src={cat.thumbnail_url}
                            alt={cat.name_en}
                            className="h-10 w-10 rounded-lg object-cover border border-line shadow-xs"
                          />
                        ) : (
                          <div className="h-10 w-10 rounded-lg bg-linen border border-line flex items-center justify-center text-muted">
                            <ImageIcon className="h-4 w-4 opacity-50" />
                          </div>
                        )}
                      </td>

                      {/* Name */}
                      <td className="py-3 px-4">
                        <div className="font-semibold text-ink text-sm">{cat.name_en}</div>
                        <div className="text-xs font-bangla text-terracotta">{cat.name_bn}</div>
                        {cat.description && (
                          <p className="text-[11px] text-muted truncate max-w-xs mt-0.5">
                            {cat.description}
                          </p>
                        )}
                      </td>

                      {/* Slug */}
                      <td className="py-3 px-4 font-mono text-[11px] text-muted">
                        /{cat.slug}
                      </td>

                      {/* Product Count */}
                      <td className="py-3 px-4 text-center">
                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-paper border border-line font-medium text-ink">
                          <Package className="h-3 w-3 text-terracotta" />
                          {cat.product_count} posters
                        </span>
                      </td>

                      {/* Display Order */}
                      <td className="py-3 px-4 text-center">
                        <span className="inline-flex items-center gap-1 font-mono text-xs text-muted">
                          #{cat.display_order}
                        </span>
                      </td>

                      {/* Status */}
                      <td className="py-3 px-4 text-center">
                        <span
                          className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                            cat.is_active
                              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                              : 'bg-stone-100 text-stone-600 border border-stone-200'
                          }`}
                        >
                          {cat.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>

                      {/* Actions */}
                      <td className="py-3 px-4 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => openCategoryProductsModal(cat, '')}
                            title="Manage Products in Category"
                            className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-semibold rounded-lg border border-line bg-paper text-ink hover:bg-linen transition-colors"
                          >
                            <Package className="h-3 w-3 text-terracotta" />
                            Products
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingCategory(cat);
                              setCategoryModalOpen(true);
                            }}
                            title="Edit Category"
                            className="p-1.5 rounded-lg border border-line bg-paper text-muted hover:text-ink hover:bg-linen transition-colors"
                          >
                            <Edit2 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteCategory(cat)}
                            title="Delete Category"
                            className="p-1.5 rounded-lg border border-line bg-paper text-muted hover:text-red-600 hover:bg-red-50 transition-colors"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}

        {/* Collections Tab Content */}
        {activeTab === 'collections' && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line bg-linen/50 text-muted uppercase tracking-wider font-semibold">
                <tr>
                  <th className="py-3 px-4">Collection</th>
                  <th className="py-3 px-4">Rule Type</th>
                  <th className="py-3 px-4">Slug</th>
                  <th className="py-3 px-4 text-center">Assigned Items</th>
                  <th className="py-3 px-4 text-center">Order</th>
                  <th className="py-3 px-4 text-center">Status</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {loading ? (
                  <tr>
                    <td colSpan="7" className="py-12 text-center text-muted">
                      Loading collections...
                    </td>
                  </tr>
                ) : collections.length === 0 ? (
                  <tr>
                    <td colSpan="7" className="py-12 text-center text-muted">
                      <Layers className="h-8 w-8 mx-auto mb-2 opacity-40" />
                      <p className="font-semibold text-ink">No collections found</p>
                      <p className="text-[11px] mt-0.5">Click "New Collection" to create curated poster groups.</p>
                    </td>
                  </tr>
                ) : (
                  collections.map((col) => {
                    const ruleBadge = RULE_TYPE_LABELS[col.rule_type] || RULE_TYPE_LABELS.MANUAL;
                    const isRuleBased = col.rule_type && col.rule_type !== 'MANUAL';

                    return (
                      <tr key={col.id} className="hover:bg-linen/30 transition-colors">
                        {/* Name */}
                        <td className="py-3 px-4">
                          <div className="flex items-center gap-2.5">
                            {col.thumbnail_url ? (
                              <img
                                src={col.thumbnail_url}
                                alt={col.name_en}
                                className="h-10 w-10 rounded-lg object-cover border border-line shrink-0"
                              />
                            ) : (
                              <div className="h-10 w-10 rounded-lg bg-linen border border-line flex items-center justify-center text-muted shrink-0">
                                <Layers className="h-4 w-4 opacity-50" />
                              </div>
                            )}
                            <div>
                              <div className="flex items-center gap-1.5">
                                <span className="font-semibold text-ink text-sm">{col.name_en}</span>
                                {col.discount_percent && Number(col.discount_percent) > 0 && (
                                  <span className="rounded bg-emerald-100 text-emerald-800 px-1.5 py-0.2 text-[10px] font-bold">
                                    {Number(col.discount_percent)}% OFF
                                  </span>
                                )}
                              </div>
                              <div className="text-xs font-bangla text-terracotta">{col.name_bn}</div>
                              {col.description && (
                                <p className="text-[11px] text-muted truncate max-w-xs mt-0.5">
                                  {col.description}
                                </p>
                              )}
                            </div>
                          </div>
                        </td>

                        {/* Rule Type */}
                        <td className="py-3 px-4">
                          <div className="inline-flex flex-col items-start gap-0.5">
                            <span
                              className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${ruleBadge.color}`}
                            >
                              {isRuleBased && <Sparkles className="h-3 w-3" />}
                              {ruleBadge.label}
                            </span>
                            <span className="text-[10px] text-muted font-bangla pl-1">
                              {ruleBadge.bn} {col.rule_value ? `• "${col.rule_value}"` : ''}
                            </span>
                          </div>
                        </td>

                        {/* Slug */}
                        <td className="py-3 px-4 font-mono text-[11px] text-muted">
                          /{col.slug}
                        </td>

                        {/* Assigned Items Count */}
                        <td className="py-3 px-4 text-center">
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-paper border border-line font-medium text-ink">
                            <Package className="h-3 w-3 text-terracotta" />
                            {col.items_count} items
                          </span>
                        </td>

                        {/* Display Order */}
                        <td className="py-3 px-4 text-center">
                          <span className="font-mono text-xs text-muted">#{col.display_order}</span>
                        </td>

                        {/* Status */}
                        <td className="py-3 px-4 text-center">
                          <div className="inline-flex flex-wrap items-center justify-center gap-1">
                            <span
                              className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                                col.is_active
                                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                  : 'bg-stone-100 text-stone-600 border border-stone-200'
                              }`}
                            >
                              {col.is_active ? 'Active' : 'Inactive'}
                            </span>
                            {col.is_featured && (
                              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-50 text-amber-800 border border-amber-200">
                                Featured
                              </span>
                            )}
                            {col.show_on_home && (
                              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-semibold bg-sky-50 text-sky-800 border border-sky-200">
                                Home
                              </span>
                            )}
                            {col.is_bundle && col.bundle_price && (
                              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-terracotta/10 text-terracotta border border-terracotta/25">
                                Bundle ₹{Number(col.bundle_price).toFixed(0)}
                              </span>
                            )}
                          </div>
                        </td>

                        {/* Actions */}
                        <td className="py-3 px-4 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            {/* Sync Rule button if automated */}
                            {isRuleBased && (
                              <button
                                type="button"
                                onClick={() => handleSyncRule(col)}
                                disabled={syncingId === col.id}
                                title="Evaluate and sync matching products"
                                className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-semibold rounded-lg border border-terracotta/30 bg-terracotta/10 text-terracotta hover:bg-terracotta hover:text-white transition-colors"
                              >
                                <RefreshCw className={`h-3 w-3 ${syncingId === col.id ? 'animate-spin' : ''}`} />
                                Sync
                              </button>
                            )}

                            {/* Manage Products button */}
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedCollectionForProducts(col);
                                setProductsModalOpen(true);
                              }}
                              title="Manage Products in Collection"
                              className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-semibold rounded-lg border border-line bg-paper text-ink hover:bg-linen transition-colors"
                            >
                              <Package className="h-3 w-3 text-terracotta" />
                              Products
                            </button>

                            {/* Edit */}
                            <button
                              type="button"
                              onClick={() => {
                                setEditingCollection(col);
                                setCollectionModalOpen(true);
                              }}
                              title="Edit Collection Settings"
                              className="p-1.5 rounded-lg border border-line bg-paper text-muted hover:text-ink hover:bg-linen transition-colors"
                            >
                              <Edit2 className="h-3.5 w-3.5" />
                            </button>

                            {/* Delete */}
                            <button
                              type="button"
                              onClick={() => handleDeleteCollection(col)}
                              title="Delete Collection"
                              className="p-1.5 rounded-lg border border-line bg-paper text-muted hover:text-red-600 hover:bg-red-50 transition-colors"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Category Modal */}
      {categoryModalOpen && (
        <CategoryModal
          category={editingCategory}
          onSave={handleSaveCategory}
          onClose={() => {
            setCategoryModalOpen(false);
            setEditingCategory(null);
          }}
        />
      )}

      {/* Collection Modal */}
      {collectionModalOpen && (
        <CollectionModal
          collection={editingCollection}
          onSave={handleSaveCollection}
          onClose={() => {
            setCollectionModalOpen(false);
            setEditingCollection(null);
          }}
        />
      )}

      {/* Collection Products Modal */}
      {productsModalOpen && selectedCollectionForProducts && (
        <CollectionProductsModal
          collection={selectedCollectionForProducts}
          onSaveProducts={handleSaveCollectionProducts}
          onRuleSynced={(updatedCol) => {
            setSelectedCollectionForProducts(updatedCol);
            loadData();
          }}
          onClose={() => {
            setProductsModalOpen(false);
            setSelectedCollectionForProducts(null);
          }}
        />
      )}

      {/* Safe Category Deletion Dialog (Reassign / Unlink — Never Deletes Products) */}
      {deleteCategoryTarget && (() => {
        const otherCats = categories.filter((c) => c.id !== deleteCategoryTarget.id);
        const count = deleteCategoryTarget.product_count || 0;
        return (
          <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
            <div className="relative w-full max-w-md rounded-2xl border border-line bg-linen p-6 shadow-2xl space-y-4">
              <div className="flex items-center gap-3">
                <div className="p-2.5 rounded-xl bg-red-100 text-red-700">
                  <AlertTriangle className="h-6 w-6" />
                </div>
                <div>
                  <h3 className="text-lg font-bold font-serif text-ink">
                    Confirm Deletion — &ldquo;{deleteCategoryTarget.name_en}&rdquo;
                  </h3>
                  <p className="text-xs text-muted">
                    {count > 0
                      ? `${count} poster${count === 1 ? '' : 's'} assigned · Products will NOT be deleted.`
                      : 'No posters are currently assigned to this category.'}
                  </p>
                </div>
              </div>

              {count > 0 && (
                <div className="space-y-2.5 rounded-xl border border-line bg-paper p-3.5 text-xs">
                  <p className="font-semibold text-ink">What should happen to the {count} assigned poster{count === 1 ? '' : 's'}?</p>
                  {otherCats.length > 0 && (
                    <label className="flex items-start gap-2 cursor-pointer">
                      <input
                        type="radio"
                        name="deleteCategoryMode"
                        checked={deleteMode === 'reassign'}
                        onChange={() => setDeleteMode('reassign')}
                        className="mt-0.5 accent-terracotta"
                      />
                      <span className="flex-1">
                        <strong className="text-ink block">Reassign to another category</strong>
                        <select
                          value={deleteReassignId}
                          onChange={(e) => setDeleteReassignId(e.target.value)}
                          disabled={deleteMode !== 'reassign'}
                          className="mt-1.5 w-full rounded-lg border border-line bg-white px-2.5 py-1.5 text-xs disabled:opacity-50"
                        >
                          {otherCats.map((c) => (
                            <option key={c.id} value={String(c.id)}>
                              {c.name_en}{c.name_bn ? ` (${c.name_bn})` : ''}
                            </option>
                          ))}
                        </select>
                      </span>
                    </label>
                  )}
                  <label className="flex items-start gap-2 cursor-pointer">
                    <input
                      type="radio"
                      name="deleteCategoryMode"
                      checked={deleteMode === 'remove'}
                      onChange={() => setDeleteMode('remove')}
                      className="mt-0.5 accent-terracotta"
                    />
                    <span>
                      <strong className="text-ink block">Remove category assignment only</strong>
                      <span className="text-muted">Keep the posters safely in the catalog without this category.</span>
                    </span>
                  </label>
                </div>
              )}

              <div className="flex items-center justify-end gap-3 pt-1">
                <button
                  type="button"
                  disabled={deletingCategory}
                  onClick={() => setDeleteCategoryTarget(null)}
                  className="px-4 py-2 text-xs font-semibold rounded-lg border border-line text-muted hover:bg-paper hover:text-ink transition-colors"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={deletingCategory || (deleteMode === 'reassign' && !deleteReassignId)}
                  onClick={confirmDeleteCategory}
                  className="px-4 py-2 text-xs font-semibold rounded-lg bg-red-600 text-white hover:bg-red-700 transition-colors shadow-sm disabled:opacity-50"
                >
                  {deletingCategory ? 'Deleting…' : 'Delete Category'}
                </button>
              </div>
            </div>
          </div>
        );
      })()}

      {/* Category Products Management Modal */}
      {catProductsTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
          <div className="relative w-full max-w-3xl rounded-2xl border border-line bg-linen shadow-2xl flex flex-col max-h-[88vh]">
            <div className="flex items-center justify-between border-b border-line px-6 py-4">
              <div>
                <h2 className="text-xl font-bold font-serif text-ink">
                  Manage Products — {catProductsTarget.name_en}
                </h2>
                <p className="text-xs text-muted">
                  {catProductsData?.assigned_count ?? catProductsTarget.product_count ?? 0} assigned product(s). Bulk assign or remove posters safely.
                </p>
              </div>
              <button
                type="button"
                onClick={() => { setCatProductsTarget(null); setCatProductsData(null); setCatProductsSelected([]); setCatProductsSearch(''); }}
                className="rounded-lg p-1 text-muted hover:bg-paper hover:text-ink"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="p-5 grid grid-cols-1 md:grid-cols-2 gap-4 overflow-hidden flex-1 min-h-0">
              <div className="flex flex-col border border-line rounded-xl bg-paper overflow-hidden">
                <div className="px-3 py-2.5 border-b border-line bg-linen/50 text-xs font-bold uppercase text-muted">
                  Assigned ({catProductsData?.assigned_count ?? 0})
                </div>
                <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
                  {catProductsLoading ? (
                    <p className="py-8 text-center text-xs text-muted">Loading…</p>
                  ) : (catProductsData?.assigned_products || []).length === 0 ? (
                    <p className="py-8 text-center text-xs text-muted">No products assigned yet.</p>
                  ) : (
                    (catProductsData?.assigned_products || []).map((p) => (
                      <div key={p.id} className="flex items-center gap-2 rounded-lg border border-line/60 bg-white p-2 text-xs">
                        {p.image_url && <img src={p.image_url} alt={p.title} className="h-8 w-8 rounded object-cover" />}
                        <div className="flex-1 min-w-0">
                          <p className="font-semibold text-ink truncate">{p.title}</p>
                          <p className="text-[10px] text-muted">{p.is_active ? 'Active' : 'Hidden'}</p>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleBulkCategoryProducts('remove', [p.id])}
                          className="rounded px-2 py-1 text-[10px] font-semibold text-red-600 hover:bg-red-50"
                        >
                          Remove
                        </button>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="flex flex-col border border-line rounded-xl bg-paper overflow-hidden">
                <div className="px-3 py-2 border-b border-line bg-linen/50 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase text-muted">All Posters</span>
                    {catProductsSelected.length > 0 && (
                      <button
                        type="button"
                        onClick={() => handleBulkCategoryProducts('assign')}
                        className="rounded bg-terracotta px-2.5 py-1 text-[10px] font-semibold text-white hover:bg-terracotta-dark"
                      >
                        Assign Selected ({catProductsSelected.length})
                      </button>
                    )}
                  </div>
                  <input
                    type="text"
                    value={catProductsSearch}
                    onChange={(e) => {
                      const val = e.target.value;
                      setCatProductsSearch(val);
                      openCategoryProductsModal(catProductsTarget, val);
                    }}
                    placeholder="Search posters…"
                    className="w-full rounded-lg border border-line bg-white px-2.5 py-1 text-xs"
                  />
                </div>
                <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
                  {(catProductsData?.available_products || []).map((p) => {
                    const isAssigned = (catProductsData?.assigned_ids || []).includes(p.id);
                    const checked = catProductsSelected.includes(p.id);
                    return (
                      <label key={p.id} className="flex items-center gap-2 rounded-lg border border-line/60 bg-white p-2 text-xs cursor-pointer">
                        <input
                          type="checkbox"
                          className="accent-terracotta"
                          disabled={isAssigned}
                          checked={isAssigned || checked}
                          onChange={(e) => {
                            setCatProductsSelected((cur) => (
                              e.target.checked ? [...cur, p.id] : cur.filter((id) => id !== p.id)
                            ));
                          }}
                        />
                        <div className="flex-1 min-w-0">
                          <p className="font-semibold text-ink truncate">{p.title}</p>
                          <p className="text-[10px] text-muted">{isAssigned ? 'Already assigned' : p.category}</p>
                        </div>
                      </label>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Generic Confirmation Dialog */}
      {confirmDialog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
          <div className="relative w-full max-w-md rounded-2xl border border-line bg-linen p-6 shadow-2xl">
            <div className="flex items-center gap-3 mb-4">
              <div className="p-2.5 rounded-xl bg-red-100 text-red-700">
                <AlertTriangle className="h-6 w-6" />
              </div>
              <div>
                <h3 className="text-lg font-bold font-serif text-ink">{confirmDialog.title}</h3>
                <p className="text-xs text-muted">Destructive action</p>
              </div>
            </div>
            <p className="text-xs text-muted leading-relaxed mb-6">
              {confirmDialog.message}
            </p>
            <div className="flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => setConfirmDialog(null)}
                className="px-4 py-2 text-xs font-semibold rounded-lg border border-line text-muted hover:bg-paper hover:text-ink transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmDialog.onConfirm}
                className="px-4 py-2 text-xs font-semibold rounded-lg bg-red-600 text-white hover:bg-red-700 transition-colors shadow-sm"
              >
                {confirmDialog.confirmLabel || 'Yes, Delete'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
