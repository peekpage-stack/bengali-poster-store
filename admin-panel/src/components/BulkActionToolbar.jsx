import { useEffect, useRef } from 'react';
import { AlertTriangle, CheckCircle2, X } from 'lucide-react';

export function SelectAllCheckbox({ checked, indeterminate, onChange, label = 'Select all on current page' }) {
  const ref = useRef(null);

  useEffect(() => {
    if (ref.current) {
      ref.current.indeterminate = Boolean(indeterminate);
    }
  }, [indeterminate]);

  return (
    <input
      ref={ref}
      type="checkbox"
      checked={checked}
      onChange={onChange}
      aria-label={label}
      title={label}
      className="h-4 w-4 rounded border-line text-terracotta focus:ring-terracotta cursor-pointer accent-terracotta"
    />
  );
}

export function BulkActionToolbar({
  selectedCount,
  onClear,
  itemLabel = 'record',
  children,
}) {
  if (!selectedCount) return null;
  const plural = selectedCount === 1 ? itemLabel : `${itemLabel}s`;

  return (
    <div
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-terracotta/40 bg-terracotta-tint/50 px-4 py-3 shadow-2xs"
      role="region"
      aria-label="Bulk actions toolbar"
    >
      <div className="flex flex-wrap items-center gap-3">
        <span className="inline-flex items-center rounded-full bg-ink px-3 py-1 text-xs font-semibold text-linen">
          {selectedCount} {plural} selected (current page)
        </span>
        <button
          type="button"
          onClick={onClear}
          className="inline-flex items-center gap-1 text-xs font-semibold text-muted hover:text-ink underline-offset-2 hover:underline"
        >
          <X size={13} /> Clear Selection
        </button>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {children}
      </div>
    </div>
  );
}

export function BulkResultSummary({ result, onDismiss, itemLabel = 'record' }) {
  if (!result) return null;

  const succeededCount = Number(result.succeeded_count ?? 0);
  const failedCount = Number(result.failed_count ?? 0);
  const results = Array.isArray(result.results) ? result.results : [];
  const failedItems = results.filter((r) => r.status === 'failed');
  const hasFailures = failedCount > 0;

  return (
    <div
      className={`rounded-xl border p-4 text-xs ${
        hasFailures
          ? 'border-amber-300 bg-amber-50/80 text-amber-950'
          : 'border-emerald-200 bg-emerald-50 text-emerald-900'
      }`}
      role="status"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          {hasFailures ? (
            <AlertTriangle size={17} className="mt-0.5 shrink-0 text-amber-600" />
          ) : (
            <CheckCircle2 size={17} className="mt-0.5 shrink-0 text-emerald-600" />
          )}
          <div>
            <p className="font-semibold text-sm">
              {succeededCount} {succeededCount === 1 ? itemLabel : `${itemLabel}s`} updated successfully
              {hasFailures ? `, ${failedCount} failed` : '.'}
            </p>
            {failedItems.length > 0 && (
              <ul className="mt-2 space-y-1 list-disc pl-4 text-xs">
                {failedItems.map((item, idx) => (
                  <li key={`${item.id ?? item.poster_id ?? idx}`}>
                    <span className="font-semibold">
                      {item.label || item.title || `#${item.id ?? item.poster_id}`}:
                    </span>{' '}
                    {item.message}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            className="rounded p-1 hover:bg-black/5"
            aria-label="Dismiss summary"
          >
            <X size={15} />
          </button>
        )}
      </div>
    </div>
  );
}
