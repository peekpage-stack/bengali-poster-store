import { useState } from 'react';
import { X, ShieldAlert, AlertTriangle, Clock, Calendar } from 'lucide-react';

const DURATION_PRESETS = [
  { label: '24 Hours', hours: 24 },
  { label: '3 Days', hours: 72 },
  { label: '7 Days', hours: 168 },
  { label: '30 Days', hours: 720 },
  { label: 'Custom Date', hours: 'custom' },
];

export default function CustomerBanModal({ customer, isOpen, onClose, onConfirm, loading }) {
  const [banType, setBanType] = useState('TEMPORARY');
  const [durationHours, setDurationHours] = useState(24);
  const [customExpiresAt, setCustomExpiresAt] = useState('');
  const [reason, setReason] = useState('');
  const [error, setError] = useState('');

  if (!isOpen || !customer) return null;

  const handleSubmit = (e) => {
    e.preventDefault();
    setError('');

    if (!reason.trim()) {
      setError('Please provide a mandatory reason for this ban.');
      return;
    }

    if (banType === 'TEMPORARY' && durationHours === 'custom') {
      if (!customExpiresAt) {
        setError('Please select a valid custom expiry date & time.');
        return;
      }
      const selectedDate = new Date(customExpiresAt);
      if (selectedDate <= new Date()) {
        setError('Custom expiry date must be in the future.');
        return;
      }
    }

    onConfirm({
      userId: customer.id,
      banType,
      durationHours: banType === 'TEMPORARY' && durationHours !== 'custom' ? durationHours : undefined,
      expiresAt: banType === 'TEMPORARY' && durationHours === 'custom' ? new Date(customExpiresAt).toISOString() : undefined,
      reason: reason.trim(),
    });
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-xl border border-line bg-paper p-6 shadow-xl animate-in fade-in zoom-in duration-150">
        <div className="flex items-center justify-between border-b border-line pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-danger/10 text-danger">
              <ShieldAlert size={22} />
            </div>
            <div>
              <h2 className="font-serif text-xl font-semibold text-ink">Ban Customer Account</h2>
              <p className="text-xs text-muted">Suspend access to login and checkout</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded p-1 text-muted hover:bg-sand hover:text-ink transition-colors"
            aria-label="Close"
          >
            <X size={20} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-5">
          {/* Target Customer Summary */}
          <div className="rounded-lg border border-line/60 bg-sand/40 p-3.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-muted">Customer</p>
            <p className="mt-0.5 text-sm font-semibold text-ink">
              {customer.full_name || 'Anonymous Customer'} <span className="font-mono text-xs text-muted">#{customer.id}</span>
            </p>
            <p className="text-xs text-muted">{customer.email} {customer.phone ? `• ${customer.phone}` : ''}</p>
          </div>

          {/* Ban Type Selector */}
          <div>
            <label className="label">Ban Duration Type</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setBanType('TEMPORARY')}
                className={`flex items-center justify-center gap-2 rounded-lg border p-3 text-sm font-medium transition-colors ${
                  banType === 'TEMPORARY'
                    ? 'border-terracotta bg-terracotta/10 text-terracotta font-semibold'
                    : 'border-line bg-white text-muted hover:border-ink/30 hover:text-ink'
                }`}
              >
                <Clock size={16} /> Temporary Ban
              </button>
              <button
                type="button"
                onClick={() => setBanType('PERMANENT')}
                className={`flex items-center justify-center gap-2 rounded-lg border p-3 text-sm font-medium transition-colors ${
                  banType === 'PERMANENT'
                    ? 'border-danger bg-danger/10 text-danger font-semibold'
                    : 'border-line bg-white text-muted hover:border-ink/30 hover:text-ink'
                }`}
              >
                <ShieldAlert size={16} /> Permanent Ban
              </button>
            </div>
          </div>

          {/* Temporary Duration Options */}
          {banType === 'TEMPORARY' && (
            <div className="space-y-3 rounded-lg border border-line/60 bg-white p-3.5">
              <label className="label mb-2">Select Duration</label>
              <div className="flex flex-wrap gap-2">
                {DURATION_PRESETS.map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => setDurationHours(preset.hours)}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                      durationHours === preset.hours
                        ? 'bg-ink text-linen'
                        : 'border border-line bg-sand/30 text-ink hover:bg-sand'
                    }`}
                  >
                    {preset.label}
                  </button>
                ))}
              </div>

              {durationHours === 'custom' && (
                <div className="pt-2">
                  <label className="label flex items-center gap-1.5">
                    <Calendar size={14} /> Custom Expiry Date & Time
                  </label>
                  <input
                    type="datetime-local"
                    value={customExpiresAt}
                    onChange={(e) => setCustomExpiresAt(e.target.value)}
                    className="field"
                    required
                  />
                  <p className="mt-1 text-[11px] text-muted">The ban will automatically lift when this timestamp passes.</p>
                </div>
              )}
            </div>
          )}

          {/* Mandatory Ban Reason */}
          <div>
            <label className="label">
              Reason for Ban <span className="text-danger">*</span>
            </label>
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g., Repeated fraudulent order cancellations, payment abuse, or inappropriate communications..."
              rows={3}
              className="field"
              required
            />
          </div>

          {/* Warning Notice */}
          <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-xs text-amber-900">
            <AlertTriangle size={16} className="mt-0.5 shrink-0 text-amber-600" />
            <div>
              <p className="font-semibold">Backend Access Restriction</p>
              <p className="mt-0.5 text-amber-800">
                Active bans immediately prevent the customer from logging in and placing new orders. A 5-second undo window will be available after confirming.
              </p>
            </div>
          </div>

          {error && (
            <div className="rounded-md border border-danger/20 bg-danger/10 p-2.5 text-xs text-danger font-medium">
              {error}
            </div>
          )}

          <div className="flex items-center justify-end gap-3 border-t border-line pt-4">
            <button
              type="button"
              onClick={onClose}
              disabled={loading}
              className="btn btn-outline btn-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className={`btn btn-sm ${banType === 'PERMANENT' ? 'bg-danger text-white hover:bg-red-700' : 'btn-primary'}`}
            >
              {loading ? 'Processing Ban...' : `Confirm ${banType === 'PERMANENT' ? 'Permanent' : 'Temporary'} Ban`}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
