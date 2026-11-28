# API authorization matrix

The backend is the authorization authority. Frontend route guards improve UX only and are not security boundaries.

| Route | Access class | Enforcement / notes |
|---|---|---|
| `GET /` | Public | API index only; contains no credentials or customer data. |
| `GET /health/live/` | Public / infrastructure | Process liveness only; no dependency details. |
| `GET /health/ready/` | Public / infrastructure | Checks PostgreSQL and returns only `ready` or `not_ready`; restrict at the edge if infrastructure policy requires it. |
| `GET /api/products/` | Public | Active catalog only. |
| `GET /api/products/<id>/` | Public | Active product only. |
| `POST /api/auth/register/` | Public, throttled | Creates a customer through the registration serializer. |
| `POST /api/auth/login/` | Public, throttled | Generic credential failures; inactive accounts are rejected. |
| `POST /api/auth/password-reset/` | Public, throttled | Enumeration-safe response. |
| `POST /api/auth/password-reset-confirm/` | Public, throttled | Requires a valid single-use reset token. |
| `POST /api/auth/token/refresh/` | Public with valid refresh token, throttled | Rotation and blacklist checks apply. |
| `POST /api/auth/logout/` | Public with refresh token, throttled | Blacklists the submitted refresh token. |
| `GET /api/auth/me/` | Authenticated customer | Uses the customer identity from the verified JWT. |
| `GET /api/products/manage/` | Authenticated administrator | Mongo-backed administrator permission. |
| `POST /api/products/manage/` | Authenticated administrator | Explicit serializer validation and image allowlist. |
| `GET`, `PUT`, `PATCH`, `DELETE /api/products/manage/<id>/` | Authenticated administrator | Mongo-backed administrator permission; write operations are audited. |
| `POST /api/orders/checkout/preview/` | Authenticated customer | Prices are recalculated by the backend; no order is created. |
| `POST /api/orders/checkout/` | Authenticated customer | Uses the authenticated owner, validated address and server pricing; disabled in production until payment processing is approved. |
| `GET /api/orders/checkout/recover/` | Customer-owned resource | Requires an idempotency key and filters by the authenticated customer. |
| `GET /api/orders/my-orders/` | Authenticated customer | Queryset is restricted to the authenticated customer. |
| `GET /api/orders/my-orders/<id>/` | Customer-owned resource | Object lookup is restricted by authenticated customer ownership. |
| `GET /api/orders/admin/orders/` | Authenticated administrator | Mongo-backed administrator permission; internal notes are controlled by admin serializers. |
| `GET /api/orders/admin/orders/<id>/` | Authenticated administrator | Mongo-backed administrator permission. |
| `PATCH /api/orders/admin/orders/<id>/delivery/` | Authenticated administrator | Validated delivery/status fields and audit trail. |
| `GET /api/orders/admin/dashboard-stats/` | Authenticated administrator | Mongo-backed administrator permission; aggregates PostgreSQL data. |
| `GET /api/admin-portal/csrf/` | Public | Issues a masked CSRF token for the administrator browser client. |
| `POST /api/admin-portal/login/` | Public, throttled, CSRF-protected | Authentication only; cannot bootstrap/create an administrator; sets an HttpOnly cookie. |
| `GET /api/admin-portal/verify/` | Authenticated administrator | Validates cookie token purpose, claims, account state, role, and token version. |
| `POST /api/admin-portal/logout/` | Authenticated administrator, CSRF-protected | Increments the Mongo-backed token version and clears the auth cookie. |
| `GET /api/admin-portal/logs/` | Authenticated administrator | Audit records only; access is denied to customer tokens. |
| `/django-admin/` | Django staff session | Django's session and CSRF protections remain enabled. Do not expose publicly without a separate access policy. |
| `create_mongo_admin` management command | Deployment operator | Interactive local/host command; never an HTTP endpoint and never automatic. |

Customer JWT and administrator JWT validation are separate: admin endpoints require the admin cookie token purpose and live MongoDB account authorization; customer tokens are not accepted as administrator tokens. Unsafe cookie-authenticated administrator requests require CSRF validation. Customer object lookups use the authenticated user rather than a client-supplied owner ID.
