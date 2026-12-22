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
  Calendar,
  MessageSquare,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import AuthMoodCharacter from '../components/AuthMoodCharacter';
import RecaptchaWidget, { requireRecaptchaToken } from '../components/RecaptchaWidget';
import { isValidEmail, isValidPhone } from '../utils/customerValidation';
import { getSafeInternalRedirect } from '../utils/safeRedirect';

const calculateAgeFromDob = (dateStr) => {
  if (!dateStr || typeof dateStr !== 'string') return null;
  const parts = dateStr.split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
  const [y, m, d] = parts;
  const dob = new Date(y, m - 1, d);
  const today = new Date();
  const todayLocal = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  if (Number.isNaN(dob.getTime()) || dob.getFullYear() !== y || dob.getMonth() !== m - 1 || dob.getDate() !== d) {
    return null;
  }
  if (dob >= todayLocal) return -1;
  let age = todayLocal.getFullYear() - dob.getFullYear();
  const monthDiff = todayLocal.getMonth() - dob.getMonth();
  if (monthDiff < 0 || (monthDiff === 0 && todayLocal.getDate() < dob.getDate())) {
    age -= 1;
  }
  return age;
};

const validateRegistration = (values, confirmPassword, captchaToken) => {
  const errors = {};
  const fullName = values.fullName.trim();
  const email = values.email.trim();
  const phone = values.phone.trim();
  const whatsappNumber = values.whatsappNumber ? values.whatsappNumber.trim() : '';
  const dateOfBirth = values.dateOfBirth;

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

  if (whatsappNumber && (whatsappNumber.length > 20 || !isValidPhone(whatsappNumber))) {
    errors.whatsappNumber = 'Please enter a valid WhatsApp number.';
  }

  if (dateOfBirth) {
    const age = calculateAgeFromDob(dateOfBirth);
    if (age === null || age < 0) {
      errors.dateOfBirth = 'Please enter a valid past date of birth.';
    } else if (age < 13) {
      errors.dateOfBirth = 'Patrons must be at least 13 years of age.';
    } else if (age > 125) {
      errors.dateOfBirth = 'Please provide a valid date of birth.';
    } else if (age < 18) {
      // Parent / legal guardian details required for customers under 18 (no OTP required)
      if (!values.guardianName?.trim()) {
        errors.guardianName = 'Parent or legal guardian full name is required for customers under 18.';
      }
      if (!values.guardianEmail?.trim() || !isValidEmail(values.guardianEmail.trim())) {
        errors.guardianEmail = 'A valid parent or legal guardian email address is required.';
      }
      if (!values.guardianPhone?.trim() || !isValidPhone(values.guardianPhone.trim())) {
        errors.guardianPhone = 'A valid parent or legal guardian phone/WhatsApp number is required.';
      }
      if (!values.guardianRelationship?.trim()) {
        errors.guardianRelationship = 'Please select the relationship with the customer.';
      }
    }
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
    dateOfBirth: '',
    gender: '',
    whatsappNumber: '',
    whatsappCountryCode: '+91',
    sameAsPhone: false,
    consentWhatsapp: true,
    consentEmail: true,
    consentMarketing: false,
    guardianName: '',
    guardianEmail: '',
    guardianPhone: '',
    guardianRelationship: '',
    guardianNotifyOrderPlaced: true,
    guardianNotifyOrderStatus: true,
    guardianNotifyPayment: true,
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
  const [mood, setMood] = useState('wave');
  const [moodCaption, setMoodCaption] = useState("Let's create your account!");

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
    const { name, value, type, checked } = event.target;
    if (type === 'checkbox') {
      if (name === 'sameAsPhone') {
        setFormData((prev) => ({
          ...prev,
          sameAsPhone: checked,
          whatsappNumber: checked ? prev.phone : prev.whatsappNumber,
        }));
      } else {
        setFormData((prev) => ({ ...prev, [name]: checked }));
      }
    } else {
      setFormData((prev) => {
        const next = { ...prev, [name]: value };
        if (name === 'phone' && prev.sameAsPhone) {
          next.whatsappNumber = value;
        }
        return next;
      });
    }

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
    if (['fullName', 'email', 'phone', 'whatsappNumber'].includes(field)) {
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
      whatsappNumber: formData.sameAsPhone ? formData.phone.trim() : formData.whatsappNumber.trim(),
    };
    const validation = validateRegistration(values, confirmPassword, captchaToken);
    if (Object.keys(validation).length) return;

    setFormData(values);
    setIsSubmitting(true);
    const calculatedAge = calculateAgeFromDob(values.dateOfBirth);
    const isUnder18 = calculatedAge !== null && calculatedAge >= 13 && calculatedAge < 18;
    const result = await register({
      full_name: values.fullName,
      email: values.email || null,
      phone: values.phone || null,
      password: formData.password,
      date_of_birth: values.dateOfBirth || null,
      gender: values.gender || '',
      whatsapp_number: values.whatsappNumber || '',
      whatsapp_country_code: values.whatsappCountryCode || '+91',
      same_as_phone: values.sameAsPhone,
      consent_whatsapp_transactional: values.consentWhatsapp,
      consent_email_transactional: values.consentEmail,
      consent_marketing: values.consentMarketing,
      ...(isUnder18 ? {
        guardian_name: values.guardianName.trim(),
        guardian_email: values.guardianEmail.trim(),
        guardian_phone: values.guardianPhone.trim(),
        guardian_relationship: values.guardianRelationship,
        guardian_notify_order_placed: values.guardianNotifyOrderPlaced,
        guardian_notify_order_status: values.guardianNotifyOrderStatus,
        guardian_notify_payment: values.guardianNotifyPayment,
      } : {}),
    });
    setIsSubmitting(false);
    if (result.success) {
      setMood('success');
      setMoodCaption('Welcome aboard! Your poster journey starts here.');
      setTimeout(() => navigate(redirectTarget, { replace: true }), 900);
    } else {
      setCaptchaReset((value) => value + 1);
      setCaptchaToken('');
      setServerFieldErrors(result.fieldErrors || {});
      setError(result.error || 'Registration failed. Please try again.');
      setMood('error');
      setMoodCaption('Please check the highlighted details.');
    }
  };

  return (
    <div className="min-h-[calc(100vh-140px)] py-8 sm:py-16 bg-surface flex items-center justify-center w-full max-w-full overflow-x-hidden">
      <div className="max-w-lg w-full mx-auto px-4">
        <div className="p-6 sm:p-10 rounded-3xl bg-surface-container-lowest border border-surface-container shadow-atelier space-y-5 sm:space-y-6">
          <div className="text-center space-y-2">
            <AuthMoodCharacter mood={mood} caption={moodCaption} />
            <Link to="/" className="inline-block">
              <img src="/logo.png" alt="PeekPage" className="h-10 mx-auto w-auto object-contain" />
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
                  onFocus={() => {
                    if (mood !== 'success') {
                      setMood('smile');
                      setMoodCaption('Nice to meet you!');
                    }
                  }}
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
                    onFocus={() => {
                      if (mood !== 'success') {
                        setMood('thinking');
                        setMoodCaption('Where should we send order updates?');
                      }
                    }}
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

            {/* Demographics: Date of Birth and Optional Gender */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4">
              <div>
                <label htmlFor="register-dob" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                  Date of Birth
                </label>
                <div className="relative">
                  <Calendar className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                  <input
                    id="register-dob"
                    type="date"
                    name="dateOfBirth"
                    value={formData.dateOfBirth}
                    onChange={handleInputChange}
                    onBlur={() => handleBlur('dateOfBirth')}
                    {...errorProps('dateOfBirth')}
                    className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-2.5 sm:py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors ${visibleError('dateOfBirth') ? 'border-error' : 'border-surface-container'}`}
                  />
                </div>
                {fieldError('dateOfBirth')}
              </div>

              <div>
                <label htmlFor="register-gender" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">
                  Gender (Optional)
                </label>
                <select
                  id="register-gender"
                  name="gender"
                  value={formData.gender}
                  onChange={handleInputChange}
                  className="w-full bg-surface-container-low text-on-surface text-xs font-body px-3.5 py-2.5 sm:py-3 rounded-xl border border-surface-container outline-none focus:border-primary focus:bg-surface transition-colors"
                >
                  <option value="">Select Gender (Optional)</option>
                  <option value="MALE">Male</option>
                  <option value="FEMALE">Female</option>
                  <option value="NON_BINARY">Non-binary</option>
                  <option value="PREFER_NOT_TO_SAY">Prefer not to say</option>
                </select>
              </div>
            </div>

            {/* Parent / Legal Guardian Details Section (Under 18 only, no OTP verification) */}
            {(() => {
              const a = calculateAgeFromDob(formData.dateOfBirth);
              return a !== null && a >= 13 && a < 18;
            })() && (
              <div className="p-3.5 sm:p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 space-y-3">
                <div className="flex items-start gap-2.5">
                  <ShieldCheck className="w-4 h-4 text-primary mt-0.5 flex-shrink-0" />
                  <div>
                    <h4 className="font-label text-xs font-bold text-on-surface">
                      Parent / Legal Guardian Details
                    </h4>
                    <p className="text-[11px] text-on-surface-variant leading-relaxed mt-0.5">
                      For customers under 18 years of age, please provide your parent or legal guardian&apos;s contact information. No OTP verification is required to complete registration.
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                  <div>
                    <label htmlFor="register-guardian-name" className="block text-[10px] uppercase font-label font-bold text-on-surface mb-1">
                      Guardian Full Name *
                    </label>
                    <input
                      id="register-guardian-name"
                      type="text"
                      name="guardianName"
                      value={formData.guardianName}
                      onChange={handleInputChange}
                      onBlur={() => handleBlur('guardianName')}
                      placeholder="Full name of guardian"
                      {...errorProps('guardianName')}
                      className={`w-full bg-surface-container-low text-on-surface text-xs font-body px-3 py-2.5 rounded-xl border outline-none focus:border-primary ${visibleError('guardianName') ? 'border-error' : 'border-surface-container'}`}
                    />
                    {fieldError('guardianName')}
                  </div>

                  <div>
                    <label htmlFor="register-guardian-rel" className="block text-[10px] uppercase font-label font-bold text-on-surface mb-1">
                      Relationship with Customer *
                    </label>
                    <select
                      id="register-guardian-rel"
                      name="guardianRelationship"
                      value={formData.guardianRelationship}
                      onChange={handleInputChange}
                      onBlur={() => handleBlur('guardianRelationship')}
                      {...errorProps('guardianRelationship')}
                      className={`w-full bg-surface-container-low text-on-surface text-xs font-body px-3 py-2.5 rounded-xl border outline-none focus:border-primary ${visibleError('guardianRelationship') ? 'border-error' : 'border-surface-container'}`}
                    >
                      <option value="">Select Relationship</option>
                      <option value="FATHER">Father</option>
                      <option value="MOTHER">Mother</option>
                      <option value="LEGAL_GUARDIAN">Legal Guardian</option>
                      <option value="OTHER">Other</option>
                    </select>
                    {fieldError('guardianRelationship')}
                  </div>

                  <div>
                    <label htmlFor="register-guardian-email" className="block text-[10px] uppercase font-label font-bold text-on-surface mb-1">
                      Guardian Email Address *
                    </label>
                    <input
                      id="register-guardian-email"
                      type="email"
                      name="guardianEmail"
                      value={formData.guardianEmail}
                      onChange={handleInputChange}
                      onBlur={() => handleBlur('guardianEmail')}
                      placeholder="guardian@example.com"
                      {...errorProps('guardianEmail')}
                      className={`w-full bg-surface-container-low text-on-surface text-xs font-body px-3 py-2.5 rounded-xl border outline-none focus:border-primary ${visibleError('guardianEmail') ? 'border-error' : 'border-surface-container'}`}
                    />
                    {fieldError('guardianEmail')}
                  </div>

                  <div>
                    <label htmlFor="register-guardian-phone" className="block text-[10px] uppercase font-label font-bold text-on-surface mb-1">
                      Guardian WhatsApp / Phone Number *
                    </label>
                    <input
                      id="register-guardian-phone"
                      type="tel"
                      name="guardianPhone"
                      value={formData.guardianPhone}
                      onChange={handleInputChange}
                      onBlur={() => handleBlur('guardianPhone')}
                      placeholder="e.g. +91 98301 23456"
                      {...errorProps('guardianPhone')}
                      className={`w-full bg-surface-container-low text-on-surface text-xs font-body px-3 py-2.5 rounded-xl border outline-none focus:border-primary ${visibleError('guardianPhone') ? 'border-error' : 'border-surface-container'}`}
                    />
                    {fieldError('guardianPhone')}
                  </div>
                </div>

                <div className="space-y-1.5 pt-2 border-t border-amber-500/20">
                  <span className="block text-[10px] uppercase font-label font-bold text-on-surface">
                    Guardian Notification Preferences
                  </span>
                  <label className="flex items-center gap-2 text-[11px] font-body text-on-surface cursor-pointer">
                    <input
                      type="checkbox"
                      name="guardianNotifyOrderPlaced"
                      checked={formData.guardianNotifyOrderPlaced}
                      onChange={handleInputChange}
                      className="rounded border-surface-container text-primary focus:ring-primary h-3.5 w-3.5"
                    />
                    <span>Notify guardian when an order is placed</span>
                  </label>
                  <label className="flex items-center gap-2 text-[11px] font-body text-on-surface cursor-pointer">
                    <input
                      type="checkbox"
                      name="guardianNotifyOrderStatus"
                      checked={formData.guardianNotifyOrderStatus}
                      onChange={handleInputChange}
                      className="rounded border-surface-container text-primary focus:ring-primary h-3.5 w-3.5"
                    />
                    <span>Notify guardian about shipping and order status updates</span>
                  </label>
                  <label className="flex items-center gap-2 text-[11px] font-body text-on-surface cursor-pointer">
                    <input
                      type="checkbox"
                      name="guardianNotifyPayment"
                      checked={formData.guardianNotifyPayment}
                      onChange={handleInputChange}
                      className="rounded border-surface-container text-primary focus:ring-primary h-3.5 w-3.5"
                    />
                    <span>Notify guardian about payment receipts and invoices</span>
                  </label>
                </div>
              </div>
            )}

            {/* WhatsApp Integration */}
            <div className="space-y-2 pt-1 border-t border-surface-container-low">
              <div className="flex items-center justify-between">
                <label htmlFor="register-whatsapp" className="text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface">
                  WhatsApp Number
                </label>
                <label className="flex items-center gap-1.5 text-xs font-label text-on-surface-variant cursor-pointer">
                  <input
                    type="checkbox"
                    name="sameAsPhone"
                    checked={formData.sameAsPhone}
                    onChange={handleInputChange}
                    className="rounded border-surface-container text-primary focus:ring-primary h-3.5 w-3.5"
                  />
                  <span>Same as Mobile Number</span>
                </label>
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  name="whatsappCountryCode"
                  value={formData.whatsappCountryCode}
                  onChange={handleInputChange}
                  className="w-16 bg-surface-container-low text-on-surface text-xs font-body px-2.5 py-2.5 sm:py-3 rounded-xl border border-surface-container outline-none text-center"
                  placeholder="+91"
                  readOnly
                />
                <div className="relative flex-1">
                  <MessageSquare className="w-4 h-4 absolute left-3.5 top-1/2 -translate-y-1/2 text-on-surface-variant" />
                  <input
                    id="register-whatsapp"
                    type="tel"
                    name="whatsappNumber"
                    value={formData.whatsappNumber}
                    onChange={handleInputChange}
                    onBlur={() => handleBlur('whatsappNumber')}
                    disabled={formData.sameAsPhone}
                    placeholder="WhatsApp contact"
                    {...errorProps('whatsappNumber')}
                    className={`w-full bg-surface-container-low text-on-surface text-xs font-body pl-10 pr-3.5 py-2.5 sm:py-3 rounded-xl border outline-none focus:border-primary focus:bg-surface transition-colors disabled:opacity-60 ${visibleError('whatsappNumber') ? 'border-error' : 'border-surface-container'}`}
                  />
                </div>
              </div>
              {fieldError('whatsappNumber')}
            </div>

            {/* Communication Preferences Checkboxes */}
            <div className="space-y-2 pt-2 border-t border-surface-container-low">
              <span className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface">
                Communication & Consent Preferences
              </span>

              <label className="flex items-start gap-2.5 text-xs font-body text-on-surface cursor-pointer">
                <input
                  type="checkbox"
                  name="consentWhatsapp"
                  checked={formData.consentWhatsapp}
                  onChange={handleInputChange}
                  className="rounded border-surface-container text-primary focus:ring-primary h-4 w-4 mt-0.5"
                />
                <span>I agree to receive transactional shopping and order updates through WhatsApp.</span>
              </label>

              <label className="flex items-start gap-2.5 text-xs font-body text-on-surface cursor-pointer">
                <input
                  type="checkbox"
                  name="consentEmail"
                  checked={formData.consentEmail}
                  onChange={handleInputChange}
                  className="rounded border-surface-container text-primary focus:ring-primary h-4 w-4 mt-0.5"
                />
                <span>I agree to receive transactional shopping and order updates through Email.</span>
              </label>

              <label className="flex items-start gap-2.5 text-xs font-body text-on-surface-variant cursor-pointer">
                <input
                  type="checkbox"
                  name="consentMarketing"
                  checked={formData.consentMarketing}
                  onChange={handleInputChange}
                  className="rounded border-surface-container text-primary focus:ring-primary h-4 w-4 mt-0.5"
                />
                <span>I agree to receive occasional archival drops, newsletters, and promotional alerts (optional).</span>
              </label>
            </div>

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
                  onFocus={() => {
                    if (mood !== 'success') {
                      setMood('coverEyes');
                      setMoodCaption("Not peeking! Choose a strong password.");
                    }
                  }}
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
                  onFocus={() => {
                    if (mood !== 'success') {
                      setMood('coverEyes');
                      setMoodCaption('Confirm your secret passcode!');
                    }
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
            <p className="text-[11px] font-body text-on-surface-variant text-center leading-relaxed">
              By creating an account, you acknowledge our{' '}
              <Link to="/privacy-policy" className="text-primary font-semibold hover:underline">Privacy Policy</Link>
              {' '}and{' '}
              <Link to="/terms-and-conditions" className="text-primary font-semibold hover:underline">Terms &amp; Conditions</Link>.
              Marketing emails are strictly optional.
            </p>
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

