import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Copy,
  Frame,
  Globe,
  Package,
  Plus,
  Star,
  Trash2,
  X,
} from 'lucide-react';
import { adminProductsApi } from '../services/productManagementApi';
import { getApiErrorMessage } from '../services/api';

function computePreview(basePrice, framePrice, mode) {
  const base = Number(basePrice) || 0;
  const frame = Number(framePrice) || 0;
  if (mode === 'TOTAL') return frame.toFixed(2);
  return (base + frame).toFixed(2);
}

export default function GlobalPricingModal({ onSaved, onClose }) {
  const [profiles, setProfiles] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [draft, setDraft] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [newProfileName, setNewProfileName] = useState('');
  const [showNewForm, setShowNewForm] = useState(false);
  const [showAssigned, setShowAssigned] = useState(false);
  const [deleteDialog, setDeleteDialog] = useState(null);
  const [reassignId, setReassignId] = useState('');

  const loadProfiles = useCallback(async (keepId = null) => {
    setLoading(true);
    setError('');
    try {
      const data = await adminProductsApi.getPricingProfiles();
      const list = Array.isArray(data?.profiles) ? data.profiles : [];
      setProfiles(list);
      const targetId = keepId || (list.find((p) => p.is_default)?.id ?? list[0]?.id ?? null);
      setSelectedId(targetId);
      const match = list.find((p) => p.id === targetId) || null;
      setDraft(match ? structuredClone(match) : null);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not load global pricing profiles.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadProfiles();
  }, [loadProfiles]);

  const selectProfile = (profile) => {
    setSelectedId(profile.id);
    setDraft(structuredClone(profile));
    setError('');
    setNotice('');
    setShowAssigned(false);
  };

  const handleCreateProfile = async () => {
    const trimmed = newProfileName.trim();
    if (!trimmed) {
      setError('Enter a name for the new pricing profile.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const created = await adminProductsApi.createPricingProfile({ name: trimmed });
      setNewProfileName('');
      setShowNewForm(false);
      setNotice(`Profile "${created.name}" created.`);
      await loadProfiles(created.id);
      onSaved?.(created);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not create pricing profile.'));
    } finally {
      setSaving(false);
    }
  };

  const handleDuplicate = async () => {
    if (!draft) return;
    setSaving(true);
    setError('');
    try {
      const copy = await adminProductsApi.duplicatePricingProfile(draft.id);
      setNotice(`Duplicated as "${copy.name}".`);
      await loadProfiles(copy.id);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not duplicate profile.'));
    } finally {
      setSaving(false);
    }
  };

  const handleDeletePrompt = () => {
    if (!draft) return;
    const others = profiles.filter((p) => p.id !== draft.id);
    setReassignId(others[0]?.id ? String(others[0].id) : '');
    setDeleteDialog(draft);
  };

  const handleConfirmDelete = async () => {
    if (!deleteDialog) return;
    setSaving(true);
    setError('');
    try {
      const assigned = deleteDialog.assigned_product_count || 0;
      await adminProductsApi.deletePricingProfile(
        deleteDialog.id,
        assigned > 0 ? reassignId : undefined
      );
      setNotice(`Deleted profile "${deleteDialog.name}".`);
      setDeleteDialog(null);
      await loadProfiles();
      onSaved?.();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not delete pricing profile.'));
    } finally {
      setSaving(false);
    }
  };

  const updateSize = (idx, patch) => {
    setDraft((cur) => ({
      ...cur,
      sizes: (cur.sizes || []).map((s, i) => (i === idx ? { ...s, ...patch } : s)),
    }));
  };

  const addCustomSize = () => {
    setDraft((cur) => ({
      ...cur,
      sizes: [
        ...(cur.sizes || []),
        {
          size_code: `CUSTOM${(cur.sizes?.length || 0) + 1}`,
          name: 'Custom Size',
          dimensions: '',
          is_popular: false,
          base_price: '199.00',
          frame_price: '599.00',
          allow_framed: true,
          allow_unframed: true,
          is_enabled: true,
          bulk_discount_enabled: true,
          display_order: cur.sizes?.length || 0,
          tiers: [{ min_quantity: 1, max_quantity: null, price_per_poster: '199.00', is_active: true }],
        },
      ],
    }));
  };

  const removeSize = (idx) => {
    setDraft((cur) => ({
      ...cur,
      sizes: (cur.sizes || []).filter((_, i) => i !== idx),
    }));
  };

  const addTier = (sizeIdx) => {
    setDraft((cur) => ({
      ...cur,
      sizes: cur.sizes.map((s, i) => {
        if (i !== sizeIdx) return s;
        const tiers = s.tiers || [];
        const last = tiers[tiers.length - 1];
        const nextMin = last?.max_quantity ? Number(last.max_quantity) + 1 : Number(last?.min_quantity || 1) + 3;
        return {
          ...s,
          tiers: [
            ...tiers,
            { min_quantity: nextMin, max_quantity: null, price_per_poster: last?.price_per_poster || s.base_price, is_active: true },
          ],
        };
      }),
    }));
  };

  const updateTier = (sizeIdx, tierIdx, patch) => {
    setDraft((cur) => ({
      ...cur,
      sizes: cur.sizes.map((s, i) => {
        if (i !== sizeIdx) return s;
        return {
          ...s,
          tiers: (s.tiers || []).map((t, j) => (j === tierIdx ? { ...t, ...patch } : t)),
        };
      }),
    }));
  };

  const removeTier = (sizeIdx, tierIdx) => {
    setDraft((cur) => ({
      ...cur,
      sizes: cur.sizes.map((s, i) => {
        if (i !== sizeIdx) return s;
        return { ...s, tiers: (s.tiers || []).filter((_, j) => j !== tierIdx) };
      }),
    }));
  };

  const handleSave = async (event) => {
    event.preventDefault();
    if (!draft) return;
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const payload = {
        name: draft.name.trim(),
        description: draft.description || '',
        is_active: draft.is_active,
        is_default: draft.is_default,
        allow_framed: draft.allow_framed,
        allow_unframed: draft.allow_unframed,
        frame_pricing_mode: draft.frame_pricing_mode,
        sizes: (draft.sizes || []).map((s, idx) => ({
          size_code: String(s.size_code || s.size || '').trim().toUpperCase(),
          name: s.name || s.size_code,
          dimensions: s.dimensions || '',
          is_popular: Boolean(s.is_popular),
          base_price: String(s.base_price),
          frame_price: String(s.frame_price),
          allow_framed: Boolean(s.allow_framed),
          allow_unframed: Boolean(s.allow_unframed),
          is_enabled: Boolean(s.is_enabled),
          bulk_discount_enabled: Boolean(s.bulk_discount_enabled),
          display_order: idx,
          tiers: (s.tiers || []).map((t) => ({
            min_quantity: Number(t.min_quantity) || 1,
            max_quantity: t.max_quantity === '' || t.max_quantity === null || t.max_quantity === undefined ? null : Number(t.max_quantity),
            price_per_poster: String(t.price_per_poster ?? t.tier_price ?? s.base_price),
            is_active: t.is_active !== false,
          })),
        })),
      };
      const updated = await adminProductsApi.updatePricingProfile(draft.id, payload);
      setNotice(`Saved "${updated.name}" successfully.`);
      await loadProfiles(updated.id);
      onSaved?.(updated);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not save pricing profile.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4 overflow-y-auto" role="dialog" aria-modal="true" aria-label="Global Pricing Profiles">
      <div className="fixed inset-0 bg-ink/50" onClick={() => !saving && onClose()} />
      <form onSubmit={handleSave} className="relative max-h-[94vh] w-full max-w-5xl overflow-y-auto rounded-xl border border-line bg-linen p-6 shadow-float my-auto">
        <div className="mb-4 flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-terracotta-tint p-2 text-terracotta">
              <Globe size={18} />
            </div>
            <div>
              <h2 className="text-xl sm:text-2xl font-serif text-ink">Global Pricing Profiles & Frame Pricing</h2>
              <p className="text-xs text-muted">
                Create independent global pricing profiles with custom poster sizes, bulk tiers, and editable frame pricing (A5 ₹299 / A4 ₹499 / A3 ₹999 defaults).
              </p>
            </div>
          </div>
          <button type="button" onClick={onClose} disabled={saving} aria-label="Close" className="text-muted hover:text-ink">
            <X size={20} />
          </button>
        </div>

        {/* Profile Selector Bar */}
        <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-line bg-white p-3">
          {profiles.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => selectProfile(p)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition-colors ${
                selectedId === p.id
                  ? 'border-terracotta bg-terracotta text-white'
                  : 'border-line bg-linen text-ink hover:border-terracotta'
              }`}
            >
              {p.is_default && <Star size={12} className="fill-current" />}
              <span>{p.name}</span>
              <span className={`rounded-full px-1.5 py-0.2 text-[10px] ${selectedId === p.id ? 'bg-white/20 text-white' : 'bg-line text-muted'}`}>
                {p.assigned_product_count || 0}
              </span>
              {!p.is_active && <span className="text-[10px] opacity-75">(Off)</span>}
            </button>
          ))}
          <button
            type="button"
            onClick={() => setShowNewForm((v) => !v)}
            className="inline-flex items-center gap-1 rounded-lg border border-dashed border-terracotta px-3 py-1.5 text-xs font-semibold text-terracotta hover:bg-terracotta-tint/40"
          >
            <Plus size={13} /> New Profile
          </button>
        </div>

        {showNewForm && (
          <div className="mb-4 flex flex-wrap items-center gap-2 rounded-lg border border-line bg-paper p-3">
            <input
              type="text"
              value={newProfileName}
              onChange={(e) => setNewProfileName(e.target.value)}
              placeholder="Profile name (e.g. Festival Pricing, Premium Pricing)"
              className="field flex-1 !h-9 text-xs"
            />
            <button
              type="button"
              onClick={handleCreateProfile}
              disabled={saving}
              className="btn btn-primary btn-sm"
            >
              Create
            </button>
            <button
              type="button"
              onClick={() => { setShowNewForm(false); setNewProfileName(''); }}
              className="btn btn-outline btn-sm"
            >
              Cancel
            </button>
          </div>
        )}

        {notice && (
          <div className="mb-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs font-medium text-emerald-800">
            <CheckCircle2 size={15} /> {notice}
          </div>
        )}
        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700" role="alert">
            {error}
          </div>
        )}

        {loading || !draft ? (
          <p className="py-10 text-center text-sm text-muted">Loading pricing profiles…</p>
        ) : (
          <div className="space-y-4">
            {/* Profile Metadata & Frame Settings */}
            <div className="rounded-xl border border-line bg-white p-4 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line/60 pb-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowAssigned((v) => !v)}
                    className="inline-flex items-center gap-1 rounded border border-line bg-linen px-2.5 py-1 text-xs font-medium text-ink hover:border-terracotta"
                  >
                    <Package size={13} className="text-terracotta" />
                    {draft.assigned_product_count || 0} Assigned Products
                  </button>
                  <button
                    type="button"
                    onClick={handleDuplicate}
                    disabled={saving}
                    className="inline-flex items-center gap-1 rounded border border-line bg-linen px-2.5 py-1 text-xs font-medium text-ink hover:border-terracotta"
                  >
                    <Copy size={13} /> Duplicate
                  </button>
                </div>
                {!draft.is_default && (
                  <button
                    type="button"
                    onClick={handleDeletePrompt}
                    disabled={saving}
                    className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-2.5 py-1 text-xs font-semibold text-red-700 hover:bg-red-100"
                  >
                    <Trash2 size={13} /> Delete Profile
                  </button>
                )}
              </div>

              {showAssigned && (
                <div className="rounded-lg border border-line bg-paper p-3 max-h-40 overflow-y-auto text-xs">
                  {(draft.assigned_products || []).length === 0 ? (
                    <p className="text-muted">No products are currently assigned to this profile.</p>
                  ) : (
                    <div className="flex flex-wrap gap-1.5">
                      {draft.assigned_products.map((prod) => (
                        <span key={prod.id} className="rounded border border-line bg-white px-2 py-0.5 text-ink">
                          {prod.title} {!prod.is_active && <span className="text-muted">(Hidden)</span>}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="label">Profile Name *</label>
                  <input
                    className="field !h-9 text-xs"
                    value={draft.name}
                    onChange={(e) => setDraft((c) => ({ ...c, name: e.target.value }))}
                  />
                </div>
                <div>
                  <label className="label">Frame Pricing Mode</label>
                  <select
                    className="field !h-9 text-xs"
                    value={draft.frame_pricing_mode}
                    onChange={(e) => setDraft((c) => ({ ...c, frame_pricing_mode: e.target.value }))}
                  >
                    <option value="ADDITIONAL">Mode 1: Additional Frame Price (Poster Base + Frame Price)</option>
                    <option value="TOTAL">Mode 2: Total Framed Price (Frame Price = Full Framed Price)</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap gap-5 pt-1 text-xs">
                <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-ink">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-terracotta"
                    checked={draft.allow_unframed}
                    onChange={(e) => setDraft((c) => ({ ...c, allow_unframed: e.target.checked }))}
                  />
                  <span>Enable Unframed Posters</span>
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-ink">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-terracotta"
                    checked={draft.allow_framed}
                    onChange={(e) => setDraft((c) => ({ ...c, allow_framed: e.target.checked }))}
                  />
                  <span className="inline-flex items-center gap-1"><Frame size={13} /> Enable Framed Posters</span>
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-ink">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-terracotta"
                    checked={draft.is_active}
                    disabled={draft.is_default}
                    onChange={(e) => setDraft((c) => ({ ...c, is_active: e.target.checked }))}
                  />
                  <span>Active</span>
                </label>
                <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-ink">
                  <input
                    type="checkbox"
                    className="h-4 w-4 accent-terracotta"
                    checked={draft.is_default}
                    onChange={(e) => setDraft((c) => ({ ...c, is_default: e.target.checked, is_active: e.target.checked ? true : c.is_active }))}
                  />
                  <span>Default Profile</span>
                </label>
              </div>
            </div>

            {/* Sizes & Frame Prices */}
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="font-serif text-base font-semibold text-ink">Poster Sizes & Frame Pricing</h3>
                <button
                  type="button"
                  onClick={addCustomSize}
                  className="inline-flex items-center gap-1 rounded border border-line bg-white px-2.5 py-1 text-xs font-semibold text-ink hover:border-terracotta hover:text-terracotta"
                >
                  <Plus size={13} /> Add Size
                </button>
              </div>

              {(draft.sizes || []).map((sz, idx) => (
                <div key={`${sz.id || 'new'}-${idx}`} className="rounded-xl border border-line bg-white p-4 space-y-3">
                  <div className="grid grid-cols-2 sm:grid-cols-[90px_130px_110px_110px_100px_auto] gap-2 items-end">
                    <div>
                      <label className="text-[10px] font-semibold uppercase text-muted block mb-1">Code</label>
                      <input
                        className="field !h-8 text-xs font-mono uppercase"
                        value={sz.size_code}
                        onChange={(e) => updateSize(idx, { size_code: e.target.value.toUpperCase() })}
                      />
                    </div>
                    <div>
                      <label className="text-[10px] font-semibold uppercase text-muted block mb-1">Dimensions</label>
                      <input
                        className="field !h-8 text-xs"
                        placeholder="21 × 29.7 cm"
                        value={sz.dimensions}
                        onChange={(e) => updateSize(idx, { dimensions: e.target.value })}
                      />
                    </div>
                    <div>
                      <label className="text-[10px] font-semibold uppercase text-muted block mb-1">Base Price (₹)</label>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        className="field !h-8 text-xs"
                        value={sz.base_price}
                        onChange={(e) => updateSize(idx, { base_price: e.target.value })}
                      />
                    </div>
                    <div>
                      <label className="text-[10px] font-semibold uppercase text-muted block mb-1">Frame Price (₹)</label>
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        className="field !h-8 text-xs"
                        value={sz.frame_price}
                        onChange={(e) => updateSize(idx, { frame_price: e.target.value })}
                      />
                    </div>
                    <div className="rounded bg-terracotta-tint/50 border border-terracotta/20 px-2 py-1 text-center">
                      <span className="text-[9px] uppercase font-bold text-terracotta block">Framed Final</span>
                      <span className="text-xs font-bold text-ink">
                        ₹{computePreview(sz.base_price, sz.frame_price, draft.frame_pricing_mode)}
                      </span>
                    </div>
                    <div className="flex items-center justify-end gap-1.5">
                      {(draft.sizes || []).length > 1 && (
                        <button
                          type="button"
                          onClick={() => removeSize(idx)}
                          className="rounded p-1.5 text-muted hover:bg-red-50 hover:text-red-600"
                          title="Remove size"
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-4 text-[11px]">
                    <label className="inline-flex items-center gap-1.5 cursor-pointer">
                      <input type="checkbox" className="accent-terracotta" checked={sz.is_enabled} onChange={(e) => updateSize(idx, { is_enabled: e.target.checked })} />
                      <span>Size Enabled</span>
                    </label>
                    <label className="inline-flex items-center gap-1.5 cursor-pointer">
                      <input type="checkbox" className="accent-terracotta" checked={sz.allow_unframed} onChange={(e) => updateSize(idx, { allow_unframed: e.target.checked })} />
                      <span>Unframed Allowed</span>
                    </label>
                    <label className="inline-flex items-center gap-1.5 cursor-pointer">
                      <input type="checkbox" className="accent-terracotta" checked={sz.allow_framed} onChange={(e) => updateSize(idx, { allow_framed: e.target.checked })} />
                      <span>Framed Allowed</span>
                    </label>
                    <button
                      type="button"
                      onClick={() => addTier(idx)}
                      className="ml-auto inline-flex items-center gap-1 rounded border border-line bg-linen px-2 py-0.5 font-semibold text-ink hover:border-terracotta"
                    >
                      <Plus size={12} /> Bulk Tier
                    </button>
                  </div>

                  {(sz.tiers || []).length > 0 && (
                    <div className="space-y-1.5 pt-2 border-t border-line/50">
                      {sz.tiers.map((tier, tIdx) => (
                        <div key={tIdx} className="grid grid-cols-4 sm:grid-cols-[80px_90px_110px_60px_30px] gap-2 items-center text-xs bg-linen/60 p-1.5 rounded">
                          <input
                            type="number"
                            min="1"
                            className="field !h-7 text-xs"
                            placeholder="Min"
                            value={tier.min_quantity}
                            onChange={(e) => updateTier(idx, tIdx, { min_quantity: e.target.value })}
                          />
                          <input
                            type="number"
                            min="1"
                            className="field !h-7 text-xs"
                            placeholder="Max (∞)"
                            value={tier.max_quantity ?? ''}
                            onChange={(e) => updateTier(idx, tIdx, { max_quantity: e.target.value })}
                          />
                          <input
                            type="number"
                            min="0"
                            step="0.01"
                            className="field !h-7 text-xs"
                            placeholder="₹/poster"
                            value={tier.price_per_poster ?? tier.tier_price}
                            onChange={(e) => updateTier(idx, tIdx, { price_per_poster: e.target.value })}
                          />
                          <label className="inline-flex items-center gap-1 text-[11px] cursor-pointer">
                            <input
                              type="checkbox"
                              className="accent-terracotta"
                              checked={tier.is_active !== false}
                              onChange={(e) => updateTier(idx, tIdx, { is_active: e.target.checked })}
                            /> On
                          </label>
                          <button
                            type="button"
                            onClick={() => removeTier(idx, tIdx)}
                            className="text-muted hover:text-red-600 justify-self-end"
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="mt-6 flex items-center justify-end gap-3 border-t border-line pt-4">
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={saving}>Close</button>
          <button type="submit" className="btn btn-primary" disabled={saving || loading || !draft}>
            {saving ? 'Saving…' : 'Save Pricing Profile'}
          </button>
        </div>

        {/* Safe Delete & Reassign Prompt */}
        {deleteDialog && (
          <div className="fixed inset-0 z-[60] grid place-items-center bg-ink/60 p-4">
            <div className="w-full max-w-md rounded-xl border border-line bg-linen p-5 shadow-2xl space-y-4">
              <h3 className="font-serif text-lg font-bold text-ink">
                Delete &ldquo;{deleteDialog.name}&rdquo;?
              </h3>
              {(deleteDialog.assigned_product_count || 0) > 0 ? (
                <div className="space-y-2 text-xs">
                  <p className="text-ink">
                    This profile is currently assigned to <strong>{deleteDialog.assigned_product_count}</strong> product(s).
                    Select a profile to reassign them to before deleting:
                  </p>
                  <select
                    className="field text-xs"
                    value={reassignId}
                    onChange={(e) => setReassignId(e.target.value)}
                  >
                    {profiles.filter((p) => p.id !== deleteDialog.id).map((p) => (
                      <option key={p.id} value={String(p.id)}>{p.name}{p.is_default ? ' (Default)' : ''}</option>
                    ))}
                  </select>
                </div>
              ) : (
                <p className="text-xs text-muted">No products are assigned to this profile. It can be safely deleted.</p>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" className="btn btn-outline btn-sm" onClick={() => setDeleteDialog(null)}>Cancel</button>
                <button
                  type="button"
                  onClick={handleConfirmDelete}
                  disabled={saving || ((deleteDialog.assigned_product_count || 0) > 0 && !reassignId)}
                  className="btn btn-sm bg-red-600 text-white hover:bg-red-700"
                >
                  {saving ? 'Deleting…' : 'Confirm Delete'}
                </button>
              </div>
            </div>
          </div>
        )}
      </form>
    </div>
  );
}
