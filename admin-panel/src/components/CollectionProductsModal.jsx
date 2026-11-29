import { useEffect, useMemo, useState } from 'react';
import {
  Check,
  CheckCircle2,
  Package,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import categoryApi from '../services/categoryApi';
import { getApiErrorMessage } from '../services/api';

export default function CollectionProductsModal({
  collection,
  onSaveProducts,
  onRuleSynced,
  onClose,
}) {
  const [items, setItems] = useState(() => collection?.items || []);
  const [catalog, setCatalog] = useState([]);
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [catalogSearch, setCatalogSearch] = useState('');
  const [saving, setSaving] = useState(false);
  const [syncingRule, setSyncingRule] = useState(false);
  const [error, setError] = useState('');
  const [successNotice, setSuccessNotice] = useState('');

  // Selected product IDs in current collection
  const selectedProductIds = useMemo(() => {
    return new Set(items.map((item) => item.poster_id || item.poster));
  }, [items]);

  useEffect(() => {
    let isMounted = true;
    async function loadCatalog() {
      setLoadingCatalog(true);
      try {
        const posters = await categoryApi.getCatalogProducts();
        if (isMounted) setCatalog(posters);
      } catch (err) {
        if (isMounted) {
          setError(getApiErrorMessage(err, 'Could not fetch catalog posters.'));
        }
      } finally {
        if (isMounted) setLoadingCatalog(false);
      }
    }
    loadCatalog();
    return () => {
      isMounted = false;
    };
  }, []);

  const handleToggleProduct = (poster) => {
    const posterId = poster.id;
    if (selectedProductIds.has(posterId)) {
      // Remove
      setItems((curr) => curr.filter((item) => (item.poster_id || item.poster) !== posterId));
    } else {
      // Add
      setItems((curr) => [
        ...curr,
        {
          id: `temp-${Date.now()}-${posterId}`,
          poster_id: posterId,
          poster_title: poster.title,
          poster_bengali_title: poster.bengali_title || poster.bengaliTitle,
          poster_image: poster.image_url || poster.image,
          poster_price: poster.base_price ?? poster.basePrice,
          poster_stock: poster.stock,
          display_order: curr.length,
        },
      ]);
    }
  };

  const handleRemoveItem = (posterId) => {
    setItems((curr) => curr.filter((item) => (item.poster_id || item.poster) !== posterId));
  };

  const handleSyncRule = async () => {
    setSyncingRule(true);
    setError('');
    setSuccessNotice('');
    try {
      const res = await categoryApi.syncCollectionRule(collection.id);
      setSuccessNotice(res.message || `Successfully synced ${res.synced_count} items!`);
      if (res.collection?.items) {
        setItems(res.collection.items);
      }
      if (onRuleSynced) onRuleSynced(res.collection);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to sync collection rule.'));
    } finally {
      setSyncingRule(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    setError('');
    try {
      const productIds = items.map((item) => item.poster_id || item.poster);
      await onSaveProducts(collection.id, productIds);
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to update collection products.'));
    } finally {
      setSaving(false);
    }
  };

  const filteredCatalog = useMemo(() => {
    if (!catalogSearch.trim()) return catalog;
    const q = catalogSearch.toLowerCase().trim();
    return catalog.filter((p) => {
      const title = (p.title || '').toLowerCase();
      const bTitle = (p.bengali_title || p.bengaliTitle || '').toLowerCase();
      const sku = (p.sku || '').toLowerCase();
      const tags = (p.tags || '').toLowerCase();
      return title.includes(q) || bTitle.includes(q) || sku.includes(q) || tags.includes(q);
    });
  }, [catalog, catalogSearch]);

  const isRuleBased = collection.rule_type && collection.rule_type !== 'MANUAL';

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
      <div className="relative w-full max-w-4xl rounded-2xl border border-line bg-linen shadow-2xl flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-line px-6 py-4 flex-shrink-0">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-bold font-serif text-ink">
                Manage Collection Products
              </h2>
              <span className="text-xs px-2.5 py-0.5 rounded-full font-semibold bg-terracotta/10 text-terracotta border border-terracotta/20">
                {collection.rule_type_display || collection.rule_type}
              </span>
            </div>
            <p className="text-xs text-muted mt-0.5">
              <strong className="text-ink">{collection.name_en}</strong> ({collection.name_bn}) — {items.length} posters assigned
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

        {/* Sync Rule Banner for Automated Collections */}
        {isRuleBased && (
          <div className="mx-6 mt-4 p-3 rounded-xl border border-terracotta/20 bg-terracotta/5 flex items-center justify-between flex-shrink-0">
            <div className="flex items-center gap-2.5">
              <Sparkles className="h-5 w-5 text-terracotta flex-shrink-0" />
              <div>
                <p className="text-xs font-semibold text-ink">Automated Rule-Based Collection</p>
                <p className="text-[11px] text-muted">
                  Rule: <strong>{collection.rule_type}</strong>
                  {collection.rule_value ? ` ("${collection.rule_value}")` : ''}. Click sync to re-evaluate and assign matching store posters.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={handleSyncRule}
              disabled={syncingRule}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-terracotta text-white hover:bg-terracotta-dark shadow-sm transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncingRule ? 'animate-spin' : ''}`} />
              {syncingRule ? 'Evaluating...' : 'Sync Rule Now'}
            </button>
          </div>
        )}

        {/* Success/Error Notices */}
        {successNotice && (
          <div className="mx-6 mt-3 p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs font-medium text-emerald-800 flex items-center gap-2 flex-shrink-0">
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            <span>{successNotice}</span>
          </div>
        )}
        {error && (
          <div className="mx-6 mt-3 p-3 rounded-lg bg-red-50 border border-red-200 text-xs font-medium text-red-700 flex-shrink-0">
            {error}
          </div>
        )}

        {/* Content Columns: Left (Current Collection Items), Right (Catalog Picker) */}
        <div className="p-6 grid grid-cols-1 md:grid-cols-2 gap-6 overflow-hidden flex-1 min-h-0">
          {/* Column 1: Assigned Products */}
          <div className="flex flex-col border border-line rounded-xl bg-paper overflow-hidden">
            <div className="px-4 py-3 border-b border-line bg-linen/50 flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-muted">
                Assigned Posters ({items.length})
              </span>
              <span className="text-[11px] text-muted">Included in collection</span>
            </div>

            <div className="flex-1 overflow-y-auto p-3 space-y-2">
              {items.length === 0 ? (
                <div className="py-12 text-center text-muted">
                  <Package className="h-8 w-8 mx-auto mb-2 opacity-40" />
                  <p className="text-xs">No posters assigned to this collection yet.</p>
                  <p className="text-[11px] mt-0.5">Select posters from the catalog on the right.</p>
                </div>
              ) : (
                items.map((item, idx) => {
                  const posterId = item.poster_id || item.poster;
                  return (
                    <div
                      key={item.id || `item-${posterId}-${idx}`}
                      className="flex items-center gap-3 p-2 rounded-lg border border-line/60 bg-white hover:border-terracotta/40 transition-colors"
                    >
                      <span className="text-[11px] font-mono text-muted w-5 text-center flex-shrink-0">
                        #{idx + 1}
                      </span>
                      {item.poster_image ? (
                        <img
                          src={item.poster_image}
                          alt={item.poster_title}
                          className="h-10 w-10 rounded object-cover border border-line/60 flex-shrink-0"
                        />
                      ) : (
                        <div className="h-10 w-10 rounded bg-linen border border-line flex items-center justify-center flex-shrink-0">
                          <Package className="h-4 w-4 text-muted" />
                        </div>
                      )}
                      <div className="flex-1 min-w-0">
                        <p className="text-xs font-semibold text-ink truncate">{item.poster_title}</p>
                        <p className="text-[11px] text-muted font-bangla truncate">
                          {item.poster_bengali_title}
                        </p>
                        <div className="flex items-center gap-2 mt-0.5 text-[10px] text-muted">
                          <span>₹{item.poster_price}</span>
                          <span>•</span>
                          <span>Stock: {item.poster_stock}</span>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRemoveItem(posterId)}
                        title="Remove from collection"
                        className="p-1 rounded text-muted hover:text-red-600 hover:bg-red-50 transition-colors"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Column 2: Available Store Catalog */}
          <div className="flex flex-col border border-line rounded-xl bg-paper overflow-hidden">
            <div className="px-4 py-3 border-b border-line bg-linen/50">
              <span className="text-xs font-bold uppercase tracking-wider text-muted block mb-2">
                Browse Store Catalog
              </span>
              <div className="relative">
                <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted" />
                <input
                  type="text"
                  value={catalogSearch}
                  onChange={(e) => setCatalogSearch(e.target.value)}
                  placeholder="Search by poster title, Bengali name, tag..."
                  className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg border border-line bg-white placeholder:text-muted/60 focus:border-terracotta focus:outline-none focus:ring-1 focus:ring-terracotta"
                />
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-3 space-y-2">
              {loadingCatalog ? (
                <div className="py-12 text-center text-xs text-muted">Loading store catalog...</div>
              ) : filteredCatalog.length === 0 ? (
                <div className="py-12 text-center text-xs text-muted">No matching posters found.</div>
              ) : (
                filteredCatalog.map((poster) => {
                  const isSelected = selectedProductIds.has(poster.id);
                  return (
                    <div
                      key={poster.id}
                      onClick={() => handleToggleProduct(poster)}
                      className={`flex items-center gap-3 p-2 rounded-lg border cursor-pointer transition-all ${
                        isSelected
                          ? 'border-terracotta/40 bg-terracotta/5'
                          : 'border-line/60 bg-white hover:border-line'
                      }`}
                    >
                      {poster.image_url || poster.image ? (
                        <img
                          src={poster.image_url || poster.image}
                          alt={poster.title}
                          className="h-10 w-10 rounded object-cover border border-line/60 flex-shrink-0"
                        />
                      ) : (
                        <div className="h-10 w-10 rounded bg-linen border border-line flex items-center justify-center flex-shrink-0">
                          <Package className="h-4 w-4 text-muted" />
                        </div>
                      )}
                      <div className="flex-1 min-w-0">
                        <p className="text-xs font-semibold text-ink truncate">{poster.title}</p>
                        <p className="text-[11px] text-muted font-bangla truncate">
                          {poster.bengali_title || poster.bengaliTitle}
                        </p>
                        <div className="flex items-center gap-2 mt-0.5 text-[10px] text-muted">
                          <span>₹{poster.base_price ?? poster.basePrice}</span>
                          <span>•</span>
                          <span>Stock: {poster.stock}</span>
                        </div>
                      </div>
                      <div
                        className={`h-6 w-6 rounded-full flex items-center justify-center flex-shrink-0 transition-colors ${
                          isSelected
                            ? 'bg-terracotta text-white'
                            : 'border border-line text-muted hover:border-terracotta hover:text-terracotta'
                        }`}
                      >
                        {isSelected ? <Check className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* Footer Actions */}
        <div className="flex items-center justify-between border-t border-line px-6 py-4 flex-shrink-0 bg-linen/50 rounded-b-2xl">
          <p className="text-xs text-muted">
            Total {items.length} items will be saved for <strong>{collection.name_en}</strong>.
          </p>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="px-4 py-2 text-sm font-medium rounded-lg border border-line text-muted hover:bg-paper hover:text-ink transition-colors"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={saving}
              className="px-5 py-2 text-sm font-medium rounded-lg bg-terracotta text-white hover:bg-terracotta-dark shadow-sm transition-colors disabled:opacity-50"
            >
              {saving ? 'Saving...' : 'Save Product List'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
