import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Check, PackagePlus, X } from 'lucide-react';
import { getApiErrorMessage, getApiFieldErrors } from '../services/api';

const MOVEMENT_TYPES = [
  { id: 'PURCHASE', label: 'Purchase Receipt / Restock', direction: 'in', description: 'Stock received from printer or vendor' },
  { id: 'RETURN', label: 'Customer Return', direction: 'in', description: 'Item returned by customer in reusable condition' },
  { id: 'DAMAGED', label: 'Damaged Goods', direction: 'out', description: 'Item damaged, torn, or discarded' },
  { id: 'ADJUSTMENT', label: 'Manual Adjustment', direction: 'both', description: 'General inventory adjustment (+ or -)' },
  { id: 'CORRECTION', label: 'Audit Count Correction', direction: 'both', description: 'Reconciliation to match physical warehouse count' },
  { id: 'SALE', label: 'Manual Sale / Deduction', direction: 'out', description: 'Deduction for offline or complimentary order' },
];

const REASON_PRESETS = {
  PURCHASE: ['New batch received from print press', 'Reprint restock of popular title', 'Special exhibition stock delivery'],
  RETURN: ['Customer exchange returned to stock', 'Undelivered return package checked & restocked', 'Customer return in mint condition'],
  DAMAGED: ['Water damage during storage', 'Creased / torn during unboxing', 'Printing ink defect / discolored', 'Frame glass shattered'],
  ADJUSTMENT: ['Display sample moved to shop floor', 'Stock transferred for exhibition', 'Packaging count discrepancy'],
  CORRECTION: ['Monthly physical inventory audit count', 'Barcoding discrepancy resolved', 'Discrepancy found during stock audit'],
  SALE: ['Offline gallery sale', 'Promo copy provided to author/artist', 'Manual replacement shipment'],
};

export default function StockAdjustModal({
  poster = null,
  allProducts = [],
  onSave,
  onClose,
}) {
  const [selectedPosterId, setSelectedPosterId] = useState(poster?.id ? String(poster.id) : (allProducts[0]?.id ? String(allProducts[0].id) : ''));
  const [movementType, setMovementType] = useState('PURCHASE');
  const [rawQuantity, setRawQuantity] = useState('');
  const [direction, setDirection] = useState('in'); // 'in' (+) or 'out' (-) for adjustable types
  const [reason, setReason] = useState('');
  const [note, setNote] = useState('');

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});

  // Resolve currently targeted product
  const targetPoster = useMemo(() => {
    if (poster && String(poster.id) === String(selectedPosterId)) return poster;
    return allProducts.find((p) => String(p.id) === String(selectedPosterId)) || poster;
  }, [poster, selectedPosterId, allProducts]);

  const currentStock = targetPoster?.stock ?? 0;

  // Selected movement meta
  const currentMovementMeta = useMemo(() => {
    return MOVEMENT_TYPES.find((m) => m.id === movementType) || MOVEMENT_TYPES[0];
  }, [movementType]);

  // Adjust direction based on movement type
  useEffect(() => {
    if (currentMovementMeta.direction === 'in') {
      setDirection('in');
    } else if (currentMovementMeta.direction === 'out') {
      setDirection('out');
    }
  }, [currentMovementMeta]);

  // Compute quantity change integer
  const quantityChange = useMemo(() => {
    const qty = parseInt(rawQuantity, 10);
    if (!Number.isInteger(qty) || qty <= 0) return 0;
    return direction === 'out' ? -qty : qty;
  }, [rawQuantity, direction]);

  // Projected stock balance
  const projectedBalance = currentStock + quantityChange;

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape' && !saving) onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose, saving]);

  const submit = async (e) => {
    e.preventDefault();
    setError('');
    setFieldErrors({});

    if (!targetPoster?.id) {
      setError('Please select a product to adjust.');
      return;
    }

    const qty = parseInt(rawQuantity, 10);
    if (!Number.isInteger(qty) || qty <= 0) {
      setFieldErrors({ quantity_change: 'Please enter a whole number greater than 0.' });
      return;
    }

    if (projectedBalance < 0) {
      setFieldErrors({
        quantity_change: `Cannot deduct ${qty} units. Current stock is only ${currentStock}.`,
      });
      return;
    }

    if (!reason.trim()) {
      setFieldErrors({ reason: 'Please select or enter an adjustment reason.' });
      return;
    }

    setSaving(true);
    try {
      await onSave({
        posterId: targetPoster.id,
        movementType,
        quantityChange,
        reason: reason.trim(),
        note: note.trim(),
      });
    } catch (err) {
      setFieldErrors(getApiFieldErrors(err));
      setError(getApiErrorMessage(err, 'Failed to record stock adjustment.'));
    } finally {
      setSaving(false);
    }
  };

  const fieldError = (key) =>
    fieldErrors[key] && <p className="mt-1 text-xs text-danger" role="alert">{fieldErrors[key]}</p>;

  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4 overflow-y-auto" role="dialog" aria-modal="true">
      <div className="fixed inset-0 animate-fadeIn bg-ink/50" onClick={() => !saving && onClose()} />
      <form
        onSubmit={submit}
        className="relative max-h-[92vh] w-full max-w-xl overflow-y-auto rounded-xl border border-line bg-linen p-6 shadow-float sm:p-8 my-auto"
      >
        <div className="mb-6 flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2.5">
            <div className="grid h-10 w-10 place-items-center rounded-lg bg-terracotta-tint text-terracotta-dark">
              <PackagePlus size={20} />
            </div>
            <div>
              <h2 className="text-2xl font-serif">Record Stock Movement</h2>
              <p className="text-xs text-muted">Stock-in, stock-out, damaged inventory, or audit correction.</p>
            </div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close" disabled={saving} className="text-muted hover:text-ink">
            <X size={22} />
          </button>
        </div>

        {error && (
          <div className="mb-5 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700" role="alert">
            {error}
          </div>
        )}

        {/* Product selector if not preset or if allProducts provided */}
        <div className="space-y-4">
          {poster && !allProducts.length ? (
            <div className="rounded-lg border border-line bg-white p-3.5 flex items-center gap-3">
              <span className="grid h-12 w-9 shrink-0 place-items-center overflow-hidden rounded border border-line bg-terracotta-tint text-[9px] text-terracotta-dark">
                {poster.image ? (
                  <img src={poster.image} alt={poster.title} className="h-full w-full object-cover" />
                ) : (
                  'No img'
                )}
              </span>
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-sm text-ink truncate">{poster.title}</p>
                {poster.bengaliTitle && (
                  <p className="font-bangla text-xs text-terracotta truncate">{poster.bengaliTitle}</p>
                )}
                <p className="text-[11px] font-mono text-muted">
                  SKU: {poster.sku || 'N/A'} · ID: #{poster.id}
                </p>
              </div>
              <div className="text-right shrink-0">
                <span className="text-xs text-muted block">Current Stock</span>
                <span className="text-base font-bold text-ink">{currentStock} units</span>
              </div>
            </div>
          ) : (
            <div>
              <label className="label" htmlFor="posterSelect">Target Product *</label>
              <select
                id="posterSelect"
                className="field"
                value={selectedPosterId}
                onChange={(e) => setSelectedPosterId(e.target.value)}
                disabled={saving}
              >
                {allProducts.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title} {p.bengali_title ? `(${p.bengali_title})` : ''} — Stock: {p.stock} (SKU: {p.sku || 'N/A'})
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Movement Type */}
          <div>
            <label className="label" htmlFor="movementType">Movement Type *</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {MOVEMENT_TYPES.map((m) => {
                const isSelected = movementType === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => {
                      setMovementType(m.id);
                      if (REASON_PRESETS[m.id]?.[0]) {
                        setReason(REASON_PRESETS[m.id][0]);
                      }
                    }}
                    className={`text-left p-2.5 rounded-lg border text-xs transition-all ${
                      isSelected
                        ? 'border-terracotta bg-terracotta-tint/50 text-terracotta-dark font-semibold shadow-xs'
                        : 'border-line bg-white text-muted hover:border-ink/30'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-ink flex items-center gap-1">
                        {m.direction === 'in' && <ArrowUpRight size={13} className="text-emerald-600" />}
                        {m.direction === 'out' && <ArrowDownRight size={13} className="text-danger" />}
                        {m.direction === 'both' && <span className="text-xs">±</span>}
                        {m.label}
                      </span>
                      {isSelected && <Check size={14} className="text-terracotta" />}
                    </div>
                    <p className="text-[10px] text-muted mt-0.5">{m.description}</p>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Quantity and Direction */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
            <div>
              <label className="label" htmlFor="quantity">Quantity (Units) *</label>
              <div className="flex items-center gap-1.5">
                {currentMovementMeta.direction === 'both' && (
                  <div className="flex rounded border border-line bg-white overflow-hidden shrink-0">
                    <button
                      type="button"
                      onClick={() => setDirection('in')}
                      className={`px-3 py-2 text-xs font-bold ${direction === 'in' ? 'bg-emerald-600 text-white' : 'text-muted hover:bg-sand'}`}
                    >
                      + Add
                    </button>
                    <button
                      type="button"
                      onClick={() => setDirection('out')}
                      className={`px-3 py-2 text-xs font-bold ${direction === 'out' ? 'bg-danger text-white' : 'text-muted hover:bg-sand'}`}
                    >
                      - Deduct
                    </button>
                  </div>
                )}
                <input
                  id="quantity"
                  type="number"
                  min="1"
                  step="1"
                  required
                  className="field flex-1 font-mono text-base font-semibold"
                  value={rawQuantity}
                  onChange={(e) => setRawQuantity(e.target.value)}
                  placeholder="e.g. 10"
                />
              </div>
              {fieldError('quantity_change')}
            </div>

            {/* Projected Live Balance Card */}
            <div className="rounded-lg border border-line bg-white p-3 flex flex-col justify-center">
              <span className="text-xs font-semibold text-muted">Stock Calculation Preview</span>
              <div className="flex items-center gap-2 mt-1">
                <span className="font-mono text-sm text-ink">{currentStock}</span>
                <span className={`text-xs font-bold ${quantityChange >= 0 ? 'text-emerald-600' : 'text-danger'}`}>
                  {quantityChange >= 0 ? `+${quantityChange}` : quantityChange}
                </span>
                <span className="text-muted">➔</span>
                <span
                  className={`font-mono text-base font-bold ${
                    projectedBalance < 0
                      ? 'text-danger'
                      : projectedBalance <= (targetPoster?.lowStockThreshold ?? 5)
                      ? 'text-amber-700'
                      : 'text-emerald-800'
                  }`}
                >
                  {projectedBalance} units
                </span>
              </div>
              {projectedBalance < 0 && (
                <p className="text-[11px] font-semibold text-danger flex items-center gap-1 mt-1">
                  <AlertTriangle size={12} /> Stock cannot go below zero.
                </p>
              )}
            </div>
          </div>

          {/* Reason input + presets */}
          <div className="pt-2">
            <label className="label" htmlFor="reason">Adjustment Reason *</label>
            <input
              id="reason"
              required
              className="field text-sm mb-2"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Received new print run batch"
            />
            {fieldError('reason')}

            {/* Quick Reason Presets */}
            {REASON_PRESETS[movementType] && (
              <div className="flex flex-wrap gap-1.5 mt-1">
                <span className="text-[10px] text-muted self-center mr-1">Quick fill:</span>
                {REASON_PRESETS[movementType].map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => setReason(preset)}
                    className="rounded bg-sand/70 hover:bg-sand px-2 py-0.5 text-[10px] text-ink font-medium transition-colors"
                  >
                    {preset}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Note / Memo */}
          <div>
            <label className="label" htmlFor="note">Internal Notes (Optional)</label>
            <textarea
              id="note"
              rows="2"
              className="field text-xs"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. Invoice #PO-902, stored on Shelf 3"
            />
          </div>
        </div>

        <div className="mt-8 flex items-center justify-end gap-3 border-t border-line pt-4">
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={saving}>
            Cancel
          </button>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={saving || projectedBalance < 0 || !rawQuantity}
          >
            {saving ? 'Recording…' : 'Record stock movement'}
          </button>
        </div>
      </form>
    </div>
  );
}
