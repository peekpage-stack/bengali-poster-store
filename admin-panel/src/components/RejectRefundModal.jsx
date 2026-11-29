import { useState } from 'react';
import { X, AlertCircle, XCircle } from 'lucide-react';
import { paymentApi } from '../services/paymentApi';
import { getApiErrorMessage } from '../services/api';

export default function RejectRefundModal({ refundRequest, onClose, onRejected }) {
  const [reason, setReason] = useState('');
  const [rejecting, setRejecting] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!reason.trim()) {
      setError('Please provide a reason for rejecting this refund request.');
      return;
    }

    setRejecting(true);
    try {
      const result = await paymentApi.rejectRefund(refundRequest.id, {
        rejection_reason: reason.trim(),
      });
      if (onRejected) onRejected(result);
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to reject refund request.'));
    } finally {
      setRejecting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6 backdrop-blur-xs" role="presentation">
      <div className="relative w-full max-w-md rounded-lg border border-line bg-paper p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2">
            <XCircle className="h-5 w-5 text-danger" />
            <div>
              <h3 className="font-serif text-lg font-bold text-ink">Reject Refund Request</h3>
              <p className="text-xs text-muted">Refund Request #{refundRequest.id} · ₹{Number(refundRequest.amount).toFixed(2)}</p>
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
            <AlertCircle size={16} className="shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div className="rounded border border-line bg-linen/50 p-3 text-xs space-y-1">
            <div className="flex justify-between">
              <span className="text-muted">Requested Amount:</span>
              <span className="font-bold text-ink">₹{Number(refundRequest.amount).toFixed(2)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted">Customer Reason:</span>
              <span className="text-ink italic">{refundRequest.reason}</span>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-ink mb-1">
              Rejection Reason <span className="text-danger">*</span>
            </label>
            <textarea
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Returned item was damaged by customer, not eligible under return policy."
              className="w-full rounded border border-line bg-linen px-3 py-2 text-sm text-ink placeholder-muted/60 focus:border-danger focus:outline-none"
              required
            />
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-line">
            <button
              type="button"
              onClick={onClose}
              disabled={rejecting}
              className="rounded border border-line px-4 py-2 text-sm font-medium text-ink hover:bg-sand transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={rejecting}
              className="rounded bg-danger px-5 py-2 text-sm font-medium text-linen hover:bg-danger/90 disabled:opacity-50 transition-colors"
            >
              {rejecting ? 'Rejecting...' : 'Confirm Rejection'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
