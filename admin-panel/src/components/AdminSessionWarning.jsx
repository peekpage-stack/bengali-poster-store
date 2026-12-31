import { AlertTriangle, Clock, RefreshCw } from 'lucide-react';
import { formatSessionDuration, useAdminAuth } from '../context/AdminAuthContext';

const WARNING_CONFIG = {
  '15m': {
    container: 'border-amber-300 bg-amber-50 text-amber-950',
    badge: 'bg-amber-200/80 text-amber-950',
    message: 'Your admin session will expire in 15 minutes due to inactivity. Please save your work.',
  },
  '5m': {
    container: 'border-orange-300 bg-orange-50 text-orange-950',
    badge: 'bg-orange-200 text-orange-950',
    message: 'Your admin session will expire in 5 minutes. Save your changes to avoid losing your work.',
  },
  '1m': {
    container: 'border-red-300 bg-red-50 text-red-950',
    badge: 'bg-red-200 text-red-950',
    message: 'Your admin session is about to expire. Please save your work.',
  },
};

export default function AdminSessionWarning() {
  const {
    warningLevel,
    remainingSeconds,
    continueWorking,
    sessionBusy,
    sessionError,
    hasUnsavedChanges,
  } = useAdminAuth();

  if (!warningLevel) return null;
  const cfg = WARNING_CONFIG[warningLevel] || WARNING_CONFIG['15m'];

  return (
    <div
      role="alert"
      aria-live="polite"
      className={`border-b px-5 py-2.5 text-xs md:px-8 print:hidden ${cfg.container}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2 min-w-0">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          <div className="space-y-0.5 min-w-0">
            <p className="font-semibold leading-snug">{cfg.message}</p>
            <div className="flex flex-wrap items-center gap-2 text-[11px] opacity-90">
              <span className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono font-semibold tabular-nums ${cfg.badge}`}>
                <Clock size={11} />
                {formatSessionDuration(remainingSeconds)}
              </span>
              {hasUnsavedChanges && (
                <span className="font-semibold underline">
                  Unsaved changes detected — please save before logging out.
                </span>
              )}
              {sessionError && (
                <span className="font-semibold text-red-700">{sessionError}</span>
              )}
            </div>
          </div>
        </div>

        <button
          type="button"
          onClick={() => continueWorking({ force: true })}
          disabled={sessionBusy}
          className="btn btn-primary btn-sm shrink-0"
        >
          {sessionBusy ? <RefreshCw size={13} className="animate-spin" /> : null}
          <span>{sessionBusy ? 'Extending…' : 'Continue Working'}</span>
        </button>
      </div>
    </div>
  );
}
