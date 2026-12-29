import { loadRazorpayScript } from './loadRazorpay';

const PEEKPAGE_THEME_COLOR = '#c2652a';

/**
 * Launches Razorpay Standard Checkout for an already-created backend Order.
 *
 * Note: `api` is the customer storefront Axios instance whose baseURL already
 * ends in `/api` (e.g. `http://127.0.0.1:8000/api`), so paths below start with
 * `/payments/razorpay/...`.
 */
export async function startRazorpayCheckout({
  api,
  dbOrderId,
  customer = {},
  onSuccess,
  onFailure,
  onDismiss,
}) {
  const loaded = await loadRazorpayScript();
  if (!loaded || typeof window === 'undefined' || !window.Razorpay) {
    onFailure?.(new Error('Unable to load Razorpay Checkout. Please check your internet connection and try again.'));
    return;
  }

  let data;
  try {
    const response = await api.post('/payments/razorpay/create-order/', {
      order_id: dbOrderId,
    });
    data = response.data;
  } catch (error) {
    onFailure?.(error);
    return;
  }

  if (!data?.key || !data?.razorpay_order_id) {
    onFailure?.(new Error('Invalid payment initialization response from server.'));
    return;
  }

  let settled = false;
  const setModalOpenFlag = (open) => {
    try {
      if (open) document.body.dataset.razorpayOpen = '1';
      else delete document.body.dataset.razorpayOpen;
    } catch {
      // Ignore DOM dataset issues
    }
  };

  const options = {
    key: data.key,
    amount: data.amount,
    currency: data.currency || 'INR',
    order_id: data.razorpay_order_id,
    name: 'PeekPage',
    description: `Order ${data.order_number || dbOrderId}`,
    prefill: {
      name: customer.name || '',
      email: customer.email || '',
      contact: customer.contact || '',
    },
    theme: {
      color: PEEKPAGE_THEME_COLOR,
    },
    modal: {
      ondismiss: () => {
        setModalOpenFlag(false);
        if (!settled) {
          settled = true;
          onDismiss?.();
        }
      },
    },
    handler: async (rzpResponse) => {
      setModalOpenFlag(false);
      settled = true;
      try {
        const verifyResponse = await api.post('/payments/razorpay/verify/', {
          order_id: dbOrderId,
          razorpay_payment_id: rzpResponse.razorpay_payment_id,
          razorpay_signature: rzpResponse.razorpay_signature,
        });
        onSuccess?.(verifyResponse.data, rzpResponse);
      } catch (verifyError) {
        onFailure?.(verifyError);
      }
    },
  };

  try {
    const rzp = new window.Razorpay(options);
    rzp.on('payment.failed', (failedEvent) => {
      setModalOpenFlag(false);
      settled = true;
      const reason = failedEvent?.error?.description
        || failedEvent?.error?.reason
        || 'Payment failed. Please try again.';
      onFailure?.(new Error(reason), failedEvent);
    });
    setModalOpenFlag(true);
    rzp.open();
  } catch (openError) {
    setModalOpenFlag(false);
    settled = true;
    onFailure?.(openError);
  }
}

export default startRazorpayCheckout;
