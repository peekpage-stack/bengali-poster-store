import { useState } from 'react';
import { Globe, Layers, Tag, X } from 'lucide-react';
import { getApiErrorMessage } from '../services/api';

const SIZE_LIST = ['A5', 'A4', 'A3'];

export default function BulkPricingModal({ selectedIds, selectedCount, onExecute, onClose }) {
  const [action, setAction] = useState('apply_global'); // apply_global | set_special | update_special_prices
  const [checkedSizes, setCheckedSizes] = useState({ A5: false, A4: true, A3: false });
  const [prices, setPrices] = useState({ A5: '', A4: '', A3: '' });
  const [switchToSpecial, setSwitchToSpecial] = useState(true);
  const [confirmStep, setConfirmStep] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const buildPayload = () => {
    if (action === 'apply_global') {
      return { action: 'apply_global', ids: selectedIds };
    }
    if (action === 'set_special') {
      return { action: 'set_mode', pricing_mode: 'SPECIAL', ids: selectedIds };
    }
    const sizePrices = {};
    SIZE_LIST.forEach((size) => {
      if (checkedSizes[size]) {
        sizePrices[size] = String(prices[size]);
      }
    });
    return {
      action: 'update_special_prices',
      ids: selectedIds,
      size_prices: sizePrices,
      switch_to_special: switchToSpecial,
    };
  };

  const validate = () => {
    if (action !== 'update_special_prices') return '';
    const chosen = SIZE_LIST.filter((s) => checkedSizes[s]);
    if (chosen.length === 0) return 'Select at least one size (A5, A4, or A3) to update.';
    for (const s of chosen) {
      const val = Number(prices[s]);
      if (prices[s] === '' || !Number.isFinite(val) || val <= 0) {
        return `${s}: Enter a valid price greater than zero.`;
      }
    }
    return '';
  };

  const describeAction = () => {
    if (action === 'apply_global') {
      return `Switch ${selectedCount} selected product${selectedCount === 1 ? '' : 's'} to Standard Global Pricing (mixed-design bulk discounts enabled).`;
    }
    if (action === 'set_special') {
      return `Switch ${selectedCount} selected product${selectedCount === 1 ? '' : 's'} to Special Admin-Controlled Pricing (excluded from global bulk table).`;
    }
    const parts = SIZE_LIST.filter((s) => checkedSizes[s]).map((s) => `${s}: ₹${Number(prices[s]).toFixed(2)}`);
    return `Update ${parts.join(', ')} on ${selectedCount} selected product${selectedCount === 1 ? '' : 's'}. Unchecked sizes will NOT be overwritten.${switchToSpecial ? ' Selected Standard products will also switch to Special Pricing.' : ' Standard products will be skipped.'}`;
  };

  const handleNext = (event) => {
    event.preventDefault();
    setError('');
    const err = validate();
    if (err) {
      setError(err);
      return;
    }
    setConfirmStep(true);
  };

  const handleConfirm = async () => {
    setError('');
    setSubmitting(true);
    try {
      await onExecute(buildPayload());
    } catch (err) {
      setError(getApiErrorMessage(err, 'Bulk pricing update failed.'));
      setConfirmStep(false);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4 overflow-y-auto" role="dialog" aria-modal="true" aria-label="Bulk Pricing Management">
      <div className="fixed inset-0 bg-ink/50" onClick={() => !submitting && onClose()} />
      <div className="relative w-full max-w-xl rounded-xl border border-line bg-linen p-6 shadow-float my-auto">
        <div className="mb-5 flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-terracotta-tint p-2 text-terracotta">
              <Layers size={18} />
            </div>
            <div>
              <h2 className="text-xl font-serif text-ink">Bulk Pricing Management</h2>
              <p className="text-xs text-muted">
                {selectedCount} product{selectedCount === 1 ? '' : 's'} selected · Unselected products stay untouched.
              </p>
            </div>
          </div>
          <button type="button" onClick={onClose} disabled={submitting} aria-label="Close" className="text-muted hover:text-ink">
            <X size={20} />
          </button>
        </div>

        {!confirmStep ? (
          <form onSubmit={handleNext} className="space-y-4">
            <div className="space-y-2">
              <label className="label">Choose Bulk Action</label>
              <label className={`flex items-start gap-2.5 rounded-lg border p-3 cursor-pointer transition-colors ${action === 'apply_global' ? 'border-terracotta bg-white' : 'border-line bg-white/60'}`}>
                <input type="radio" name="bulkPricingAction" checked={action === 'apply_global'} onChange={() => setAction('apply_global')} className="mt-1 accent-terracotta" />
                <div>
                  <span className="text-sm font-semibold text-ink inline-flex items-center gap-1.5">
                    <Globe size={14} className="text-terracotta" /> Apply Standard Global Pricing
                  </span>
                  <p className="text-xs text-muted">Uses the shared A5/A4/A3 table and joins mixed-design bulk quantity totals.</p>
                </div>
              </label>

              <label className={`flex items-start gap-2.5 rounded-lg border p-3 cursor-pointer transition-colors ${action === 'set_special' ? 'border-terracotta bg-white' : 'border-line bg-white/60'}`}>
                <input type="radio" name="bulkPricingAction" checked={action === 'set_special'} onChange={() => setAction('set_special')} className="mt-1 accent-terracotta" />
                <div>
                  <span className="text-sm font-semibold text-ink inline-flex items-center gap-1.5">
                    <Tag size={14} className="text-terracotta" /> Switch to Special Admin-Controlled Pricing
                  </span>
                  <p className="text-xs text-muted">Keeps individual fixed prices and excludes products from global bulk discounts.</p>
                </div>
              </label>

              <label className={`flex items-start gap-2.5 rounded-lg border p-3 cursor-pointer transition-colors ${action === 'update_special_prices' ? 'border-terracotta bg-white' : 'border-line bg-white/60'}`}>
                <input type="radio" name="bulkPricingAction" checked={action === 'update_special_prices'} onChange={() => setAction('update_special_prices')} className="mt-1 accent-terracotta" />
                <div>
                  <span className="text-sm font-semibold text-ink">Bulk Update Special Prices</span>
                  <p className="text-xs text-muted">Update only the sizes you check below. Unchecked sizes are preserved.</p>
                </div>
              </label>
            </div>

            {action === 'update_special_prices' && (
              <div className="rounded-lg border border-line bg-white p-4 space-y-3">
                <p className="text-xs font-bold uppercase tracking-wider text-muted">Select Sizes & New Fixed Prices (₹)</p>
                <div className="space-y-2.5">
                  {SIZE_LIST.map((size) => (
                    <div key={size} className="flex items-center justify-between gap-3">
                      <label className="inline-flex items-center gap-2 text-sm font-semibold text-ink cursor-pointer">
                        <input
                          type="checkbox"
                          checked={checkedSizes[size]}
                          onChange={(e) => setCheckedSizes((cur) => ({ ...cur, [size]: e.target.checked }))}
                          className="h-4 w-4 rounded border-line accent-terracotta"
                        />
                        <span>Update {size}</span>
                      </label>
                      <input
                        type="number"
                        min="0.01"
                        step="0.01"
                        disabled={!checkedSizes[size]}
                        placeholder={`${size} ₹ price`}
                        className="field !h-9 !w-36 text-xs disabled:opacity-50"
                        value={prices[size]}
                        onChange={(e) => setPrices((cur) => ({ ...cur, [size]: e.target.value }))}
                      />
                    </div>
                  ))}
                </div>
                <label className="pt-2 border-t border-line/60 flex items-center gap-2 text-xs text-ink cursor-pointer">
                  <input
                    type="checkbox"
                    checked={switchToSpecial}
                    onChange={(e) => setSwitchToSpecial(e.target.checked)}
                    className="h-4 w-4 rounded border-line accent-terracotta"
                  />
                  <span>Also switch selected Standard products to Special Pricing</span>
                </label>
              </div>
            )}

            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700" role="alert">
                {error}
              </div>
            )}

            <div className="flex items-center justify-end gap-3 border-t border-line pt-4">
              <button type="button" className="btn btn-outline" onClick={onClose}>Cancel</button>
              <button type="submit" className="btn btn-primary">Review Changes</button>
            </div>
          </form>
        ) : (
          <div className="space-y-4">
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 space-y-2">
              <p className="font-semibold">Confirm Bulk Pricing Update</p>
              <p className="text-xs leading-relaxed">{describeAction()}</p>
              <p className="text-[11px] text-amber-800">Existing confirmed orders will NOT be affected.</p>
            </div>

            {error && (
              <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-700" role="alert">
                {error}
              </div>
            )}

            <div className="flex items-center justify-end gap-3 border-t border-line pt-4">
              <button type="button" className="btn btn-outline" onClick={() => setConfirmStep(false)} disabled={submitting}>Back</button>
              <button type="button" className="btn btn-primary" onClick={handleConfirm} disabled={submitting}>
                {submitting ? 'Applying changes…' : `Confirm (${selectedCount} products)`}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
