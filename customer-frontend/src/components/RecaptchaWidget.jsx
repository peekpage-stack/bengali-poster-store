import { useEffect, useId, useRef, useState } from 'react';
import {
  getRecaptchaSiteKey,
  isRecaptchaConfigured,
  loadRecaptchaScript,
} from '../utils/recaptcha';

/**
 * Google reCAPTCHA v2 checkbox for storefront auth forms.
 * Verification is enforced in the browser before submit; the token is not sent to the API.
 */
export default function RecaptchaWidget({
  onChange,
  resetSignal = 0,
  className = '',
}) {
  const reactId = useId().replace(/:/g, '');
  const containerRef = useRef(null);
  const widgetIdRef = useRef(null);
  const onChangeRef = useRef(onChange);
  const [error, setError] = useState('');
  const configured = isRecaptchaConfigured();
  const siteKey = getRecaptchaSiteKey();

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useEffect(() => {
    if (!configured) {
      onChangeRef.current('');
      return undefined;
    }

    let cancelled = false;
    const container = containerRef.current;

    loadRecaptchaScript()
      .then((grecaptcha) => {
        if (cancelled || !containerRef.current) return;

        // Strict Mode remounts leave an empty container; always re-render into the live node.
        if (widgetIdRef.current !== null && containerRef.current === container) {
          return;
        }

        containerRef.current.innerHTML = '';
        widgetIdRef.current = grecaptcha.render(containerRef.current, {
          sitekey: siteKey,
          callback: (token) => {
            setError('');
            onChangeRef.current(token || '');
          },
          'expired-callback': () => onChangeRef.current(''),
          'error-callback': () => {
            setError('CAPTCHA failed to load. Please refresh and try again.');
            onChangeRef.current('');
          },
        });
      })
      .catch(() => {
        if (!cancelled) {
          setError('CAPTCHA failed to load. Please refresh and try again.');
          onChangeRef.current('');
        }
      });

    return () => {
      cancelled = true;
      widgetIdRef.current = null;
      onChangeRef.current('');
      if (containerRef.current) {
        containerRef.current.innerHTML = '';
      }
    };
  }, [configured, siteKey]);

  useEffect(() => {
    if (!configured || widgetIdRef.current === null || !window.grecaptcha) return;
    if (!resetSignal) return;
    window.grecaptcha.reset(widgetIdRef.current);
    onChangeRef.current('');
  }, [configured, resetSignal]);

  if (!configured) {
    if (import.meta.env.DEV) {
      return (
        <p className="text-[11px] font-label text-on-surface-variant" role="status">
          reCAPTCHA is skipped in local development until `VITE_RECAPTCHA_SITE_KEY` is set.
        </p>
      );
    }
    return (
      <p className="text-[11px] font-label text-error" role="alert">
        CAPTCHA is not configured. Set `VITE_RECAPTCHA_SITE_KEY` before deploying.
      </p>
    );
  }

  return (
    <div className={className}>
      <div ref={containerRef} id={`recaptcha-${reactId}`} />
      {error && (
        <p className="mt-1 text-[11px] text-error" role="alert">{error}</p>
      )}
    </div>
  );
}

export function requireRecaptchaToken(token) {
  if (!isRecaptchaConfigured()) {
    return import.meta.env.PROD
      ? 'CAPTCHA is not configured. Please contact support.'
      : '';
  }
  if (!token) return 'Please complete the CAPTCHA before continuing.';
  return '';
}
