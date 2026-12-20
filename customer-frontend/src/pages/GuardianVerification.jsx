import { useEffect, useState } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import {
  ShieldCheck,
  CheckCircle2,
  AlertCircle,
  Lock,
  ArrowRight,
  RefreshCw,
  User,
} from 'lucide-react';
import { authApi } from '../services/api';

export default function GuardianVerification() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';

  const [verification, setVerification] = useState({
    token: '',
    loading: false,
    tokenInfo: null,
    error: '',
  });
  const loading = Boolean(token) && (verification.token !== token || verification.loading);
  const tokenInfo = verification.token === token ? verification.tokenInfo : null;
  const error = !token
    ? 'A valid verification token parameter is required.'
    : (verification.token === token ? verification.error : '');

  const [otpCode, setOtpCode] = useState('');
  const [adulthoodDeclaration, setAdulthoodDeclaration] = useState(false);
  const [consentAccepted, setConsentAccepted] = useState(false);
  const [notifyOrderPlaced, setNotifyOrderPlaced] = useState(true);
  const [notifyOrderStatus, setNotifyOrderStatus] = useState(true);
  const [notifyPayment, setNotifyPayment] = useState(true);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [verifiedSuccess, setVerifiedSuccess] = useState(false);

  const [withdrawing, setWithdrawing] = useState(false);
  const [withdrawReason, setWithdrawReason] = useState('');
  const [withdrawSuccess, setWithdrawSuccess] = useState(false);

  useEffect(() => {
    if (!token) return undefined;

    let active = true;
    authApi.getGuardianTokenInfo(token)
      .then((data) => {
        if (!active) return;
        setVerification({
          token,
          loading: false,
          tokenInfo: data,
          error: data.valid ? '' : (data.message || 'This verification link is no longer valid.'),
        });
      })
      .catch((err) => {
        if (!active) return;
        setVerification({
          token,
          loading: false,
          tokenInfo: null,
          error: err.response?.data?.token || err.response?.data?.error || 'Unable to retrieve verification details.',
        });
      });

    return () => {
      active = false;
    };
  }, [token]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!token || submitting) return;
    setSubmitError('');

    if (!otpCode.trim() || otpCode.trim().length !== 6) {
      setSubmitError('Please enter the 6-digit verification code.');
      return;
    }
    if (!adulthoodDeclaration) {
      setSubmitError('You must legally declare that you are 18+ and the lawful parent or guardian.');
      return;
    }
    if (!consentAccepted) {
      setSubmitError('You must accept the statutory consent terms under the DPDP Act 2023.');
      return;
    }

    setSubmitting(true);
    try {
      await authApi.submitGuardianVerification({
        token,
        otp_code: otpCode.trim(),
        adulthood_declaration: adulthoodDeclaration,
        consent_accepted: consentAccepted,
        notify_order_placed: notifyOrderPlaced,
        notify_order_status: notifyOrderStatus,
        notify_payment: notifyPayment,
      });
      setVerifiedSuccess(true);
    } catch (err) {
      const msg = err.response?.data?.otp_code
        || err.response?.data?.token
        || err.response?.data?.adulthood_declaration
        || err.response?.data?.consent_accepted
        || err.response?.data?.error
        || 'Verification submission failed. Please check the code and retry.';
      setSubmitError(typeof msg === 'string' ? msg : JSON.stringify(msg));
    } finally {
      setSubmitting(false);
    }
  };

  const handleWithdrawConsent = async () => {
    if (!token || withdrawing) return;
    setSubmitError('');
    setWithdrawing(true);
    try {
      await authApi.withdrawGuardianConsent({
        token,
        reason: withdrawReason || 'Withdrawn by parent/guardian request',
      });
      setWithdrawSuccess(true);
    } catch (err) {
      setSubmitError(err.response?.data?.error || 'Unable to withdraw consent at this time.');
    } finally {
      setWithdrawing(false);
    }
  };

  return (
    <div className="min-h-screen bg-surface py-12 px-4 sm:px-6 lg:px-8">
      <div className="max-w-2xl mx-auto space-y-6">
        {/* Header */}
        <div className="text-center space-y-2">
          <div className="inline-flex items-center gap-2 rounded-full bg-secondary-container/70 px-3.5 py-1 text-xs font-bold uppercase tracking-widest text-on-surface">
            <ShieldCheck className="w-4 h-4 text-primary" />
            <span>DPDP Act 2023 · Section 9 Compliance</span>
          </div>
          <h1 className="font-headline text-2xl sm:text-3xl text-on-surface font-normal">
            Verifiable Parental Consent Portal
          </h1>
          <p className="font-bengali text-xs sm:text-sm text-primary">
            নাবালক গ্রাহকদের জন্য অভিভাবকের সম্মতি ও পর্যবেক্ষণ পোর্টাল
          </p>
        </div>

        {loading && (
          <div className="p-8 rounded-3xl bg-surface-container-low border border-surface-container text-center space-y-3">
            <RefreshCw className="w-8 h-8 text-primary animate-spin mx-auto" />
            <p className="text-xs text-on-surface-variant font-label">Retrieving statutory verification session...</p>
          </div>
        )}

        {!loading && error && !tokenInfo?.valid && (
          <div className="p-6 rounded-3xl bg-error/10 border border-error/20 space-y-3 text-center">
            <AlertCircle className="w-8 h-8 text-error mx-auto" />
            <h3 className="font-headline text-lg text-error">Verification Link Inactive</h3>
            <p className="text-xs text-on-surface-variant">{error}</p>
            <p className="text-[11px] text-on-surface-variant">
              If you are the parent or guardian, please ask your ward to sign in to their account and click "Resend Guardian Verification Link".
            </p>
          </div>
        )}

        {!loading && tokenInfo?.valid && !verifiedSuccess && !withdrawSuccess && (
          <div className="space-y-6">
            {/* Identity & Minor Ward Card */}
            <div className="p-5 sm:p-6 rounded-3xl bg-surface-container-low border border-surface-container space-y-3">
              <div className="flex items-center gap-2 font-headline text-base text-on-surface">
                <User className="w-4 h-4 text-primary" />
                <span>Verification Request Details</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <span className="text-[11px] text-on-surface-variant block">Minor Account (Ward)</span>
                  <span className="font-semibold text-on-surface">{tokenInfo.child_name}</span>
                </div>
                <div>
                  <span className="text-[11px] text-on-surface-variant block">Parent / Lawful Guardian</span>
                  <span className="font-semibold text-on-surface">{tokenInfo.guardian_name} ({tokenInfo.relationship})</span>
                </div>
                <div>
                  <span className="text-[11px] text-on-surface-variant block">Guardian Contact</span>
                  <span className="font-mono text-on-surface">{tokenInfo.guardian_email}</span>
                </div>
                <div>
                  <span className="text-[11px] text-on-surface-variant block">Code Validity</span>
                  <span className="text-on-surface">15 minutes from dispatch</span>
                </div>
              </div>
            </div>

            {/* Statutory DPDP Act Disclosure Notice */}
            <div className="p-5 sm:p-6 rounded-3xl bg-surface-container-lowest border border-surface-container space-y-3 text-xs leading-relaxed text-on-surface-variant">
              <h3 className="font-headline text-sm font-semibold text-on-surface flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-primary" />
                <span>Statutory Parental Consent Notice (DPDP Act, 2023)</span>
              </h3>
              <ul className="space-y-2 list-disc list-inside text-[11px]">
                <li><strong className="text-on-surface">Data Processed:</strong> Only your child's full name, delivery addresses, and transactional order selections are collected strictly to fulfill artwork poster purchases.</li>
                <li><strong className="text-on-surface">Zero Behavioural Profiling:</strong> In strict compliance with DPDP Act Section 9(3), we do not engage in tracking, behavioural monitoring, or targeted advertising directed at children.</li>
                <li><strong className="text-on-surface">Guardian Notifications:</strong> You will receive transparent transactional order confirmations and delivery updates regarding purchases made on this account.</li>
                <li><strong className="text-on-surface">Right to Withdraw:</strong> You may revoke or withdraw this parental consent at any time, which immediately halts order checkout privileges for the minor.</li>
              </ul>
            </div>

            {/* Verification Form */}
            <form onSubmit={handleSubmit} className="p-6 rounded-3xl bg-surface-container-low border border-surface-container space-y-5">
              <div>
                <label htmlFor="otp-input" className="block text-xs uppercase font-label font-bold text-on-surface mb-1">
                  Enter 6-Digit Verification Code (OTP)
                </label>
                <input
                  id="otp-input"
                  type="text"
                  maxLength={6}
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ''))}
                  placeholder="e.g. 123456"
                  className="w-full tracking-widest text-center font-mono text-lg py-3 rounded-xl bg-surface-container-lowest border border-surface-container text-on-surface outline-none focus:border-primary"
                />
                <span className="text-[10px] text-on-surface-variant mt-1 block">
                  Enter the 6-digit code sent to your guardian email or WhatsApp contact.
                </span>
              </div>

              {/* Declarations */}
              <div className="space-y-3 pt-2 border-t border-surface-container">
                <label className="flex items-start gap-2.5 text-xs text-on-surface cursor-pointer">
                  <input
                    type="checkbox"
                    checked={adulthoodDeclaration}
                    onChange={(e) => setAdulthoodDeclaration(e.target.checked)}
                    className="mt-0.5 rounded border-surface-container text-primary focus:ring-primary h-4 w-4"
                  />
                  <span>
                    <strong>Adulthood Affirmation:</strong> I declare under penalty of law that I am eighteen (18) years of age or older and am the lawful parent or legal guardian of {tokenInfo.child_name}.
                  </span>
                </label>

                <label className="flex items-start gap-2.5 text-xs text-on-surface cursor-pointer">
                  <input
                    type="checkbox"
                    checked={consentAccepted}
                    onChange={(e) => setConsentAccepted(e.target.checked)}
                    className="mt-0.5 rounded border-surface-container text-primary focus:ring-primary h-4 w-4"
                  />
                  <span>
                    <strong>Statutory Consent:</strong> I give verifiable parental consent to the collection and processing of order fulfillment data under the Digital Personal Data Protection Act, 2023.
                  </span>
                </label>
              </div>

              {/* Notification Preferences */}
              <div className="space-y-2 pt-3 border-t border-surface-container">
                <span className="text-xs font-bold uppercase text-on-surface block">
                  Guardian Safety Notifications
                </span>
                <label className="flex items-center gap-2 text-xs text-on-surface-variant cursor-pointer">
                  <input
                    type="checkbox"
                    checked={notifyOrderPlaced}
                    onChange={(e) => setNotifyOrderPlaced(e.target.checked)}
                    className="rounded text-primary h-3.5 w-3.5"
                  />
                  <span>Notify me whenever an order is placed</span>
                </label>
                <label className="flex items-center gap-2 text-xs text-on-surface-variant cursor-pointer">
                  <input
                    type="checkbox"
                    checked={notifyOrderStatus}
                    onChange={(e) => setNotifyOrderStatus(e.target.checked)}
                    className="rounded text-primary h-3.5 w-3.5"
                  />
                  <span>Notify me of shipping dispatch and delivery milestones</span>
                </label>
                <label className="flex items-center gap-2 text-xs text-on-surface-variant cursor-pointer">
                  <input
                    type="checkbox"
                    checked={notifyPayment}
                    onChange={(e) => setNotifyPayment(e.target.checked)}
                    className="rounded text-primary h-3.5 w-3.5"
                  />
                  <span>Notify me with payment receipts and invoices</span>
                </label>
              </div>

              {submitError && (
                <div className="p-3 rounded-xl bg-error/10 border border-error/20 text-xs text-error flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>{submitError}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={submitting || !adulthoodDeclaration || !consentAccepted || otpCode.length !== 6}
                className="w-full py-3.5 rounded-xl bg-primary text-on-primary font-semibold text-xs sm:text-sm hover:bg-primary-hover disabled:opacity-50 transition-all flex items-center justify-center gap-2 shadow-subtle"
              >
                {submitting ? (
                  <>
                    <RefreshCw className="w-4 h-4 animate-spin" />
                    <span>Verifying Parental Consent...</span>
                  </>
                ) : (
                  <>
                    <Lock className="w-4 h-4" />
                    <span>Authorize & Grant Parental Consent</span>
                  </>
                )}
              </button>
            </form>

            {/* Consent Revocation Accordion */}
            <div className="p-4 rounded-2xl bg-surface-container-low border border-surface-container/60 text-xs space-y-2">
              <span className="text-on-surface font-semibold block">Need to withdraw consent?</span>
              <p className="text-[11px] text-on-surface-variant">
                If you do not recognize this registration or wish to revoke your consent, you can withdraw permission at any time.
              </p>
              <div className="pt-2 flex gap-2">
                <input
                  type="text"
                  placeholder="Optional reason for withdrawal"
                  value={withdrawReason}
                  onChange={(e) => setWithdrawReason(e.target.value)}
                  className="flex-1 bg-surface-container-lowest px-3 py-1.5 rounded-xl border border-surface-container text-xs outline-none"
                />
                <button
                  type="button"
                  disabled={withdrawing}
                  onClick={handleWithdrawConsent}
                  className="px-3 py-1.5 rounded-xl bg-error/10 text-error hover:bg-error/20 text-xs font-semibold"
                >
                  {withdrawing ? 'Revoking...' : 'Withdraw Consent'}
                </button>
              </div>
            </div>
          </div>
        )}

        {verifiedSuccess && (
          <div className="p-8 rounded-3xl bg-emerald-500/10 border border-emerald-500/30 text-center space-y-4">
            <CheckCircle2 className="w-12 h-12 text-emerald-600 dark:text-emerald-400 mx-auto" />
            <h2 className="font-headline text-2xl text-on-surface">
              Parental Consent Verified
            </h2>
            <p className="text-xs text-on-surface-variant max-w-md mx-auto leading-relaxed">
              Thank you. Your verifiable parental consent under Section 9 of the DPDP Act 2023 has been formally recorded and attributed. Your ward ({tokenInfo?.child_name}) can now proceed with order placement.
            </p>
            <div className="pt-2">
              <Link
                to="/"
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-on-primary text-xs font-semibold"
              >
                <span>Return to Gallery Store</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
            </div>
          </div>
        )}

        {withdrawSuccess && (
          <div className="p-8 rounded-3xl bg-surface-container-low border border-surface-container text-center space-y-4">
            <ShieldCheck className="w-12 h-12 text-on-surface-variant mx-auto" />
            <h2 className="font-headline text-2xl text-on-surface">
              Consent Revoked Successfully
            </h2>
            <p className="text-xs text-on-surface-variant max-w-md mx-auto leading-relaxed">
              Parental consent for this minor account has been revoked. All order placement and checkout capabilities have been suspended in accordance with DPDP Act 2023.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
