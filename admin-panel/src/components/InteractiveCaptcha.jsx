import { useCallback, useEffect, useState } from 'react';
import { LoaderCircle, RefreshCw, ShieldCheck } from 'lucide-react';
import { adminAuthApi } from '../services/adminAuthApi';

/**
 * Server-verified calculation (math) CAPTCHA for Admin Panel login.
 * Never receives or stores correct answers on the client.
 */
export default function InteractiveCaptcha({
  resetSignal = 0,
  onChange,
  disabled = false,
}) {
  const [challenge, setChallenge] = useState(null);
  const [answer, setAnswer] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [expiresAt, setExpiresAt] = useState(0);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const emitChange = useCallback((nextChallengeId, nextAnswer, expired = false) => {
    const trimmed = String(nextAnswer ?? '').trim();
    const isValidInteger = /^-?\d+$/.test(trimmed);
    onChange?.({
      challengeId: nextChallengeId || '',
      answer: trimmed,
      isComplete: Boolean(nextChallengeId && isValidInteger && !expired),
    });
  }, [onChange]);

  const loadChallenge = useCallback(async (previousId = '') => {
    setLoading(true);
    setLoadError('');
    setAnswer('');
    emitChange('', '', false);
    try {
      const data = await adminAuthApi.getCaptchaChallenge(previousId);
      setChallenge(data);
      const ttlMs = Math.max(30, Number(data?.expires_in_seconds) || 180) * 1000;
      setExpiresAt(Date.now() + ttlMs);
      setNowMs(Date.now());
      emitChange(data.challenge_id, '', false);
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

  useEffect(() => {
    if (isExpired && challenge?.challenge_id) {
      emitChange(challenge.challenge_id, answer, true);
    }
  }, [isExpired, challenge?.challenge_id, answer, emitChange]);

  const handleAnswerChange = (e) => {
    const raw = e.target.value;
    // Allow only optional leading minus and digits
    if (!/^-?\d*$/.test(raw)) return;
    setAnswer(raw);
    emitChange(challenge?.challenge_id || '', raw, isExpired);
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
          title="Refresh calculation challenge"
          aria-label="Refresh calculation challenge"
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
        <div className="flex h-16 items-center justify-center rounded-lg border border-dashed border-line bg-white/70">
          <LoaderCircle size={20} className="animate-spin text-terracotta" />
        </div>
      ) : (
        <div className="space-y-2.5">
          <div
            className="flex h-16 items-center justify-center overflow-hidden rounded-lg border border-line bg-[#FAF6F1] px-2 select-none"
            aria-label="Calculation CAPTCHA image"
          >
            <div
              className="pointer-events-none flex w-full max-w-[260px] items-center justify-center"
              dangerouslySetInnerHTML={{ __html: challenge?.svg || '' }}
            />
          </div>

          <div>
            <label htmlFor="admin-captcha-answer" className="sr-only">
              Calculation answer
            </label>
            <input
              id="admin-captcha-answer"
              name="captcha_answer"
              type="text"
              inputMode="numeric"
              autoComplete="off"
              disabled={disabled || isExpired}
              value={answer}
              onChange={handleAnswerChange}
              placeholder="Enter your answer"
              className="field h-11 w-full text-center font-serif text-base font-semibold tracking-wide"
            />
          </div>
        </div>
      )}

      <div className="flex items-center justify-between text-[11px] text-muted">
        <span>Type the exact number</span>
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
