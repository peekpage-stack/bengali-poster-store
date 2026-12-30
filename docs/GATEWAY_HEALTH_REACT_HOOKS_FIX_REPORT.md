# GatewayHealthTab React Hooks Order Fix Report

## Summary

Fixed the runtime `React has detected a change in the order of Hooks called by GatewayHealthTab` / `Rendered more hooks than during the previous render` error in `admin-panel/src/components/PaymentMonitoringTabs.jsx`.

- **No error boundary workaround or Strict Mode suppression was used.**
- **No admin panel theme, layout, API contract, permission check, or non-polling behavior was changed.**
- **No backend or database changes were required.**

---

## Root Cause

In `GatewayHealthTab` (`admin-panel/src/components/PaymentMonitoringTabs.jsx`, starting at line 486), three `useState` hooks for the on-demand Manual Payment Reconciliation panel were declared **after** two conditional early `return` statements:

- **Before the fix (hook execution trace):**
  1. `useState(null)` — `data` (line 487)
  2. `useState(true)` — `loading` (line 488)
  3. `useState('')` — `error` (line 489)
  4. `useCallback` — `load` (line 491)
  5. `useEffect` — initial fetch (line 504)
  6. **Early return #1:** `if (loading && !data) return ...` (lines 506–508)
  7. **Early return #2:** `if (error) return ...` (lines 509–511)
  8. `useState('')` — `reconcileInput` (**line 539** — skipped during loading/error renders)
  9. `useState(null)` — `reconcileResult` (**line 540** — skipped during loading/error renders)
  10. `useState(false)` — `reconciling` (**line 541** — skipped during loading/error renders)

On the initial loading render, only **5 hooks** executed (`useState`, `useState`, `useState`, `useCallback`, `useEffect`, `undefined`). Once `paymentApi.getGatewayHealth()` resolved and execution bypassed the early returns, **8 hooks** executed, triggering React's Rules of Hooks mismatch error.

---

## Files Modified

- [PaymentMonitoringTabs.jsx](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/admin-panel/src/components/PaymentMonitoringTabs.jsx)

---

## Changes Made

1. **Imported `useRef`** alongside `useCallback`, `useEffect`, and `useState` at line 1.
2. **Moved all reconciliation hooks to the top level of `GatewayHealthTab`** (before `load`, `useEffect`, `handleReconcile`, and all early returns):
   - `reconcileInput` (line 490)
   - `reconcileResult` (line 491)
   - `reconciling` (line 492)
   - `reconcileError` (line 493) — keeps reconciliation validation/API errors inline inside the reconciliation card instead of replacing the entire Gateway Health tab with the top-level `if (error)` view.
   - `isMountedRef` (line 494) — guards async state updates in `load` and `handleReconcile` after unmount.
3. **Moved `handleReconcile` above the early returns** (lines 517–534) so all hooks and callbacks are cleanly grouped before conditional rendering.
4. **Added `useEffect` mount cleanup** (lines 509–515): sets `isMountedRef.current = true` on mount (safe under React Strict Mode double-invocation), calls `load()` once on mount (zero polling), and sets `isMountedRef.current = false` on unmount.
5. **Added defensive `if (!data)` early return** (lines 542–548) after the `loading` and `error` checks so an empty API response cannot throw a null-dereference error when reading `data.active_downtime` or `data.has_events`.
6. **Rendered `reconcileError` inline** inside the Manual Payment Reconciliation panel.

---

## Full-File Hooks Audit (`PaymentMonitoringTabs.jsx`)

Verified via `Select-String` scan and full line-by-line inspection:

| Component | Line | Hooks Declared (Top Level) | Early Returns | Status |
| --- | ---: | --- | --- | --- |
| `MonitoringOverviewTab` | 50 | `useState` ×3 (51–53), `useCallback` (55), `useEffect` (68) | Lines 70, 73, 76 (after all hooks) | PASS |
| `SecurityAlertsTab` | 199 | `useState` ×9 (200–209), `useCallback` (211), `useEffect` (228) | None at component level | PASS |
| `DisputesTab` | 359 | `useState` ×6 (360–366), `useCallback` (368), `useEffect` (381) | None at component level | PASS |
| `GatewayHealthTab` | 486 | `useState` ×7 (487–493), `useRef` (494), `useCallback` (496), `useEffect` (509) | Lines 536, 539, 542 (after all hooks) | PASS |
| `WebhookLogsTab` | 674 | `useState` ×10 (675–685), `useCallback` (687), `useEffect` (707) | None at component level | PASS |

---

## Verification Results

| Check | Result | Details |
| --- | --- | --- |
| Static hook-order scan (`Select-String`) | PASS | Zero hooks appear after any early return across all 5 exported components. |
| Production build (`npx.cmd vite build` in `admin-panel/`) | PASS | Exit code `0`; `1697 modules transformed`, built in `1.25s`. |
| ESLint (`admin-panel/`) | NOT RUN | `eslint` is not installed in `admin-panel/package.json` and the sandbox has no npm registry access. |
| Live browser tab switching & DevTools console check | NOT TESTED | Not executed in a live Chrome session against the running dev server in this turn. |
