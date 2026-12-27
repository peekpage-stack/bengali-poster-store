import { useState } from 'react';
import { Check, Copy } from 'lucide-react';

/**
 * Displays a public Order ID (e.g. PP-2026-000001) with a one-click clipboard copy button.
 */
export default function OrderIdCopy({ orderId, label = 'Order ID', className = '', size = 'md' }) {
  const [copied, setCopied] = useState(false);
  const value = String(orderId || '').trim();
  if (!value) return null;

  const handleCopy = async () => {
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
      } else {
        const el = document.createElement('textarea');
        el.value = value;
        el.setAttribute('readonly', '');
        el.style.position = 'absolute';
        el.style.left = '-9999px';
        document.body.appendChild(el);
        el.select();
        document.execCommand('copy');
        document.body.removeChild(el);
      }
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Ignore clipboard errors gracefully
    }
  };

  return (
    <span className={`inline-flex flex-wrap items-center gap-2 ${className}`}>
      {label && <span className="text-on-surface-variant font-label text-xs">{label}:</span>}
      <span className={`font-mono font-bold text-on-surface ${size === 'lg' ? 'text-lg sm:text-xl' : 'text-xs sm:text-sm'}`}>
        {value}
      </span>
      <button
        type="button"
        onClick={handleCopy}
        className="inline-flex items-center gap-1 rounded-lg border border-surface-container bg-surface px-2 py-1 font-label text-[10px] font-semibold text-on-surface-variant transition-colors hover:border-primary/40 hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        aria-label={`Copy ${value}`}
        title="Copy Order ID"
      >
        {copied ? (
          <>
            <Check className="h-3 w-3 text-emerald-600" />
            <span className="text-emerald-700">Copied</span>
          </>
        ) : (
          <>
            <Copy className="h-3 w-3" />
            <span>Copy</span>
          </>
        )}
      </button>
    </span>
  );
}
