import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, Clock, Megaphone, Tag, X } from 'lucide-react';
import { siteContentApi } from '../services/api';

const BG_STYLES = {
  PRIMARY: 'bg-primary text-on-primary',
  CRIMSON: 'bg-[#8c3c3c] text-white',
  GOLD: 'bg-[#c8a75d] text-[#2a221d]',
  CHARCOAL: 'bg-[#3a302a] text-[#faf5ee]',
};

function computeTimeLeft(expiresAtIso, serverOffsetMs = 0) {
  if (!expiresAtIso) return null;
  const target = new Date(expiresAtIso).getTime();
  if (!Number.isFinite(target)) return null;
  const now = Date.now() + serverOffsetMs;
  const diff = target - now;
  if (diff <= 0) return { expired: true, days: 0, hours: 0, minutes: 0, seconds: 0 };
  const days = Math.floor(diff / (1000 * 60 * 60 * 24));
  const hours = Math.floor((diff / (1000 * 60 * 60)) % 24);
  const minutes = Math.floor((diff / (1000 * 60)) % 60);
  const seconds = Math.floor((diff / 1000) % 60);
  return { expired: false, days, hours, minutes, seconds };
}

export function CountdownClock({ expiresAt, serverTime, onExpire }) {
  const [serverOffsetMs] = useState(() => (
    serverTime ? new Date(serverTime).getTime() - Date.now() : 0
  ));
  const [left, setLeft] = useState(() => computeTimeLeft(expiresAt, serverOffsetMs));

  useEffect(() => {
    if (!expiresAt) return undefined;
    const tick = () => {
      const next = computeTimeLeft(expiresAt, serverOffsetMs);
      setLeft(next);
      if (next?.expired && onExpire) onExpire();
    };
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [expiresAt, serverOffsetMs, onExpire]);

  if (!left || left.expired) return null;
  const pad = (n) => String(n).padStart(2, '0');
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-black/20 px-2.5 py-0.5 font-mono text-[10px] font-bold tracking-wider sm:text-[11px]">
      <Clock className="h-3 w-3 shrink-0" />
      {left.days > 0 && <span>{left.days}d</span>}
      <span>{pad(left.hours)}h</span>
      <span>{pad(left.minutes)}m</span>
      <span>{pad(left.seconds)}s</span>
    </span>
  );
}

function SmartLink({ url, text, className }) {
  if (!url) return null;
  const isExternal = url.startsWith('http://') || url.startsWith('https://');
  if (isExternal) {
    return (
      <a href={url} target="_blank" rel="noopener noreferrer" className={className}>
        {text || 'Learn More'}
      </a>
    );
  }
  return (
    <Link to={url} className={className}>
      {text || 'Shop Now'}
    </Link>
  );
}

export function PromotionalBannerStrip({ location, className = '' }) {
  const [banners, setBanners] = useState([]);
  const [serverTime, setServerTime] = useState(null);
  const [expiredIds, setExpiredIds] = useState(() => new Set());

  useEffect(() => {
    let active = true;
    siteContentApi.getPromotionalBanners(location)
      .then((res) => {
        if (!active) return;
        setBanners(Array.isArray(res?.banners) ? res.banners : []);
        setServerTime(res?.server_time || null);
      })
      .catch(() => {});
    return () => { active = false; };
  }, [location]);

  const visible = banners.filter((b) => !(b.hide_when_expired && expiredIds.has(b.id)));
  if (visible.length === 0) return null;

  return (
    <div className={`space-y-2 ${className}`}>
      {visible.map((banner) => {
        const styleClass = BG_STYLES[banner.bg_style] || BG_STYLES.PRIMARY;
        return (
          <div
            key={banner.id}
            className={`flex flex-wrap items-center justify-center gap-x-3 gap-y-1.5 rounded-2xl px-4 py-2.5 text-center font-label text-xs font-semibold shadow-sm ${styleClass}`}
          >
            <Tag className="h-3.5 w-3.5 shrink-0 opacity-90" />
            <span>{banner.promo_text}</span>
            {banner.timer_enabled && banner.expires_at && (
              <CountdownClock
                expiresAt={banner.expires_at}
                serverTime={serverTime}
                onExpire={() => setExpiredIds((prev) => new Set(prev).add(banner.id))}
              />
            )}
            {banner.link_url && (
              <SmartLink
                url={banner.link_url}
                text={banner.link_text || 'Shop Now'}
                className="underline underline-offset-2 font-bold hover:opacity-85"
              />
            )}
          </div>
        );
      })}
    </div>
  );
}

export function AnnouncementSection({ location = 'HOME_SECTION', className = '' }) {
  const [items, setItems] = useState([]);
  const [dismissed, setDismissed] = useState(() => new Set());

  useEffect(() => {
    let active = true;
    siteContentApi.getAnnouncements(location)
      .then((res) => {
        if (!active) return;
        const list = Array.isArray(res?.announcements) ? res.announcements : [];
        setItems(list);
      })
      .catch(() => {});
    return () => { active = false; };
  }, [location]);

  const visible = items.filter((a) => !dismissed.has(a.id));
  if (visible.length === 0) return null;

  return (
    <div className={`space-y-3 ${className}`}>
      {visible.map((ann) => {
        const isMaint = ann.announcement_type === 'MAINTENANCE';
        const isImportant = ann.announcement_type === 'IMPORTANT';
        return (
          <div
            key={ann.id}
            role={isMaint ? 'alert' : 'status'}
            className={`relative flex flex-col gap-1.5 rounded-2xl border p-4 sm:flex-row sm:items-center sm:justify-between sm:gap-4 ${
              isMaint
                ? 'border-amber-300 bg-amber-50 text-amber-950'
                : isImportant
                  ? 'border-tertiary/30 bg-tertiary/8 text-on-surface'
                  : 'border-primary/25 bg-surface-container-low text-on-surface'
            }`}
          >
            <div className="flex items-start gap-3 min-w-0">
              {isMaint ? (
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
              ) : (
                <Megaphone className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
              )}
              <div className="min-w-0 space-y-0.5">
                <p className="font-headline text-base font-semibold leading-tight">{ann.title}</p>
                <p className="font-body text-xs leading-relaxed opacity-90">{ann.content}</p>
                {ann.scheduled_window_text && (
                  <p className="font-label text-[11px] font-semibold">
                    Scheduled: {ann.scheduled_window_text}
                  </p>
                )}
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-3 self-end sm:self-center">
              {ann.link_url && (
                <SmartLink
                  url={ann.link_url}
                  text={ann.link_text || 'Learn More'}
                  className="font-label text-xs font-bold text-primary underline hover:opacity-80"
                />
              )}
              {ann.is_dismissible && (
                <button
                  type="button"
                  onClick={() => setDismissed((prev) => new Set(prev).add(ann.id))}
                  aria-label="Dismiss announcement"
                  className="rounded-full p-1 opacity-70 hover:bg-black/10 hover:opacity-100"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
