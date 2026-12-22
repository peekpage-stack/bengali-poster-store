import { useCallback, useEffect, useState } from 'react';
import { Check, LoaderCircle, RefreshCw, ShieldCheck } from 'lucide-react';
import { adminAuthApi } from '../services/adminAuthApi';

/**
 * Interactive server-verified symbol-selection CAPTCHA for Admin Panel login.
 * Never receives or stores correct answers on the client.
 */
export default function InteractiveCaptcha({
  resetSignal = 0,
  onChange,
  disabled = false,
}) {
  const [challenge, setChallenge] = useState(null);
  const [selectedIds, setSelectedIds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [expiresAt, setExpiresAt] = useState(0);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const emitChange = useCallback((nextChallengeId, nextSelected, targetCount) => {
    onChange?.({
      challengeId: nextChallengeId || '',
      selectedIds: nextSelected,
      isComplete: Boolean(nextChallengeId && nextSelected.length === targetCount && targetCount > 0),
    });
  }, [onChange]);

  const loadChallenge = useCallback(async (previousId = '') => {
    setLoading(true);
    setLoadError('');
    setSelectedIds([]);
    emitChange('', [], 0);
    try {
      const data = await adminAuthApi.getCaptchaChallenge(previousId);
      setChallenge(data);
      const ttlMs = Math.max(30, Number(data?.expires_in_seconds) || 180) * 1000;
      setExpiresAt(Date.now() + ttlMs);
      setNowMs(Date.now());
      emitChange(data.challenge_id, [], Number(data.target_count) || 2);
    } catch (err) {
      setChallenge(null);
      setLoadError(
        err?.response?.data?.detail ||
        err?.response?.data?.error ||
        'Could not load security CAPTCHA. Please retry.'
      );
    } finally {
      setLoading(false);
    }
  }, [emitChange]);

  useEffect(() => {
    loadChallenge('');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (resetSignal > 0) {
      loadChallenge(challenge?.challenge_id || '');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resetSignal]);

  useEffect(() => {
    if (!expiresAt) return undefined;
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt]);

  const remainingSeconds = expiresAt ? Math.max(0, Math.ceil((expiresAt - nowMs) / 1000)) : 0;
  const isExpired = Boolean(challenge && remainingSeconds === 0);
  const targetCount = Number(challenge?.target_count) || 2;

  const toggleTile = (tileId) => {
    if (disabled || loading || isExpired || !challenge) return;
    setSelectedIds((prev) => {
      const exists = prev.includes(tileId);
      let next;
      if (exists) {
        next = prev.filter((id) => id !== tileId);
      } else if (prev.length < targetCount) {
        next = [...prev, tileId];
      } else {
        next = [...prev.slice(1), tileId];
      }
      emitChange(challenge.challenge_id, next, targetCount);
      return next;
    });
  };

  return (
    <div className="rounded-xl border border-line bg-paper/70 p-3.5 space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted">
            <ShieldCheck size={14} className="text-terracotta shrink-0" />
            <span>Security Verification</span>
          </div>
          <p className="mt-1 text-xs font-semibold text-ink">
            {loading
              ? 'Loading challenge…'
              : challenge?.prompt || 'Verification challenge unavailable'}
          </p>
        </div>
        <button
          type="button"
          onClick={() => loadChallenge(challenge?.challenge_id || '')}
          disabled={loading || disabled}
          title="Refresh CAPTCHA challenge"
          aria-label="Refresh CAPTCHA challenge"
          className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line bg-white text-muted transition-colors hover:bg-sand hover:text-ink disabled:opacity-50"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
        </button>
      </div>

      {loadError ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-[11px] text-danger" role="alert">
          {loadError}
        </div>
      ) : loading ? (
        <div className="flex h-28 items-center justify-center rounded-lg border border-dashed border-line bg-white/70">
          <LoaderCircle size={20} className="animate-spin text-terracotta" />
        </div>
      ) : (
        <div
          className="grid grid-cols-3 gap-2"
          role="group"
          aria-label={challenge?.prompt || 'CAPTCHA symbol options'}
        >
          {(challenge?.options || []).map((option, idx) => {
            const selected = selectedIds.includes(option.id);
            return (
              <button
                key={option.id}
                type="button"
                onClick={() => toggleTile(option.id)}
                disabled={disabled || isExpired}
                aria-pressed={selected}
                aria-label={`Symbol option ${idx + 1}${selected ? ', selected' : ''}`}
                className={`relative flex h-16 items-center justify-center rounded-lg border bg-white transition-all focus:outline-none focus:ring-2 focus:ring-terracotta/50 disabled:opacity-50 ${
                  selected
                    ? 'border-terracotta bg-terracotta/10 ring-2 ring-terracotta/40'
                    : 'border-line hover:border-terracotta/60 hover:bg-sand/40'
                }`}
              >
                <span
                  className="pointer-events-none select-none flex items-center justify-center"
                  dangerouslySetInnerHTML={{ __html: option.svg }}
                />
                {selected && (
                  <span className="absolute right-1 top-1 flex h-4 w-4 items-center justify-center rounded-full bg-terracotta text-white">
                    <Check size={10} strokeWidth={3} />
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}

      <div className="flex items-center justify-between text-[11px] text-muted">
        <span>
          Selected: <strong className="text-ink">{selectedIds.length}/{targetCount}</strong>
        </span>
        <span className={isExpired ? 'font-semibold text-danger' : ''}>
          {isExpired
            ? 'Expired — click refresh'
            : challenge
              ? `Expires in ${Math.floor(remainingSeconds / 60)}:${String(remainingSeconds % 60).padStart(2, '0')}`
              : ''}
        </span>
      </div>
    </div>
  );
}
