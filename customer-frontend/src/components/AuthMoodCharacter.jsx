const MOOD_CONFIG = {
  wave: {
    emoji: '👋',
    ringClass: 'from-amber-100 via-orange-50 to-surface-container-low border-primary/25',
    animClass: 'animate-emoji-wave',
  },
  smile: {
    emoji: '😊',
    ringClass: 'from-amber-100 via-yellow-50 to-surface-container-low border-amber-300/60',
    animClass: 'animate-price-pop',
  },
  thinking: {
    emoji: '🧐',
    ringClass: 'from-orange-100 via-amber-50 to-surface-container-low border-primary/30',
    animClass: 'animate-emoji-tilt',
  },
  typing: {
    emoji: '👀',
    ringClass: 'from-amber-100 via-surface-container-low to-orange-50 border-primary/30',
    animClass: 'animate-emoji-bounce-subtle',
  },
  coverEyes: {
    emoji: '🙈',
    ringClass: 'from-rose-50 via-amber-50 to-surface-container-low border-primary/35',
    animClass: 'animate-emoji-peek',
  },
  success: {
    emoji: '🥳',
    ringClass: 'from-emerald-100 via-teal-50 to-amber-50 border-emerald-300',
    animClass: 'animate-emoji-celebrate',
  },
  error: {
    emoji: '😕',
    ringClass: 'from-red-50 via-rose-50 to-surface-container-low border-error/40',
    animClass: 'animate-emoji-shake',
  },
};

export default function AuthMoodCharacter({ mood = 'wave', caption = '' }) {
  const cfg = MOOD_CONFIG[mood] || MOOD_CONFIG.wave;

  return (
    <div className="flex flex-col items-center justify-center gap-2 py-1" aria-live="polite">
      <div
        className={`relative flex h-16 w-16 sm:h-18 sm:w-18 items-center justify-center rounded-full border-2 bg-gradient-to-br shadow-sm transition-all duration-300 ${cfg.ringClass}`}
      >
        <span
          key={mood}
          className={`text-3xl sm:text-4xl leading-none select-none inline-block ${cfg.animClass}`}
          role="img"
          aria-hidden="true"
        >
          {cfg.emoji}
        </span>
        {mood === 'coverEyes' && (
          <span
            className="absolute -bottom-1 -right-1 rounded-full bg-ink px-1.5 py-0.5 font-label text-[8px] font-bold uppercase tracking-wider text-surface shadow"
            aria-hidden="true"
          >
            Safe
          </span>
        )}
        {mood === 'success' && (
          <>
            <span className="pointer-events-none absolute -top-2 -left-2 text-sm animate-confetti-pop" aria-hidden="true">✨</span>
            <span className="pointer-events-none absolute -top-1 -right-2 text-sm animate-confetti-pop" style={{ animationDelay: '120ms' }} aria-hidden="true">🎉</span>
          </>
        )}
      </div>
      {caption && (
        <p
          key={`${mood}-${caption}`}
          className={`font-label text-xs font-semibold animate-price-pop ${
            mood === 'success'
              ? 'text-emerald-700'
              : mood === 'error'
                ? 'text-error'
                : 'text-primary'
          }`}
        >
          {caption}
        </p>
      )}
    </div>
  );
}
