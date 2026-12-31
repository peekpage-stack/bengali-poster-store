import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, CheckCircle2, ChevronDown, ChevronUp, Clock, Layers, Lock, Minus, Plus, RefreshCw, ShieldCheck, Tag, Trash2, X, Zap } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import { useShipping } from '../context/ShippingContext';
import OrderTruckOverlay from '../components/OrderTruckOverlay';
import BulkDiscountProgress from '../components/BulkDiscountProgress';
import CelebrationOverlay from '../components/CelebrationOverlay';
import apiClient, { addressesApi, getApiErrorMessage, ordersApi, paymentsApi, productsApi } from '../services/api';
import { getAvailableSizeOptions } from '../utils/posterPricing';
import { startRazorpayCheckout } from '../utils/startRazorpayCheckout';
import {
  getSessionStorage,
  readStoredValue,
  removeStoredValue,
  writeStoredValue,
} from '../utils/customerStorage';

const formatINR = (amount) => `₹${Number(amount).toFixed(2)}`;
const getAttemptStorageKey = (userId, isBuyNow = false) => (
  isBuyNow
    ? `peekpage_checkout_attempt_buynow_user_${userId}`
    : `peekpage_checkout_attempt_user_${userId}`
);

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
    if (line.product_type === 'MERCHANDISE' && line.merchandise_product) {
      const merchItem = remaining.find((candidate) => (
        candidate.productType === 'MERCHANDISE'
        && Number(candidate.merchandiseProductId) === Number(line.merchandise_product)
        && Number(candidate.merchandiseVariantId || 0) === Number(line.merchandise_variant || 0)
      ));
      if (merchItem) snapshot.push({ ...merchItem, quantity: line.quantity });
      return;
    }
    if (line.is_bundle && line.bundle_collection_id) {
      const bundleItem = remaining.find((candidate) => (
        Boolean(candidate.isBundle)
        && Number(candidate.bundleCollectionId || candidate.collectionId) === Number(line.bundle_collection_id)
        && (candidate.selectedSize?.id || 'A4') === line.size
        && Boolean(candidate.isFramed) === Boolean(line.is_framed)
      ));
      if (bundleItem) snapshot.push({ ...bundleItem, quantity: line.quantity });
      return;
    }
    const frameId = line.frame_type === 'None' ? 'unframed' : line.frame_type;
    const item = remaining.find((candidate) => (
      !candidate.isBundle
      && Number(candidate.id) === Number(line.poster)
      && (candidate.selectedSize?.id || 'A4') === line.size
      && Boolean(candidate.isFramed) === Boolean(line.is_framed)
      && (candidate.selectedFrame?.id || 'unframed') === frameId
      && Number(candidate.collectionId || 0) === Number(line.collection_id || 0)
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
    items: allCartItems,
    selectedItems,
    selectedSizeGroups,
    checkoutSession,
    buyNowItems,
    buyNowSizeGroups,
    clearBuyNowSession,
    updateBuyNowQuantity,
    updateBuyNowSize,
    updateBuyNowFrame,
    removeBuyNowItem,
    coupon,
    applyCoupon,
    removeCoupon,
    updateQuantity,
    updateSize,
    updateItemFrame,
    removeFromCart,
    celebration,
    triggerCelebration,
    removeOrderedItems,
    removeCouponIfMatches,
    cartReady,
  } = useCart();
  const { deliveryChargeLabel, ready: shippingReady } = useShipping();

  const isBuyNowMode = checkoutSession?.mode === 'buy_now' && Array.isArray(buyNowItems) && buyNowItems.length > 0;
  const items = isBuyNowMode ? buyNowItems : selectedItems;
  const activeSizeGroups = isBuyNowMode ? buyNowSizeGroups : selectedSizeGroups;
  const unselectedCartCount = isBuyNowMode
    ? allCartItems.length
    : Math.max(0, allCartItems.length - selectedItems.length);
  const handleUpdateQty = isBuyNowMode ? updateBuyNowQuantity : updateQuantity;
  const handleUpdateSize = isBuyNowMode ? updateBuyNowSize : updateSize;
  const handleUpdateFrame = isBuyNowMode ? updateBuyNowFrame : updateItemFrame;
  const handleRemoveItem = isBuyNowMode ? removeBuyNowItem : removeFromCart;
  const [checkoutCouponInput, setCheckoutCouponInput] = useState('');
  const [checkoutCouponError, setCheckoutCouponError] = useState('');
  const [checkingCoupon, setCheckingCoupon] = useState(false);
  const [expandedBundles, setExpandedBundles] = useState(() => new Set());
  const [confirmRemoveItem, setConfirmRemoveItem] = useState(null);
  const [frameUpdatingId, setFrameUpdatingId] = useState(null);
  const { user, isAuthenticated, loading: authLoading } = useAuth();

  const [formData, setFormData] = useState({
    fullName: '',
    phone: '',
    email: '',
    alternatePhone: '',
    houseFlat: '',
    address: '',
    landmark: '',
    city: '',
    district: '',
    state: '',
    pincode: '',
    addressType: 'HOME',
  });
  const [savedAddresses, setSavedAddresses] = useState([]);
  const [addrMaxLimit, setAddrMaxLimit] = useState(3);
  const [selectedAddressId, setSelectedAddressId] = useState(null); // null = enter new address
  const [saveNewAddress, setSaveNewAddress] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [preview, setPreview] = useState(null);
  const [previewError, setPreviewError] = useState('');
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);
  const [previewVersion, setPreviewVersion] = useState(0);
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [termsError, setTermsError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [truckStage, setTruckStage] = useState(null); // null | 'processing' | 'confirmed'
  const [confirmedOrderId, setConfirmedOrderId] = useState(null);
  const [submitError, setSubmitError] = useState('');
  const [paymentConfig, setPaymentConfig] = useState({ cod_enabled: true, prepaid_enabled: true, loaded: false });
  const [selectedPaymentMethod, setSelectedPaymentMethod] = useState('RAZORPAY');
  const [recoveredAttemptKey, setRecoveredAttemptKey] = useState('');

  useEffect(() => {
    let active = true;
    paymentsApi.getConfiguration()
      .then((cfg) => {
        if (!active) return;
        const codOn = Boolean(cfg?.cod_enabled);
        const prepaidOn = Boolean(cfg?.prepaid_enabled);
        setPaymentConfig({ cod_enabled: codOn, prepaid_enabled: prepaidOn, loaded: true });
        setSelectedPaymentMethod((prev) => {
          if (prev === 'RAZORPAY' && prepaidOn) return 'RAZORPAY';
          if (prev === 'COD' && codOn) return 'COD';
          if (prepaidOn) return 'RAZORPAY';
          if (codOn) return 'COD';
          return '';
        });
      })
      .catch(() => {
        if (active) setPaymentConfig((prev) => ({ ...prev, loaded: true }));
      });
    return () => { active = false; };
  }, []);
  const [recoveryError, setRecoveryError] = useState('');
  const [pendingRazorpayOrder, setPendingRazorpayOrder] = useState(null);
  const termsSectionRef = useRef(null);
  const termsCheckboxRef = useRef(null);
  const attemptKeysRef = useRef(new Map());
  const removeActionsRef = useRef({ removeOrderedItems, clearBuyNowSession, removeCouponIfMatches, isBuyNowMode });
  removeActionsRef.current = { removeOrderedItems, clearBuyNowSession, removeCouponIfMatches, isBuyNowMode };
  const attemptStorageKey = user?.id ? getAttemptStorageKey(user.id, isBuyNowMode) : '';
  const attemptKey = attemptStorageKey
    ? (readStoredValue(getSessionStorage(), attemptStorageKey) || attemptKeysRef.current.get(attemptStorageKey))
    : '';
  const recoveryPending = Boolean(
    attemptKey && attemptKey !== recoveredAttemptKey && !recoveryError
  );

  const checkoutItems = useMemo(() => items.map((item) => {
    if (item.productType === 'MERCHANDISE') {
      return {
        product_type: 'MERCHANDISE',
        poster_id: null,
        merchandise_product_id: Number(item.merchandiseProductId),
        merchandise_variant_id: item.merchandiseVariantId ? Number(item.merchandiseVariantId) : null,
        size: item.variantLabel || 'Standard',
        is_framed: false,
        frame_type: 'None',
        mat_type: 'none',
        quantity: Number(item.quantity) || 1,
      };
    }
    if (item.isBundle && (item.bundleCollectionId || item.collectionId)) {
      return {
        product_type: 'COLLECTION',
        poster_id: null,
        bundle_collection_id: Number(item.bundleCollectionId || item.collectionId),
        is_bundle: true,
        size: item.selectedSize?.id || 'A4',
        is_framed: Boolean(item.isFramed),
        frame_type: item.isFramed ? (item.selectedFrame?.name || 'Standard Frame') : 'None',
        mat_type: 'none',
        quantity: Number(item.quantity) || 1,
      };
    }
    return {
    product_type: 'POSTER',
    poster_id: Number(item.id),
    size: item.selectedSize?.id || 'A4',
    is_framed: Boolean(item.isFramed),
    frame_type: item.isFramed
      ? (item.selectedFrame?.name || item.selectedFrame?.id || 'Standard Frame')
      : (item.selectedFrame?.id === 'unframed' ? 'None' : (item.selectedFrame?.id || 'None')),
    mat_type: item.selectedMat?.id || 'none',
    custom_option_id: item.customOptionId ?? null,
    collection_id: item.collectionId ?? null,
    collection_option_name: item.collectionOptionName || '',
    quantity: Number(item.quantity),
  };
  }), [items]);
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
    if (!isAuthenticated) return;
    let active = true;
    addressesApi.list()
      .then((data) => {
        if (!active) return;
        const list = Array.isArray(data?.results) ? data.results : [];
        setSavedAddresses(list);
        if (data?.max_limit) setAddrMaxLimit(data.max_limit);
        const def = list.find((a) => a.is_default) || list[0];
        if (def) setSelectedAddressId(def.id);
      })
      .catch(() => {});
    return () => { active = false; };
  }, [isAuthenticated]);

  useEffect(() => {
    if (!isAuthenticated || !cartReady || !attemptKey || attemptKey === recoveredAttemptKey) {
      return undefined;
    }

    let active = true;
    ordersApi.recoverOrder(attemptKey)
      .then((order) => {
        if (!active) return;
        const payStatus = String(order.payment_status || '').toUpperCase();
        const isConfirmedOrder = order.payment_method === 'COD' || ['PAID', 'CAPTURED', 'AUTHORIZED'].includes(payStatus);
        if (!isConfirmedOrder) {
          // Never clear cart or Buy Now session for an unpaid/failed/cancelled Razorpay order!
          setRecoveredAttemptKey(attemptKey);
          setPendingRazorpayOrder({
            id: order.id,
            order_number: order.order_number,
            full_name: order.full_name,
            phone: order.phone,
            payment_method: order.payment_method,
            signature: null, // Only reuse on explicit same-session retry if user didn't change details
          });
          setSubmitError(
            'A previous online payment attempt for this checkout is still pending. Review your details and click Pay Securely to retry or continue.'
          );
          return;
        }
        if (removeActionsRef.current.isBuyNowMode) {
          removeActionsRef.current.clearBuyNowSession();
        } else {
          const orderedSnapshot = getOrderedCartSnapshot(order, items);
          removeActionsRef.current.removeOrderedItems(orderedSnapshot);
        }
        removeActionsRef.current.removeCouponIfMatches(order.coupon_code || '');
        removeStoredValue(getSessionStorage(), attemptStorageKey);
        attemptKeysRef.current.delete(attemptStorageKey);
        navigate(`/order-confirmation/${encodeURIComponent(order.order_number || order.id)}`, { replace: true });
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
    setTermsAccepted(false);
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

  const handleApplyCouponInSummary = async () => {
    const code = checkoutCouponInput.trim().toUpperCase();
    if (!code) {
      setCheckoutCouponError('Please enter a coupon code.');
      return;
    }
    setCheckoutCouponError('');
    setCheckingCoupon(true);
    try {
      const testQuote = await ordersApi.previewCheckout({
        items: checkoutItems,
        coupon_code: code,
      });
      applyCoupon(code);
      setPreview(testQuote);
      setCheckoutCouponInput('');
      const savedAmt = Number(testQuote?.discount || 0);
      triggerCelebration(
        'coupon',
        savedAmt > 0
          ? `Coupon ${code} applied! You saved ${formatINR(savedAmt)}!`
          : `Coupon ${code} applied!`
      );
    } catch (err) {
      setCheckoutCouponError(getApiErrorMessage(err) || 'This coupon cannot be applied to your order.');
    } finally {
      setCheckingCoupon(false);
    }
  };

  const handleToggleItemFrame = async (item, wantFramed) => {
    if (Boolean(item.isFramed) === wantFramed || item.isBundle) return;
    setFrameUpdatingId(item.cartItemId);
    try {
      const opts = await productsApi.getPurchaseOptions(item.id, item.collectionId || null);
      const szId = item.selectedSize?.id || 'A4';
      const szEntry = (opts?.sizes || []).find((s) => String(s.size).toUpperCase() === String(szId).toUpperCase());
      if (wantFramed && szEntry && !szEntry.allow_framed) {
        setSubmitError(`Framed option is unavailable for "${item.title}" in ${szId}.`);
        return;
      }
      if (!wantFramed && szEntry && !szEntry.allow_unframed) {
        setSubmitError(`Unframed option is unavailable for "${item.title}" in ${szId}.`);
        return;
      }
      const nextPrice = szEntry
        ? Number(wantFramed ? szEntry.framed_price : szEntry.unframed_price)
        : null;
      handleUpdateFrame(item.cartItemId, {
        isFramed: wantFramed,
        frameName: szEntry?.frame_type_name || opts?.default_frame_type || 'Standard Frame',
        framePrice: wantFramed ? Number(szEntry?.frame_price || 0) : 0,
        unitPriceOverride: nextPrice,
        imageOverride: wantFramed ? (opts?.framed_image_url || item.framedImage || null) : (opts?.image_url || null),
      });
    } catch {
      handleUpdateFrame(item.cartItemId, {
        isFramed: wantFramed,
        frameName: 'Standard Frame',
      });
    } finally {
      setFrameUpdatingId(null);
    }
  };

  const handleSubmitOrder = async (event) => {
    event.preventDefault();
    if (isSubmitting) return;
    setSubmitError('');
    const usingSavedAddress = Boolean(selectedAddressId);
    const errors = usingSavedAddress ? {} : validateShipping(formData);
    setFieldErrors(errors);
    if (Object.keys(errors).length) return;

    if (!items.length) {
      setSubmitError('Your cart is empty. Add a poster before checking out.');
      return;
    }
    if (!preview) {
      setSubmitError('A live server quote is required before placing your order.');
      return;
    }
    if (!termsAccepted) {
      const msg = 'Please review and accept the purchase confirmation before proceeding.';
      setTermsError(msg);
      setSubmitError(msg);
      termsSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      termsCheckboxRef.current?.focus();
      return;
    }
    setTermsError('');

    if (!paymentConfig.cod_enabled && !paymentConfig.prepaid_enabled) {
      setSubmitError('Orders cannot be placed right now because all payment methods are temporarily unavailable.');
      return;
    }
    if (!selectedPaymentMethod) {
      setSubmitError('Please select an available payment method before placing your order.');
      return;
    }

    const payload = usingSavedAddress
      ? {
          saved_address_id: selectedAddressId,
          coupon_code: coupon || '',
          payment_method: selectedPaymentMethod,
          expected_total: preview.total_amount,
          terms_accepted: true,
          items: checkoutItems,
        }
      : {
          save_address: Boolean(saveNewAddress && savedAddresses.length < addrMaxLimit),
          full_name: formData.fullName.trim(),
          phone: formData.phone.trim(),
          alternate_phone: formData.alternatePhone.trim(),
          house_flat: formData.houseFlat.trim(),
          address: formData.address.trim(),
          landmark: formData.landmark.trim(),
          city: formData.city.trim(),
          district: formData.district.trim(),
          state: formData.state.trim(),
          pincode: formData.pincode.trim(),
          country: 'India',
          address_type: formData.addressType || 'HOME',
          coupon_code: coupon || '',
          payment_method: selectedPaymentMethod,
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
    const retrySignature = JSON.stringify({
      payload,
      attemptStorageKey,
    });
    try {
      const canReusePending = (
        selectedPaymentMethod === 'RAZORPAY'
        && pendingRazorpayOrder?.id
        && pendingRazorpayOrder.signature === retrySignature
      );
      let order = canReusePending ? pendingRazorpayOrder : null;
      if (!order) {
        // If user edited details after a cancelled/failed Razorpay attempt, generate a fresh idempotency key
        if (pendingRazorpayOrder?.id && pendingRazorpayOrder.signature !== retrySignature) {
          idempotencyKey = window.crypto.randomUUID();
          writeStoredValue(storage, attemptStorageKey, idempotencyKey);
          attemptKeysRef.current.set(attemptStorageKey, idempotencyKey);
        }
        order = await ordersApi.createOrder(payload, idempotencyKey);
      }
      if (order?.id === undefined || order?.id === null) {
        throw new Error('The server response did not contain an order ID. Your cart has been kept.');
      }

      // Cash on Delivery (COD): skip Razorpay checkout and navigate straight to confirmation
      if (selectedPaymentMethod === 'COD' || order.payment_method === 'COD') {
        setPendingRazorpayOrder(null);
        setConfirmedOrderId(order.id);
        setTruckStage('confirmed');
        if (isBuyNowMode) {
          clearBuyNowSession();
        } else {
          removeOrderedItems(submittedItems);
        }
        removeCouponIfMatches(coupon || '');
        removeStoredValue(storage, attemptStorageKey);
        attemptKeysRef.current.delete(attemptStorageKey);
        setIsSubmitting(false);
        setTimeout(() => {
          setTruckStage(null);
          navigate(`/order-confirmation/${encodeURIComponent(order.order_number || order.id)}`, { replace: true });
        }, 950);
        return;
      }

      setPendingRazorpayOrder({
        id: order.id,
        order_number: order.order_number,
        full_name: order.full_name,
        phone: order.phone,
        payment_method: order.payment_method || 'RAZORPAY',
        signature: retrySignature,
      });

      const customerName = usingSavedAddress
        ? (order.full_name || user?.fullName || user?.name || '')
        : (formData.fullName.trim() || user?.fullName || '');
      const customerContact = usingSavedAddress
        ? (order.phone || user?.phone || '')
        : (formData.phone.trim() || user?.phone || '');

      await startRazorpayCheckout({
        api: apiClient,
        dbOrderId: order.id,
        customer: {
          name: customerName,
          email: user?.email || '',
          contact: customerContact,
        },
        onSuccess: (verifyData) => {
          const verifiedPaid = ['paid', 'already_paid'].includes(String(verifyData?.status || '').toLowerCase());
          // Clear checkout session only after server verification confirms payment (or authorized awaiting webhook capture)
          setPendingRazorpayOrder(null);
          setConfirmedOrderId(order.id);
          setTruckStage(verifiedPaid ? 'confirmed' : null);
          if (verifiedPaid) {
            if (isBuyNowMode) {
              clearBuyNowSession();
            } else {
              removeOrderedItems(submittedItems);
            }
            removeCouponIfMatches(coupon || '');
            removeStoredValue(storage, attemptStorageKey);
            attemptKeysRef.current.delete(attemptStorageKey);
            setIsSubmitting(false);
            setTimeout(() => {
              setTruckStage(null);
              navigate(`/order-confirmation/${encodeURIComponent(order.order_number || order.id)}`, { replace: true });
            }, 950);
          } else {
            // Payment is authorized / awaiting Razorpay webhook capture confirmation (no polling!)
            setIsSubmitting(false);
            navigate(`/order-confirmation/${encodeURIComponent(order.order_number || order.id)}`, { replace: true });
          }
        },
        onFailure: (payError) => {
          setTruckStage(null);
          setConfirmedOrderId(null);
          setIsSubmitting(false);
          setSubmitError(
            payError?.response
              ? getApiErrorMessage(payError)
              : (payError?.message || 'Payment could not be completed. Your cart has been kept — click Pay Securely to retry.')
          );
        },
        onDismiss: () => {
          setTruckStage(null);
          setConfirmedOrderId(null);
          setIsSubmitting(false);
          setSubmitError('Payment cancelled. Your items are still safe — click Pay Securely to retry payment on the same order.');
        },
      });
    } catch (error) {
      setTruckStage(null);
      setConfirmedOrderId(null);
      const changedPreview = error?.response?.data?.preview;
      if (changedPreview) {
        setPreview(changedPreview);
        setTermsAccepted(false);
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

  if (truckStage === 'confirmed' && items.length === 0) {
    return (
      <div className="min-h-screen py-24 flex items-center justify-center bg-surface">
        <OrderTruckOverlay stage={truckStage} orderId={confirmedOrderId} />
      </div>
    );
  }

  if (items.length === 0) {
    if (!isBuyNowMode && allCartItems.length > 0) {
      return (
        <div className="min-h-screen py-20 bg-surface flex items-center justify-center">
          <div className="text-center space-y-4 p-8 bg-surface-container-low rounded-2xl border border-surface-container max-w-md mx-4">
            <h2 className="font-headline text-2xl text-on-surface">No Items Selected for Checkout</h2>
            <p className="text-xs text-on-surface-variant leading-relaxed">
              You have {allCartItems.length} item{allCartItems.length === 1 ? '' : 's'} in your cart, but none are currently selected for checkout.
            </p>
            <Link to="/cart" className="inline-block px-6 py-2.5 rounded-xl bg-primary text-on-primary text-xs font-label font-semibold">
              Return to Cart &amp; Select Items
            </Link>
          </div>
        </div>
      );
    }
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
      <div className="atelier-container">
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

        <div className="py-4 sm:py-6 flex flex-wrap items-end justify-between gap-3">
          <div>
            <span className="text-xs font-label uppercase tracking-widest text-primary font-bold">
              {isBuyNowMode ? 'Express Buy Now' : 'Authenticated order'}
            </span>
            <h1 className="font-headline text-2xl sm:text-4xl text-on-surface font-normal mt-1">
              Checkout &amp; Shipping Details
            </h1>
          </div>
          {isBuyNowMode && (
            <div className="flex flex-wrap items-center gap-2 rounded-xl border border-primary/30 bg-primary/8 px-3.5 py-2 text-xs font-label text-on-surface">
              <Zap className="h-3.5 w-3.5 text-primary shrink-0" />
              <span>
                Buying this item directly
                {unselectedCartCount > 0
                  ? ` · ${unselectedCartCount} cart item${unselectedCartCount === 1 ? '' : 's'} remain untouched`
                  : ''}
              </span>
              <button
                type="button"
                onClick={() => {
                  clearBuyNowSession();
                  navigate(allCartItems.length > 0 ? '/cart' : '/shop');
                }}
                className="ml-1 font-bold text-primary underline hover:text-ink"
              >
                Cancel
              </button>
            </div>
          )}
          {!isBuyNowMode && unselectedCartCount > 0 && (
            <div className="flex flex-wrap items-center gap-2 rounded-xl border border-surface-container bg-surface-container-low px-3.5 py-2 text-xs font-label text-on-surface-variant">
              <span>
                Checking out <strong className="text-on-surface">{selectedItems.length} of {allCartItems.length}</strong> cart item{allCartItems.length === 1 ? '' : 's'} · {unselectedCartCount} stay{unselectedCartCount === 1 ? 's' : ''} safely in your cart.
              </span>
              <Link to="/cart" className="font-bold text-primary underline hover:text-ink">
                Edit selection
              </Link>
            </div>
          )}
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
                  <p className="text-[10px] sm:text-[11px] text-on-surface-variant font-label">Choose a saved address or enter a new delivery destination.</p>
                </div>
              </div>

              {savedAddresses.length > 0 && (
                <div className="space-y-2">
                  <span className="block text-[10px] uppercase font-label font-bold text-on-surface">
                    Saved Addresses ({savedAddresses.length}/{addrMaxLimit})
                  </span>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {savedAddresses.map((addr) => {
                      const active = selectedAddressId === addr.id;
                      return (
                        <button
                          key={addr.id}
                          type="button"
                          onClick={() => { setSelectedAddressId(addr.id); setFieldErrors({}); }}
                          className={`rounded-xl border p-3 text-left text-xs transition-all ${
                            active
                              ? 'border-primary bg-primary/8 ring-1 ring-primary'
                              : 'border-surface-container bg-surface hover:border-primary/40'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-semibold text-on-surface">{addr.full_name}</span>
                            <span className="rounded bg-surface-container px-1.5 py-0.5 text-[9px] font-bold uppercase">{addr.address_type}</span>
                          </div>
                          <p className="text-[11px] text-on-surface-variant mt-0.5">{addr.formatted_address || addr.street_area}</p>
                          <p className="text-[11px] text-on-surface-variant">{addr.city}, {addr.state} - {addr.pincode}</p>
                          <p className="text-[10px] text-on-surface-variant">{addr.phone}</p>
                        </button>
                      );
                    })}
                    <button
                      type="button"
                      onClick={() => setSelectedAddressId(null)}
                      className={`rounded-xl border border-dashed p-3 text-left text-xs transition-all ${
                        selectedAddressId === null
                          ? 'border-primary bg-primary/8 ring-1 ring-primary'
                          : 'border-outline-variant bg-surface hover:border-primary/40'
                      }`}
                    >
                      <span className="font-semibold text-primary block">+ Use a Different Address</span>
                      <span className="text-[11px] text-on-surface-variant">Does not overwrite your saved addresses</span>
                    </button>
                  </div>
                </div>
              )}

              {selectedAddressId === null && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4 pt-1">
                  <div>
                    <label htmlFor="houseFlat" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">House / Flat (optional)</label>
                    <input id="houseFlat" name="houseFlat" type="text" value={formData.houseFlat} onChange={handleInputChange} className={inputClass('houseFlat')} />
                  </div>
                  <div>
                    <label htmlFor="landmark" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">Landmark (optional)</label>
                    <input id="landmark" name="landmark" type="text" value={formData.landmark} onChange={handleInputChange} className={inputClass('landmark')} />
                  </div>
                  <div className="sm:col-span-2">
                    <label htmlFor="address" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">Street / Area Address *</label>
                    <textarea id="address" name="address" autoComplete="street-address" required maxLength={1000} rows={3} value={formData.address} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.addressLine)} className={inputClass('addressLine')} />
                    <FieldError id="address-error">{fieldErrors.addressLine}</FieldError>
                  </div>
                  <div>
                    <label htmlFor="city" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">City *</label>
                    <input id="city" name="city" type="text" autoComplete="address-level2" required maxLength={100} value={formData.city} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.city)} className={inputClass('city')} />
                    <FieldError id="city-error">{fieldErrors.city}</FieldError>
                  </div>
                  <div>
                    <label htmlFor="state" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">State *</label>
                    <input id="state" name="state" type="text" autoComplete="address-level1" required maxLength={100} value={formData.state} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.state)} className={inputClass('state')} />
                    <FieldError id="state-error">{fieldErrors.state}</FieldError>
                  </div>
                  <div>
                    <label htmlFor="pincode" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">PIN code *</label>
                    <input id="pincode" name="pincode" type="text" inputMode="numeric" autoComplete="postal-code" required maxLength={6} pattern="[1-9][0-9]{5}" value={formData.pincode} onChange={handleInputChange} aria-invalid={Boolean(fieldErrors.pincode)} className={inputClass('pincode')} />
                    <FieldError id="pincode-error">{fieldErrors.pincode}</FieldError>
                  </div>
                  <div>
                    <label htmlFor="addressType" className="block text-[10px] sm:text-[11px] uppercase font-label font-bold text-on-surface mb-1">Address Type</label>
                    <select id="addressType" name="addressType" value={formData.addressType} onChange={handleInputChange} className={inputClass('addressType')}>
                      <option value="HOME">Home</option>
                      <option value="WORK">Work</option>
                      <option value="OTHER">Other</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="flex items-center gap-2 text-xs text-on-surface-variant cursor-pointer">
                      <input
                        type="checkbox"
                        disabled={savedAddresses.length >= addrMaxLimit}
                        checked={saveNewAddress && savedAddresses.length < addrMaxLimit}
                        onChange={(e) => setSaveNewAddress(e.target.checked)}
                        className="accent-primary"
                      />
                      <span>
                        {savedAddresses.length >= addrMaxLimit
                          ? `Address book full (${addrMaxLimit}/${addrMaxLimit} saved). This order will still use the entered address.`
                          : `Save this address to my address book (${savedAddresses.length}/${addrMaxLimit} used)`}
                      </span>
                    </label>
                  </div>
                </div>
              )}
            </section>

            <section className="p-4 sm:p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-3">
              <div className="flex items-center gap-3">
                <span className="w-7 h-7 rounded-full bg-primary text-on-primary font-label text-xs font-bold flex items-center justify-center">3</span>
                <div>
                  <h2 className="font-headline text-base sm:text-lg font-medium text-on-surface">Payment</h2>
                  <p className="text-[10px] sm:text-[11px] text-on-surface-variant font-label">Choose Prepaid (Razorpay) or Cash on Delivery in the Order Summary.</p>
                </div>
              </div>
              <div className="p-3.5 rounded-xl bg-surface border border-surface-container text-xs text-on-surface-variant flex items-start gap-2">
                <ShieldCheck className="w-4 h-4 text-primary shrink-0" />
                <p>Online payments are processed securely through Razorpay Checkout with server-side signature verification. Cash on Delivery is available when enabled by the store administrator.</p>
              </div>
              <p className="text-[10px] text-on-surface-variant">Available poster sizes, frame options, collection bundles, and bulk quantity discounts are calculated dynamically from the store database.</p>
            </section>
          </div>

          <aside className="lg:col-span-5 lg:sticky lg:top-[132px] space-y-4 sm:space-y-6 w-full max-w-full">
            <section className="relative p-4 sm:p-6 rounded-2xl bg-surface-container-low border border-surface-container space-y-4">
              <CelebrationOverlay
                triggerKey={celebration?.key}
                type={celebration?.type || 'coupon'}
                message={celebration?.message || ''}
              />
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-surface-container">
                <div>
                  <h2 className="font-headline text-lg sm:text-xl text-on-surface font-medium">Expanded Order Summary</h2>
                  <p className="text-[10px] font-label text-on-surface-variant">
                    {items.length} selected {items.length === 1 ? 'item' : 'items'} · Unselected bag items remain saved in your Bag
                  </p>
                </div>
                <div className="flex items-center gap-2 text-[11px] font-label">
                  <Link to="/cart" className="font-semibold text-primary hover:underline">Back to Bag</Link>
                  <span className="text-outline-variant">·</span>
                  <Link to="/shop" className="text-on-surface-variant hover:text-primary">Shop</Link>
                </div>
              </div>

              <BulkDiscountProgress sizeGroups={activeSizeGroups} compact />

              <div className="space-y-3 max-h-[520px] overflow-y-auto pr-1">
                {items.map((item, idx) => {
                  const quotedLine = preview?.items?.[idx];
                  const isMerch = item.productType === 'MERCHANDISE' || Boolean(item.merchandiseProductId);
                  const sizeId = item.selectedSize?.id || 'A4';
                  const isBundle = Boolean(item.isBundle);
                  const isBundleOpen = expandedBundles.has(item.cartItemId);
                  const sizeOptions = (isBundle || isMerch) ? [] : getAvailableSizeOptions(item);
                  const unitPrice = quotedLine ? Number(quotedLine.unit_price) : Number(item.unitPrice || 0);
                  const mrpUnit = quotedLine?.mrp_unit_price !== undefined
                    ? Number(quotedLine.mrp_unit_price)
                    : Number(isMerch ? item.originalPrice : (!item.isFramed ? item.mrp : 0)) || 0;
                  const showItemMrp = mrpUnit > unitPrice + 0.009;
                  const itemMrpPct = showItemMrp ? Math.max(0, Math.round(((mrpUnit - unitPrice) / mrpUnit) * 100)) : 0;
                  const lineTotal = quotedLine ? quotedLine.subtotal : (item.lineTotal ?? item.unitPrice * item.quantity);
                  const itemProdDisc = quotedLine?.product_discount !== undefined
                    ? Number(quotedLine.product_discount)
                    : (showItemMrp ? (mrpUnit - unitPrice) * item.quantity : 0);
                  const savings = quotedLine ? Number(quotedLine.bulk_savings || 0) : Number(item.bulkSavings || 0);
                  const tierLabel = quotedLine ? quotedLine.applied_tier_label : item.appliedTierLabel;
                  const pricingMode = quotedLine ? (quotedLine.pricing_mode || 'STANDARD') : (item.pricingMode || 'STANDARD');
                  const groupQty = quotedLine?.global_group_quantity ?? item.globalGroupQuantity;
                  const materialsText = quotedLine?.materials_snapshot || (
                    Array.isArray(item.materials) ? item.materials.map((m) => m.name).filter(Boolean).join(', ') : ''
                  );
                  return (
                    <div key={item.cartItemId} className="rounded-xl border border-surface-container/80 bg-surface p-2.5 space-y-2">
                      <div className="flex gap-2.5">
                        <img src={item.image} alt={item.title} className="w-12 h-16 object-cover rounded-md bg-surface-container shrink-0" />
                        <div className="flex-1 min-w-0">
                          <div className="flex items-start justify-between gap-1.5">
                            <div className="min-w-0">
                              <span className="inline-block rounded bg-surface-container px-1.5 py-0.2 font-label text-[8px] font-bold uppercase tracking-wider text-on-surface-variant mb-0.5">
                                {isBundle ? 'COLLECTION' : isMerch ? 'MERCHANDISE' : 'POSTER'}
                              </span>
                              <h3 className="font-headline text-xs sm:text-sm font-medium text-on-surface truncate">{item.title}</h3>
                            </div>
                            <button
                              type="button"
                              onClick={() => setConfirmRemoveItem(item)}
                              aria-label={`Remove ${item.title}`}
                              title="Remove item"
                              className="p-1 rounded text-on-surface-variant/60 hover:text-error hover:bg-error/10 transition-colors shrink-0"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                          <p className="text-[10px] font-label text-on-surface-variant">
                            {isMerch
                              ? (item.variantLabel || sizeId || 'Standard variant')
                              : `${sizeId} · ${item.isFramed ? `With Frame (${item.selectedFrame?.name || 'Standard Frame'})` : 'Without Frame'}`}
                            {' · '}
                            {showItemMrp && (
                              <>
                                <span className="line-through mr-1 opacity-75">MRP {formatINR(mrpUnit)}</span>
                                <span className="mr-1 rounded bg-emerald-100 px-1 py-0.2 text-[9px] font-bold text-emerald-800">{itemMrpPct}% OFF</span>
                              </>
                            )}
                            <span className={(showItemMrp || savings > 0) ? 'font-bold text-emerald-700' : ''}>{formatINR(unitPrice)} each</span>
                          </p>
                          {itemProdDisc > 0 && !isBundle && (
                            <p className="text-[9px] font-label font-semibold text-emerald-700">
                              Product savings: {formatINR(itemProdDisc)}
                            </p>
                          )}
                          {materialsText && (
                            <p className="text-[9px] font-label text-on-surface-variant truncate">
                              Materials: {materialsText}
                            </p>
                          )}
                          {isBundle && (
                            <div className="mt-0.5 space-y-0.5">
                              <span className="inline-flex items-center gap-1 rounded bg-emerald-100 text-emerald-900 px-1.5 py-0.2 text-[9px] font-label font-bold">
                                <Layers className="w-2.5 h-2.5" /> Bundle · {item.bundleProducts?.length || item.bundleItemCount || 0} Posters
                              </span>
                              {Array.isArray(item.bundleProducts) && item.bundleProducts.length > 0 && (
                                <>
                                  <button
                                    type="button"
                                    onClick={() => setExpandedBundles((prev) => {
                                      const next = new Set(prev);
                                      if (next.has(item.cartItemId)) next.delete(item.cartItemId);
                                      else next.add(item.cartItemId);
                                      return next;
                                    })}
                                    className="ml-1 inline-flex items-center gap-0.5 text-[9px] font-bold text-primary hover:underline"
                                  >
                                    {isBundleOpen ? <ChevronUp className="w-2.5 h-2.5" /> : <ChevronDown className="w-2.5 h-2.5" />}
                                    {isBundleOpen ? 'Hide' : 'View'}
                                  </button>
                                  {isBundleOpen && (
                                    <ul className="mt-1 rounded bg-surface-container-low px-2 py-1 text-[9px] text-on-surface-variant space-y-0.5">
                                      {item.bundleProducts.map((bp, bi) => (
                                        <li key={`${bp.poster_id || bi}`} className="truncate">• {bp.title}</li>
                                      ))}
                                    </ul>
                                  )}
                                </>
                              )}
                            </div>
                          )}
                          {!isBundle && item.collectionName && (
                            <span className="inline-block mt-0.5 mr-1 rounded bg-purple-100 text-purple-900 px-1.5 py-0.2 text-[9px] font-label font-bold">
                              Collection: {item.collectionName}
                            </span>
                          )}
                          {item.customOptionName && (
                            <span className="inline-block mt-0.5 mr-1 rounded bg-blue-100 text-blue-900 px-1.5 py-0.2 text-[9px] font-label font-bold">
                              {item.customOptionName}
                            </span>
                          )}
                          {!isBundle && (pricingMode === 'SPECIAL' ? (
                            <span className="inline-block mt-0.5 rounded bg-amber-100 text-amber-900 px-1.5 py-0.2 text-[9px] font-label font-bold">
                              Special Fixed Price
                            </span>
                          ) : (
                            tierLabel && tierLabel !== 'Regular price' && (
                              <p className="text-[10px] font-label font-semibold text-primary">
                                Tier: {tierLabel}{groupQty ? ` (${groupQty} mixed ${sizeId})` : ''}
                              </p>
                            )
                          ))}
                          {savings > 0 && (
                            <p className="text-[10px] font-label font-bold text-emerald-700">
                              {isBundle ? 'Bundle savings' : 'Bulk savings'}: {formatINR(savings)}
                            </p>
                          )}
                        </div>
                        <div className="text-right shrink-0 text-xs font-label font-semibold text-on-surface">
                          {formatINR(lineTotal)}
                        </div>
                      </div>

                      {/* Inline Editable Controls */}
                      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-surface-container/60 pt-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {/* Quantity stepper */}
                          <div className="inline-flex items-center rounded-lg border border-surface-container bg-surface-container-low p-0.5">
                            <button
                              type="button"
                              onClick={() => {
                                if (item.quantity <= 1) setConfirmRemoveItem(item);
                                else handleUpdateQty(item.cartItemId, item.quantity - 1);
                              }}
                              aria-label="Decrease quantity"
                              className="flex h-5 w-5 items-center justify-center rounded text-on-surface hover:bg-surface"
                            >
                              <Minus className="w-3 h-3" />
                            </button>
                            <span className="w-6 text-center font-label text-[11px] font-bold text-on-surface">
                              {item.quantity}
                            </span>
                            <button
                              type="button"
                              onClick={() => handleUpdateQty(item.cartItemId, item.quantity + 1)}
                              aria-label="Increase quantity"
                              className="flex h-5 w-5 items-center justify-center rounded text-on-surface hover:bg-surface"
                            >
                              <Plus className="w-3 h-3" />
                            </button>
                          </div>

                          {/* Size selector (Posters only — NEVER shown on merchandise or bundles) */}
                          {!isBundle && !isMerch && sizeOptions.length > 1 && (
                            <select
                              aria-label={`Change size for ${item.title}`}
                              value={sizeId}
                              onChange={(e) => handleUpdateSize(item.cartItemId, e.target.value)}
                              className="rounded-md border border-surface-container bg-surface-container-low px-1.5 py-0.5 font-label text-[10px] font-semibold text-on-surface"
                            >
                              {sizeOptions.map((opt) => (
                                <option key={opt.id} value={opt.id}>{opt.name || opt.id}</option>
                              ))}
                            </select>
                          )}

                          {/* Frame toggle (Posters only — NEVER shown on merchandise or bundles) */}
                          {!isBundle && !isMerch && (
                            <select
                              aria-label={`Change frame for ${item.title}`}
                              value={item.isFramed ? 'framed' : 'unframed'}
                              disabled={frameUpdatingId === item.cartItemId}
                              onChange={(e) => handleToggleItemFrame(item, e.target.value === 'framed')}
                              className="rounded-md border border-surface-container bg-surface-container-low px-1.5 py-0.5 font-label text-[10px] font-semibold text-on-surface disabled:opacity-50"
                            >
                              <option value="unframed">Unframed</option>
                              <option value="framed">With Frame</option>
                            </select>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Coupon code input inside Checkout billing (Server-validated) */}
              <div className="pt-2 border-t border-surface-container">
                {coupon ? (
                  <div className="flex items-center justify-between rounded-xl border border-primary/25 bg-primary/10 px-3 py-2 text-[11px] font-label">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-primary min-w-0">
                      <Tag className="w-3.5 h-3.5 shrink-0" />
                      <span className="truncate">
                        {coupon}{preview?.coupon_name && preview.coupon_name !== coupon ? ` — ${preview.coupon_name}` : ''}
                        {Number(preview?.discount) > 0 ? ` (-${formatINR(preview.discount)})` : ''}
                      </span>
                    </span>
                    <button
                      type="button"
                      onClick={() => { removeCoupon(); setCheckoutCouponError(''); }}
                      className="text-on-surface-variant underline hover:text-error shrink-0 ml-2"
                    >
                      Remove
                    </button>
                  </div>
                ) : (
                  <div className="space-y-1">
                    <div className="flex gap-1.5">
                      <input
                        type="text"
                        value={checkoutCouponInput}
                        onChange={(e) => { setCheckoutCouponInput(e.target.value); setCheckoutCouponError(''); }}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            handleApplyCouponInSummary();
                          }
                        }}
                        placeholder="Enter coupon code"
                        className="flex-1 rounded-lg border border-surface-container bg-surface px-2.5 py-1.5 text-[11px] font-label focus:border-primary focus:outline-none"
                      />
                      <button
                        type="button"
                        disabled={checkingCoupon}
                        onClick={handleApplyCouponInSummary}
                        className="rounded-lg border border-surface-container bg-surface px-3 py-1.5 text-[11px] font-label font-bold text-on-surface hover:border-primary hover:text-primary disabled:opacity-50"
                      >
                        {checkingCoupon ? 'Checking…' : 'Apply'}
                      </button>
                    </div>
                    {checkoutCouponError && (
                      <p className="text-[10px] text-error flex items-center gap-1" role="alert">
                        <AlertCircle className="w-3 h-3 shrink-0" /> {checkoutCouponError}
                      </p>
                    )}
                  </div>
                )}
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
                {!isLoadingPreview && preview && (() => {
                  const pMrp = Number(preview.total_mrp ?? preview.subtotal ?? 0);
                  const pSub = Number(preview.subtotal ?? 0);
                  const pProdDisc = Number(preview.product_discount ?? Math.max(0, pMrp - pSub));
                  const pCouponDisc = Number(preview.discount ?? 0);
                  const pTotalSavings = Number(preview.total_savings ?? (pProdDisc + pCouponDisc));
                  const pShip = Number(preview.shipping_charge ?? 0);
                  return (
                    <div className="space-y-1.5 text-xs font-label text-on-surface-variant">
                      {pMrp > pSub + 0.009 && (
                        <>
                          <div className="flex justify-between">
                            <span>Total MRP</span>
                            <span>{formatINR(pMrp)}</span>
                          </div>
                          <div className="flex justify-between text-emerald-700 font-semibold">
                            <span>Product Discount</span>
                            <span>-{formatINR(pProdDisc)}</span>
                          </div>
                        </>
                      )}
                      {Number(preview.bulk_savings) > 0 && (
                        <div className="flex justify-between text-primary font-semibold">
                          <span>Bulk Discount (included)</span>
                          <span>-{formatINR(preview.bulk_savings)}</span>
                        </div>
                      )}
                      {Number(preview.bundle_subtotal) > 0 ? (
                        <>
                          {Number(preview.product_subtotal) > 0 && (
                            <div className="flex justify-between"><span>Posters subtotal</span><span>{formatINR(preview.product_subtotal)}</span></div>
                          )}
                          {Number(preview.merchandise_subtotal) > 0 && (
                            <div className="flex justify-between"><span>Merchandise subtotal</span><span>{formatINR(preview.merchandise_subtotal)}</span></div>
                          )}
                          <div className="flex justify-between"><span>Collection bundle subtotal</span><span>{formatINR(preview.bundle_subtotal)}</span></div>
                        </>
                      ) : (
                        <div className="flex justify-between pt-1 border-t border-surface-container/60 text-on-surface font-medium">
                          <span>Subtotal (after product discounts)</span>
                          <span>{formatINR(pSub)}</span>
                        </div>
                      )}
                      {preview.coupon_code && (pCouponDisc > 0 || preview.is_free_shipping) && (
                        <div className="flex justify-between text-emerald-700 font-semibold">
                          <span>Coupon ({preview.coupon_code})</span>
                          <span>{preview.is_free_shipping && pCouponDisc === 0 ? 'FREE SHIPPING' : `-${formatINR(pCouponDisc)}`}</span>
                        </div>
                      )}
                      <div className="flex justify-between">
                        <span>Shipping Charges</span>
                        <span>{pShip === 0 ? <span className="text-emerald-700 font-bold">FREE</span> : formatINR(pShip)}</span>
                      </div>
                      {Number(preview.tax_amount) > 0 && (
                        <div className="flex justify-between"><span>Applicable tax</span><span>{formatINR(preview.tax_amount)}</span></div>
                      )}
                      {pTotalSavings > 0 && (
                        <div className="flex justify-between pt-1 border-t border-surface-container/60 text-emerald-800 font-bold">
                          <span>Total Discount</span>
                          <span>-{formatINR(pTotalSavings)}</span>
                        </div>
                      )}
                      <div className="pt-2 border-t border-surface-container flex justify-between items-baseline text-on-surface">
                        <span className="font-headline text-base font-semibold">Final Payable Amount</span>
                        <span className="font-headline text-xl sm:text-2xl font-bold text-primary">{formatINR(preview.total_amount)}</span>
                      </div>
                      {pTotalSavings > 0 && (
                        <div className="mt-2 rounded-xl bg-emerald-50 border border-emerald-200 px-3 py-2 text-center text-[11px] font-bold text-emerald-800">
                          You Saved {formatINR(pTotalSavings)} on this order!
                        </div>
                      )}
                    </div>
                  );
                })()}
                {!isLoadingPreview && !preview && !previewError && (
                  <p className="text-xs text-on-surface-variant">A live server quote is required before an order can be placed.</p>
                )}
              </div>

              {/* Payment Method Selection (Server-Controlled) */}
              <div className="space-y-2.5 border-t border-surface-container pt-4">
                <p className="font-label text-xs font-semibold uppercase tracking-wider text-on-surface">
                  Payment Method
                </p>
                {paymentConfig.loaded && !paymentConfig.cod_enabled && !paymentConfig.prepaid_enabled ? (
                  <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
                    All payment methods are temporarily disabled by the store administrator. Please check back shortly.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {paymentConfig.prepaid_enabled && (
                      <label className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition-colors ${
                        selectedPaymentMethod === 'RAZORPAY'
                          ? 'border-primary bg-primary/5 ring-1 ring-primary/30'
                          : 'border-surface-container bg-surface hover:border-primary/40'
                      }`}>
                        <input
                          type="radio"
                          name="payment_method"
                          value="RAZORPAY"
                          checked={selectedPaymentMethod === 'RAZORPAY'}
                          onChange={() => setSelectedPaymentMethod('RAZORPAY')}
                          className="mt-0.5 accent-[#c2652a]"
                        />
                        <div className="min-w-0 flex-1 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-on-surface">Pay Online / Prepaid</span>
                            {preview && <span className="font-bold text-primary">{formatINR(preview.total_amount)}</span>}
                          </div>
                          <p className="mt-0.5 text-[11px] text-on-surface-variant">
                            UPI, Credit/Debit Cards, Net Banking &amp; Wallets via Razorpay.
                          </p>
                        </div>
                      </label>
                    )}

                    {paymentConfig.cod_enabled && (
                      <label className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition-colors ${
                        selectedPaymentMethod === 'COD'
                          ? 'border-primary bg-primary/5 ring-1 ring-primary/30'
                          : 'border-surface-container bg-surface hover:border-primary/40'
                      }`}>
                        <input
                          type="radio"
                          name="payment_method"
                          value="COD"
                          checked={selectedPaymentMethod === 'COD'}
                          onChange={() => setSelectedPaymentMethod('COD')}
                          className="mt-0.5 accent-[#c2652a]"
                        />
                        <div className="min-w-0 flex-1 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-on-surface">Cash on Delivery (COD)</span>
                            {preview && <span className="font-bold text-on-surface">{formatINR(preview.total_amount)}</span>}
                          </div>
                          <p className="mt-0.5 text-[11px] text-on-surface-variant">
                            Pay cash when your poster order is delivered to your address.
                          </p>
                        </div>
                      </label>
                    )}
                  </div>
                )}
              </div>

              {/* Mandatory Purchase Consent Checkbox (EXACT required wording) */}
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
                    aria-describedby="checkout-terms-error"
                    className="mt-0.5 h-4 w-4 accent-primary shrink-0 rounded cursor-pointer"
                  />
                  <span className="leading-relaxed">
                    I have reviewed the current server-calculated prices, discount and shipping charge.
                    <br />
                    Please review our{' '}
                    <Link
                      to="/terms-and-conditions"
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={(event) => event.stopPropagation()}
                      className="font-semibold text-primary underline hover:text-primary-hover"
                    >
                      Terms &amp; Conditions
                    </Link>{' '}
                    before confirming your purchase.
                  </span>
                </label>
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
                disabled={isSubmitting || isLoadingPreview || !preview || !selectedPaymentMethod || (!paymentConfig.cod_enabled && !paymentConfig.prepaid_enabled)}
                aria-disabled={!termsAccepted}
                className={`btn-atelier-cta w-full py-3.5 sm:py-4 rounded-xl font-label text-xs sm:text-sm font-bold tracking-wider flex items-center justify-center gap-2 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 ${!termsAccepted ? 'opacity-90' : ''}`}
              >
                {isSubmitting ? <><RefreshCw className="w-4 h-4 animate-spin" /><span>Saving Order Securely…</span></> : <><Lock className="w-4 h-4" /><span>{selectedPaymentMethod === 'COD' ? 'Place Order (COD)' : 'Pay Securely & Place Order'}</span></>}
              </button>
              <p className="text-[10px] text-on-surface-variant text-center leading-relaxed">
                Stock is rechecked and deducted only if the transaction commits successfully. View our{' '}
                <Link to="/privacy-policy" className="text-primary hover:underline">Privacy Policy</Link>,{' '}
                <Link to="/terms-and-conditions" className="text-primary hover:underline">Terms</Link>,{' '}
                <Link to="/shipping-policy" className="text-primary hover:underline">
                  {shippingReady && deliveryChargeLabel ? `Shipping (${deliveryChargeLabel})` : 'Shipping Policy'}
                </Link>, and{' '}
                <Link to="/return-refund-policy" className="text-primary hover:underline">Return &amp; Refund Policy</Link>.
              </p>
              {preview && <p className="text-[10px] text-secondary flex items-center justify-center gap-1"><CheckCircle2 className="w-3 h-3" />Current quote verified by the store API</p>}
            </section>
          </aside>
        </form>
      </div>

      {/* In-theme Item Removal Confirmation Dialog */}
      {confirmRemoveItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs" role="dialog" aria-modal="true" aria-label="Confirm item removal">
          <div className="w-full max-w-sm rounded-2xl border border-surface-container bg-surface p-6 shadow-2xl space-y-4">
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-headline text-xl text-on-surface">Remove item?</h3>
              <button type="button" onClick={() => setConfirmRemoveItem(null)} aria-label="Close" className="text-on-surface-variant hover:text-on-surface">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-xs sm:text-sm text-on-surface-variant leading-relaxed">
              Are you sure you want to remove <strong className="text-on-surface">{confirmRemoveItem.title}</strong>
              {confirmRemoveItem.isBundle ? ' (entire collection bundle)' : ''} from your order summary? Totals, discounts, and coupons will recalculate immediately.
            </p>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setConfirmRemoveItem(null)}
                className="rounded-xl border border-surface-container px-4 py-2 font-label text-xs font-semibold text-on-surface hover:bg-surface-container"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  const removed = confirmRemoveItem;
                  handleRemoveItem(removed.cartItemId);
                  setConfirmRemoveItem(null);
                  setCheckoutCouponError('');
                  if (isBuyNowMode) {
                    navigate(allCartItems.length > 0 ? '/cart' : '/shop');
                  }
                }}
                className="rounded-xl bg-error px-4 py-2 font-label text-xs font-bold text-white hover:opacity-90"
              >
                Remove
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
