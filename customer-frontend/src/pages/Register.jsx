import { useState } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import {
  User,
  Mail,
  Lock,
  Phone,
  ArrowRight,
  Check,
  Award,
  AlertCircle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import RecaptchaWidget, { requireRecaptchaToken } from '../components/RecaptchaWidget';
import { isValidEmail, isValidPhone } from '../utils/customerValidation';
import { getSafeInternalRedirect } from '../utils/safeRedirect';

const validateRegistration = (values, confirmPassword, captchaToken) => {
  const errors = {};
  const fullName = values.fullName.trim();
  const email = values.email.trim();
  const phone = values.phone.trim();

  if (!fullName) {
    errors.fullName = 'Please enter your full name.';
  } else if ([...fullName].length > 150) {
    errors.fullName = 'Your name must be 150 characters or fewer.';
  }

  if (email && !isValidEmail(email)) {
    errors.email = 'Please enter a valid email address (maximum 254 characters).';
  }
  if (phone && (phone.length > 20 || !isValidPhone(phone))) {
    errors.phone = 'Please enter a valid phone number.';
  }
  if (!email && !phone) {
    errors.email = 'Enter an email address or phone number.';
    errors.phone = 'Enter an email address or phone number.';
  }

  if (values.password.length < 6) {
    errors.password = 'Password must be at least 6 characters.';
  }
  if (!confirmPassword) {
    errors.confirmPassword = 'Please confirm your password.';
  } else if (values.password !== confirmPassword) {
    errors.confirmPassword = 'Passwords do not match.';
  }

  const captchaError = requireRecaptchaToken(captchaToken);
  if (captchaError) errors.captcha = captchaError;

  return errors;
};

export default function Register() {
  const navigate = useNavigate();
  const location = useLocation();
  const { register } = useAuth();

  const searchParams = new URLSearchParams(location.search);
  const redirectTarget = getSafeInternalRedirect(searchParams.get('redirect') || location.state?.from || '/account');

  const [formData, setFormData] = useState({
    fullName: '',
    email: '',
    phone: '',
    password: '',
  });
  const [confirmPassword, setConfirmPassword] = useState('');
  const [captchaToken, setCaptchaToken] = useState('');
  const [captchaReset, setCaptchaReset] = useState(0);
  const [selectedInterests, setSelectedInterests] = useState([
    'Cinema Classics',
    'Colonial Architecture',
  ]);
  const [serverFieldErrors, setServerFieldErrors] = useState({});
  const [touched, setTouched] = useState({});
  const [attempted, setAttempted] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');

  const interestOptions = [
    'Cinema Classics (Satyajit Ray)',
    'Colonial Architecture & Trams',
    'Literature & Tagore Calligraphy',
    'Modernist Folk (Jamini Roy)',
    'Battala 19th C. Letterpress',
  ];

  const toggleInterest = (item) => {
    setSelectedInterests((previous) => (
      previous.includes(item) ? previous.filter((interest) => interest !== item) : [...previous, item]
    ));
  };

  const handleInputChange = (event) => {
    const { name, value } = event.target;
    setFormData((previous) => ({ ...previous, [name]: value }));
    setServerFieldErrors((previous) => {
      const next = { ...previous, [name]: '' };
      if (name === 'email' || name === 'phone') {
        next.email = '';
        next.phone = '';
      }
      return next;
    });
    setError('');
  };

  const handleBlur = (field) => {
    setTouched((previous) => ({ ...previous, [field]: true }));
    if (['fullName', 'email', 'phone'].includes(field)) {
      setFormData((previous) => ({ ...previous, [field]: previous[field].trim() }));
    }
  };

  const validationErrors = validateRegistration(formData, confirmPassword, captchaToken);
  const visibleError = (field) => (
    (attempted || touched[field]) ? (validationErrors[field] || serverFieldErrors[field] || '') : ''
  );
  const errorProps = (field) => ({
    'aria-invalid': Boolean(visibleError(field)),
    'aria-describedby': visibleError(field) ? `register-${field}-error` : undefined,
  });
  const fieldError = (field) => visibleError(field) && (
    <p id={`register-${field}-error`} className="mt-1 text-[11px] text-error" role="alert">
      {visibleError(field)}
    </p>
  );

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (isSubmitting) return;
    setAttempted(true);
    setError('');
    const values = {
      ...formData,
      fullName: formData.fullName.trim(),
      email: formData.email.trim(),
      phone: formData.phone.trim(),
    };
    const validation = validateRegistration(values, confirmPassword, captchaToken);
    if (Object.keys(validation).length) return;

    setFormData(values);
    setIsSubmitting(true);
    const result = await register({
      fullName: values.fullName,
      email: values.email,
      phone: values.phone,
      password: formData.password,
    });
    setIsSubmitting(false);
    if (result.success) {
      navigate(redirectTarget, { replace: true });
    } else {
      setCaptchaReset((value) => value + 1);
      setCaptchaToken('');
      setServerFieldErrors(result.fieldErrors || {});
      setError(result.error || 'Registration failed. Please try again.');
    }
  };

  return (
    <div className="min-h-[calc(100vh-140px)] py-8 sm:py-16 bg-surface flex items-center justify-center w-full max-w-full overflow-x-hidden">
      <div className="max-w-lg w-full mx-auto px-4">
        <div className="p-6 sm:p-10 rounded-3xl bg-surface-container-lowest border border-surface-container shadow-atelier space-y-5 sm:space-y-6">
          <div className="text-center space-y-2">
            <Link to="/" className="inline-block">
              <img src="/logo.png" alt="Peel page" className="h-10 mx-auto w-auto object-contain" />
            </Link>
            <span className="font-bengali text-xs sm:text-sm text-primary block">
              বাংলার ঐতিহ্য সংগ্রাহক সমাজ
            </span>
            <h1 className="font-headline text-2xl sm:text-3xl font-normal text-on-surface">
              Patron Guild Registration
            </h1>
            <p className="text-xs font-body text-on-surface-variant max-w-sm mx-auto">
              Register as an authorized patron of PeekPage for certified provenance dockets, early centenary drops, and private archival viewings.
            </p>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-error/10 border border-error/20 flex items-start gap-2 text-xs font-label text-error" role="alert">
              <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
              <span className="whitespace-pre-line">{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3.5 sm:space-y-4" noValidate>
            <div>
              <label htmlFor="register-fullName" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                Full Patron Name
              </label>
              <div className="relative">
                <User className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                <input
                  id="register-fullName"
                  type="text"
                  required
                  maxLength={150}
                  name="fullName"
                  value={formData.fullName}
                  onChange={handleInputChange}
                  onBlur={() => handleBlur('fullName')}
                  placeholder="e.g. Smt. Nandita Ray"
                  {...errorProps('fullName')}
                  className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-2.5 sm:py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('fullName') ? 'border-error' : 'border-surface-container'}`}
                />
              </div>
              {fieldError('fullName')}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4">
              <div>
                <label htmlFor="register-email" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                  <input
                    id="register-email"
                    type="email"
                    maxLength={254}
                    name="email"
                    value={formData.email}
                    onChange={handleInputChange}
                    onBlur={() => handleBlur('email')}
                    placeholder="patron@gmail.com"
                    autoComplete="email"
                    {...errorProps('email')}
                    className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-2.5 sm:py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('email') ? 'border-error' : 'border-surface-container'}`}
                  />
                </div>
                {fieldError('email')}
              </div>

              <div>
                <label htmlFor="register-phone" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                  Mobile Number
                </label>
                <div className="relative">
                  <Phone className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                  <input
                    id="register-phone"
                    type="tel"
                    maxLength={20}
                    name="phone"
                    value={formData.phone}
                    onChange={handleInputChange}
                    onBlur={() => handleBlur('phone')}
                    placeholder="+91 98301 23456"
                    autoComplete="tel"
                    {...errorProps('phone')}
                    className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-2.5 sm:py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('phone') ? 'border-error' : 'border-surface-container'}`}
                  />
                </div>
                {fieldError('phone')}
              </div>
            </div>

            <p className="text-[10px] text-on-surface-variant font-label -mt-2">
              At least one of Email or Mobile Number is required.
            </p>

            <div>
              <label htmlFor="register-password" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                Vault Security Passcode
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                <input
                  id="register-password"
                  type="password"
                  required
                  minLength={6}
                  autoComplete="new-password"
                  name="password"
                  value={formData.password}
                  onChange={handleInputChange}
                  onBlur={() => setTouched((previous) => ({ ...previous, password: true }))}
                  placeholder="At least 6 characters"
                  {...errorProps('password')}
                  className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-2.5 sm:py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('password') ? 'border-error' : 'border-surface-container'}`}
                />
              </div>
              {fieldError('password')}
            </div>

            <div>
              <label htmlFor="register-confirmPassword" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                Confirm Passcode
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                <input
                  id="register-confirmPassword"
                  type="password"
                  required
                  autoComplete="new-password"
                  name="confirmPassword"
                  value={confirmPassword}
                  onChange={(event) => {
                    setConfirmPassword(event.target.value);
                    setServerFieldErrors((previous) => ({ ...previous, confirmPassword: '' }));
                  }}
                  onBlur={() => setTouched((previous) => ({ ...previous, confirmPassword: true }))}
                  {...errorProps('confirmPassword')}
                  className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-2.5 sm:py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('confirmPassword') ? 'border-error' : 'border-surface-container'}`}
                />
              </div>
              {fieldError('confirmPassword')}
            </div>

            <div className="pt-1">
              <label className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1.5">
                Select Your Archival Interests
              </label>
              <div className="flex flex-wrap gap-1.5 sm:gap-2">
                {interestOptions.map((option) => {
                  const isSelected = selectedInterests.includes(option);
                  return (
                    <button
                      key={option}
                      type="button"
                      onClick={() => toggleInterest(option)}
                      className={`px-2.5 sm:px-3 py-1 sm:py-1.5 rounded-lg text-[11px] sm:text-xs font-label flex items-center gap-1.5 transition-all ${
                        isSelected
                          ? 'bg-primary text-on-primary font-semibold shadow-xs'
                          : 'bg-surface-container text-on-surface hover:bg-surface-container-high'
                      }`}
                    >
                      {isSelected && <Check className="w-3 h-3" />}
                      <span>{option}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="p-3 sm:p-3.5 rounded-xl bg-surface-container-low text-[10px] sm:text-[11px] font-label text-on-surface-variant space-y-1">
              <div className="flex items-center gap-2 text-primary font-semibold">
                <Award className="w-3.5 h-3.5 sm:w-4 sm:h-4 flex-shrink-0" />
                <span>Patron Guild Privileges</span>
              </div>
              <p>• 48-Hour Priority Window on Numbered Limited Editions</p>
              <p>• Digital Certificate of Provenance stored permanently in your Dossier</p>
            </div>

            <div>
              <RecaptchaWidget onChange={setCaptchaToken} resetSignal={captchaReset} />
              {fieldError('captcha')}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full py-3.5 rounded-xl bg-primary hover:bg-primary-hover text-on-primary font-label text-xs sm:text-sm font-semibold tracking-wider flex items-center justify-center gap-2 shadow-subtle transition-all active:scale-[0.98] disabled:opacity-50"
            >
              <span>{isSubmitting ? 'Registering Patron Docket...' : 'Complete Atelier Registration'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div className="text-center pt-1 text-xs font-label text-on-surface-variant">
            <span>Already an authorized patron? </span>
            <Link to={`/login${location.search}`} className="text-primary font-bold hover:underline">
              Enter Existing Dossier
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
