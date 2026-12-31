import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { clearLegacyAdminStorage } from '../services/api';
import { adminAuthApi } from '../services/adminAuthApi';

const Ctx = createContext(null);

const SESSION_CHANNEL_NAME = 'peekpage_admin_session';
const SESSION_SYNC_KEY = 'peekpage_admin_session_sync';
const ACTIVITY_THROTTLE_MS = 60 * 1000; // Refresh server inactivity window at most once per minute on genuine activity
const DEFAULT_TIMEOUT_SECONDS = 90 * 60;

export function formatSessionDuration(totalSeconds) {
  const safe = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const hours = Math.floor(safe / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  const seconds = safe % 60;
  return [hours, minutes, seconds].map((v) => String(v).padStart(2, '0')).join(':');
}

export function getWarningLevel(remainingSeconds) {
  if (remainingSeconds === null || remainingSeconds === undefined) return null;
  if (remainingSeconds <= 0) return null;
  if (remainingSeconds <= 60) return '1m';
  if (remainingSeconds <= 5 * 60) return '5m';
  if (remainingSeconds <= 15 * 60) return '15m';
  return null;
}

function parseIsoMs(value) {
  if (!value) return null;
  const ms = Date.parse(value);
  return Number.isFinite(ms) ? ms : null;
}

export function AdminAuthProvider({ children }) {
  const [admin, setAdmin] = useState(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpiresAt, setSessionExpiresAt] = useState(null);
  const [serverOffsetMs, setServerOffsetMs] = useState(0);
  const [remainingSeconds, setRemainingSeconds] = useState(null);
  const [sessionBusy, setSessionBusy] = useState(false);
  const [sessionError, setSessionError] = useState('');
  const [logoutReason, setLogoutReason] = useState('');
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);

  const channelRef = useRef(null);
  const expiresAtRef = useRef(null);
  const serverOffsetRef = useRef(0);
  const lastActivitySentRef = useRef(0);
  const expiringRef = useRef(false);
  const adminRef = useRef(null);

  useEffect(() => {
    adminRef.current = admin;
  }, [admin]);

  useEffect(() => {
    expiresAtRef.current = sessionExpiresAt;
  }, [sessionExpiresAt]);

  useEffect(() => {
    serverOffsetRef.current = serverOffsetMs;
  }, [serverOffsetMs]);

  const broadcastSessionEvent = useCallback((payload) => {
    const message = { ...payload, ts: Date.now() };
    try {
      channelRef.current?.postMessage(message);
    } catch {
      // BroadcastChannel may be unavailable in older browsers.
    }
    try {
      localStorage.setItem(SESSION_SYNC_KEY, JSON.stringify(message));
    } catch {
      // Storage may be unavailable.
    }
  }, []);

  const applyServerSession = useCallback((data, { broadcast = false } = {}) => {
    const expiresMs = parseIsoMs(data?.session_expires_at);
    const serverMs = parseIsoMs(data?.server_time);
    const timeoutSec = Number(data?.inactivity_timeout_seconds) || DEFAULT_TIMEOUT_SECONDS;
    const offsetMs = serverMs !== null ? serverMs - Date.now() : 0;
    const effectiveExpiresMs = expiresMs !== null ? expiresMs : (Date.now() + offsetMs + timeoutSec * 1000);

    setServerOffsetMs(offsetMs);
    serverOffsetRef.current = offsetMs;
    setSessionExpiresAt(effectiveExpiresMs);
    expiresAtRef.current = effectiveExpiresMs;
    setRemainingSeconds(Math.max(0, Math.floor((effectiveExpiresMs - (Date.now() + offsetMs)) / 1000)));
    setSessionError('');
    expiringRef.current = false;

    if (broadcast) {
      broadcastSessionEvent({
        type: 'sync',
        expiresAt: effectiveExpiresMs,
        serverOffsetMs: offsetMs,
      });
    }
  }, [broadcastSessionEvent]);

  const clearLocalSession = useCallback((reason = '') => {
    clearLegacyAdminStorage();
    setAdmin(null);
    setSessionExpiresAt(null);
    expiresAtRef.current = null;
    setRemainingSeconds(null);
    setSessionError('');
    setHasUnsavedChanges(false);
    if (reason) setLogoutReason(reason);
  }, []);

  const handleSessionExpiry = useCallback(async ({ broadcast = true } = {}) => {
    if (expiringRef.current) return;
    expiringRef.current = true;
    if (broadcast) {
      broadcastSessionEvent({ type: 'expired' });
    }
    try {
      await adminAuthApi.logout();
    } catch {
      // Session may already be expired server-side; local cleanup still runs.
    } finally {
      clearLocalSession('expired');
      expiringRef.current = false;
    }
  }, [broadcastSessionEvent, clearLocalSession]);

  // Multi-tab session synchronization (BroadcastChannel + localStorage fallback)
  useEffect(() => {
    const handleSyncMessage = (msg) => {
      if (!msg || typeof msg !== 'object') return;
      if (msg.type === 'sync' && Number.isFinite(msg.expiresAt)) {
        const nextOffset = Number.isFinite(msg.serverOffsetMs) ? msg.serverOffsetMs : serverOffsetRef.current;
        if (msg.expiresAt >= (expiresAtRef.current || 0)) {
          setServerOffsetMs(nextOffset);
          serverOffsetRef.current = nextOffset;
          setSessionExpiresAt(msg.expiresAt);
          expiresAtRef.current = msg.expiresAt;
          setRemainingSeconds(Math.max(0, Math.floor((msg.expiresAt - (Date.now() + nextOffset)) / 1000)));
          setSessionError('');
        }
      } else if (msg.type === 'expired') {
        if (adminRef.current) {
          clearLocalSession('expired');
        }
      } else if (msg.type === 'logout') {
        if (adminRef.current) {
          clearLocalSession('manual');
        }
      }
    };

    if (typeof BroadcastChannel !== 'undefined') {
      const ch = new BroadcastChannel(SESSION_CHANNEL_NAME);
      channelRef.current = ch;
      ch.onmessage = (event) => handleSyncMessage(event.data);
    }

    const onStorage = (event) => {
      if (event.key !== SESSION_SYNC_KEY || !event.newValue) return;
      try {
        handleSyncMessage(JSON.parse(event.newValue));
      } catch {
        // Ignore malformed cross-tab messages.
      }
    };
    window.addEventListener('storage', onStorage);

    return () => {
      window.removeEventListener('storage', onStorage);
      try {
        channelRef.current?.close();
      } catch {
        // Ignore close errors.
      }
      channelRef.current = null;
    };
  }, [clearLocalSession]);

  // Verify existing session on initial load (does NOT extend server inactivity timer)
  useEffect(() => {
    const handleUnauthorized = () => {
      if (adminRef.current) {
        broadcastSessionEvent({ type: 'expired' });
        clearLocalSession('expired');
      } else {
        clearLocalSession('');
      }
    };
    window.addEventListener('admin:unauthorized', handleUnauthorized);

    adminAuthApi.verifyToken()
      .then((result) => {
        if (!result.valid || !result.username) {
          throw new Error('Administrator session is invalid.');
        }
        const verifiedUser = {
          username: result.username,
          name: result.full_name || result.username,
          role: result.role_name || 'Administrator',
          admin_role: result.admin_role || 'super_admin',
          permissions: result.permissions || [],
          email: result.email || '',
        };
        setAdmin(verifiedUser);
        setLogoutReason('');
        applyServerSession(result, { broadcast: false });
      })
      .catch(() => {
        clearLocalSession('');
      })
      .finally(() => setLoading(false));

    return () => window.removeEventListener('admin:unauthorized', handleUnauthorized);
  }, [applyServerSession, broadcastSessionEvent, clearLocalSession]);

  // Live 1-second countdown reconciled against server time & expiry
  useEffect(() => {
    if (!admin || !sessionExpiresAt) return undefined;

    const tick = () => {
      const serverNow = Date.now() + serverOffsetRef.current;
      const secs = Math.max(0, Math.floor((expiresAtRef.current - serverNow) / 1000));
      setRemainingSeconds(secs);
      if (secs <= 0 && !expiringRef.current) {
        handleSessionExpiry({ broadcast: true });
      }
    };

    tick();
    const interval = window.setInterval(tick, 1000);
    return () => window.clearInterval(interval);
  }, [admin, sessionExpiresAt, handleSessionExpiry]);

  const continueWorking = useCallback(async ({ force = true } = {}) => {
    if (!adminRef.current || expiringRef.current) return false;
    if (!force && Date.now() - lastActivitySentRef.current < ACTIVITY_THROTTLE_MS) {
      return true;
    }
    lastActivitySentRef.current = Date.now();
    if (force) {
      setSessionBusy(true);
      setSessionError('');
    }
    try {
      const data = await adminAuthApi.recordActivity();
      if (!data?.valid) {
        throw new Error('Your admin session has expired.');
      }
      applyServerSession(data, { broadcast: true });
      return true;
    } catch (err) {
      const errStatus = err?.response?.status;
      if (errStatus === 401 || errStatus === 403) {
        broadcastSessionEvent({ type: 'expired' });
        clearLocalSession('expired');
      } else if (force) {
        setSessionError('Could not extend session right now. Please save your work and try again.');
      }
      return false;
    } finally {
      if (force) setSessionBusy(false);
    }
  }, [applyServerSession, broadcastSessionEvent, clearLocalSession]);

  // Track genuine admin DOM activity (NEVER background API polling!)
  useEffect(() => {
    if (!admin) return undefined;

    const onActivity = () => {
      if (!expiresAtRef.current || expiringRef.current) return;
      const serverNow = Date.now() + serverOffsetRef.current;
      if (serverNow >= expiresAtRef.current) return;
      if (Date.now() - lastActivitySentRef.current < ACTIVITY_THROTTLE_MS) return;
      continueWorking({ force: false });
    };

    const events = ['pointerdown', 'keydown', 'wheel', 'touchstart', 'submit'];
    events.forEach((evt) => window.addEventListener(evt, onActivity, { passive: true }));
    return () => {
      events.forEach((evt) => window.removeEventListener(evt, onActivity));
    };
  }, [admin, continueWorking]);

  // Automatic unsaved-changes detection on admin panel forms + beforeunload protection
  useEffect(() => {
    if (!admin) return undefined;

    const onFormInput = (e) => {
      const target = e.target;
      if (!(target instanceof HTMLElement)) return;
      if (target.closest('main') || target.closest('[role="dialog"]')) {
        const tag = target.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
          if (target.type !== 'search') {
            setHasUnsavedChanges(true);
          }
        }
      }
    };
    const onFormSubmit = () => {
      setHasUnsavedChanges(false);
    };

    document.addEventListener('input', onFormInput, true);
    document.addEventListener('change', onFormInput, true);
    document.addEventListener('submit', onFormSubmit, true);

    return () => {
      document.removeEventListener('input', onFormInput, true);
      document.removeEventListener('change', onFormInput, true);
      document.removeEventListener('submit', onFormSubmit, true);
    };
  }, [admin]);

  useEffect(() => {
    if (!admin || !hasUnsavedChanges) return undefined;
    const onBeforeUnload = (event) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [admin, hasUnsavedChanges]);

  const login = useCallback(async ({ username, password, captchaId, captchaAnswer }) => {
    const result = await adminAuthApi.login(username.trim(), password, {
      challengeId: captchaId,
      answer: captchaAnswer,
    });
    if (!result.admin?.username) {
      throw new Error('The login response did not include a valid administrator account.');
    }
    const adminUser = {
      username: result.admin.username,
      name: result.admin.full_name || result.admin.username,
      role: result.admin.role_name || 'Administrator',
      admin_role: result.admin.admin_role || 'super_admin',
      permissions: result.admin.permissions || [],
      email: result.admin.email || '',
    };

    clearLegacyAdminStorage();
    setLogoutReason('');
    setAdmin(adminUser);
    lastActivitySentRef.current = Date.now();
    applyServerSession(result, { broadcast: true });
    return adminUser;
  }, [applyServerSession]);

  const logout = useCallback(async () => {
    broadcastSessionEvent({ type: 'logout' });
    try {
      await adminAuthApi.logout();
    } catch {
      console.error('Administrator server-side logout failed; local session was cleared.');
    } finally {
      clearLocalSession('manual');
    }
  }, [broadcastSessionEvent, clearLocalSession]);

  const warningLevel = useMemo(
    () => (admin ? getWarningLevel(remainingSeconds) : null),
    [admin, remainingSeconds],
  );

  return (
    <Ctx.Provider
      value={{
        admin,
        login,
        logout,
        loading,
        sessionExpiresAt,
        remainingSeconds,
        warningLevel,
        continueWorking,
        sessionBusy,
        sessionError,
        logoutReason,
        clearLogoutReason: () => setLogoutReason(''),
        hasUnsavedChanges,
        setHasUnsavedChanges,
      }}
    >
      {!loading && children}
    </Ctx.Provider>
  );
}

export const useAdminAuth = () => useContext(Ctx);
