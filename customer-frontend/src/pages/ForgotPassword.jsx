import { useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, MailCheck } from 'lucide-react';
import RecaptchaWidget, { requireRecaptchaToken } from '../components/RecaptchaWidget';
import { authApi } from '../services/api';
import { isValidEmail } from '../utils/customerValidation';

const validateEmail = (value) => {
  const email = value.trim();
  if (!email) return 'Please enter your email address.';
  if (!isValidEmail(email)) return 'Please enter a valid email address.';
  return '';
};

export default function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [captchaToken, setCaptchaToken] = useState('');
  const [captchaReset, setCaptchaReset] = useState(0);
  const [touched, setTouched] = useState({});
  const [attempted, setAttempted] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState('');

  const validationErrors = {
    email: validateEmail(email),
    captcha: requireRecaptchaToken(captchaToken),
  };
  const visibleError = (field) => (
    (attempted || touched[field]) ? validationErrors[field] : ''
  );

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSubmitting) return;
    setAttempted(true);
    setError('');

    const normalizedEmail = email.trim();
    const errors = {
      email: validateEmail(normalizedEmail),
      captcha: requireRecaptchaToken(captchaToken),
    };
    if (Object.values(errors).some(Boolean)) return;

    setEmail(normalizedEmail);
    setIsSubmitting(true);
    try {
      await authApi.requestPasswordReset({ email: normalizedEmail, captcha: captchaToken });
      setSent(true);
    } catch (requestError) {
      setCaptchaReset((value) => value + 1);
      setCaptchaToken('');
      if (requestError.response?.status === 429) {
        setError('Too many requests. Please wait a while before trying again.');
      } else if (requestError.response?.status === 400) {
        setError('Please enter a valid email address.');
      } else {
        setError('We could not process your request right now. Please try again later.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (sent) {
    return (
      <div className="min-h-[calc(100vh-140px)] py-8 sm:py-16 bg-surface flex items-center justify-center w-full max-w-full overflow-x-hidden">
        <div className="max-w-md w-full mx-auto px-4">
          <div className="p-6 sm:p-10 rounded-3xl bg-surface-container-lowest border border-surface-container shadow-atelier space-y-5 text-center">
            <MailCheck size={44} className="mx-auto text-primary" aria-hidden="true" />
            <h1 className="font-headline text-2xl sm:text-3xl font-normal text-on-surface">Check your inbox</h1>
            <p className="text-sm text-on-surface-variant" role="status">
              If an account exists with that email address, a password reset link will be sent. Use it within its validity period.
            </p>
            <Link to="/login" className="w-full py-3.5 rounded-xl bg-primary hover:bg-primary-hover text-on-primary font-label text-sm font-semibold tracking-wider inline-flex items-center justify-center">
              Back to sign in
            </Link>
            <button type="button" onClick={() => setSent(false)} className="text-xs text-on-surface-variant underline">
              Use a different email address
            </button>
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
            <h1 className="font-headline text-2xl sm:text-3xl font-normal text-on-surface">Forgot your password?</h1>
            <p className="text-xs font-body text-on-surface-variant">
              Enter the email address registered to your PeekPage account and we will send a reset link.
            </p>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-error/10 border border-error/20 flex items-start gap-2 text-xs text-error" role="alert">
              <AlertCircle size={16} className="shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <label htmlFor="forgot-email" className="block text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                Email address
              </label>
              <input
                id="forgot-email"
                name="email"
                type="email"
                autoComplete="email"
                maxLength={254}
                required
                value={email}
                onChange={(event) => {
                  setEmail(event.target.value);
                  setError('');
                }}
                onBlur={() => {
                  setTouched((previous) => ({ ...previous, email: true }));
                  setEmail((value) => value.trim());
                }}
                aria-invalid={Boolean(visibleError('email'))}
                aria-describedby={visibleError('email') ? 'forgot-email-error' : undefined}
                className={`w-full bg-surface-container-low text-on-surface text-xs font-body px-3.5 py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('email') ? 'border-error' : 'border-surface-container'}`}
              />
              {visibleError('email') && (
                <p id="forgot-email-error" className="mt-1 text-[11px] text-error" role="alert">{visibleError('email')}</p>
              )}
            </div>
            <div>
              <RecaptchaWidget onChange={setCaptchaToken} resetSignal={captchaReset} />
              {visibleError('captcha') && (
                <p className="mt-1 text-[11px] text-error" role="alert">{visibleError('captcha')}</p>
              )}
            </div>
            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full py-3.5 rounded-xl bg-primary hover:bg-primary-hover text-on-primary font-label text-xs sm:text-sm font-semibold tracking-wider transition-all disabled:opacity-50"
            >
              {isSubmitting ? 'Sending reset link…' : 'Send reset link'}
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
