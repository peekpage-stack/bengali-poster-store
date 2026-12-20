import { useState } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import {
  Lock,
  Mail,
  ArrowRight,
  AlertCircle,
  ShoppingBag,
  Info,
  CheckCircle2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import RecaptchaWidget, { requireRecaptchaToken } from '../components/RecaptchaWidget';
import { isValidEmail, isValidPhone } from '../utils/customerValidation';
import { getSafeInternalRedirect } from '../utils/safeRedirect';

const getIdentifierError = (value) => {
  const identifier = value.trim();
  if (!identifier) return 'Please enter your email address or phone number.';
  if (identifier.includes('@') ? !isValidEmail(identifier) : !isValidPhone(identifier)) {
    return 'Please enter a valid email address or phone number.';
  }
  return '';
};

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();

  const searchParams = new URLSearchParams(location.search);
  const redirectTarget = getSafeInternalRedirect(searchParams.get('redirect') || location.state?.from || '/account');
  const isFromCheckout = redirectTarget === '/checkout' || searchParams.get('redirect') === '/checkout';
  const passwordResetComplete = searchParams.get('passwordReset') === 'success';

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [captchaToken, setCaptchaToken] = useState('');
  const [captchaReset, setCaptchaReset] = useState(0);
  const [fieldErrors, setFieldErrors] = useState({});
  const [touched, setTouched] = useState({});
  const [attempted, setAttempted] = useState(false);
  const [error, setError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const validationErrors = {
    identifier: getIdentifierError(identifier),
    password: password.length ? '' : 'Please enter your password.',
    captcha: requireRecaptchaToken(captchaToken),
  };
  const visibleError = (field) => (
    (attempted || touched[field]) ? (validationErrors[field] || fieldErrors[field] || '') : ''
  );

  const handleIdentifierChange = (event) => {
    const value = event.target.value;
    setIdentifier(value);
    setFieldErrors((previous) => ({ ...previous, identifier: '' }));
    setError('');
  };

  const handlePasswordChange = (event) => {
    setPassword(event.target.value);
    setFieldErrors((previous) => ({ ...previous, password: '' }));
    setError('');
  };

  const handleBlur = (field) => {
    setTouched((previous) => ({ ...previous, [field]: true }));
    if (field === 'identifier') setIdentifier((previous) => previous.trim());
  };

  const handlePasswordLogin = async (event) => {
    event.preventDefault();
    if (isSubmitting) return;
    setAttempted(true);
    setError('');
    const cleanedIdentifier = identifier.trim();
    const errors = {
      identifier: getIdentifierError(cleanedIdentifier),
      password: password.length ? '' : 'Please enter your password.',
      captcha: requireRecaptchaToken(captchaToken),
    };
    if (Object.values(errors).some(Boolean)) return;

    setIdentifier(cleanedIdentifier);
    setIsSubmitting(true);
    const result = await login({ email: cleanedIdentifier, password, captcha: captchaToken });
    setIsSubmitting(false);
    if (result.success) {
      navigate(redirectTarget, { replace: true });
    } else {
      setCaptchaReset((value) => value + 1);
      setCaptchaToken('');
      setFieldErrors(result.fieldErrors || {});
      setError(result.error || 'Invalid login credentials. Please try again.');
    }
  };

  return (
    <div className="min-h-[calc(100vh-140px)] py-8 sm:py-16 bg-surface flex items-center justify-center w-full max-w-full overflow-x-hidden">
      <div className="max-w-md w-full mx-auto px-4">
        <div className="p-6 sm:p-10 rounded-3xl bg-surface-container-lowest border border-surface-container shadow-atelier space-y-5 sm:space-y-6">
          <div className="text-center space-y-2">
            <Link to="/" className="inline-block">
              <img src="/logo.png" alt="Peel page" className="h-10 mx-auto w-auto object-contain" />
            </Link>
            <span className="font-bengali text-xs sm:text-sm text-primary block">
              বাংলার শিল্প সংগ্রাহক প্রবেশদ্বার
            </span>
            <h1 className="font-headline text-2xl sm:text-3xl font-normal text-on-surface">
              Patron Authentication
            </h1>
            <p className="text-xs font-body text-on-surface-variant max-w-xs mx-auto">
              Access your personal curatorial dossier, past archival acquisitions, and priority art drop allocations.
            </p>
          </div>

          {isFromCheckout && (
            <div className="p-3.5 sm:p-4 rounded-2xl bg-primary/10 border border-primary/20 text-on-surface text-xs font-label flex items-start gap-3 animate-in fade-in duration-300">
              <ShoppingBag className="w-4 h-4 text-primary flex-shrink-0 mt-0.5" />
              <div>
                <p className="font-bold text-primary">Session Sign-in Required</p>
                <p className="text-on-surface-variant text-[11px] mt-0.5 leading-relaxed">
                  Please log in to authenticate your patron session and proceed to checkout.
                </p>
              </div>
            </div>
          )}

          {passwordResetComplete && (
            <div className="p-3 rounded-xl bg-primary/10 border border-primary/20 flex items-start gap-2 text-xs font-label text-on-surface" role="status">
              <CheckCircle2 className="w-4 h-4 text-primary flex-shrink-0 mt-0.5" />
              <span>Your password has been changed successfully. Please sign in with your new password.</span>
            </div>
          )}

          <div className="p-3 rounded-xl bg-surface-container-low border border-surface-container text-[11px] font-label text-on-surface-variant flex items-start gap-2">
            <Info className="w-3.5 h-3.5 flex-shrink-0 mt-0.5 text-on-surface-variant" />
            <span>OTP login is not currently available. Please use your password to sign in.</span>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-error/10 border border-error/20 flex items-start gap-2 text-xs font-label text-error" role="alert">
              <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
              <span className="whitespace-pre-line">{error}</span>
            </div>
          )}

          <form onSubmit={handlePasswordLogin} className="space-y-4" noValidate>
            <div>
              <label htmlFor="login-identifier" className="block text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                Email or Phone Number
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                <input
                  id="login-identifier"
                  name="identifier"
                  type="text"
                  required
                  autoComplete="username"
                  value={identifier}
                  onChange={handleIdentifierChange}
                  onBlur={() => handleBlur('identifier')}
                  placeholder="patron@example.com or +91 98301 23456"
                  aria-invalid={Boolean(visibleError('identifier'))}
                  aria-describedby={visibleError('identifier') ? 'login-identifier-error' : undefined}
                  className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('identifier') ? 'border-error' : 'border-surface-container'}`}
                />
              </div>
              {visibleError('identifier') && (
                <p id="login-identifier-error" className="mt-1 text-[11px] text-error" role="alert">
                  {visibleError('identifier')}
                </p>
              )}
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label htmlFor="login-password" className="text-[11px] uppercase font-label font-bold text-on-surface">
                  Vault Password
                </label>
                <Link to="/forgot-password" className="text-[11px] font-label text-primary hover:underline">
                  Forgot?
                </Link>
              </div>
              <div className="relative">
                <Lock className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                <input
                  id="login-password"
                  name="password"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={handlePasswordChange}
                  onBlur={() => handleBlur('password')}
                  placeholder="••••••••••••"
                  aria-invalid={Boolean(visibleError('password'))}
                  aria-describedby={visibleError('password') ? 'login-password-error' : undefined}
                  className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('password') ? 'border-error' : 'border-surface-container'}`}
                />
              </div>
              {visibleError('password') && (
                <p id="login-password-error" className="mt-1 text-[11px] text-error" role="alert">
                  {visibleError('password')}
                </p>
              )}
            </div>

            <div>
              <RecaptchaWidget onChange={setCaptchaToken} resetSignal={captchaReset} />
              {visibleError('captcha') && (
                <p className="mt-1 text-[11px] text-error" role="alert">
                  {visibleError('captcha')}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full py-3.5 rounded-xl bg-primary hover:bg-primary-hover text-on-primary font-label text-xs sm:text-sm font-semibold tracking-wider flex items-center justify-center gap-2 shadow-subtle transition-all active:scale-[0.98] disabled:opacity-50"
            >
              <span>{isSubmitting ? 'Verifying Patron...' : 'Enter Curatorial Dossier'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div className="text-center pt-1 text-xs font-label text-on-surface-variant">
            <span>New collector to PeekPage? </span>
            <Link to={`/register${location.search}`} className="text-primary font-bold hover:underline">
              Register Patron Dossier
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
