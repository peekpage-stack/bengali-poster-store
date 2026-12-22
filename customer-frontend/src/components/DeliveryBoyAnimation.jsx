import {
  AlertTriangle,
  Box,
  CheckCircle2,
  ClipboardCheck,
  MapPin,
  Printer,
  RotateCcw,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { ORDER_STATUS_STEPS, formatOrderDate, getOrderStatusInfo } from '../utils/orderStatus';

function getStepIndex(status) {
  if (status === 'CONFIRMED') return 0;
  const idx = ORDER_STATUS_STEPS.findIndex((step) => step.value === status);
  return idx;
}

/**
 * Custom animated SVG delivery boy carrying a parcel.
 * Rendered ONLY for active transit statuses (SHIPPED / OUT_FOR_DELIVERY).
 */
function RunningDeliveryBoySvg({ fast = false }) {
  const speedClass = fast ? 'delivery-runner-fast' : 'delivery-runner';
  return (
    <div className="relative flex flex-col items-center">
      {/* Motion lines behind runner */}
      <div className="pointer-events-none absolute -left-8 top-4 flex flex-col gap-1.5" aria-hidden="true">
        <span className={`block h-0.5 rounded-full bg-primary/50 ${fast ? 'w-7' : 'w-5'} animate-motion-line`} />
        <span className={`block h-0.5 rounded-full bg-primary/35 ${fast ? 'w-5' : 'w-4'} animate-motion-line`} style={{ animationDelay: '160ms' }} />
        <span className={`block h-0.5 rounded-full bg-amber-500/40 ${fast ? 'w-6' : 'w-3.5'} animate-motion-line`} style={{ animationDelay: '300ms' }} />
      </div>

      {/* Dust puffs behind feet */}
      <div className="pointer-events-none absolute -left-4 bottom-0 flex items-end gap-1" aria-hidden="true">
        <span className="h-2.5 w-2.5 rounded-full bg-stone-400/40 animate-dust-puff" />
        <span className="h-2 w-2 rounded-full bg-stone-400/30 animate-dust-puff" style={{ animationDelay: '220ms' }} />
      </div>

      <svg
        viewBox="0 0 92 84"
        className={`h-16 w-16 sm:h-20 sm:w-20 ${speedClass}`}
        role="img"
        aria-label={fast ? 'Delivery boy running fast with your parcel' : 'Delivery boy running with your parcel'}
      >
        {/* Back leg */}
        <g className="runner-leg-back" style={{ transformOrigin: '38px 50px' }}>
          <line x1="38" y1="50" x2="26" y2="66" stroke="#3a302a" strokeWidth="5.5" strokeLinecap="round" />
          <line x1="26" y1="66" x2="18" y2="75" stroke="#3a302a" strokeWidth="5" strokeLinecap="round" />
          <rect x="11" y="74" width="12" height="5" rx="2.5" fill="#9f4518" />
        </g>

        {/* Front leg */}
        <g className="runner-leg-front" style={{ transformOrigin: '42px 50px' }}>
          <line x1="42" y1="50" x2="55" y2="63" stroke="#3a302a" strokeWidth="5.5" strokeLinecap="round" />
          <line x1="55" y1="63" x2="62" y2="75" stroke="#3a302a" strokeWidth="5" strokeLinecap="round" />
          <rect x="59" y="74" width="13" height="5" rx="2.5" fill="#c2652a" />
        </g>

        {/* Torso (atelier kurta/uniform) */}
        <g transform="rotate(8 42 38)">
          <rect x="31" y="27" width="20" height="26" rx="7" fill="#c2652a" />
          <rect x="31" y="42" width="20" height="5" fill="#9f4518" />

          {/* Back arm */}
          <g className="runner-arm-back" style={{ transformOrigin: '34px 32px' }}>
            <line x1="34" y1="32" x2="24" y2="43" stroke="#e8b892" strokeWidth="4.5" strokeLinecap="round" />
          </g>

          {/* Head */}
          <circle cx="43" cy="17" r="9.5" fill="#f1c7a1" />
          {/* Friendly smile & eye */}
          <circle cx="46.5" cy="16.5" r="1.2" fill="#3a302a" />
          <path d="M44 20.5 Q47 23 50 20" stroke="#3a302a" strokeWidth="1.3" fill="none" strokeLinecap="round" />
          {/* Cap */}
          <path d="M33.5 15 Q43 5 52.5 14 L58 15 L34 15 Z" fill="#9f4518" />
          <rect x="33" y="13.5" width="20" height="3" rx="1.5" fill="#7c3410" />

          {/* Front arm holding parcel */}
          <g className="runner-arm-front" style={{ transformOrigin: '46px 33px' }}>
            <line x1="46" y1="33" x2="58" y2="39" stroke="#f1c7a1" strokeWidth="4.5" strokeLinecap="round" />
            {/* Parcel Box */}
            <g transform="translate(52, 26)">
              <rect x="0" y="0" width="23" height="19" rx="3" fill="#d99b52" stroke="#8a5a2b" strokeWidth="1.5" />
              <line x1="11.5" y1="0" x2="11.5" y2="19" stroke="#faf5ee" strokeWidth="2.5" opacity="0.85" />
              <line x1="0" y1="9.5" x2="23" y2="9.5" stroke="#8a5a2b" strokeWidth="1.2" opacity="0.55" />
            </g>
          </g>
        </g>
      </svg>
    </div>
  );
}

export default function DeliveryBoyAnimation({ status, updatedAt = null, compact = false }) {
  const info = getOrderStatusInfo(status);
  const stepIndex = getStepIndex(status);
  const isShipped = status === 'SHIPPED';
  const isOutForDelivery = status === 'OUT_FOR_DELIVERY';
  const isDelivered = status === 'DELIVERED';
  const isCancelled = status === 'CANCELLED';
  const isReturned = status === 'RETURNED' || status === 'REFUNDED';
  const isFailed = status === 'FAILED_DELIVERY';

  const stageCopy = {
    PENDING: {
      title: 'Order received',
      subtitle: 'Your poster order has been recorded and is queued for processing.',
      tone: 'from-amber-50/70 via-surface-container-low to-surface-container-low border-surface-container',
    },
    CONFIRMED: {
      title: 'Order confirmed',
      subtitle: 'We have confirmed your order and are preparing it for printing.',
      tone: 'from-amber-50/70 via-surface-container-low to-surface-container-low border-primary/20',
    },
    PROCESSING: {
      title: 'Printing & preparing your artwork',
      subtitle: 'Your posters are being prepared carefully. Dispatch has not started yet.',
      tone: 'from-amber-50/70 via-surface-container-low to-surface-container-low border-primary/20',
    },
    PACKED: {
      title: 'Parcel packed & ready for pickup',
      subtitle: 'Your artwork is sealed safely and waiting to be handed to the courier.',
      tone: 'from-amber-50 via-surface-container-low to-surface-container-low border-amber-300/60',
    },
    SHIPPED: {
      title: 'On the way!',
      subtitle: 'Your parcel has been handed to our courier partner and is in transit.',
      tone: 'from-sky-50/80 via-surface-container-low to-amber-50/50 border-sky-200',
    },
    OUT_FOR_DELIVERY: {
      title: 'Out for delivery right now!',
      subtitle: 'Our delivery partner is heading toward your delivery address.',
      tone: 'from-orange-50 via-amber-50/70 to-surface-container-low border-primary/35',
    },
    DELIVERED: {
      title: 'Delivered successfully!',
      subtitle: 'Your Bengali poster order has reached you. Enjoy your artwork!',
      tone: 'from-emerald-50 via-teal-50/60 to-surface-container-low border-emerald-200',
    },
    CANCELLED: {
      title: 'Order cancelled',
      subtitle: 'This order was cancelled. No delivery is in progress.',
      tone: 'from-red-50/70 via-surface-container-low to-surface-container-low border-error/25',
    },
    FAILED_DELIVERY: {
      title: 'Delivery attempt unsuccessful',
      subtitle: 'Please check courier notes or tracking details for re-delivery updates.',
      tone: 'from-amber-50 via-surface-container-low to-surface-container-low border-amber-300',
    },
    RETURNED: {
      title: 'Order returned',
      subtitle: 'This parcel is recorded as returned.',
      tone: 'from-stone-100 via-surface-container-low to-surface-container-low border-stone-300',
    },
    REFUNDED: {
      title: 'Order refunded',
      subtitle: 'This order is marked as refunded.',
      tone: 'from-stone-100 via-surface-container-low to-surface-container-low border-stone-300',
    },
  };

  const copy = stageCopy[status] || {
    title: info.label,
    subtitle: 'Latest status fetched directly from your order record.',
    tone: 'from-surface-container-low to-surface-container-low border-surface-container',
  };

  const progressPct = (() => {
    if (isDelivered) return 100;
    if (isOutForDelivery) return 84;
    if (isShipped) return 64;
    if (status === 'PACKED') return 42;
    if (status === 'PROCESSING') return 24;
    if (status === 'CONFIRMED' || status === 'PENDING') return 8;
    return 0;
  })();

  return (
    <div
      className={`rounded-3xl border bg-gradient-to-br p-4 sm:p-6 shadow-subtle transition-all duration-500 ${copy.tone}`}
      role="status"
      aria-live="polite"
    >
      {/* Header row */}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <p className="font-label text-[10px] font-bold uppercase tracking-widest text-primary">
            Live Fulfilment Status
          </p>
          <h3 className="font-headline text-lg sm:text-2xl text-on-surface leading-tight">
            {copy.title}
          </h3>
        </div>
        <span className={`rounded-full px-3 py-1 text-[11px] font-bold ${info.className}`}>
          {info.label}
        </span>
      </div>

      {/* Status-Specific Visual Stage (Strictly honest to backend status!) */}
      <div className={`relative overflow-hidden rounded-2xl border border-surface-container/80 bg-surface/85 px-4 ${compact ? 'py-3' : 'py-5'}`}>
        {(isShipped || isOutForDelivery) && (
          <div className="relative h-24 sm:h-28 flex items-end justify-between">
            {/* Moving dashed road */}
            <div className="pointer-events-none absolute inset-x-0 bottom-2 h-2 rounded-full bg-ink/10 overflow-hidden">
              <div
                className={`h-full w-[200%] ${isOutForDelivery ? 'animate-road-scroll-fast' : 'animate-road-scroll'}`}
                style={{
                  backgroundImage: 'repeating-linear-gradient(90deg, #c2652a 0px, #c2652a 24px, transparent 24px, transparent 48px)',
                }}
              />
            </div>

            {/* Delivery Boy Runner positioned according to actual status */}
            <div
              className="relative z-10 mb-2 transition-all duration-700"
              style={{ left: isOutForDelivery ? '52%' : '26%' }}
            >
              <RunningDeliveryBoySvg fast={isOutForDelivery} />
            </div>

            {/* Destination Pin */}
            <div className={`relative z-10 mb-3 flex flex-col items-center ${isOutForDelivery ? 'animate-emoji-bounce-subtle' : ''}`}>
              <div className={`flex h-9 w-9 items-center justify-center rounded-full border-2 shadow-sm ${
                isOutForDelivery
                  ? 'border-primary bg-primary text-on-primary'
                  : 'border-primary/40 bg-surface text-primary'
              }`}>
                <MapPin className="h-4 w-4" />
              </div>
              <span className="mt-1 font-label text-[9px] font-bold uppercase tracking-wider text-on-surface-variant">
                You
              </span>
            </div>
          </div>
        )}

        {status === 'PENDING' || status === 'CONFIRMED' ? (
          <div className="flex items-center justify-center gap-4 py-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/12 text-primary animate-float-slow">
              <ClipboardCheck className="h-7 w-7" />
            </div>
            <div className="text-left">
              <p className="font-label text-xs font-bold text-on-surface">Queued at PeekPage Atelier</p>
              <p className="font-label text-[11px] text-on-surface-variant">We’ll begin printing shortly.</p>
            </div>
          </div>
        ) : null}

        {status === 'PROCESSING' ? (
          <div className="flex items-center justify-center gap-4 py-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-100 text-amber-800 animate-float-slow">
              <Printer className="h-7 w-7" />
            </div>
            <div className="text-left">
              <p className="font-label text-xs font-bold text-on-surface">Printing &amp; Quality Inspection</p>
              <p className="font-label text-[11px] text-on-surface-variant">Your poster print is in preparation.</p>
            </div>
          </div>
        ) : null}

        {status === 'PACKED' ? (
          <div className="flex items-center justify-center gap-4 py-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-100 text-amber-900 animate-price-pop border border-amber-300">
              <Box className="h-7 w-7" />
            </div>
            <div className="text-left">
              <p className="font-label text-xs font-bold text-on-surface">Sealed &amp; Ready for Dispatch</p>
              <p className="font-label text-[11px] text-on-surface-variant">Waiting for courier pickup.</p>
            </div>
          </div>
        ) : null}

        {isDelivered ? (
          <div className="flex flex-col items-center justify-center gap-2 py-3 text-center">
            <div className="relative flex h-16 w-16 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 animate-emoji-celebrate border-2 border-emerald-300">
              <CheckCircle2 className="h-8 w-8" />
              <Sparkles className="absolute -top-1 -right-1 h-4 w-4 text-amber-500" />
            </div>
            <p className="font-label text-xs font-bold text-emerald-800">
              Parcel delivered — thank you for collecting with us!
            </p>
          </div>
        ) : null}

        {isCancelled ? (
          <div className="flex items-center justify-center gap-3 py-3 text-error">
            <XCircle className="h-9 w-9 shrink-0" />
            <div className="text-left">
              <p className="font-label text-xs font-bold">Order Cancelled</p>
              <p className="font-label text-[11px] text-on-surface-variant">No shipment is active for this order.</p>
            </div>
          </div>
        ) : null}

        {isFailed ? (
          <div className="flex items-center justify-center gap-3 py-3 text-amber-800">
            <AlertTriangle className="h-9 w-9 shrink-0" />
            <div className="text-left">
              <p className="font-label text-xs font-bold">Delivery Attempt Pending Review</p>
              <p className="font-label text-[11px] text-on-surface-variant">Check courier tracking for the next attempt.</p>
            </div>
          </div>
        ) : null}

        {isReturned ? (
          <div className="flex items-center justify-center gap-3 py-3 text-stone-700">
            <RotateCcw className="h-9 w-9 shrink-0" />
            <div className="text-left">
              <p className="font-label text-xs font-bold">{info.label}</p>
              <p className="font-label text-[11px] text-on-surface-variant">This order is no longer in transit.</p>
            </div>
          </div>
        ) : null}
      </div>

      {/* Progress steps bar (hidden for cancelled/returned/failed) */}
      {!compact && !isCancelled && !isReturned && !isFailed && (
        <div className="mt-4 space-y-2">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-container">
            <div
              className={`h-full rounded-full transition-all duration-700 ${
                isDelivered
                  ? 'bg-emerald-500'
                  : 'bg-gradient-to-r from-primary to-amber-500'
              }`}
              style={{ width: `${progressPct}%` }}
            />
          </div>
          <div className="grid grid-cols-3 sm:grid-cols-6 gap-1 text-[9px] sm:text-[10px] font-label">
            {ORDER_STATUS_STEPS.map((step, idx) => {
              const reached = stepIndex >= idx || isDelivered;
              return (
                <span
                  key={step.value}
                  className={`truncate ${reached ? 'font-bold text-primary' : 'text-on-surface-variant/70'}`}
                >
                  {step.label}
                </span>
              );
            })}
          </div>
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] font-label text-on-surface-variant">
        <span>{copy.subtitle}</span>
        {updatedAt && (
          <span className="shrink-0">Updated {formatOrderDate(updatedAt)}</span>
        )}
      </div>
    </div>
  );
}
