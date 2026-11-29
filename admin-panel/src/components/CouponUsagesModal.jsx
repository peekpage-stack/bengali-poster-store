import { useEffect, useState } from 'react';
import {
  Calendar,
  CheckCircle2,
  Clock,
  IndianRupee,
  Package,
  ShoppingBag,
  TrendingUp,
  User,
  X,
} from 'lucide-react';
import couponApi from '../services/couponApi';
import { getApiErrorMessage } from '../services/api';

export default function CouponUsagesModal({ coupon, onClose }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [page, setPage] = useState(1);

  useEffect(() => {
    let isMounted = true;
    async function loadUsages() {
      setLoading(true);
      setError('');
      try {
        const res = await couponApi.getCouponUsages(coupon.id || coupon.code, { page });
        if (isMounted) setData(res);
      } catch (err) {
        if (isMounted) setError(getApiErrorMessage(err, 'Could not fetch coupon usage history.'));
      } finally {
        if (isMounted) setLoading(false);
      }
    }
    loadUsages();
    return () => {
      isMounted = false;
    };
  }, [coupon, page]);

  const usagesList = data?.results?.usages || data?.usages || [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/60 p-4 backdrop-blur-sm">
      <div className="relative w-full max-w-3xl rounded-2xl border border-line bg-linen shadow-2xl flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-line px-6 py-4 flex-shrink-0">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-bold font-serif text-ink">Coupon Usage History</h2>
              <span className="font-mono text-xs px-2.5 py-0.5 rounded-full font-bold bg-terracotta/10 text-terracotta border border-terracotta/20">
                {coupon.code}
              </span>
            </div>
            <p className="text-xs text-muted mt-0.5">
              Customer redemptions and revenue metrics for this promotional code.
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

        {/* Metrics Banner */}
        <div className="grid grid-cols-3 gap-4 p-6 pb-2 flex-shrink-0">
          <div className="rounded-xl border border-line bg-paper p-3 text-center">
            <span className="text-[11px] font-bold uppercase tracking-wider text-muted block mb-1">
              Total Redemptions
            </span>
            <span className="text-xl font-bold text-ink">
              {data?.results?.total_usages ?? data?.total_usages ?? coupon.usage_count ?? 0}
            </span>
          </div>

          <div className="rounded-xl border border-line bg-paper p-3 text-center">
            <span className="text-[11px] font-bold uppercase tracking-wider text-muted block mb-1">
              Discount Given
            </span>
            <span className="text-xl font-bold text-terracotta">
              ₹{data?.results?.total_discount_given ?? data?.total_discount_given ?? '0.00'}
            </span>
          </div>

          <div className="rounded-xl border border-line bg-paper p-3 text-center">
            <span className="text-[11px] font-bold uppercase tracking-wider text-muted block mb-1">
              Revenue Generated
            </span>
            <span className="text-xl font-bold text-emerald-700">
              ₹{data?.results?.total_order_revenue ?? data?.total_order_revenue ?? '0.00'}
            </span>
          </div>
        </div>

        {/* Content */}
        <div className="p-6 pt-3 flex-1 overflow-y-auto min-h-0">
          {error && (
            <div className="p-3 mb-4 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">
              {error}
            </div>
          )}

          {loading ? (
            <div className="py-16 text-center text-xs text-muted">
              Loading usage history records...
            </div>
          ) : usagesList.length === 0 ? (
            <div className="py-16 text-center text-muted">
              <ShoppingBag className="h-10 w-10 mx-auto mb-2 opacity-30 text-ink" />
              <p className="text-sm font-semibold text-ink">No usages recorded yet</p>
              <p className="text-xs text-muted mt-1">
                When customers apply this promo code during checkout, orders will appear here.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {usagesList.map((usage) => (
                <div
                  key={usage.id}
                  className="rounded-xl border border-line bg-paper p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 hover:border-terracotta/40 transition-colors"
                >
                  <div className="flex items-start gap-3">
                    <div className="p-2 rounded-lg bg-linen text-terracotta flex-shrink-0 mt-0.5">
                      <ShoppingBag className="h-4 w-4" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-xs text-ink">Order #{usage.order_id}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full font-semibold bg-stone-100 text-stone-700 border border-stone-200">
                          {usage.order_status}
                        </span>
                      </div>
                      <p className="text-xs text-ink mt-0.5">
                        {usage.customer_name} {usage.customer_email ? `(${usage.customer_email})` : ''}
                      </p>
                      <p className="text-[11px] text-muted flex items-center gap-1 mt-0.5">
                        <Clock className="h-3 w-3" />
                        {new Date(usage.used_at).toLocaleString()}
                      </p>
                    </div>
                  </div>

                  <div className="text-right sm:border-l sm:border-line/60 sm:pl-4 flex-shrink-0">
                    <div className="text-xs text-muted">
                      Order: <strong className="text-ink">₹{usage.order_total}</strong>
                    </div>
                    <div className="text-xs text-terracotta font-semibold mt-0.5">
                      Discount: -₹{usage.discount_amount}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end border-t border-line px-6 py-4 flex-shrink-0 bg-linen/50 rounded-b-2xl">
          <button
            type="button"
            onClick={onClose}
            className="px-5 py-2 text-xs font-semibold rounded-lg bg-paper border border-line text-ink hover:bg-linen transition-colors shadow-xs"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
