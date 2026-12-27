import { useEffect, useMemo, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Package,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import categoryApi from '../services/categoryApi';
import { adminProductsApi } from '../services/productManagementApi';
import { getApiErrorMessage } from '../services/api';

const DEFAULT_SIZES = ['A5', 'A4', 'A3'];

export default function CollectionProductsModal({
  collection,
  onSaveProducts,
  onRuleSynced,
  onClose,
}) {
  const [items, setItems] = useState(() => (
    (collection?.items || []).map((item) => ({
      ...item,
      custom_size_prices: item.custom_size_prices && typeof item.custom_size_prices === 'object' ? { ...item.custom_size_prices } : {},
      custom_options: Array.isArray(item.custom_options) ? [...item.custom_options] : [],
      custom_materials: Array.isArray(item.custom_materials) ? item.custom_materials.map(Number) : [],
      custom_description: item.custom_description || '',
    }))
  ));
  const [catalog, setCatalog] = useState([]);
  const [materials, setMaterials] = useState([]);
  const [newMatName, setNewMatName] = useState('');
  const [expandedIdx, setExpandedIdx] = useState(null);
  const [newSizeCode, setNewSizeCode] = useState('');
  const [newOptDraft, setNewOptDraft] = useState({ name: '', size: 'A4', is_framed: false, price: '' });
  const [loadingCatalog, setLoadingCatalog] = useState(true);
  const [catalogSearch, setCatalogSearch] = useState('');
  const [saving, setSaving] = useState(false);
  const [syncingRule, setSyncingRule] = useState(false);
  const [error, setError] = useState('');
  const [successNotice, setSuccessNotice] = useState('');

  const selectedProductIds = useMemo(() => {
    return new Set(items.map((item) => item.poster_id || item.poster));
  }, [items]);

  useEffect(() => {
    let isMounted = true;
    async function loadData() {
      setLoadingCatalog(true);
      try {
        const [posters, matRes] = await Promise.all([
          categoryApi.getCatalogProducts(),
          adminProductsApi.getMaterials().catch(() => ({ materials: [] })),
        ]);
        if (isMounted) {
          setCatalog(posters);
          setMaterials(Array.isArray(matRes?.materials) ? matRes.materials : []);
        }
      } catch (err) {
        if (isMounted) setError(getApiErrorMessage(err, 'Could not fetch catalog posters.'));
      } finally {
        if (isMounted) setLoadingCatalog(false);
      }
    }
    loadData();
    return () => { isMounted = false; };
  }, []);

  const handleToggleProduct = (poster) => {
    const posterId = poster.id;
    if (selectedProductIds.has(posterId)) {
      setItems((curr) => curr.filter((item) => (item.poster_id || item.poster) !== posterId));
    } else {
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
          custom_size_prices: {},
          custom_options: [],
          custom_materials: [],
          custom_description: '',
        },
      ]);
    }
  };

  const handleRemoveItem = (posterId) => {
    setItems((curr) => curr.filter((item) => (item.poster_id || item.poster) !== posterId));
    setExpandedIdx(null);
  };

  const handleMoveItem = (idx, direction) => {
    setItems((curr) => {
      const target = idx + direction;
      if (target < 0 || target >= curr.length) return curr;
      const next = [...curr];
      const [moved] = next.splice(idx, 1);
      next.splice(target, 0, moved);
      return next;
    });
  };

  const handleUpdateItem = (idx, patch) => {
    setItems((curr) => curr.map((item, i) => (i === idx ? { ...item, ...patch } : item)));
  };

  const handleUpdateSizeEntry = (idx, sizeCode, patch) => {
    setItems((curr) => curr.map((item, i) => {
      if (i !== idx) return item;
      const prevMap = item.custom_size_prices && typeof item.custom_size_prices === 'object' ? item.custom_size_prices : {};
      const prevEntry = prevMap[sizeCode] && typeof prevMap[sizeCode] === 'object' ? prevMap[sizeCode] : { is_enabled: true, allow_unframed: true, allow_framed: true };
      return {
        ...item,
        custom_size_prices: {
          ...prevMap,
          [sizeCode]: { ...prevEntry, ...patch },
        },
      };
    }));
  };

  const handleAddInlineMaterial = async (idx) => {
    const trimmed = newMatName.trim();
    if (!trimmed) return;
    try {
      const created = await adminProductsApi.createMaterial({ name: trimmed });
      setMaterials((c) => [...c, created]);
      const currentMats = items[idx]?.custom_materials || [];
      handleUpdateItem(idx, { custom_materials: [...new Set([...currentMats, Number(created.id)])] });
      setNewMatName('');
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not add material.'));
    }
  };

  const handleSyncRule = async () => {
    setSyncingRule(true);
    setError('');
    setSuccessNotice('');
    try {
      const res = await categoryApi.syncCollectionRule(collection.id);
      setSuccessNotice(res.message || `Synced ${res.synced_count} items!`);
      if (res.collection?.items) setItems(res.collection.items);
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
      const itemsPricing = items.map((item, idx) => ({
        poster: item.poster_id || item.poster,
        display_order: idx,
        custom_price: item.custom_price === '' ? null : (item.custom_price ?? null),
        custom_unframed_price: item.custom_unframed_price === '' ? null : (item.custom_unframed_price ?? null),
        custom_framed_price: item.custom_framed_price === '' ? null : (item.custom_framed_price ?? null),
        discount_percent: item.discount_percent === '' ? null : (item.discount_percent ?? null),
        custom_size_prices: item.custom_size_prices || {},
        custom_options: Array.isArray(item.custom_options) ? item.custom_options : [],
        custom_description: item.custom_description || '',
        custom_materials: Array.isArray(item.custom_materials) ? item.custom_materials.map(Number) : [],
      }));
      const productIds = itemsPricing.map((i) => i.poster);
      await onSaveProducts(collection.id, productIds, itemsPricing);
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
      <div className="relative w-full max-w-6xl rounded-2xl border border-line bg-linen shadow-2xl flex flex-col max-h-[92vh]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-line px-6 py-4 flex-shrink-0">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-bold font-serif text-ink">
                Manage Collection Products &amp; Custom Selling
              </h2>
              <span className="text-xs px-2.5 py-0.5 rounded-full font-semibold bg-terracotta/10 text-terracotta border border-terracotta/20">
                {collection.rule_type_display || collection.rule_type}
              </span>
            </div>
            <p className="text-xs text-muted mt-0.5">
              <strong className="text-ink">{collection.name_en}</strong> ({collection.name_bn}) — Configure independent sizes, framed/unframed prices, materials, descriptions &amp; options. Normal product pricing stays untouched.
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

        {isRuleBased && (
          <div className="mx-6 mt-3 p-3 rounded-xl border border-terracotta/20 bg-terracotta/5 flex items-center justify-between flex-shrink-0">
            <div className="flex items-center gap-2.5">
              <Sparkles className="h-5 w-5 text-terracotta flex-shrink-0" />
              <p className="text-xs text-ink">
                Automated rule: <strong>{collection.rule_type}</strong>
                {collection.rule_value ? ` ("${collection.rule_value}")` : ''}.
              </p>
            </div>
            <button
              type="button"
              onClick={handleSyncRule}
              disabled={syncingRule}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-terracotta text-white hover:bg-terracotta-dark disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncingRule ? 'animate-spin' : ''}`} />
              {syncingRule ? 'Evaluating...' : 'Sync Rule Now'}
            </button>
          </div>
        )}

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

        <div className="p-5 grid grid-cols-1 lg:grid-cols-[1.5fr_1fr] gap-5 overflow-hidden flex-1 min-h-0">
          {/* Left: Assigned Products + Customizers */}
          <div className="flex flex-col border border-line rounded-xl bg-paper overflow-hidden">
            <div className="px-4 py-3 border-b border-line bg-linen/50 flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-muted">
                Assigned Posters ({items.length})
              </span>
              <span className="text-[11px] text-muted">Click Customize for per-size, material &amp; description settings</span>
            </div>

            <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
              {items.length === 0 ? (
                <div className="py-12 text-center text-muted">
                  <Package className="h-8 w-8 mx-auto mb-2 opacity-40" />
                  <p className="text-xs">No posters assigned yet. Select posters from the catalog on the right.</p>
                </div>
              ) : (
                items.map((item, idx) => {
                  const posterId = item.poster_id || item.poster;
                  const imgUrl = item.poster_image || item.image_url;
                  const baseP = item.poster_price ?? item.price;
                  const isExpanded = expandedIdx === idx;
                  const sizeKeys = [...new Set([...DEFAULT_SIZES, ...Object.keys(item.custom_size_prices || {})])];

                  return (
                    <div
                      key={item.id || `item-${posterId}-${idx}`}
                      className="p-2.5 rounded-lg border border-line/70 bg-white space-y-2"
                    >
                      <div className="flex items-center gap-2.5">
                        <div className="flex flex-col gap-0.5 shrink-0">
                          <button type="button" onClick={() => handleMoveItem(idx, -1)} disabled={idx === 0} className="p-0.5 rounded hover:bg-linen disabled:opacity-30" title="Move up">
                            <ArrowUp className="h-3 w-3" />
                          </button>
                          <button type="button" onClick={() => handleMoveItem(idx, 1)} disabled={idx === items.length - 1} className="p-0.5 rounded hover:bg-linen disabled:opacity-30" title="Move down">
                            <ArrowDown className="h-3 w-3" />
                          </button>
                        </div>
                        {imgUrl ? (
                          <img src={imgUrl} alt={item.poster_title} className="h-10 w-10 rounded object-cover border border-line/60 shrink-0" />
                        ) : (
                          <div className="h-10 w-10 rounded bg-linen border border-line flex items-center justify-center shrink-0">
                            <Package className="h-4 w-4 text-muted" />
                          </div>
                        )}
                        <div className="flex-1 min-w-0">
                          <p className="text-xs font-semibold text-ink truncate">{item.poster_title}</p>
                          <p className="text-[11px] text-muted font-bangla truncate">{item.poster_bengali_title}</p>
                          <p className="text-[10px] text-muted">Normal ₹{baseP} · Stock: {item.poster_stock ?? item.stock}</p>
                        </div>
                        <button
                          type="button"
                          onClick={() => setExpandedIdx(isExpanded ? null : idx)}
                          className="inline-flex items-center gap-1 rounded border border-line bg-linen px-2 py-1 text-[11px] font-semibold text-ink hover:border-terracotta"
                        >
                          {isExpanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                          Customize
                        </button>
                        <button type="button" onClick={() => handleRemoveItem(posterId)} title="Remove from collection" className="p-1 rounded text-muted hover:text-red-600 hover:bg-red-50">
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>

                      {/* Quick collection-level overrides */}
                      <div className="grid grid-cols-3 gap-2 pt-1 border-t border-line/40">
                        <div>
                          <label className="block text-[9px] font-semibold uppercase text-muted">Default Unframed ₹</label>
                          <input
                            type="number" min="0" step="0.01" placeholder="Normal"
                            value={item.custom_unframed_price ?? ''}
                            onChange={(e) => handleUpdateItem(idx, { custom_unframed_price: e.target.value })}
                            className="w-full rounded border border-line bg-linen/50 px-1.5 py-0.5 text-[11px]"
                          />
                        </div>
                        <div>
                          <label className="block text-[9px] font-semibold uppercase text-muted">Default Framed ₹</label>
                          <input
                            type="number" min="0" step="0.01" placeholder="Normal"
                            value={item.custom_framed_price ?? ''}
                            onChange={(e) => handleUpdateItem(idx, { custom_framed_price: e.target.value })}
                            className="w-full rounded border border-line bg-linen/50 px-1.5 py-0.5 text-[11px]"
                          />
                        </div>
                        <div>
                          <label className="block text-[9px] font-semibold uppercase text-muted">Discount %</label>
                          <input
                            type="number" min="0" max="100" step="0.01" placeholder="None"
                            value={item.discount_percent ?? ''}
                            onChange={(e) => handleUpdateItem(idx, { discount_percent: e.target.value })}
                            className="w-full rounded border border-line bg-linen/50 px-1.5 py-0.5 text-[11px]"
                          />
                        </div>
                      </div>

                      {/* Expanded Collection Customization Panel */}
                      {isExpanded && (
                        <div className="mt-2 pt-3 border-t border-line space-y-3 bg-linen/40 rounded-lg p-3 text-xs">
                          {/* Custom Description */}
                          <div>
                            <label className="block text-[10px] font-bold uppercase text-muted mb-1">
                              Collection-Specific Description (overrides normal product description in this collection)
                            </label>
                            <textarea
                              rows={2}
                              className="w-full rounded border border-line bg-white px-2.5 py-1.5 text-xs"
                              placeholder="Optional custom description for customers viewing this poster in this collection..."
                              value={item.custom_description || ''}
                              onChange={(e) => handleUpdateItem(idx, { custom_description: e.target.value })}
                            />
                          </div>

                          {/* Per-Size Independent Pricing & Frame Options */}
                          <div className="space-y-1.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-[10px] font-bold uppercase text-muted">
                                Independent Size &amp; Frame Pricing
                              </span>
                              <div className="flex items-center gap-1">
                                <input
                                  type="text"
                                  placeholder="Add size (e.g. A2)"
                                  value={newSizeCode}
                                  onChange={(e) => setNewSizeCode(e.target.value.toUpperCase())}
                                  className="w-28 rounded border border-line bg-white px-1.5 py-0.5 text-[10px] uppercase"
                                />
                                <button
                                  type="button"
                                  onClick={() => {
                                    const code = newSizeCode.trim().toUpperCase();
                                    if (!code) return;
                                    handleUpdateSizeEntry(idx, code, { is_enabled: true, allow_unframed: true, allow_framed: true, unframed: '', framed: '' });
                                    setNewSizeCode('');
                                  }}
                                  className="rounded border border-line bg-white px-2 py-0.5 text-[10px] font-semibold hover:border-terracotta"
                                >
                                  + Size
                                </button>
                              </div>
                            </div>
                            <div className="space-y-1">
                              {sizeKeys.map((sz) => {
                                const entry = (item.custom_size_prices || {})[sz] || {};
                                const isEn = entry.is_enabled !== false;
                                return (
                                  <div key={sz} className="grid grid-cols-2 sm:grid-cols-[56px_78px_78px_78px_auto] gap-1.5 items-center bg-white rounded border border-line/60 p-1.5 text-[10px]">
                                    <label className="inline-flex items-center gap-1 font-bold text-ink">
                                      <input
                                        type="checkbox"
                                        className="accent-terracotta"
                                        checked={isEn}
                                        onChange={(e) => handleUpdateSizeEntry(idx, sz, { is_enabled: e.target.checked })}
                                      />
                                      {sz}
                                    </label>
                                    <input
                                      type="number" min="0" step="0.01" placeholder="Unframed ₹"
                                      value={entry.unframed ?? ''}
                                      onChange={(e) => handleUpdateSizeEntry(idx, sz, { unframed: e.target.value })}
                                      className="rounded border border-line px-1.5 py-0.5 text-[10px]"
                                    />
                                    <input
                                      type="number" min="0" step="0.01" placeholder="Framed ₹"
                                      value={entry.framed ?? ''}
                                      onChange={(e) => handleUpdateSizeEntry(idx, sz, { framed: e.target.value })}
                                      className="rounded border border-line px-1.5 py-0.5 text-[10px]"
                                    />
                                    <input
                                      type="text" placeholder="Dimensions"
                                      value={entry.dimensions ?? ''}
                                      onChange={(e) => handleUpdateSizeEntry(idx, sz, { dimensions: e.target.value })}
                                      className="rounded border border-line px-1.5 py-0.5 text-[10px]"
                                    />
                                    <div className="flex items-center gap-2 justify-end">
                                      <label className="inline-flex items-center gap-0.5 cursor-pointer">
                                        <input type="checkbox" className="accent-terracotta" checked={entry.allow_unframed !== false} onChange={(e) => handleUpdateSizeEntry(idx, sz, { allow_unframed: e.target.checked })} />
                                        U
                                      </label>
                                      <label className="inline-flex items-center gap-0.5 cursor-pointer">
                                        <input type="checkbox" className="accent-terracotta" checked={entry.allow_framed !== false} onChange={(e) => handleUpdateSizeEntry(idx, sz, { allow_framed: e.target.checked })} />
                                        F
                                      </label>
                                    </div>
                                  </div>
                                );
                              })}
                            </div>
                          </div>

                          {/* Collection-Specific Materials */}
                          <div className="space-y-1.5">
                            <span className="block text-[10px] font-bold uppercase text-muted">
                              Collection-Specific Materials
                            </span>
                            <div className="flex flex-wrap gap-1.5">
                              {materials.map((mat) => {
                                const selected = (item.custom_materials || []).includes(Number(mat.id));
                                return (
                                  <label
                                    key={mat.id}
                                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] cursor-pointer ${
                                      selected ? 'border-terracotta bg-terracotta/10 text-ink font-semibold' : 'border-line bg-white text-muted'
                                    }`}
                                  >
                                    <input
                                      type="checkbox"
                                      className="accent-terracotta"
                                      checked={selected}
                                      onChange={(e) => {
                                        const mid = Number(mat.id);
                                        const prev = item.custom_materials || [];
                                        handleUpdateItem(idx, {
                                          custom_materials: e.target.checked ? [...new Set([...prev, mid])] : prev.filter((x) => x !== mid),
                                        });
                                      }}
                                    />
                                    {mat.name}
                                  </label>
                                );
                              })}
                            </div>
                            <div className="flex gap-1.5">
                              <input
                                className="flex-1 rounded border border-line bg-white px-2 py-1 text-[10px]"
                                placeholder="Add custom material name..."
                                value={newMatName}
                                onChange={(e) => setNewMatName(e.target.value)}
                              />
                              <button
                                type="button"
                                onClick={() => handleAddInlineMaterial(idx)}
                                className="rounded border border-line bg-white px-2 py-1 text-[10px] font-semibold hover:border-terracotta"
                              >
                                + Add
                              </button>
                            </div>
                          </div>

                          {/* Collection-Specific Custom Purchasing Options */}
                          <div className="space-y-1.5">
                            <span className="block text-[10px] font-bold uppercase text-muted">
                              Custom Purchasing Options
                            </span>
                            {(item.custom_options || []).map((opt, oIdx) => (
                              <div key={oIdx} className="flex items-center justify-between rounded bg-white border border-line/60 px-2 py-1 text-[11px]">
                                <span><strong>{opt.name}</strong> · {opt.size} · {opt.is_framed ? 'Framed' : 'Unframed'} · ₹{opt.price}</span>
                                <button
                                  type="button"
                                  onClick={() => handleUpdateItem(idx, { custom_options: item.custom_options.filter((_, j) => j !== oIdx) })}
                                  className="text-red-600 hover:underline text-[10px]"
                                >
                                  Remove
                                </button>
                              </div>
                            ))}
                            <div className="grid grid-cols-2 sm:grid-cols-[1.2fr_60px_76px_76px_auto] gap-1.5 items-center">
                              <input
                                className="rounded border border-line bg-white px-1.5 py-1 text-[10px]"
                                placeholder="Option name"
                                value={newOptDraft.name}
                                onChange={(e) => setNewOptDraft((c) => ({ ...c, name: e.target.value }))}
                              />
                              <input
                                className="rounded border border-line bg-white px-1.5 py-1 text-[10px] uppercase"
                                placeholder="Size"
                                value={newOptDraft.size}
                                onChange={(e) => setNewOptDraft((c) => ({ ...c, size: e.target.value.toUpperCase() }))}
                              />
                              <select
                                className="rounded border border-line bg-white px-1 py-1 text-[10px]"
                                value={newOptDraft.is_framed ? 'framed' : 'unframed'}
                                onChange={(e) => setNewOptDraft((c) => ({ ...c, is_framed: e.target.value === 'framed' }))}
                              >
                                <option value="unframed">Unframed</option>
                                <option value="framed">Framed</option>
                              </select>
                              <input
                                type="number" min="1" step="0.01" placeholder="₹ Price"
                                className="rounded border border-line bg-white px-1.5 py-1 text-[10px]"
                                value={newOptDraft.price}
                                onChange={(e) => setNewOptDraft((c) => ({ ...c, price: e.target.value }))}
                              />
                              <button
                                type="button"
                                onClick={() => {
                                  if (!newOptDraft.name.trim() || !newOptDraft.price) return;
                                  handleUpdateItem(idx, {
                                    custom_options: [...(item.custom_options || []), { ...newOptDraft, name: newOptDraft.name.trim() }],
                                  });
                                  setNewOptDraft({ name: '', size: 'A4', is_framed: false, price: '' });
                                }}
                                className="rounded border border-line bg-white px-2 py-1 text-[10px] font-semibold hover:border-terracotta"
                              >
                                Add
                              </button>
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Right: Store Catalog Picker */}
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
                        isSelected ? 'border-terracotta/40 bg-terracotta/5' : 'border-line/60 bg-white hover:border-line'
                      }`}
                    >
                      {poster.image_url || poster.image ? (
                        <img src={poster.image_url || poster.image} alt={poster.title} className="h-10 w-10 rounded object-cover border border-line/60 shrink-0" />
                      ) : (
                        <div className="h-10 w-10 rounded bg-linen border border-line flex items-center justify-center shrink-0">
                          <Package className="h-4 w-4 text-muted" />
                        </div>
                      )}
                      <div className="flex-1 min-w-0">
                        <p className="text-xs font-semibold text-ink truncate">{poster.title}</p>
                        <p className="text-[11px] text-muted font-bangla truncate">{poster.bengali_title || poster.bengaliTitle}</p>
                        <p className="text-[10px] text-muted">₹{poster.base_price ?? poster.basePrice} · Stock: {poster.stock}</p>
                      </div>
                      <div className={`h-6 w-6 rounded-full flex items-center justify-center shrink-0 ${isSelected ? 'bg-terracotta text-white' : 'border border-line text-muted'}`}>
                        {isSelected ? <Check className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-line px-6 py-4 flex-shrink-0 bg-linen/50 rounded-b-2xl">
          <p className="text-xs text-muted">
            {items.length} poster(s) configured for <strong>{collection.name_en}</strong>.
          </p>
          <div className="flex items-center gap-3">
            <button type="button" onClick={onClose} disabled={saving} className="px-4 py-2 text-sm font-medium rounded-lg border border-line text-muted hover:bg-paper hover:text-ink">
              Cancel
            </button>
            <button type="button" onClick={handleSave} disabled={saving} className="px-5 py-2 text-sm font-medium rounded-lg bg-terracotta text-white hover:bg-terracotta-dark shadow-sm disabled:opacity-50">
              {saving ? 'Saving...' : 'Save Collection Setup'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
