const RECAPTCHA_SCRIPT_ID = 'google-recaptcha-v2';
const RECAPTCHA_SCRIPT_SRC = 'https://www.google.com/recaptcha/api.js?render=explicit';

let scriptPromise = null;

export function getRecaptchaSiteKey() {
  return (import.meta.env.VITE_RECAPTCHA_SITE_KEY || '').trim();
}

export function isRecaptchaConfigured() {
  return Boolean(getRecaptchaSiteKey());
}

function waitForRecaptchaReady(grecaptcha) {
  return new Promise((resolve, reject) => {
    if (!grecaptcha) {
      reject(new Error('reCAPTCHA failed to initialize.'));
      return;
    }
    if (typeof grecaptcha.ready === 'function') {
      grecaptcha.ready(() => resolve(grecaptcha));
      return;
    }
    if (typeof grecaptcha.render === 'function') {
      resolve(grecaptcha);
      return;
    }
    reject(new Error('reCAPTCHA failed to initialize.'));
  });
}

export function loadRecaptchaScript() {
  if (typeof window === 'undefined') {
    return Promise.reject(new Error('reCAPTCHA requires a browser environment.'));
  }

  if (window.grecaptcha?.render) {
    return waitForRecaptchaReady(window.grecaptcha);
  }

  if (scriptPromise) return scriptPromise;

  scriptPromise = new Promise((resolve, reject) => {
    const finish = (grecaptcha) => {
      waitForRecaptchaReady(grecaptcha).then(resolve).catch((error) => {
        scriptPromise = null;
        reject(error);
      });
    };

    const fail = (message) => {
      scriptPromise = null;
      reject(new Error(message));
    };

    const existing = document.getElementById(RECAPTCHA_SCRIPT_ID);
    if (existing) {
      if (window.grecaptcha) {
        finish(window.grecaptcha);
        return;
      }
      existing.addEventListener('load', () => finish(window.grecaptcha), { once: true });
      existing.addEventListener('error', () => fail('Failed to load reCAPTCHA.'), { once: true });
      return;
    }

    const script = document.createElement('script');
    script.id = RECAPTCHA_SCRIPT_ID;
    script.src = RECAPTCHA_SCRIPT_SRC;
    script.async = true;
    script.defer = true;
    script.onload = () => finish(window.grecaptcha);
    script.onerror = () => fail('Failed to load reCAPTCHA.');
    document.head.appendChild(script);
  });

  return scriptPromise;
}
