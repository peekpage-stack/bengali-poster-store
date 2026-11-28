import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { getSafeInternalRedirect } from '../utils/safeRedirect';

export default function CustomerRoute({ children }) {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-[50vh] flex items-center justify-center bg-surface">
        <div className="text-center space-y-3">
          <div className="w-9 h-9 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="font-headline text-base text-on-surface">Restoring your account...</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    const requestedPath = getSafeInternalRedirect(
      `${location.pathname}${location.search}`,
      '/my-orders',
    );
    return <Navigate to={`/login?redirect=${encodeURIComponent(requestedPath)}`} replace />;
  }

  return children;
}
