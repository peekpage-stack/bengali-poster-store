const SESSION_KEY = 'pp_anon_session_id';
const RETURNING_KEY = 'pp_anon_returning';

function getApiBase() {
  return (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api').replace(/\/+$/, '');
}

function getOrCreateSessionId() {
  try {
    let sid = sessionStorage.getItem(SESSION_KEY);
    if (!sid) {
      sid = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
      sessionStorage.setItem(SESSION_KEY, sid);
    }
    return sid;
  } catch {
    return 'ephemeral-session';
  }
}

function isReturningVisitor() {
  try {
    const seen = localStorage.getItem(RETURNING_KEY) === '1';
    if (!seen) {
      localStorage.setItem(RETURNING_KEY, '1');
    }
    return seen;
  } catch {
    return false;
  }
}

function detectDeviceType() {
  const ua = (navigator.userAgent || '').toLowerCase();
  if (/bot|crawler|spider|slurp/.test(ua)) return 'Bot';
  if (/ipad|tablet/.test(ua)) return 'Tablet';
  if (/mobi|android|iphone|ipod/.test(ua)) return 'Mobile';
  return 'Desktop';
}

function detectBrowser() {
  const ua = navigator.userAgent || '';
  if (/Edg\//.test(ua)) return 'Edge';
  if (/Chrome\//.test(ua) && !/Chromium\//.test(ua)) return 'Chrome';
  if (/Firefox\//.test(ua)) return 'Firefox';
  if (/Safari\//.test(ua) && !/Chrome\//.test(ua)) return 'Safari';
  return 'Other';
}

function detectOs() {
  const ua = navigator.userAgent || '';
  if (/Windows/.test(ua)) return 'Windows';
  if (/Mac OS X/.test(ua)) return 'macOS';
  if (/Android/.test(ua)) return 'Android';
  if (/iPhone|iPad|iPod/.test(ua)) return 'iOS';
  if (/Linux/.test(ua)) return 'Linux';
  return 'Unknown';
}

/**
 * Fire-and-forget anonymous telemetry helper.
 * Never throws, never blocks, and sends zero personally identifiable information.
 */
export function trackMonitoringEvent(eventType = 'page_view', targetLabel = '', explicitPath = null) {
  try {
    const payload = {
      session_id: getOrCreateSessionId(),
      event_type: eventType,
      path: explicitPath || window.location.pathname || '/',
      target_label: String(targetLabel || '').slice(0, 180),
      device_type: detectDeviceType(),
      browser: detectBrowser(),
      os_name: detectOs(),
      referrer: document.referrer || '',
      is_returning: isReturningVisitor(),
    };
    const url = `${getApiBase()}/monitoring/track/`;
    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      keepalive: true,
    }).catch(() => {});
  } catch {
    // Telemetry must never interrupt customer shopping.
  }
}
