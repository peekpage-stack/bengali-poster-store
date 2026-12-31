import { useCallback, useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { useAdminAuth } from '../context/AdminAuthContext';
import InteractiveCaptcha from '../components/InteractiveCaptcha.jsx';

export default function AdminLogin() {
  const { admin, login, logoutReason } = useAdminAuth();
  const hasRecoverableDrafts = (() => {
    try {
      for (let i = 0; i < sessionStorage.length; i += 1) {
        if (sessionStorage.key(i)?.startsWith('peekpage_draft_')) return true;
      }
      return false;
    } catch {
      return false;
    }
  })();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [captcha, setCaptcha] = useState({ challengeId: '', answer: '', isComplete: false });
  const [captchaReset, setCaptchaReset] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const handleCaptchaChange = useCallback((state) => {
    setCaptcha(state);
  }, []);

  if (admin) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    if (!captcha.isComplete) {
      setError('Please complete the security CAPTCHA verification before signing in.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      await login({
        username,
        password,
        captchaId: captcha.challengeId,
        captchaAnswer: captcha.answer,
      });
      navigate('/', { replace: true });
    } catch (err) {
      setError(
        err.response?.data?.error ||
        err.response?.data?.detail ||
        err.message ||
        'Authentication failed. Please verify your credentials.'
      );
      // Always refresh challenge on failure to prevent replay
      setCaptchaReset((value) => value + 1);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="grid min-h-screen place-items-center bg-paper p-5">
      <form onSubmit={submit} className="card w-full max-w-md p-8 shadow-soft">
        <p className="font-bangla text-sm text-terracotta">অ্যাডমিন কন্ট্রোল</p>
        <h1 className="mt-1 text-4xl">PeekPage Studio</h1>
        <p className="mt-1 text-sm text-muted">Administrator sign-in</p>

        {logoutReason === 'expired' && !error && (
          <div className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs font-semibold text-amber-900" role="status">
            Your admin session expired due to inactivity. Please sign in again.
            {hasRecoverableDrafts && (
              <span className="mt-1 block font-normal">
                Recoverable local form drafts are preserved in this browser tab.
              </span>
            )}
          </div>
        )}

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-xs font-semibold text-red-700" role="alert">
            {error}
          </div>
        )}

        <div className="mt-5 space-y-4">
          <div>
            <label className="label" htmlFor="username">Administrator Username</label>
            <input
              id="username"
              name="username"
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="field h-12"
              autoComplete="username"
            />
          </div>
          <div>
            <label className="label" htmlFor="password">Password</label>
            <input
              id="password"
              name="password"
              type="password"
              required
              minLength={1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="field h-12"
              autoComplete="current-password"
            />
          </div>

          <InteractiveCaptcha
            resetSignal={captchaReset}
            onChange={handleCaptchaChange}
            disabled={busy}
          />

          <button className="btn btn-primary w-full" disabled={busy || !captcha.isComplete}>
            {busy ? 'Signing in…' : 'Sign in to Admin Panel'}
          </button>
        </div>
      </form>
    </main>
  );
}
