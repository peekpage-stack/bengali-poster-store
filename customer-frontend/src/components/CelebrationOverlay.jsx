import { useEffect, useState } from 'react';

const EMOJI_SETS = {
  add: ['✨', '🎨', '🛍️', '🎉', '💫'],
  coupon: ['🎉', '✨', '🎊', '💰', '🥳'],
  bulk: ['🔥', '🎉', '✨', '🏆', '🎊'],
  order: ['🎉', '🎊', '✨', '🎨', '🥳', '💫', '🛍️', '🌟', '🎉', '✨'],
};

const POSITIONS = [
  { left: '16%', top: '60%', x: '-18px', delay: '0ms' },
  { left: '34%', top: '64%', x: '-8px', delay: '60ms' },
  { left: '52%', top: '58%', x: '6px', delay: '20ms' },
  { left: '68%', top: '65%', x: '16px', delay: '90ms' },
  { left: '84%', top: '60%', x: '22px', delay: '40ms' },
  { left: '22%', top: '44%', x: '-12px', delay: '120ms' },
  { left: '42%', top: '48%', x: '10px', delay: '140ms' },
  { left: '60%', top: '42%', x: '-10px', delay: '110ms' },
  { left: '76%', top: '48%', x: '14px', delay: '160ms' },
  { left: '50%', top: '34%', x: '0px', delay: '180ms' },
];

/**
 * Lightweight CSS-only rainbow flash + floating celebration emojis.
 * Respects prefers-reduced-motion via index.css rules. Never blocks pointer events.
 */
export default function CelebrationOverlay({ triggerKey, type = 'add', message = '', large = false }) {
  const [dismissedKey, setDismissedKey] = useState(null);

  useEffect(() => {
    if (!triggerKey) return undefined;
    const timer = setTimeout(() => {
      setDismissedKey(triggerKey);
    }, large ? 1700 : 1200);
    return () => clearTimeout(timer);
  }, [triggerKey, large]);

  if (!triggerKey || dismissedKey === triggerKey) return null;

  const emojis = EMOJI_SETS[type] || EMOJI_SETS.add;
  const count = large ? 10 : Math.min(5, emojis.length);

  return (
    <div
      key={triggerKey}
      className={`pointer-events-none overflow-hidden rounded-[inherit] z-40 ${
        large ? 'fixed inset-0' : 'absolute inset-0'
      }`}
      aria-hidden="true"
    >
      <div className="absolute inset-0 animate-rainbow-flash" />
      {Array.from({ length: count }).map((_, idx) => {
        const pos = POSITIONS[idx % POSITIONS.length];
        return (
          <span
            key={idx}
            className="absolute animate-celebration-emoji select-none"
            style={{
              left: pos.left,
              top: pos.top,
              fontSize: large ? '1.6rem' : '1.15rem',
              '--emo-x': pos.x,
              animationDelay: pos.delay,
            }}
          >
            {emojis[idx % emojis.length]}
          </span>
        );
      })}
      {message && !large && (
        <div className="absolute inset-x-0 top-3 flex justify-center px-3">
          <span className="rounded-full bg-ink/90 px-3 py-1 font-label text-[11px] font-bold text-white shadow-lg animate-toast-in">
            {message}
          </span>
        </div>
      )}
    </div>
  );
}
