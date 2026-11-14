import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { useAdminAuth } from '../context/AdminAuthContext';

export default function AdminLogin() {
  const { admin, login } = useAdminAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('SecurePass123!');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (admin) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await login({ username, password });
      navigate('/', { replace: true });
    } catch (err) {
      setError(
        err.response?.data?.error ||
        err.response?.data?.detail ||
        'Authentication failed. Please verify credentials.'
      );
    } finally {
      setBusy(false);
    }
  };

  const handleQuickDemo = async () => {
    setBusy(true);
    setError('');
    try {
      await login({ username: 'admin', password: 'SecurePass123!' });
      navigate('/', { replace: true });
    } catch (err) {
      setError(
        err.response?.data?.error ||
        err.response?.data?.detail ||
        'Demo login failed. Ensure Django server is running.'
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="grid min-h-screen place-items-center bg-paper p-5">
      <form onSubmit={submit} className="card w-full max-w-md p-8 shadow-soft">
        <p className="font-bangla text-sm text-terracotta">অ্যাডমিন কন্ট্রোল</p>
        <h1 className="mt-1 text-4xl">PeekPage Studio</h1>
        <p className="mt-1 text-sm text-muted">MongoDB Atlas Authenticated Management Portal</p>

        {/* Credentials Callout */}
        <div className="mt-5 rounded-xl border border-line bg-sand/70 p-3.5 text-xs text-muted">
          <p className="font-semibold text-ink">MongoDB Atlas Administrator Credentials</p>
          <div className="mt-1.5 space-y-0.5 font-mono text-[11px]">
            <p>Username: <span className="text-terracotta font-semibold">admin</span></p>
            <p>Password: <span className="text-terracotta font-semibold">SecurePass123!</span></p>
          </div>
        </div>

        {error && (
          <div className="mt-4 rounded-lg bg-red-50 p-3 text-xs font-semibold text-red-700 border border-red-200">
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
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="field h-12"
              autoComplete="current-password"
            />
          </div>
          <button className="btn btn-primary w-full" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in to Admin Panel'}
          </button>

          <button
            type="button"
            onClick={handleQuickDemo}
            disabled={busy}
            className="btn btn-outline w-full text-xs font-semibold"
          >
            ⚡ 1-Click Authenticate (admin)
          </button>
        </div>
      </form>
    </main>
  );
}
