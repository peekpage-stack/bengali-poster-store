import { useCallback, useEffect, useMemo, useState } from 'react';

export function pruneSelectionToVisible(selectedIds, visibleIds) {
  const visibleSet = new Set(visibleIds);
  const next = selectedIds.filter((id) => visibleSet.has(id));
  return next.length === selectedIds.length ? selectedIds : next;
}

export function toggleSelectionId(selectedIds, id) {
  return selectedIds.includes(id)
    ? selectedIds.filter((x) => x !== id)
    : [...selectedIds, id];
}

export function toggleAllOnPageSelection(selectedIds, visibleIds) {
  const prevSet = new Set(selectedIds);
  if (visibleIds.length > 0 && visibleIds.every((id) => prevSet.has(id))) {
    return [];
  }
  return [...visibleIds];
}

/**
 * Reusable page-scoped bulk selection hook for paginated admin tables.
 * Automatically synchronizes selection with currently displayed records
 * so records from unrelated filters or pages are never accidentally selected.
 */
export function useBulkSelection(items = [], getId = (item) => item.id) {
  const [selectedIds, setSelectedIds] = useState([]);

  const visibleIds = useMemo(
    () => items.map((item) => getId(item)).filter((id) => id !== undefined && id !== null),
    [items, getId]
  );

  // Keep selection synchronized with currently displayed records
  useEffect(() => {
    setSelectedIds((prev) => pruneSelectionToVisible(prev, visibleIds));
  }, [visibleIds]);

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);

  const isSelected = useCallback((id) => selectedSet.has(id), [selectedSet]);

  const toggleOne = useCallback((id) => {
    setSelectedIds((prev) => toggleSelectionId(prev, id));
  }, []);

  const allOnPageSelected = visibleIds.length > 0 && visibleIds.every((id) => selectedSet.has(id));
  const someOnPageSelected = visibleIds.some((id) => selectedSet.has(id)) && !allOnPageSelected;

  const toggleSelectAllOnPage = useCallback(() => {
    setSelectedIds((prev) => toggleAllOnPageSelection(prev, visibleIds));
  }, [visibleIds]);

  const clearSelection = useCallback(() => {
    setSelectedIds([]);
  }, []);

  const selectedItems = useMemo(
    () => items.filter((item) => selectedSet.has(getId(item))),
    [items, selectedSet, getId]
  );

  return {
    selectedIds,
    selectedSet,
    selectedCount: selectedIds.length,
    selectedItems,
    isSelected,
    toggleOne,
    allOnPageSelected,
    someOnPageSelected,
    toggleSelectAllOnPage,
    clearSelection,
  };
}
