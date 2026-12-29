import { useState } from 'react';
import { X, RefreshCcw, AlertTriangle, ShieldAlert, CheckCircle2 } from 'lucide-react';
import { paymentApi } from '../services/paymentApi';
import { getApiErrorMessage } from '../services/api';

export default function InitiateRefundModal({ transaction, onClose, onRefundProcessed }) {
  const totalAmount = Number(transaction.amount);
  const refundedAmount = Number(transaction.refunded_amount || 0);
  const remaining = Number(transaction.remaining_refundable ?? (totalAmount - refundedAmount));

  const [refundType, setRefundType] = useState('FULL'); // 'FULL' or 'PARTIAL'
  const [amount, setAmount] = useState(remaining.toFixed(2));
  const [reason, setReason] = useState('');
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState('');
  const [successResult, setSuccessResult] = useState(null);

  const handleTypeChange = (type) => {
    setRefundType(type);
    if (type === 'FULL') {
      setAmount(remaining.toFixed(2));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const numericAmount = Number(amount);

    if (isNaN(numericAmount) || numericAmount <= 0) {
      setError('Refund amount must be greater than zero.');
      return;
    }
    if (numericAmount > remaining) {
      setError(`Refund amount cannot exceed remaining refundable balance of ₹${remaining.toFixed(2)}.`);
      return;
    }
    if (!reason.trim()) {
      setError('A reason for the refund is required.');
      return;
    }

    setProcessing(true);
    try {
      const result = await paymentApi.initiateRefund(transaction.id, {
        amount: numericAmount,
        reason: reason.trim(),
      });

      // Strict verification check
      if (result && result.success) {
        setSuccessResult(result);
        if (onRefundProcessed) onRefundProcessed(result);
      } else {
        setError(result?.error || 'Payment gateway could not confirm refund execution.');
      }
    } catch (err) {
      setError(getApiErrorMessage(err, 'Refund failed to process with provider.'));
    } finally {
      setProcessing(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6 backdrop-blur-xs" role="presentation">
      <div className="relative w-full max-w-lg rounded-lg border border-line bg-paper p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2">
            <RefreshCcw className="h-5 w-5 text-terracotta" />
            <div>
              <h3 className="font-serif text-lg font-bold text-ink">Process Payment Refund</h3>
              <p className="text-xs text-muted">Txn {transaction.transaction_id} · Order #{transaction.order_id || transaction.order}</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded p-1 text-muted hover:bg-sand hover:text-ink transition-colors"
            aria-label="Close"
          >
            <X size={18} />
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded bg-danger/10 p-3 text-sm text-danger border border-danger/20 flex items-center gap-2">
            <AlertTriangle size={16} className="shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {successResult && (
          <div className="mt-4 rounded bg-success/10 p-4 text-sm text-success border border-success/20 space-y-2">
            <div className="flex items-center gap-2 font-semibold">
              <CheckCircle2 size={18} />
              <span>
                {successResult.refund_status === 'COMPLETED'
                  ? 'Refund Processed & Confirmed'
                  : 'Refund Initiated (Awaiting Razorpay Webhook Confirmation)'}
              </span>
            </div>
            <p className="text-xs text-ink/80">{successResult.message}</p>
            <div className="text-xs text-muted font-mono">
              Gateway Refund ID: <strong className="text-ink">{successResult.refund_transaction_id}</strong>
              {successResult.gateway_status ? ` · Status: ${successResult.gateway_status}` : ''}
            </div>
            <div className="pt-2 flex justify-end">
              <button
                type="button"
                onClick={onClose}
                className="btn-primary px-4 py-1.5 text-xs font-semibold"
              >
                Done
              </button>
            </div>
          </div>
        )}

        {!successResult && (
          <form onSubmit={handleSubmit} className="mt-4 space-y-4">
            {/* Balance Card */}
            <div className="rounded border border-line bg-linen/50 p-3.5 grid grid-cols-3 gap-2 text-center text-xs">
              <div>
                <span className="text-muted">Total Paid</span>
                <p className="font-bold text-ink text-sm">₹{totalAmount.toFixed(2)}</p>
              </div>
              <div>
                <span className="text-muted">Already Refunded</span>
                <p className="font-bold text-danger text-sm">₹{refundedAmount.toFixed(2)}</p>
              </div>
              <div>
                <span className="text-muted">Refundable Max</span>
                <p className="font-bold text-emerald-700 text-sm">₹{remaining.toFixed(2)}</p>
              </div>
            </div>

            {/* Refund Type Selection */}
            <div>
              <label className="block text-xs font-semibold text-ink mb-1.5">Refund Option</label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => handleTypeChange('FULL')}
                  className={`rounded border p-2.5 text-xs font-medium text-center transition-colors ${
                    refundType === 'FULL'
                      ? 'border-terracotta bg-terracotta/10 text-terracotta font-semibold'
                      : 'border-line bg-linen/30 text-muted hover:bg-sand'
                  }`}
                >
                  Full Refund (₹{remaining.toFixed(2)})
                </button>
                <button
                  type="button"
                  onClick={() => handleTypeChange('PARTIAL')}
                  className={`rounded border p-2.5 text-xs font-medium text-center transition-colors ${
                    refundType === 'PARTIAL'
                      ? 'border-terracotta bg-terracotta/10 text-terracotta font-semibold'
                      : 'border-line bg-linen/30 text-muted hover:bg-sand'
                  }`}
                >
                  Partial Refund
                </button>
              </div>
            </div>

            {/* Amount input */}
            <div>
              <label className="block text-xs font-semibold text-ink mb-1">
                Refund Amount (₹) <span className="text-danger">*</span>
              </label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                max={remaining}
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                disabled={refundType === 'FULL' || processing}
                className="w-full rounded border border-line bg-linen px-3 py-2 text-sm font-semibold text-ink focus:border-terracotta focus:outline-none disabled:opacity-60"
                required
              />
            </div>

            {/* Reason */}
            <div>
              <label className="block text-xs font-semibold text-ink mb-1">
                Refund Reason <span className="text-danger">*</span>
              </label>
              <textarea
                rows={2}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="e.g. Customer requested cancellation due to print size error..."
                className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink placeholder-muted/60 focus:border-terracotta focus:outline-none"
                required
              />
            </div>

            {/* Non-reversible Warning Banner */}
            <div className="rounded border border-amber-300 bg-amber-50/80 p-3 text-xs text-amber-900 flex items-start gap-2">
              <ShieldAlert size={16} className="shrink-0 text-amber-700 mt-0.5" />
              <div>
                <strong>Non-Reversible Action:</strong> Completed payment refunds are finalized with the banking provider and cannot be automatically reversed using the 5-second Undo window.
              </div>
            </div>

            {/* Action buttons */}
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-line">
              <button
                type="button"
                onClick={onClose}
                disabled={processing}
                className="rounded border border-line px-4 py-2 text-sm font-medium text-ink hover:bg-sand transition-colors"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={processing || remaining <= 0}
                className="btn-primary px-5 py-2 text-sm font-medium disabled:opacity-50"
              >
                {processing ? 'Processing with Provider...' : `Issue ₹${Number(amount || 0).toFixed(2)} Refund`}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
