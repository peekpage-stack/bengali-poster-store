import { useState } from 'react';
import {
  X,
  CreditCard,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  ExternalLink,
  ShieldCheck,
  History,
  CornerDownRight,
  User,
  Calendar,
} from 'lucide-react';
import { paymentApi } from '../services/paymentApi';
import { getApiErrorMessage } from '../services/api';

export default function TransactionDetailsModal({ transaction, onClose, onRefundClick, onVerified }) {
  const [data, setData] = useState(transaction);
  const [verifying, setVerifying] = useState(false);
  const [verifyMsg, setVerifyMsg] = useState('');
  const [error, setError] = useState('');

  const remaining = Number(data.remaining_refundable ?? (Number(data.amount) - Number(data.refunded_amount || 0)));
  const canRefund = ['SUCCESS', 'CAPTURED', 'PARTIALLY_REFUNDED'].includes(data.status) && remaining > 0;

  const handleVerify = async () => {
    setVerifying(true);
    setVerifyMsg('');
    setError('');
    try {
      const result = await paymentApi.verifyTransaction(data.id);
      setVerifyMsg(`Verified with provider: ${result.verification_ref} (${result.status})`);
      // Refresh transaction data
      const refreshed = await paymentApi.getTransactionDetails(data.id);
      setData(refreshed);
      if (onVerified) onVerified(refreshed);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Payment verification failed.'));
    } finally {
      setVerifying(false);
    }
  };

  const getMethodBadge = (method) => {
    const labels = {
      RAZORPAY: 'Prepaid (Razorpay)',
      UPI: 'UPI',
      DEBIT_CARD: 'Debit Card',
      CREDIT_CARD: 'Credit Card',
      NET_BANKING: 'Net Banking',
      COD: 'Cash on Delivery',
    };
    return labels[method] || method;
  };

  const getStatusBadge = (status) => {
    const styles = {
      SUCCESS: 'bg-emerald-100 text-emerald-900 border-emerald-300',
      CAPTURED: 'bg-emerald-100 text-emerald-900 border-emerald-300',
      COLLECTED: 'bg-emerald-100 text-emerald-900 border-emerald-300',
      AUTHORIZED: 'bg-blue-100 text-blue-900 border-blue-300',
      CREATED: 'bg-sky-100 text-sky-900 border-sky-300',
      PENDING: 'bg-amber-100 text-amber-900 border-amber-300',
      FAILED: 'bg-rose-100 text-rose-900 border-rose-300',
      CANCELLED: 'bg-stone-200 text-stone-800 border-stone-300',
      REFUNDED: 'bg-purple-100 text-purple-900 border-purple-300',
      PARTIALLY_REFUNDED: 'bg-indigo-100 text-indigo-900 border-indigo-300',
    };
    return (
      <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${styles[status] || 'bg-linen text-ink border-line'}`}>
        {status}
      </span>
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-ink/60 p-3 py-8 sm:p-6 backdrop-blur-xs" role="presentation">
      <div className="relative w-full max-w-2xl rounded-lg border border-line bg-paper p-6 shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2">
            <CreditCard className="h-5 w-5 text-terracotta" />
            <div>
              <h3 className="font-serif text-lg font-bold text-ink">Transaction Details</h3>
              <p className="text-xs text-muted font-mono">{data.transaction_id} · Order #{data.order_id || data.order}</p>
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
          <div className="mt-4 rounded bg-danger/10 p-3 text-sm text-danger border border-danger/20">
            {error}
          </div>
        )}

        {verifyMsg && (
          <div className="mt-4 rounded bg-success/10 p-3 text-sm text-success border border-success/20 flex items-center gap-2">
            <CheckCircle2 size={16} />
            <span>{verifyMsg}</span>
          </div>
        )}

        <div className="mt-5 space-y-5">
          {/* Main Info Card */}
          <div className="grid grid-cols-2 gap-4 rounded-lg border border-line bg-linen/50 p-4 text-xs sm:grid-cols-4">
            <div>
              <span className="text-muted">Total Amount:</span>
              <p className="text-base font-bold text-ink mt-0.5">₹{Number(data.amount).toFixed(2)}</p>
            </div>
            <div>
              <span className="text-muted">Refunded Amount:</span>
              <p className="text-base font-bold text-danger mt-0.5">₹{Number(data.refunded_amount || 0).toFixed(2)}</p>
            </div>
            <div>
              <span className="text-muted">Remaining Balance:</span>
              <p className="text-base font-bold text-emerald-700 mt-0.5">₹{remaining.toFixed(2)}</p>
            </div>
            <div>
              <span className="text-muted">Payment Status:</span>
              <div className="mt-1">{getStatusBadge(data.status)}</div>
            </div>
          </div>

          {/* Details Table */}
          <div className="rounded-lg border border-line bg-paper overflow-hidden">
            <table className="w-full text-left text-xs">
              <tbody className="divide-y divide-line">
                <tr>
                  <td className="w-1/3 bg-linen/30 px-4 py-2.5 font-medium text-muted">Customer Name</td>
                  <td className="px-4 py-2.5 font-semibold text-ink">{data.customer_name || '—'}</td>
                </tr>
                <tr>
                  <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Customer Contact</td>
                  <td className="px-4 py-2.5 text-ink">
                    {data.customer_email && <div>{data.customer_email}</div>}
                    {data.customer_phone && <div className="font-mono text-muted">{data.customer_phone}</div>}
                  </td>
                </tr>
                <tr>
                  <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Payment Method</td>
                  <td className="px-4 py-2.5 font-medium text-ink">{getMethodBadge(data.payment_method)}</td>
                </tr>
                <tr>
                  <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Order / Fulfillment</td>
                  <td className="px-4 py-2.5 text-ink">
                    <span className="font-mono font-semibold">{data.order_number || `#${data.order_id || data.order}`}</span>
                    {data.order_status && <span className="ml-2 rounded bg-sand px-2 py-0.5 text-[10px] font-semibold">{data.order_status}</span>}
                  </td>
                </tr>
                <tr>
                  <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Transaction / Payment ID</td>
                  <td className="px-4 py-2.5 font-mono text-ink font-semibold">{data.razorpay_payment_id || data.transaction_id}</td>
                </tr>
                {data.razorpay_order_id && (
                  <tr>
                    <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Razorpay Order ID</td>
                    <td className="px-4 py-2.5 font-mono text-ink">{data.razorpay_order_id}</td>
                  </tr>
                )}
                {data.verification_status && (
                  <tr>
                    <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Verification Status</td>
                    <td className="px-4 py-2.5 font-semibold text-ink">{data.verification_status}</td>
                  </tr>
                )}
                {data.cod_collected_by && (
                  <tr>
                    <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">COD Collection</td>
                    <td className="px-4 py-2.5 text-ink">
                      Collected by <strong>{data.cod_collected_by}</strong>
                      {data.cod_collected_at ? ` · ${new Date(data.cod_collected_at).toLocaleString('en-IN')}` : ''}
                    </td>
                  </tr>
                )}
                {data.failure_reason && (
                  <tr>
                    <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Failure Reason</td>
                    <td className="px-4 py-2.5 text-danger font-medium">{data.failure_reason}</td>
                  </tr>
                )}
                <tr>
                  <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Created Date</td>
                  <td className="px-4 py-2.5 text-ink">{new Date(data.created_at).toLocaleString('en-IN')}</td>
                </tr>
                {data.paid_at && (
                  <tr>
                    <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Paid At</td>
                    <td className="px-4 py-2.5 text-ink">{new Date(data.paid_at).toLocaleString('en-IN')}</td>
                  </tr>
                )}
                {data.gateway_response && Object.keys(data.gateway_response).length > 0 && (
                  <tr>
                    <td className="bg-linen/30 px-4 py-2.5 font-medium text-muted">Provider Response</td>
                    <td className="px-4 py-2.5">
                      <pre className="max-h-24 overflow-y-auto rounded bg-sand/60 p-2 font-mono text-[11px] text-ink">
                        {JSON.stringify(data.gateway_response, null, 2)}
                      </pre>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {/* Refund Requests History */}
          <div>
            <div className="flex items-center gap-1.5 text-xs font-semibold text-muted uppercase tracking-wider mb-2">
              <History size={13} />
              <span>Refund History ({data.refund_requests?.length || 0})</span>
            </div>

            {(!data.refund_requests || data.refund_requests.length === 0) ? (
              <p className="rounded border border-line/60 bg-linen/30 p-3 text-xs text-muted">
                No refunds have been requested or processed for this payment.
              </p>
            ) : (
              <div className="space-y-2">
                {data.refund_requests.map((ref) => (
                  <div key={ref.id} className="rounded border border-line bg-linen/50 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <CornerDownRight size={13} className="text-terracotta" />
                        <span className="font-semibold text-ink">₹{Number(ref.amount).toFixed(2)}</span>
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          ref.status === 'COMPLETED'
                            ? 'bg-emerald-100 text-emerald-800'
                            : ref.status === 'REJECTED'
                            ? 'bg-rose-100 text-rose-800'
                            : 'bg-amber-100 text-amber-800'
                        }`}>
                          {ref.status_display || ref.status}
                        </span>
                      </div>
                      <span className="font-mono text-muted text-[11px]">
                        {ref.refund_transaction_id || `REQ #${ref.id}`}
                      </span>
                    </div>

                    <p className="mt-1 text-muted">{ref.reason}</p>

                    {ref.rejection_reason && (
                      <p className="mt-1 text-danger font-medium">Rejection Reason: {ref.rejection_reason}</p>
                    )}

                    <div className="mt-2 flex items-center justify-between text-[11px] text-muted border-t border-line/60 pt-1">
                      <span>By: {ref.requested_by}</span>
                      <span>{new Date(ref.requested_at).toLocaleDateString('en-IN')}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Footer Actions */}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-4">
          <button
            type="button"
            onClick={handleVerify}
            disabled={verifying}
            className="flex items-center gap-1.5 rounded border border-line bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:bg-sand transition-colors"
          >
            <ShieldCheck size={14} className="text-emerald-600" />
            {verifying ? 'Verifying with Provider...' : 'Verify Status with Provider'}
          </button>

          <div className="flex items-center gap-2">
            {canRefund && (
              <button
                type="button"
                onClick={() => {
                  onClose();
                  if (onRefundClick) onRefundClick(data);
                }}
                className="btn-primary px-4 py-1.5 text-xs font-semibold"
              >
                Issue Refund (₹{remaining.toFixed(2)} available)
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="rounded border border-line px-4 py-1.5 text-xs font-medium text-ink hover:bg-sand transition-colors"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
