import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AlertCircle, CheckCircle2, Eye, EyeOff, LockKeyhole } from 'lucide-react';
import RecaptchaWidget, { requireRecaptchaToken } from '../components/RecaptchaWidget';
import { authApi } from '../services/api';
import { clearCustomerSession } from '../utils/customerStorage';

const PASSWORD_MIN_LENGTH = 6;

const validatePasswords = (password, confirmPassword) => {
  const errors = {};
  if (!password) {
    errors.password = 'Please enter a new password.';
  } else if (password.length < PASSWORD_MIN_LENGTH) {
    errors.password = `Password must be at least ${PASSWORD_MIN_LENGTH} characters.`;
  }

  if (!confirmPassword) {
    errors.confirmPassword = 'Please confirm your new password.';
  } else if (password !== confirmPassword) {
    errors.confirmPassword = 'Passwords do not match.';
  }
  return errors;
};

const getErrorMessage = (messages) => (
  (Array.isArray(messages) ? messages : [messages])
    .filter((message) => typeof message === 'string')
    .join(' ')
);

export default function ResetPassword() {
  const { uid, token } = useParams();
  const navigate = useNavigate();
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [captchaToken, setCaptchaToken] = useState('');
  const [captchaReset, setCaptchaReset] = useState(0);
  const [visible, setVisible] = useState({ password: false, confirmPassword: false });
  const [touched, setTouched] = useState({});
  const [attempted, setAttempted] = useState(false);
  const [serverErrors, setServerErrors] = useState({});
  const [error, setError] = useState('');
  const [invalidLink, setInvalidLink] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [success, setSuccess] = useState(false);

  useEffect(() => {
    if (!success) return undefined;
    const redirectTimer = window.setTimeout(() => {
      navigate('/login?passwordReset=success', { replace: true });
    }, 1500);
    return () => window.clearTimeout(redirectTimer);
  }, [navigate, success]);

  const validationErrors = {
    ...validatePasswords(password, confirmPassword),
    captcha: requireRecaptchaToken(captchaToken),
  };
  const fieldError = (field) => (
    (attempted || touched[field]) ? (validationErrors[field] || serverErrors[field] || '') : ''
  );
  const handleChange = (field, value) => {
    if (field === 'password') setPassword(value);
    else setConfirmPassword(value);
    setServerErrors((previous) => ({ ...previous, [field]: '' }));
    setError('');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSubmitting || success) return;
    setAttempted(true);
    setError('');
    setServerErrors({});

    const validation = {
      ...validatePasswords(password, confirmPassword),
      captcha: requireRecaptchaToken(captchaToken),
    };
    if (Object.keys(validation).length) return;

    setIsSubmitting(true);
    try {
      await authApi.confirmPasswordReset({
        uid,
        token,
        new_password: password,
        confirm_password: confirmPassword,
        captcha: captchaToken,
      });
      setPassword('');
      setConfirmPassword('');
      clearCustomerSession();
      window.dispatchEvent(new Event('customer:unauthorized'));
      setSuccess(true);
    } catch (requestError) {
      setCaptchaReset((value) => value + 1);
      setCaptchaToken('');
      const status = requestError.response?.status;
      const data = requestError.response?.data;
      if (status === 400 && data?.detail) {
        setInvalidLink(true);
      } else if (status === 429) {
        setError('Too many attempts. Please wait a while before trying again.');
      } else if (!requestError.response) {
        setError('Unable to reach the server. Check your connection and try again.');
      } else {
        const mappedErrors = {};
        ['new_password', 'confirm_password'].forEach((field) => {
          if (data?.[field]) {
            mappedErrors[field === 'new_password' ? 'password' : 'confirmPassword'] = getErrorMessage(data[field]);
          }
        });
        setServerErrors(mappedErrors);
        setError(Object.keys(mappedErrors).length
          ? 'Please review the highlighted fields.'
          : 'We could not update your password. Please try again.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (success) {
    return (
      <div className="min-h-[calc(100vh-140px)] py-8 sm:py-16 bg-surface flex items-center justify-center w-full max-w-full overflow-x-hidden">
        <div className="max-w-md w-full mx-auto px-4">
          <div className="p-6 sm:p-10 rounded-3xl bg-surface-container-lowest border border-surface-container shadow-atelier space-y-5 text-center">
            <CheckCircle2 size={44} className="mx-auto text-primary" aria-hidden="true" />
            <h1 className="font-headline text-2xl sm:text-3xl font-normal text-on-surface">Password changed</h1>
            <p className="text-sm text-on-surface-variant" role="status">
              Your password has been changed successfully. Please sign in with your new password.
            </p>
            <Link to="/login?passwordReset=success" replace className="w-full py-3.5 rounded-xl bg-primary hover:bg-primary-hover text-on-primary font-label text-sm font-semibold tracking-wider inline-flex items-center justify-center">
              Continue to sign in
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (invalidLink || !uid || !token) {
    return (
      <div className="min-h-[calc(100vh-140px)] py-8 sm:py-16 bg-surface flex items-center justify-center w-full max-w-full overflow-x-hidden">
        <div className="max-w-md w-full mx-auto px-4">
          <div className="p-6 sm:p-10 rounded-3xl bg-surface-container-lowest border border-surface-container shadow-atelier space-y-5 text-center">
            <AlertCircle size={40} className="mx-auto text-error" aria-hidden="true" />
            <h1 className="font-headline text-2xl sm:text-3xl font-normal text-on-surface">Reset link unavailable</h1>
            <p className="text-sm text-on-surface-variant" role="alert">
              This password reset link is invalid or has expired. Request a new link to continue.
            </p>
            <Link to="/forgot-password" className="w-full py-3.5 rounded-xl bg-primary hover:bg-primary-hover text-on-primary font-label text-sm font-semibold tracking-wider inline-flex items-center justify-center">
              Request a new reset link
            </Link>
            <Link to="/login" className="block text-xs text-primary font-bold hover:underline">Back to sign in</Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-[calc(100vh-140px)] py-8 sm:py-16 bg-surface flex items-center justify-center w-full max-w-full overflow-x-hidden">
      <div className="max-w-md w-full mx-auto px-4">
        <div className="p-6 sm:p-10 rounded-3xl bg-surface-container-lowest border border-surface-container shadow-atelier space-y-5 sm:space-y-6">
          <div className="text-center space-y-2">
            <LockKeyhole size={32} className="mx-auto text-primary" aria-hidden="true" />
            <h1 className="font-headline text-2xl sm:text-3xl font-normal text-on-surface">Set a new password</h1>
            <p className="text-xs font-body text-on-surface-variant">Choose a new password for your PeekPage account.</p>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-error/10 border border-error/20 flex items-start gap-2 text-xs text-error" role="alert">
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {[
              ['password', 'New password', password],
              ['confirmPassword', 'Confirm new password', confirmPassword],
            ].map(([field, label, value]) => {
              const isConfirm = field === 'confirmPassword';
              const id = isConfirm ? 'reset-confirm-password' : 'reset-password';
              const message = fieldError(field);
              return (
                <div key={field}>
                  <label htmlFor={id} className="block text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                    {label}
                  </label>
                  <div className="relative">
                    <input
                      id={id}
                      name={field}
                      type={visible[field] ? 'text' : 'password'}
                      autoComplete="new-password"
                      minLength={PASSWORD_MIN_LENGTH}
                      required
                      value={value}
                      onChange={(event) => handleChange(field, event.target.value)}
                      onBlur={() => setTouched((previous) => ({ ...previous, [field]: true }))}
                      aria-invalid={Boolean(message)}
                      aria-describedby={message ? `${id}-error` : undefined}
                      className={`w-full bg-surface-container-low text-on-surface text-xs font-body px-3.5 py-3 pr-11 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${message ? 'border-error' : 'border-surface-container'}`}
                    />
                    <button
                      type="button"
                      onClick={() => setVisible((previous) => ({ ...previous, [field]: !previous[field] }))}
                      aria-label={`${visible[field] ? 'Hide' : 'Show'} ${label.toLowerCase()}`}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-on-surface-variant"
                    >
                      {visible[field] ? <EyeOff size={17} /> : <Eye size={17} />}
                    </button>
                  </div>
                  {message && (
                    <p id={`${id}-error`} className="mt-1 text-[11px] text-error" role="alert">{message}</p>
                  )}
                </div>
              );
            })}
            <div>
              <RecaptchaWidget onChange={setCaptchaToken} resetSignal={captchaReset} />
              {fieldError('captcha') && (
                <p className="mt-1 text-[11px] text-error" role="alert">{fieldError('captcha')}</p>
              )}
            </div>
            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full py-3.5 rounded-xl bg-primary hover:bg-primary-hover text-on-primary font-label text-xs sm:text-sm font-semibold tracking-wider transition-all disabled:opacity-50"
            >
              {isSubmitting ? 'Updating password…' : 'Change password'}
            </button>
          </form>

          <p className="text-center text-xs font-label text-on-surface-variant">
            <Link to="/login" className="text-primary font-bold hover:underline">Back to sign in</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
