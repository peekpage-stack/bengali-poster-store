# Bengali Poster Store --- Antigravity Project Build Guide

> **Purpose:** Keep this file in the project repository and provide it
> to Antigravity as persistent project context. It defines the known
> architecture, implementation boundaries, and instructions for building
> the application in a reliable, incremental way.
>
> **Source of truth:** The project structure and technology choices
> below are based on the supplied `Project Structure.txt`. Where
> requirements are not specified, Antigravity must ask or mark a clear
> TODO instead of silently inventing business rules.

## 1. Project Overview

Build an online Bengali poster store with: - A customer-facing React
storefront. - A Django REST Framework API backend. - A React-based local
admin dashboard. - Poster catalog, product variants/sizes, pricing,
customer checkout, order fulfillment, customer accounts, and order
tracking. - Cloud storage for poster images and cloud/local services for
deployment and development.

### Known deployment and data choices

  -----------------------------------------------------------------------
  Component                           Known choice
  ----------------------------------- -----------------------------------
  Backend API                         Django + Django REST Framework

  Backend deployment                  Docker container; Google Cloud Run

  Customer frontend                   React + Vite

  Customer frontend hosting           Firebase Hosting

  Admin dashboard                     React + Vite; run locally on HP
                                      OMEN

  Relational database                 Supabase PostgreSQL

  MongoDB                             MongoDB Atlas; admin logs/data and
                                      related admin functionality

  Poster image storage                Google Cloud Storage

  Styling                             Tailwind CSS; customer frontend
                                      mentions glassmorphism effects

  Local orchestration                 Optional `docker-compose.yml` for
                                      Django and local services
  -----------------------------------------------------------------------

**Important:** Do not assume MongoDB should replace PostgreSQL for core
transactional data. Follow the existing project settings and ask before
changing data ownership or database responsibilities.

## 2. Repository Structure

Preserve this structure unless a change is necessary and explained:

``` text
bengali-poster-store/
├── .gitignore
├── README.md
├── firebase.json
├── docker-compose.yml
│
├── backend/
│   ├── Dockerfile
│   ├── manage.py
│   ├── requirements.txt
│   ├── config/
│   │   ├── __init__.py
│   │   ├── asgi.py
│   │   ├── settings.py
│   │   ├── urls.py
│   │   └── wsgi.py
│   ├── apps/
│   │   ├── products/
│   │   ├── orders/
│   │   ├── accounts/
│   │   └── admin_panel/
│   └── utils/
│       └── gcs_storage.py
│
├── customer-frontend/
│   ├── package.json
│   ├── tailwind.config.js
│   ├── vite.config.js
│   ├── public/
│   └── src/
│       ├── assets/
│       ├── components/
│       ├── context/
│       ├── pages/
│       ├── services/
│       ├── App.jsx
│       └── main.jsx
│
└── admin-panel/
    ├── package.json
    ├── tailwind.config.js
    ├── vite.config.js
    └── src/
        ├── assets/
        ├── components/
        ├── context/
        ├── pages/
        ├── services/
        ├── App.jsx
        └── main.jsx
```

## 3. Module Responsibilities

### Backend --- `backend/`

Implement the Django REST Framework API.

-   `config/settings.py`: Django settings; PostgreSQL (Supabase) and
    MongoDB Atlas configuration as required by the project.
-   `config/urls.py`: API route registration.
-   `apps/products/`: poster catalog, sizes, variants, prices, stock,
    and product APIs.
-   `apps/orders/`: checkout/order creation, customer orders,
    fulfillment, and order tracking APIs.
-   `apps/accounts/`: customer authentication and profiles.
-   `apps/admin_panel/`: admin-related handlers and MongoDB logging/data
    integration.
-   `utils/gcs_storage.py`: Google Cloud Storage custom storage handler.
-   `Dockerfile`: containerize the backend for Cloud Run.
-   `requirements.txt`: explicitly declare dependencies.

Create complete Django app files as needed (models, serializers, views,
urls, tests, admin, migrations). Keep business logic out of large view
functions when practical.

### Customer Frontend --- `customer-frontend/`

React storefront deployed to Firebase Hosting.

Known pages: - Home - Product Detail - Login - Register - Checkout -
Order Tracking

Known component examples: - Navbar - Footer - ProductCard - CartDrawer -
FrameVisualizer

Known context: - `CartContext`: cart state, with localStorage mentioned
in the structure. - `AuthContext`: customer authentication state.

Known services: - Axios client configured to communicate with the Django
API deployed on Cloud Run.

Use Tailwind CSS. The project structure notes glassmorphism effects; use
them thoughtfully and maintain readable contrast and responsive layouts.

### Admin Dashboard --- `admin-panel/`

React admin dashboard intended to run locally on the HP OMEN computer.

Known pages: - Admin Login - Dashboard - Product Manager - Order
Fulfillment

Known components: - Sidebar - Header - ProductModal (one-image upload,
price, and stock) - OrderRow

Known context: - `AdminAuthContext`; the structure notes
MongoDB-validated sessions.

Known services: - Admin API services connecting to Django and MongoDB.

**Security requirement:** Do not place database credentials, service
account secrets, or privileged MongoDB credentials in frontend code. Any
privileged operations must be handled server-side. Validate and
authorize admin requests on the backend; do not treat client-side checks
as security.

## 4. Antigravity Working Instructions

Follow these instructions for every task:

1.  **Inspect before editing.** Review the existing files, dependencies,
    configuration, and git status before changing anything.
2.  **Respect the repository.** Do not replace working code or
    restructure folders without a clear reason.
3.  **Build incrementally.** Implement one module or feature at a time;
    avoid generating the entire application in one giant change.
4.  **Plan first.** For a multi-file task, provide a short plan and
    identify files to create or modify.
5.  **Keep layers separate.** Frontend UI, API clients, backend
    serializers/views, domain logic, and persistence should have clear
    responsibilities.
6.  **Use environment variables.** Keep secrets and environment-specific
    configuration out of source control. Provide `.env.example` with
    placeholder names only.
7.  **Do not invent requirements.** For unspecified payment provider,
    shipping rules, tax rules, currency, product schema, admin roles, or
    business policies, create a TODO or ask a focused question.
8.  **Validate input.** Use backend validation and appropriate HTTP
    status codes. Never rely only on frontend validation.
9.  **Handle errors clearly.** Provide user-friendly frontend error
    states and useful server logs without exposing secrets or sensitive
    data.
10. **Accessibility and responsiveness.** Use semantic HTML,
    keyboard-accessible controls, labels, loading/empty/error states,
    and mobile-friendly layouts.
11. **Test changes.** Add or update tests for backend logic and
    meaningful frontend behavior. Run relevant tests, lint/build checks
    where configured.
12. **Report honestly.** At the end of a task, summarize files changed,
    behavior added, commands/tests run, results, and remaining TODOs.
    Never claim a test passed if it was not run.
13. **Avoid destructive actions.** Do not delete user data, migrations,
    files, or configuration without explicit approval.
14. **No fake integrations.** If a cloud service or credential is
    unavailable, implement a clean integration boundary and document the
    setup required. Do not pretend deployment or external connectivity
    was verified.

## 5. Development Sequence

Use this order unless the user requests a different priority:

### Phase 1 --- Inspect and establish baseline

-   Inspect repository and current code.
-   Confirm Python, Node.js, package manager, Django, and React versions
    from existing files.
-   Identify missing files and configuration.
-   Document how to run each app locally.
-   Verify `.gitignore` excludes `.env`, secrets, virtual environments,
    `node_modules`, and build outputs.

### Phase 2 --- Backend foundation

-   Configure Django settings and environment variable loading.
-   Configure Supabase PostgreSQL connection.
-   Establish API routing and a consistent response/error approach.
-   Set up the four Django apps and initial migrations.
-   Add health/status endpoint and tests.
-   Configure CORS for the actual customer/admin origins.

### Phase 3 --- Product catalog

-   Define product/variant/size/pricing/stock model only after
    confirming business rules.
-   Implement product listing and detail endpoints.
-   Add admin-side product management APIs.
-   Integrate poster image upload through Google Cloud Storage.
-   Validate image type and size; do not expose private service
    credentials.

### Phase 4 --- Customer storefront

-   Build shared layout and reusable components.
-   Connect product listing/detail screens to the API.
-   Implement cart context and persistence.
-   Implement registration/login using the chosen secure authentication
    design.
-   Implement checkout only after payment, shipping, and order
    requirements are confirmed.
-   Implement order tracking using authorized API access.

### Phase 5 --- Admin panel

-   Implement admin login and backend-enforced authorization.
-   Build dashboard, product manager, and order fulfillment views.
-   Implement one-image upload, price, and stock editing.
-   Connect the UI to Django API endpoints.
-   Keep privileged MongoDB access on the server side.

### Phase 6 --- Integration and deployment readiness

-   Test customer and admin workflows end-to-end.
-   Verify Docker build and local Compose configuration.
-   Prepare Cloud Run backend configuration.
-   Prepare Firebase Hosting configuration.
-   Document Supabase, MongoDB Atlas, and Google Cloud Storage setup.
-   Do not deploy without user approval and credentials.

## 6. Configuration and Secret Management

Use environment variables for settings such as (names are suggestions;
align them with existing code):

``` env
# Django
DJANGO_SECRET_KEY=
DJANGO_DEBUG=
DJANGO_ALLOWED_HOSTS=
CORS_ALLOWED_ORIGINS=

# PostgreSQL / Supabase
DATABASE_URL=

# MongoDB Atlas
MONGODB_URI=
MONGODB_DATABASE=

# Google Cloud Storage
GCS_BUCKET_NAME=
GOOGLE_APPLICATION_CREDENTIALS=

# Frontend API
VITE_API_BASE_URL=
```

-   Never commit real values.
-   Add a safe `.env.example`.
-   Ensure frontend environment variables contain only public
    configuration.
-   Check `.gitignore` before creating secret/config files.

## 7. Quality Checklist

Before marking a feature complete:

-   [ ] Existing project structure retained.
-   [ ] No credentials or secrets committed.
-   [ ] Backend validation and authorization implemented.
-   [ ] Frontend loading, empty, success, and error states handled.
-   [ ] Responsive and accessible UI.
-   [ ] Tests added/updated and relevant checks run.
-   [ ] API integration matches actual endpoint contracts.
-   [ ] Setup/documentation updated.
-   [ ] Unresolved requirements clearly listed.

## 8. Requirements To Confirm (Do Not Guess)

These items are not defined in the supplied project structure:

-   Product fields and poster variant/size options.
-   Currency, pricing rules, discounts, and tax calculation.
-   Payment gateway and payment confirmation flow.
-   Shipping provider, delivery zones, shipping charges, and address
    format.
-   Order statuses and cancellation/refund rules.
-   Customer authentication method and token/session strategy.
-   Admin roles and permissions.
-   MongoDB's exact responsibility versus PostgreSQL.
-   Whether product images are public or access-controlled.
-   API versioning and expected request/response schemas.

Ask the user only for the requirement needed to proceed with the current
feature; do not block unrelated setup work.

## 9. Task Prompt Template

When starting a new Antigravity task, use this template:

``` text
Read PROJECT_BUILD_GUIDE.md and inspect the repository before making changes.

Task:
[Describe one specific feature or fix]

Constraints:
- Preserve the existing architecture and folder structure.
- Do not invent business rules; ask or leave TODOs for unspecified requirements.
- Keep secrets out of source control.
- Implement in small, reviewable steps.
- Add/update tests and run relevant checks.

Before editing: summarize the plan and files expected to change.
After editing: summarize changes, tests and their actual results, and remaining TODOs.
```

## 10. Completion Report Format

Antigravity should finish each implementation task with:

``` text
### Completed
- ...

### Files changed
- ...

### Validation
- Command: ...
- Result: PASS / FAIL / NOT RUN

### Remaining TODOs / Questions
- ...
```






