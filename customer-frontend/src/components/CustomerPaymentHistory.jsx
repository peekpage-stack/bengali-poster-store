import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CreditCard } from 'lucide-react';
import { paymentsApi } from '../services/api';

/**
 * Compact Payment Activity summary card inside My Account.
 * Links to the dedicated /payment-history center to avoid duplicating full lists.
 */
export default function CustomerPaymentHistory() {
  const [summary, setSummary] = useState(null);

  useEffect(() => {
    let active = true;
    paymentsApi.getMyPayments({ page: 1, page_size: 3 })
      .then((data) => {
        if (active) setSummary(data?.summary || null);
      })
      .catch(() => {});
    return () => { active = false; };
  }, []);

  return (
    <section className="space-y-3 rounded-3xl border border-surface-container bg-surface-container-low p-5 sm:p-6">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
          <CreditCard className="h-4 w-4" />
          <span>Payment Activity</span>
        </div>
        <Link
          to="/payment-history"
          className="inline-flex items-center gap-1 text-xs font-bold text-primary hover:underline"
        >
          View all <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {summary ? (
        <div className="grid grid-cols-3 gap-2 text-center text-xs">
          <div className="rounded-xl bg-surface p-2.5">
            <p className="font-headline text-lg font-bold text-on-surface">{summary.total_payments}</p>
            <p className="text-[10px] text-on-surface-variant">Total</p>
          </div>
          <div className="rounded-xl bg-surface p-2.5">
            <p className="font-headline text-lg font-bold text-emerald-700">{summary.successful_payments}</p>
            <p className="text-[10px] text-on-surface-variant">Paid</p>
          </div>
          <div className="rounded-xl bg-surface p-2.5">
            <p className="font-headline text-lg font-bold text-amber-700">{summary.pending_payments}</p>
            <p className="text-[10px] text-on-surface-variant">Pending</p>
          </div>
        </div>
      ) : (
        <p className="text-xs text-on-surface-variant">
          View your Razorpay payments, COD status, refunds, and printable receipts.
        </p>
      )}

      <Link
        to="/payment-history"
        className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-primary px-4 py-2.5 text-xs font-semibold text-on-primary hover:bg-primary-hover"
      >
        <CreditCard className="h-3.5 w-3.5" />
        Open Payment History
      </Link>
    </section>
  );
}
