---
name: Admin Panel Docs
overview: Create a detailed Markdown reference documenting every admin-panel feature and every React/supporting module, based on the current `admin-panel/` source.
todos: []
isProject: false
---

# Admin panel features and components MD

## Deliverable

Create [`docs/admin-panel.md`](docs/admin-panel.md) — a single detailed reference covering features and the full component inventory of the local PeekPage admin panel.

## Document structure

1. **Overview**
   - Local Vite React app (`admin-panel/`), not Firebase-hosted
   - Routes from [`admin-panel/src/App.jsx`](admin-panel/src/App.jsx): `/login`, `/` (Dashboard), `/products`, `/orders`
   - Auth: HttpOnly-cookie JWT via MongoDB admin portal; CSRF on mutating requests ([`admin-panel/src/services/api.js`](admin-panel/src/services/api.js))

2. **Features (by area)** — describe what admins can actually do today:
   - **Sign-in / session**: username/password login, session verify on load, logout, unauthorized event clears session
   - **Dashboard**: date presets + custom range (Asia/Kolkata), KPI cards, status distribution bars, revenue/orders trend charts, recent Mongo activity log, refresh, deep-links into products/orders
   - **Products**: list/search, active/low-stock counts, create/edit/delete posters (JPG/PNG upload, categories, price, stock, active flag), open-create via Header “New poster”
   - **Orders**: paginated list (page size 20), status filter + search, view details modal, delivery update modal (status transitions, courier/tracking/notes, cancellation reason, optimistic concurrency / stale conflict handling)

3. **Component inventory (complete)**
   - Count and list every UI building block under `src/`:
     - Shell: `App` / `Protected`, `Sidebar`, `Header`
     - Pages: `AdminLogin`, `Dashboard` (incl. local `MetricCard`), `ProductManager`, `OrderFulfillment`
     - Shared UI: `DashboardTrendChart`, `ProductModal`, `OrderRow`, `StatusBadge`, `OrderDetailsModal`, `DeliveryUpdateModal`
   - For each: path, purpose, key props/exports, notable behavior
   - Supporting modules (not visual components, but documented in a separate section): `AdminAuthContext`, `useAsync` (present, currently unused), `api`, `adminAuthApi`, `adminService`, `productManagementApi`, `orderStatus`

4. **API map** (brief table tying features to endpoints already used in services):
   - `/admin-portal/csrf|login|verify|logout/`
   - `/orders/admin/dashboard-stats/`, `/admin-portal/logs/`
   - `/products/manage/` CRUD
   - `/orders/admin/orders/` list/detail + `/delivery/` patch

5. **Totals summary** at the top or end (exact counts from the inventory sections so the “total components” ask is explicit).

## Approach

- Write from the current source only; do not invent future features.
- Keep prose detailed but structured with headings/lists for scanability.
- Place the file in `docs/` to match existing handover docs; do not edit the plan file.