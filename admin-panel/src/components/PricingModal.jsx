import { useEffect, useState } from 'react';
import { Tag, X } from 'lucide-react';
import { adminProductsApi } from '../services/productManagementApi';
import { getApiErrorMessage } from '../services/api';
import PricingConfigEditor, {
  normalizePricingPayloadForSubmit,
  validatePricingClient,
} from './PricingConfigEditor';

export default function PricingModal({ product, onSaved, onClose }) {
  const [pricingMode, setPricingMode] = useState(product?.pricingMode || 'STANDARD');
  const [globalPricingTable, setGlobalPricingTable] = useState([]);
  const [sizePricings, setSizePricings] = useState([]);
  const [bulkDiscountEnabled, setBulkDiscountEnabled] = useState(true);
  const [allowIndividualPurchase, setAllowIndividualPurchase] = useState(true);
  const [allowBulkPurchase, setAllowBulkPurchase] = useState(true);
  const [confirmUnusualPricing, setConfirmUnusualPricing] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [serverWarnings, setServerWarnings] = useState([]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([
      adminProductsApi.getPricing(product.id),
      adminProductsApi.getGlobalPricing().catch(() => ({ size_pricings: [] })),
    ])
      .then(async ([data, globalData]) => {
        if (!active) return;
        setPricingMode(data.pricing_mode || 'STANDARD');
        setGlobalPricingTable(globalData?.size_pricings || []);
        setBulkDiscountEnabled(data.bulk_discount_enabled ?? true);
        setAllowIndividualPurchase(data.allow_individual_purchase ?? true);
        setAllowBulkPurchase(data.allow_bulk_purchase ?? true);
        if (Array.isArray(data.size_pricings) && data.size_pricings.length > 0) {
          setSizePricings(data.size_pricings);
        } else {
          const defaults = await adminProductsApi.getPricingDefaults();
          if (active) setSizePricings(defaults.size_pricings || []);
        }
      })
      .catch((err) => {
        if (active) setError(getApiErrorMessage(err, 'Could not load pricing configuration.'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [product.id]);

  const loadDefaults = async () => {
    setError('');
    setServerWarnings([]);
    try {
      const defaults = await adminProductsApi.getPricingDefaults();
      setSizePricings(defaults.size_pricings || []);
      setConfirmUnusualPricing(false);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Could not load default pricing.'));
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setServerWarnings([]);

    const { errors, warnings } = validatePricingClient(sizePricings, {
      allowIndividualPurchase,
      allowBulkPurchase,
      bulkDiscountEnabled,
      pricingMode,
    });
    if (errors.length > 0) {
      setError(errors[0]);
      return;
    }
    if (warnings.length > 0 && !confirmUnusualPricing) {
      setServerWarnings(warnings);
      setError('Review and confirm the unusual pricing warning before saving.');
      return;
    }

    setSaving(true);
    try {
      const updated = await adminProductsApi.updatePricing(product.id, {
        pricing_mode: pricingMode,
        size_pricings: normalizePricingPayloadForSubmit(sizePricings, pricingMode),
        bulk_discount_enabled: bulkDiscountEnabled,
        allow_individual_purchase: allowIndividualPurchase,
        allow_bulk_purchase: allowBulkPurchase,
        confirm_unusual_pricing: confirmUnusualPricing,
      });
      onSaved?.(updated);
    } catch (err) {
      const data = err?.response?.data;
      if (Array.isArray(data?.warnings)) {
        setServerWarnings(data.warnings);
      }
      setError(getApiErrorMessage(err, 'Could not update pricing configuration.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 grid place-items-center p-4 overflow-y-auto" role="dialog" aria-modal="true" aria-label="Manage poster pricing">
      <div className="fixed inset-0 bg-ink/50" onClick={() => !saving && onClose()} />
      <form
        onSubmit={handleSubmit}
        className="relative max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-line bg-linen p-6 shadow-float my-auto"
      >
        <div className="mb-5 flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-terracotta-tint p-2 text-terracotta">
              <Tag size={18} />
            </div>
            <div>
              <h2 className="text-xl sm:text-2xl font-serif text-ink">Pricing Configuration</h2>
              <p className="text-xs text-muted">{product.title} · Changes apply to future orders only.</p>
            </div>
          </div>
          <button type="button" onClick={onClose} disabled={saving} aria-label="Close" className="text-muted hover:text-ink">
            <X size={20} />
          </button>
        </div>

        <PricingConfigEditor
          pricingMode={pricingMode}
          onChangePricingMode={setPricingMode}
          globalPricingTable={globalPricingTable}
          sizePricings={sizePricings}
          onChangeSizePricings={setSizePricings}
          bulkDiscountEnabled={bulkDiscountEnabled}
          onToggleBulkDiscount={setBulkDiscountEnabled}
          allowIndividualPurchase={allowIndividualPurchase}
          onToggleIndividualPurchase={setAllowIndividualPurchase}
          allowBulkPurchase={allowBulkPurchase}
          onToggleBulkPurchase={setAllowBulkPurchase}
          confirmUnusualPricing={confirmUnusualPricing}
          onToggleConfirmUnusual={setConfirmUnusualPricing}
          loading={loading}
          errorText={error}
          serverWarnings={serverWarnings}
          onResetDefaults={loadDefaults}
        />

        <div className="mt-6 flex items-center justify-end gap-3 border-t border-line pt-4">
          <button type="button" className="btn btn-outline" onClick={onClose} disabled={saving}>Cancel</button>
          <button type="submit" className="btn btn-primary" disabled={saving || loading}>
            {saving ? 'Saving pricing…' : 'Save pricing'}
          </button>
        </div>
      </form>
    </div>
  );
}
