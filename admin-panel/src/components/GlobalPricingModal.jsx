import { useEffect, useState } from 'react';
import { AlertTriangle, Globe, Plus, Trash2, X } from 'lucide-react';
import { adminProductsApi } from '../services/productManagementApi';
import { getApiErrorMessage } from '../services/api';

const SIZE_ORDER = ['A5', 'A4', 'A3'];

function validateGlobalTable(sizePricings) {
  const errors = [];
  const warnings = [];
  (sizePricings || []).forEach((entry) => {
    const label = entry.size;
    const tiers = Array.isArray(entry.tiers) ? entry.tiers : [];
    const active = [];
    tiers.forEach((tier, idx) => {
      const minQty = Number(tier.min_quantity);
      const hasMax = tier.max_quantity !== '' && tier.max_quantity !== null && tier.max_quantity !== undefined;
      const maxQty = hasMax ? Number(tier.max_quantity) : null;
      const price = Number(tier.tier_price ?? tier.price_per_poster);
      if (!Number.isInteger(minQty) || minQty < 1) {
        errors.push(`${label} tier #${idx + 1}: Minimum quantity must be at least 1.`);
      }
      if (hasMax && (!Number.isInteger(maxQty) || maxQty < minQty)) {
        errors.push(`${label} tier #${idx + 1}: Maximum quantity must be blank (N+) or >= minimum quantity.`);
      }
      if (!Number.isFinite(price) || price < 0) {
        errors.push(`${label} tier #${idx + 1}: Price cannot be negative.`);
      }
      if (tier.is_active !== false && Number.isInteger(minQty) && minQty >= 1) {
        active.push({ minQty, maxQty, price });
      }
    });
    if (active.length === 0) {
      errors.push(`${label}: At least one active tier is required.`);
      return;
    }
    if (active.every((t) => t.price <= 0)) {
      errors.push(`${label}: At least one tier price must be greater than zero.`);
    }
    active.sort((a, b) => a.minQty - b.minQty);
    for (let i = 1; i < active.length; i += 1) {
      const prev = active[i - 1];
      const cur = active[i];
      if (prev.maxQty === null) {
        errors.push(`${label}: Tier starting at ${cur.minQty} overlaps with open-ended ${prev.minQty}+ tier.`);
      } else if (cur.minQty <= prev.maxQty) {
        errors.push(`${label}: Quantity ranges ${prev.minQty}–${prev.maxQty} and ${cur.minQty}–${cur.maxQty ?? '+'} overlap.`);
      } else if (cur.price > prev.price) {
        warnings.push(`${label}: ${cur.minQty}${cur.maxQty ? `–${cur.maxQty}` : '+'} posters (₹${cur.price}) costs more than ${prev.minQty}–${prev.maxQty} posters (₹${prev.price}).`);
      }
    }
  });
  return { errors, warnings };
}

export default function GlobalPricingModal({ onSaved, onClose }) {
  const [sizePricings, setSizePricings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [warnings, setWarnings] = useState([]);
  const [confirmUnusual, setConfirmUnusual] = useState(false);

  useEffect(() => {
    let active = true;
    adminProductsApi.getGlobalPricing()
      .then((data) => {
        if (!active) return;
        const ordered = [...(data.size_pricings || [])].sort(
          (a, b) => SIZE_ORDER.indexOf(a.size) - SIZE_ORDER.indexOf(b.size)
        );
        setSizePricings(ordered);
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, 'Could not load global pricing table.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const updateSize = (size, updater) => {
    setSizePricings((cur) => cur.map((entry) => (entry.size === size ? updater(entry) : entry)));
    setError('');
    setWarnings([]);
  };

  const addTier = (size) => {
    updateSize(size, (entry) => {
      const tiers = entry.tiers || [];
      const last = tiers[tiers.length - 1];
      const nextMin = last
        ? (last.max_quantity !== '' && last.max_quantity !== null && last.max_quantity !== undefined
          ? Number(last.max_quantity) + 1
          : Number(last.min_quantity || 1) + 3)
        : 1;
      return {
        ...entry,
        tiers: [
          ...tiers,
          { min_quantity: nextMin, max_quantity: '', tier_price: last?.tier_price || '0.00', is_active: true },
        ],
      };
    });
  };

  const updateTier = (size, idx, patch) => {
    updateSize(size, (entry) => ({
      ...entry,
      tiers: (entry.tiers || []).map((tier, i) => (i === idx ? { ...tier, ...patch } : tier)),
    }));
  };

  const removeTier = (size, idx) => {
    updateSize(size, (entry) => ({
      ...entry,
      tiers: (entry.tiers || []).filter((_, i) => i !== idx),
    }));
  };

  const handleSave = async (event) => {
    event.preventDefault();
    setError('');
    const check = validateGlobalTable(sizePricings);
    if (check.errors.length > 0) {
      setError(check.errors[0]);
      return;
    }
    if (check.warnings.length > 0 && !confirmUnusual) {
      setWarnings(check.warnings);
      setError('Review and confirm the unusual pricing warning before saving.');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        size_pricings: sizePricings.map((entry) => ({
          size: entry.size,
          tiers: (entry.tiers || []).map((t) => ({
            min_quantity: Number(t.min_quantity),
            max_quantity: t.max_quantity === '' || t.max_quantity === null || t.max_quantity === undefined ? null : Number(t.max_quantity),
            tier_price: String(t.tier_price ?? t.price_per_poster),
            is_active: t.is_active !== false,
          })),
        })),
        confirm_unusual_pricing: confirmUnusual,
      };
      const updated = await adminProductsApi.updateGlobalPricing(payload);
      onSaved?.(updated);
    } catch (err) {
      if (Array.isArray(err?.response?.data?.warnings)) {
        setWarnings(err.response.data.warnings);
      }
      setError(getApiErrorMessage(err, 'Could not save global pricing table.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4 overflow-y-auto" role="dialog" aria-modal="true" aria-label="Global Pricing Table">
      <div className="fixed inset-0 bg-ink/50" onClick={() => !saving && onClose()} />
      <form onSubmit={handleSave} className="relative max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-line bg-linen p-6 shadow-float my-auto">
        <div className="mb-5 flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-terracotta-tint p-2 text-terracotta">
              <Globe size={18} />
            </div>
            <div>
              <h2 className="text-xl sm:text-2xl font-serif text-ink">Global Mixed-Design Pricing Table</h2>
              <p className="text-xs text-muted">
                Applies automatically to all <strong>Standard Global Pricing</strong> posters. Special Admin-Controlled posters are never modified.
              </p>
            </div>
          </div>
          <button type="button" onClick={onClose} disabled={saving} aria-label="Close" className="text-muted hover:text-ink">
            <X size={20} />
          </button>
        </div>

        {loading ? (
          <p className="py-8 text-center text-sm text-muted">Loading global pricing table…</p>
        ) : (
          <div className="space-y-4">
            {sizePricings.map((entry) => (
              <div key={entry.size} className="rounded-lg border border-line bg-white p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="font-serif text-lg font-semibold text-ink">{entry.size}</span>
                    {entry.dimensions && <span className="ml-2 text-xs text-muted">{entry.dimensions}</span>}
                  </div>
                  <button
                    type="button"
                    onClick={() => addTier(entry.size)}
                    className="inline-flex items-center gap-1 rounded border border-line bg-linen px-2.5 py-1 text-xs font-semibold text-ink hover:border-terracotta hover:text-terracotta"
                  >
                    <Plus size={13} /> Add tier
                  </button>
                </div>

                <div className="space-y-1.5">
                  <div className="hidden sm:grid sm:grid-cols-[90px_100px_130px_70px_34px] gap-2 text-[10px] font-semibold uppercase tracking-wider text-muted px-1">
                    <span>Min Qty</span>
                    <span>Max Qty</span>
                    <span>Price Each (₹)</span>
                    <span>Active</span>
                    <span />
                  </div>
                  {(entry.tiers || []).map((tier, idx) => (
                    <div
                      key={`${entry.size}-g-${idx}`}
                      className="grid grid-cols-2 sm:grid-cols-[90px_100px_130px_70px_34px] items-center gap-2 rounded bg-linen/70 p-2 sm:p-1.5 border border-line/50"
                    >
                      <input
                        type="number"
                        min="1"
                        step="1"
                        className="field !h-8 text-xs"
                        value={tier.min_quantity}
                        onChange={(e) => updateTier(entry.size, idx, { min_quantity: e.target.value })}
                      />
                      <input
                        type="number"
                        min="1"
                        step="1"
                        placeholder="∞ (N+)"
                        className="field !h-8 text-xs"
                        value={tier.max_quantity ?? ''}
                        onChange={(e) => updateTier(entry.size, idx, { max_quantity: e.target.value })}
                      />
                      <input
                        type="number"
                        min="0"
                        step="0.01"
                        className="field !h-8 text-xs"
                        value={tier.tier_price ?? tier.price_per_poster}
                        onChange={(e) => updateTier(entry.size, idx, { tier_price: e.target.value })}
                      />
                      <label className="inline-flex items-center gap-1.5 text-xs text-ink cursor-pointer">
                        <input
                          type="checkbox"
                          className="h-3.5 w-3.5 rounded border-line text-terracotta"
                          checked={tier.is_active !== false}
                          onChange={(e) => updateTier(entry.size, idx, { is_active: e.target.checked })}
                        />
                        <span className="sm:hidden">Active</span>
                      </label>
                      <button
                        type="button"
                        onClick={() => removeTier(entry.size, idx)}
                        className="justify-self-end rounded p-1 text-muted hover:bg-red-50 hover:text-danger"
                        title="Remove tier"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700" role="alert">
            {error}
          </div>
        )}

        {warnings.length > 0 && (
          <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 space-y-2">
            <div className="flex items-start gap-2">
              <AlertTriangle size={15} className="shrink-0 mt-0.5 text-amber-600" />
              <div className="space-y-1">
                <p className="font-semibold">Unusual Global Tier Pricing Detected</p>
                {warnings.map((w) => <p key={w}>• {w}</p>)}
              </div>
            </div>
            <label className="inline-flex items-center gap-2 font-semibold cursor-pointer">
              <input
                type="checkbox"
                className="h-4 w-4 rounded border-amber-400 text-terracotta"
                checked={confirmUnusual}
                onChange={(e) => setConfirmUnusual(e.target.checked)}
              />
              <span>I confirm this higher-quantity pricing is intentional</span>
            </label>
          </div>
        )}

        <div className="mt-6 flex items-center justify-end gap-3 border-t border-line pt-4">
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn btn-primary" disabled={saving || loading}>
            {saving ? 'Saving global pricing…' : 'Save global pricing'}
          </button>
        </div>
      </form>
    </div>
  );
}
