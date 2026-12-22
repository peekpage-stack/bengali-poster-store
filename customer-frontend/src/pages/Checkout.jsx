import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, CheckCircle2, Clock, Lock, RefreshCw, ShieldCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import OrderTruckOverlay from '../components/OrderTruckOverlay';
import { getApiErrorMessage, ordersApi } from '../services/api';
import {
  getSessionStorage,
  readStoredValue,
  removeStoredValue,
  writeStoredValue,
} from '../utils/customerStorage';

const formatINR = (amount) => `₹${Number(amount).toFixed(2)}`;
const getAttemptStorageKey = (userId) => `peekpage_checkout_attempt_user_${userId}`;

function validateShipping(formData) {
  const errors = {};
  if (!formData.fullName.trim()) errors.fullName = 'Enter the recipient’s full name.';
  else if (formData.fullName.trim().length > 200) errors.fullName = 'Name must be 200 characters or fewer.';

  if (!/^(?:\+91[\s-]?)?[6-9]\d{9}$/.test(formData.phone.trim())) {
    errors.phone = 'Enter a valid Indian mobile number.';
  }
  if (!formData.address.trim()) errors.addressLine = 'Enter the shipping address.';
  if (formData.address.trim().length > 1000) errors.addressLine = 'Address must be 1,000 characters or fewer.';
  if (!formData.city.trim()) errors.city = 'Enter the delivery city.';
  else if (formData.city.trim().length > 100) errors.city = 'City must be 100 characters or fewer.';
  if (!formData.state.trim()) errors.state = 'Enter the delivery state.';
  else if (formData.state.trim().length > 100) errors.state = 'State must be 100 characters or fewer.';
  if (!/^[1-9]\d{5}$/.test(formData.pincode.trim())) {
    errors.pincode = 'Enter a valid six-digit Indian PIN code.';
  }
  return errors;
}

function getFieldErrors(error) {
  const data = error?.response?.data;
  if (!data || typeof data !== 'object') return {};
  const mapping = {
    full_name: 'fullName',
    phone: 'phone',
    address: 'addressLine',
    city: 'city',
    pincode: 'pincode',
  };
  return Object.entries(mapping).reduce((result, [serverField, formField]) => {
    const messages = data[serverField];
    if (messages) {
      result[formField] = Array.isArray(messages) ? messages.join(' ') : String(messages);
    }
    return result;
  }, {});
}

function getOrderedCartSnapshot(order, cartItems) {
  const remaining = cartItems.map((item) => ({ ...item }));
  const snapshot = [];
  (order.items || []).forEach((line) => {
    const frameId = line.frame_type === 'None' ? 'unframed' : line.frame_type;
    const item = remaining.find((candidate) => (
      Number(candidate.id) === Number(line.poster)
      && (candidate.selectedSize?.id || 'A4') === line.size
      && (candidate.selectedFrame?.id || 'unframed') === frameId
    ));
    if (item) snapshot.push({ ...item, quantity: line.quantity });
  });
  return snapshot;
}

function FieldError({ id, children }) {
  if (!children) return null;
  return <p id={id} className="mt-1 text-[11px] text-error" role="alert">{children}</p>;
}

export default function Checkout() {
  const navigate = useNavigate();
  const {
    items,
    coupon,
    removeOrderedItems,
    removeCouponIfMatches,
    cartReady,
  } = useCart();
  const { user, isAuthenticated, loading: authLoading } = useAuth();

  const [formData, setFormData] = useState({
    fullName: '',
    phone: '',
    email: '',
    address: '',
    city: '',
    state: '',
    pincode: '',
  });
  const [fieldErrors, setFieldErrors] = useState({});
  const [preview, setPreview] = useState(null);
  const [previewError, setPreviewError] = useState('');
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);
  const [previewVersion, setPreviewVersion] = useState(0);
  const [reviewedQuote, setReviewedQuote] = useState(false);
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [termsError, setTermsError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [truckStage, setTruckStage] = useState(null); // null | 'processing' | 'confirmed'
  const [confirmedOrderId, setConfirmedOrderId] = useState(null);
  const [submitError, setSubmitError] = useState('');
  const [recoveredAttemptKey, setRecoveredAttemptKey] = useState('');
  const [recoveryError, setRecoveryError] = useState('');
  const termsSectionRef = useRef(null);
  const termsCheckboxRef = useRef(null);
  const attemptKeysRef = useRef(new Map());
  const removeActionsRef = useRef({ removeOrderedItems, removeCouponIfMatches });
  removeActionsRef.current = { removeOrderedItems, removeCouponIfMatches };
  const attemptStorageKey = user?.id ? getAttemptStorageKey(user.id) : '';
  const attemptKey = attemptStorageKey
    ? (readStoredValue(getSessionStorage(), attemptStorageKey) || attemptKeysRef.current.get(attemptStorageKey))
    : '';
  const recoveryPending = Boolean(
    attemptKey && attemptKey !== recoveredAttemptKey && !recoveryError
  );

  const checkoutItems = useMemo(() => items.map((item) => ({
    poster_id: Number(item.id),
    size: item.selectedSize?.id || 'A4',
    frame_type: item.selectedFrame?.id === 'unframed'
      ? 'None'
      : (item.selectedFrame?.id || 'None'),
    mat_type: item.selectedMat?.id || 'none',
    quantity: Number(item.quantity),
  })), [items]);
  const previewPayload = useMemo(() => ({
    items: checkoutItems,
    coupon_code: coupon || '',
  }), [checkoutItems, coupon]);
  const previewRequest = JSON.stringify(previewPayload);

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      navigate('/login?redirect=/checkout', { replace: true });
    }
  }, [authLoading, isAuthenticated, navigate]);

  useEffect(() => {
    setFormData((previous) => ({
      ...previous,
      fullName: previous.fullName || user?.fullName || user?.full_name || '',
      phone: previous.phone || user?.phone || '',
      email: user?.email || previous.email,
    }));
  }, [user]);

  useEffect(() => {
    if (!isAuthenticated || !cartReady || !attemptKey || attemptKey === recoveredAttemptKey) {
      return undefined;
    }

    let active = true;
    ordersApi.recoverOrder(attemptKey)
      .then((order) => {
        if (!active) return;
        const orderedSnapshot = getOrderedCartSnapshot(order, items);
        removeActionsRef.current.removeOrderedItems(orderedSnapshot);
        removeActionsRef.current.removeCouponIfMatches(order.coupon_code || '');
        removeStoredValue(getSessionStorage(), attemptStorageKey);
        attemptKeysRef.current.delete(attemptStorageKey);
        navigate(`/order-confirmation/${order.id}`, { replace: true });
      })
      .catch((error) => {
        if (!active) return;
        if (error?.response?.status === 404) {
          setRecoveredAttemptKey(attemptKey);
          return;
        }
        setRecoveryError(getApiErrorMessage(error));
      });

    return () => {
      active = false;
    };
  }, [attemptKey, attemptStorageKey, cartReady, isAuthenticated, items, navigate, recoveredAttemptKey]);

  useEffect(() => {
    if (!isAuthenticated || !cartReady || checkoutItems.length === 0 || recoveryPending || recoveryError) {
      setPreview(null);
      setPreviewError(recoveryError);
      return undefined;
    }

    let active = true;
    setPreview(null);
    setPreviewError('');
    setReviewedQuote(false);
    setIsLoadingPreview(true);

    ordersApi.previewCheckout(JSON.parse(previewRequest))
      .then((quote) => {
        if (active) setPreview(quote);
      })
      .catch((error) => {
        if (active) setPreviewError(getApiErrorMessage(error));
      })
      .finally(() => {
        if (active) setIsLoadingPreview(false);
      });

    return () => {
      active = false;
    };
  }, [authLoading, cartReady, checkoutItems.length, isAuthenticated, previewRequest, previewVersion, recoveryPending, recoveryError]);

  const handleInputChange = (event) => {
    const { name, value } = event.target;
    setFormData((previous) => ({ ...previous, [name]: value }));
    setFieldErrors((previous) => ({ ...previous, [name]: '' }));
    setSubmitError('');
  };

  const handleSubmitOrder = async (event) => {
    event.preventDefault();
    if (isSubmitting) return;
    setSubmitError('');
    const errors = validateShipping(formData);
    setFieldErrors(errors);
    if (Object.keys(errors).length) return;

    if (!items.length) {
      setSubmitError('Your cart is empty. Add a poster before checking out.');
      return;
    }
    if (user?.isUnder18 && !user?.isGuardianVerified) {
      setSubmitError('Parent/guardian consent verification is required before placing orders for patrons under 18 years of age (DPDP Act 2023 §9). Please check your Account.');
      return;
    }
    if (!preview || !reviewedQuote) {
      setSubmitError('Review and confirm the current server-calculated total before placing your order.');
      return;
    }
    if (!termsAccepted) {
      const msg = 'Please read and accept the Terms & Conditions before placing your order.';
      setTermsError(msg);
      setSubmitError(msg);
      termsSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      termsCheckboxRef.current?.focus();
      return;
    }
    setTermsError('');

    const payload = {
      full_name: formData.fullName.trim(),
      phone: formData.phone.trim(),
      address: `${formData.address.trim()}, ${formData.state.trim()}`,
      city: formData.city.trim(),
      pincode: formData.pincode.trim(),
      coupon_code: coupon || '',
      expected_total: preview.total_amount,
      terms_accepted: true,
      items: checkoutItems,
    };
    const storage = getSessionStorage();
    let idempotencyKey = readStoredValue(storage, attemptStorageKey)
      || attemptKeysRef.current.get(attemptStorageKey);
    if (!idempotencyKey) {
      idempotencyKey = window.crypto.randomUUID();
      writeStoredValue(storage, attemptStorageKey, idempotencyKey);
    }
    attemptKeysRef.current.set(attemptStorageKey, idempotencyKey);

    setIsSubmitting(true);
    setTruckStage('processing');
    setConfirmedOrderId(null);
    const submittedItems = items.map((item) => ({ ...item }));
    try {
      const order = await ordersApi.createOrder(payload, idempotencyKey);
      if (order?.id === undefined || order?.id === null) {
        throw new Error('The server response did not contain an order ID. Your cart has been kept.');
      }
      // Show truck reaching destination ONLY after backend confirms successful order creation
      setConfirmedOrderId(order.id);
      setTruckStage('confirmed');
      removeOrderedItems(submittedItems);
      removeCouponIfMatches(coupon || '');
      removeStoredValue(storage, attemptStorageKey);
      attemptKeysRef.current.delete(attemptStorageKey);
      setTimeout(() => {
        setTruckStage(null);
        navigate(`/order-confirmation/${order.id}`, { replace: true });
      }, 950);
    } catch (error) {
      setTruckStage(null);
      setConfirmedOrderId(null);
      const changedPreview = error?.response?.data?.preview;
      if (changedPreview) {
        setPreview(changedPreview);
        setReviewedQuote(false);
      }
      setFieldErrors((previous) => ({ ...previous, ...getFieldErrors(error) }));
      setSubmitError(error.message?.startsWith('The server response')
        ? error.message
        : getApiErrorMessage(error));
      if (!error?.response || error.response.status >= 500) {
        setRecoveredAttemptKey('');
      }
      if (['insufficient_stock', 'product_unavailable'].includes(error?.response?.data?.code)) {
        setPreviewVersion((version) => version + 1);
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (authLoading || !isAuthenticated || !cartReady) {
    return (
      <div className="min-h-screen py-24 flex items-center justify-center bg-surface">
        <div className="text-center space-y-3">
          <div className="w-10 h-10 border-2 border-primary border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="font-headline text-lg text-on-surface">Preparing secure checkout...</p>
        </div>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="min-h-screen py-20 bg-surface flex items-center justify-center">
        <div className="text-center space-y-4 p-8 bg-surface-container-low rounded-2xl border border-surface-container max-w-md mx-4">
          <h2 className="font-headline text-2xl text-on-surface">Your Bag is Empty</h2>
          <p className="text-xs text-on-surface-variant">Add a poster before proceeding to checkout.</p>
          <Link to="/shop" className="inline-block px-6 py-2.5 rounded-xl bg-primary text-on-primary text-xs font-label font-semibold">
            Explore Catalog
          </Link>
        </div>
      </div>
    );
  }

  const inputClass = (field) => (
    `w-full bg-surface text-on-surface text-xs font-body px-3.5 py-2.5 rounded-xl border outline-none transition-all focus:bg-surface-container-lowest focus:border-primary focus:ring-2 focus:ring-primary/15 ${fieldErrors[field] ? 'border-error focus:border-error focus:ring-error/15' : 'border-outline-variant/80'}`
  );

  return (
    <div className="min-h-screen pb-16 sm:pb-20 bg-surface w-full max-w-full overflow-x-hidden">
      {truckStage && <OrderTruckOverlay stage={truckStage} orderId={confirmedOrderId} />}
      <div className="max-w-7xl mx-auto px-4 sm:px-8 lg:px-12 w-full">
        <div className="flex items-center justify-between py-4 sm:py-6 border-b border-surface-container">
          <div className="flex items-center gap-2 sm:gap-3 text-[11px] sm:text-xs font-label uppercase tracking-wider text-on-surface-variant">
            <span className="inline-flex items-center gap-1.5">
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-surface-container text-[10px] font-bold text-on-surface">1</span>
              <span className="hidden xs:inline">Bag</span>
            </span>
            <span className="h-[1px] w-4 bg-outline-variant sm:w-8" aria-hidden="true" />
            <span className="inline-flex items-center gap-1.5 font-bold text-primary">
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-primary text-[10px] font-bold text-on-primary shadow-xs">2</span>
              <span>Checkout</span>
            </span>
            <span className="h-[1px] w-4 bg-outline-variant sm:w-8" aria-hidden="true" />
            <span className="inline-flex items-center gap-1.5 opacity-55">
              <span className="flex h-5 w-5 items-center justify-center rounded-full border border-outline-variant text-[10px] font-bold">3</span>
              <span className="hidden xs:inline">Confirmed</span>
            </span>
          </div>
          <div className="hidden sm:flex items-center gap-2 text-xs font-label text-on-surface-variant">
            <Clock className="w-3.5 h-3.5 text-primary" />
            <span>Prices and stock checked live</span>
          </div>
        </div>

        <div className="py-4 sm:py-6">
          <span className="text-xs font-label uppercase tracking-widest text-primary font-bold">Authenticated order</span>
          <h1 className="font-headline text-2xl sm:text-4xl text-on-surface font-normal mt-1">
            Checkout & Shipping Details
          </h1>
        </div>

        <form onSubmit={handleSubmitOrder} noValidate className="grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-start">
          <div className="lg:col-span-7 space-y-6 sm:space-y-8 w-full max-w-full">
            <section className="p-4 sm:p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-4">
              <div className="flex items-center gap-3 pb-3 border-b border-surface-container">
                <span className="w-7 h-7 rounded-full bg-primary text-on-primary font-label text-xs font-bold flex items-center justify-center">1</span>
                <div>
                  <h2 className="font-headline text-base sm:text-lg font-medium text-on-surface">Recipient Information</h2>
                  <p className="text-[10px] sm:text-[11px] text-on-surface-variant font-label">Orders are associated with your signed-in account.</p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4">
                <div className="sm:col-span-2">
                  <label htmlFor="fullName" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">Full name</label>
                  <input id="fullName" name="fullName" type="text" autoComplete="name" required maxLength={200} value={formData.fullName} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.fullName)} className={inputClass('fullName')} />
                  <FieldError id="fullName-error">{fieldErrors.fullName}</FieldError>
                </div>
                <div>
                  <label htmlFor="email" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">Account email</label>
                  <input id="email" type="email" value={formData.email} readOnly className={`${inputClass('email')} opacity-70`} />
                  <p className="mt-1 text-[10px] text-on-surface-variant">The current order record stores shipping phone only.</p>
                </div>
                <div>
                  <label htmlFor="phone" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">Shipping phone</label>
                  <input id="phone" name="phone" type="tel" autoComplete="tel" required maxLength={14} pattern="(?:\+91[\s-]?)?[6-9][0-9]{9}" value={formData.phone} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.phone)} className={inputClass('phone')} />
                  <FieldError id="phone-error">{fieldErrors.phone}</FieldError>
                </div>
              </div>
            </section>

            <section className="p-4 sm:p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-4">
              <div className="flex items-center gap-3 pb-3 border-b border-surface-container">
                <span className="w-7 h-7 rounded-full bg-primary text-on-primary font-label text-xs font-bold flex items-center justify-center">2</span>
                <div>
                  <h2 className="font-headline text-base sm:text-lg font-medium text-on-surface">Shipping Destination</h2>
                  <p className="text-[10px] sm:text-[11px] text-on-surface-variant font-label">A six-digit PIN format does not confirm delivery availability.</p>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4">
                <div className="sm:col-span-2">
                  <label htmlFor="address" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">Address (house, apartment, street, locality, landmark)</label>
                  <textarea id="address" name="address" autoComplete="street-address" required maxLength={1000} rows={3} value={formData.address} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.addressLine)} className={inputClass('addressLine')} />
                  <FieldError id="address-error">{fieldErrors.addressLine}</FieldError>
                </div>
                <div>
                  <label htmlFor="city" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">City</label>
                  <input id="city" name="city" type="text" autoComplete="address-level2" required maxLength={100} value={formData.city} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.city)} className={inputClass('city')} />
                  <FieldError id="city-error">{fieldErrors.city}</FieldError>
                </div>
                <div>
                  <label htmlFor="state" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">State</label>
                  <input id="state" name="state" type="text" autoComplete="address-level1" required maxLength={100} value={formData.state} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.state)} className={inputClass('state')} />
                  <FieldError id="state-error">{fieldErrors.state}</FieldError>
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="pincode" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">PIN code</label>
                  <input id="pincode" name="pincode" type="text" inputMode="numeric" autoComplete="postal-code" required maxLength={6} pattern="[1-9][0-9]{5}" value={formData.pincode} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.pincode)} className={`${inputClass('pincode')} sm:w-1/2`} />
                  <FieldError id="pincode-error">{fieldErrors.pincode}</FieldError>
                </div>
              </div>
              <p className="text-[10px] text-on-surface-variant">The state is included in the saved address because the current order model has no separate state field.</p>
            </section>

            <section className="p-4 sm:p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-3">
              <div className="flex items-center gap-3">
                <span className="w-7 h-7 rounded-full bg-primary text-on-primary font-label text-xs font-bold flex items-center justify-center">3</span>
                <div>
                  <h2 className="font-headline text-base sm:text-lg font-medium text-on-surface">Payment</h2>
                  <p className="text-[10px] sm:text-[11px] text-on-surface-variant font-label">No payment method is connected in this stage.</p>
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-surface border border-surface-container text-xs text-on-surface-variant flex items-start gap-2">
                <ShieldCheck className="w-4 h-4 text-primary shrink-0" />
                <p>This creates an unpaid order request only. No card, UPI or banking credentials are requested or collected, and no payment is confirmed.</p>
              </div>
              <p className="text-[10px] text-on-surface-variant">Available poster sizes (A5, A4, A3) and bulk quantity discounts are calculated dynamically from the store database. Frames and mats are not yet enabled for checkout.</p>
            </section>
          </div>

          <aside className="lg:col-span-5 lg:sticky lg:top-[132px] space-y-4 sm:space-y-6 w-full max-w-full">
            <section className="p-4 sm:p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-surface-container">
                <h2 className="font-headline text-lg sm:text-xl text-on-surface font-medium">Order Summary</h2>
                <span className="text-xs font-label font-bold text-primary">{items.length} {items.length === 1 ? 'line' : 'lines'}</span>
              </div>

              <div className="space-y-3 max-h-60 overflow-y-auto pr-1">
                {items.map((item, idx) => {
                  const quotedLine = preview?.items?.[idx];
                  const sizeId = item.selectedSize?.id || 'A4';
                  const unitPrice = quotedLine ? quotedLine.unit_price : item.unitPrice;
                  const lineTotal = quotedLine ? quotedLine.subtotal : (item.lineTotal ?? item.unitPrice * item.quantity);
                  const savings = quotedLine ? Number(quotedLine.bulk_savings || 0) : Number(item.bulkSavings || 0);
                  const tierLabel = quotedLine ? quotedLine.applied_tier_label : item.appliedTierLabel;
                  const pricingMode = quotedLine ? (quotedLine.pricing_mode || 'STANDARD') : (item.pricingMode || 'STANDARD');
                  const groupQty = quotedLine?.global_group_quantity ?? item.globalGroupQuantity;
                  return (
                    <div key={item.cartItemId} className="flex gap-3 py-2 border-b border-surface-container/60 last:border-none">
                      <img src={item.image} alt={item.title} className="w-12 h-16 object-cover rounded-md bg-surface-container shrink-0" />
                      <div className="flex-1 min-w-0">
                        <h3 className="font-headline text-xs sm:text-sm font-medium text-on-surface truncate">{item.title}</h3>
                        <p className="text-[10px] font-label text-on-surface-variant">
                          {sizeId} · Unframed · Qty {item.quantity} · {formatINR(unitPrice)} each
                        </p>
                        {pricingMode === 'SPECIAL' ? (
                          <span className="inline-block mt-0.5 rounded bg-amber-100 text-amber-900 px-1.5 py-0.2 text-[9px] font-label font-bold">
                            Special Fixed Price
                          </span>
                        ) : (
                          tierLabel && tierLabel !== 'Regular price' && (
                            <p className="text-[10px] font-label font-semibold text-primary">
                              Tier: {tierLabel}{groupQty ? ` (${groupQty} mixed ${sizeId})` : ''}
                            </p>
                          )
                        )}
                        {savings > 0 && (
                          <p className="text-[10px] font-label font-bold text-emerald-700">
                            Bulk savings: {formatINR(savings)}
                          </p>
                        )}
                      </div>
                      <div className="text-right shrink-0 text-xs font-label font-semibold text-on-surface">
                        {formatINR(lineTotal)}
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="pt-3 border-t border-surface-container min-h-24">
                {isLoadingPreview && (
                  <p className="text-xs text-on-surface-variant flex items-center gap-2"><RefreshCw className="w-3.5 h-3.5 animate-spin" />Checking current prices and stock…</p>
                )}
                {!isLoadingPreview && previewError && (
                  <div className="p-3 rounded-xl bg-error/10 border border-error/20 text-xs text-error flex items-start gap-2" role="alert">
                    <AlertCircle className="w-4 h-4 shrink-0" />
                    <span>{previewError}</span>
                    {recoveryError && (
                      <button
                        type="button"
                        onClick={() => { setRecoveryError(''); setRecoveredAttemptKey(''); }}
                        className="ml-auto underline"
                      >
                        Retry
                      </button>
                    )}
                  </div>
                )}
                {!isLoadingPreview && preview && (
                  <>
                    <div className="space-y-1.5 text-xs font-label text-on-surface-variant">
                      <div className="flex justify-between"><span>Subtotal</span><span>{formatINR(preview.subtotal)}</span></div>
                      {Number(preview.bulk_savings) > 0 && (
                        <div className="flex justify-between text-emerald-700 font-semibold">
                          <span>Bulk pricing savings included</span>
                          <span>{formatINR(preview.bulk_savings)}</span>
                        </div>
                      )}
                      {Number(preview.discount) > 0 && <div className="flex justify-between"><span>Coupon ({preview.coupon_code})</span><span>-{formatINR(preview.discount)}</span></div>}
                      <div className="flex justify-between"><span>Shipping</span><span>{formatINR(preview.shipping_charge)}</span></div>
                      <div className="pt-2 border-t border-surface-container flex justify-between items-baseline text-on-surface">
                        <span className="font-headline text-base font-semibold">Total due later</span>
                        <span className="font-headline text-xl sm:text-2xl font-bold text-primary">{formatINR(preview.total_amount)}</span>
                      </div>
                    </div>
                    <label className="mt-3 flex items-start gap-2 text-[11px] text-on-surface-variant cursor-pointer">
                      <input type="checkbox" checked={reviewedQuote} onChange={(event) => setReviewedQuote(event.target.checked)} className="mt-0.5 accent-primary" />
                      <span>I have reviewed the current server-calculated prices, discount and shipping charge.</span>
                    </label>
                  </>
                )}
                {!isLoadingPreview && !preview && !previewError && (
                  <p className="text-xs text-on-surface-variant">A live server quote is required before an order can be placed.</p>
                )}
              </div>

              <div
                ref={termsSectionRef}
                className={`rounded-xl border p-3.5 transition-all ${
                  termsError
                    ? 'border-error bg-error/5 ring-2 ring-error/20'
                    : 'border-surface-container bg-surface'
                }`}
              >
                <label
                  htmlFor="checkout-terms-accepted"
                  className="flex items-start gap-2.5 text-xs text-on-surface cursor-pointer select-none"
                >
                  <input
                    ref={termsCheckboxRef}
                    id="checkout-terms-accepted"
                    type="checkbox"
                    checked={termsAccepted}
                    onChange={(event) => {
                      const checked = event.target.checked;
                      setTermsAccepted(checked);
                      if (checked) {
                        setTermsError('');
                        setSubmitError('');
                      }
                    }}
                    aria-invalid={Boolean(termsError)}
                    aria-describedby="checkout-terms-helper checkout-terms-error"
                    className="mt-0.5 h-4 w-4 accent-primary shrink-0 rounded cursor-pointer"
                  />
                  <span className="leading-relaxed">
                    I have read and agree to the PeekPage{' '}
                    <a
                      href="/terms-and-conditions"
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={(event) => event.stopPropagation()}
                      className="font-semibold text-primary underline hover:text-primary-hover"
                    >
                      Terms &amp; Conditions
                    </a>
                    .
                  </span>
                </label>
                <p id="checkout-terms-helper" className="mt-1.5 pl-6 text-[11px] text-on-surface-variant">
                  Please review our Terms &amp; Conditions before confirming your purchase.
                </p>
                {termsError && (
                  <p id="checkout-terms-error" className="mt-1.5 pl-6 text-[11px] font-semibold text-error flex items-center gap-1.5" role="alert">
                    <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                    <span>{termsError}</span>
                  </p>
                )}
              </div>

              {submitError && submitError !== termsError && (
                <div className="p-3 rounded-xl bg-error/10 border border-error/20 text-xs text-error flex items-start gap-2" role="alert">
                  <AlertCircle className="w-4 h-4 shrink-0" />{submitError}
                </div>
              )}

              <button
                type="submit"
                disabled={isSubmitting || isLoadingPreview || !preview || !reviewedQuote}
                aria-disabled={!termsAccepted}
                className={`btn-atelier-cta w-full py-3.5 sm:py-4 rounded-xl font-label text-xs sm:text-sm font-bold tracking-wider flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 ${!termsAccepted ? 'opacity-90' : ''}`}
              >
                {isSubmitting ? <><RefreshCw className="w-4 h-4 animate-spin" /><span>Saving Order Securely…</span></> : <><Lock className="w-4 h-4" /><span>Place Order</span></>}
              </button>
              <p className="text-[10px] text-on-surface-variant text-center leading-relaxed">
                Stock is rechecked and deducted only if the transaction commits successfully. View our{' '}
                <Link to="/privacy-policy" className="text-primary hover:underline">Privacy Policy</Link>,{' '}
                <Link to="/terms-and-conditions" className="text-primary hover:underline">Terms</Link>,{' '}
                <Link to="/shipping-policy" className="text-primary hover:underline">Shipping (₹69)</Link>, and{' '}
                <Link to="/return-refund-policy" className="text-primary hover:underline">Return &amp; Refund Policy</Link>.
              </p>
              {preview && <p className="text-[10px] text-secondary flex items-center justify-center gap-1"><CheckCircle2 className="w-3 h-3" />Current quote verified by the store API</p>}
            </section>
          </aside>
        </form>
      </div>
    </div>
  );
}
