import { AlertTriangle, Trash2, X } from 'lucide-react';

/**
 * Reusable Delete Confirmation Modal for PeekPage Admin Panel.
 * Preserves the existing paper/ink/terracotta theme.
 *
 * Standard deletions move items into the centralized Recycle Bin where
 * administrators can restore or permanently delete them anytime.
 */
export default function DeleteConfirmationModal({
  isOpen = true,
  title = 'Confirm Deletion',
  itemLabel = '',
  message = '',
  bulkCount = 0,
  reversible = true,
  confirmText = 'Yes, Delete',
  cancelText = 'Cancel',
  loading = false,
  onConfirm,
  onCancel,
  children = null,
}) {
  if (!isOpen) return null;

  const defaultMessage = bulkCount > 1
    ? `Are you sure you want to delete ${bulkCount} selected items? ${
      reversible
        ? 'They will be moved to the Recycle Bin where you can restore them anytime.'
        : 'This action is permanent and cannot be undone.'
    }`
    : itemLabel
      ? `Are you sure you want to delete "${itemLabel}"? ${
        reversible
          ? 'It will be moved to the Recycle Bin where you can restore it anytime.'
          : 'This action is permanent and cannot be undone.'
      }`
      : reversible
        ? 'Are you sure you want to delete this item? It will be moved to the Recycle Bin where you can restore it anytime.'
        : 'Are you sure you want to proceed? This action is permanent and cannot be undone.';

  return (
    <div
      className="fixed inset-0 z-[90] flex items-center justify-center bg-ink/50 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="global-delete-modal-title"
    >
      <div className="w-full max-w-md rounded-xl border border-line bg-paper p-6 shadow-2xl animate-fade-in">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${
              reversible ? 'bg-terracotta/15 text-terracotta' : 'bg-danger/15 text-danger'
            }`}>
              {reversible ? <Trash2 size={17} /> : <AlertTriangle size={17} />}
            </div>
            <h3 id="global-delete-modal-title" className="font-serif text-lg font-semibold text-ink">
              {title}
            </h3>
          </div>
          <button
            type="button"
            onClick={onCancel}
            disabled={loading}
            aria-label="Close"
            className="rounded p-1 text-muted hover:bg-sand hover:text-ink disabled:opacity-50"
          >
            <X size={16} />
          </button>
        </div>

        <p className="mt-3 text-xs leading-relaxed text-muted">
          {message || defaultMessage}
        </p>

        {!reversible && (
          <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[11px] font-medium text-danger">
            Warning: This action is permanent and cannot be undone.
          </div>
        )}

        {children && <div className="mt-3">{children}</div>}

        <div className="mt-5 flex items-center justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            disabled={loading}
            className="btn btn-outline btn-sm"
          >
            {cancelText}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={loading}
            className="btn btn-sm bg-danger text-white hover:bg-red-700 disabled:opacity-50"
          >
            {loading ? 'Processing…' : confirmText}
          </button>
        </div>
      </div>
    </div>
  );
}
