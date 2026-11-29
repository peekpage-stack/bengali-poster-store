# Security configuration and residual risks

This is an implementation handover, not a penetration test, security certification, or guarantee of production readiness. No deployment or production database access was performed.

## Environment selection

`APP_ENV=development` is the default and preserves local Windows workflows. Development loads `backend/.env`, permits local HTTP origins, uses the console email backend, and uses the local in-memory cache. If `DJANGO_SECRET_KEY` is blank, Django generates a process-local key; configure a private local key in `backend/.env` if development sessions must survive restarts.

Set `APP_ENV=production` explicitly for production. Startup then requires an explicit `DJANGO_DEBUG=False`, unique Django and administrator signing keys, non-wildcard hosts, PostgreSQL and MongoDB settings, HTTPS frontend origins, and TLS SMTP settings. It rejects the console email backend, insecure database TLS modes, wildcard hosts, and a shared Django/admin signing key. Production settings do not silently fall back to development configuration.

Copy `backend/.env.example` for local development. Use `deploy/.env.production.example` only as a variable checklist; replace every placeholder through a secret manager or protected deployment environment. Never put secrets in Vite variables: `VITE_*` values are shipped to browsers.

## Request origin and transport

- CORS allows only `CUSTOMER_FRONTEND_URL` and `ADMIN_FRONTEND_URL`; credentialed requests are enabled for the administrator's HttpOnly-cookie flow and remain restricted to those origins.
- Administrator login and cookie-authenticated mutations require a Django CSRF token. `CSRF_TRUSTED_ORIGINS` is explicit, and the CSRF cookie is HttpOnly; the admin client receives a masked token from `/api/admin-portal/csrf/`. CORS controls browser cross-origin reads; it does not authenticate or authorize API requests and is not CSRF protection.
- Production redirects to HTTPS, uses secure Django cookies, enables a cautious 300-second HSTS policy, and leaves `includeSubDomains` and `preload` off. Increase HSTS only after all affected hosts are verified over HTTPS.
- PostgreSQL connections require TLS in production; prefer `POSTGRES_SSLMODE=verify-full` with a trusted CA file. MongoDB TLS is forced in production. SMTP must use TLS or SSL, never both.
- `SECURE_PROXY_SSL_HEADER` and trusted client-IP handling are enabled only for the documented reverse-proxy topology. The proxy must overwrite forwarded headers; the API container is bound to loopback in the Compose example. Do not expose the container port directly to untrusted networks.
- CORS/CSRF frontend origins and the example CSP contain `example.com` placeholders. Replace them consistently before a deployment.

## Authentication and authorization

- Customer access tokens last 15 minutes; refresh tokens last 7 days, rotate, and are blacklisted after rotation/logout. The browser retains customer tokens in `sessionStorage` to preserve tab/session isolation. JavaScript-accessible token storage remains vulnerable to XSS theft; it is not equivalent to HttpOnly-cookie storage.
- Customer logout revokes the submitted refresh token. A previously issued access token remains usable until its short expiry. Password-version checks invalidate customer JWTs after password changes/resets.
- Administrator JWTs use a separate signing key in production, a distinct issuer/audience/type, short expiry, and a MongoDB-backed token version. The browser receives the token only in an HttpOnly, SameSite=Lax cookie scoped to `/api/`; production cookies are Secure. Logout increments the version to revoke that administrator's tokens. MongoDB role/account status is rechecked on protected requests.
- Public administrator login never creates an account. Provision administrators interactively with `python manage.py create_mongo_admin`; no account is created on startup.
- Password reset responses are enumeration-safe, reset tokens expire and are single-use, and reset links use the configured customer frontend URL. Real SMTP delivery still requires a successful test from the eventual provider.
- `docs/authorization-matrix.md` lists endpoint access classes.

## Abuse limits and proxy trust

DRF uses scoped login, registration, password-reset, refresh, logout, and checkout throttles. Production selects Django `DatabaseCache` so limits are shared across workers; provision its table once with `python manage.py createcachetable django_cache`. The Nginx sample adds edge request limits. These are abuse controls, not a complete DDoS or credential-stuffing defence.

Customer auth forms (login, registration, password-reset request) use Google reCAPTCHA v2 in the Firebase-hosted storefront only. The CAPTCHA token is not submitted to or verified by the VPS API; bots that call the API directly bypass the widget. Keep relying on the scoped DRF throttles and edge rate limits for API abuse control. Do not put the reCAPTCHA secret key in any `VITE_*` variable.

The sample Nginx proxy replaces `X-Forwarded-For` with the connected client address. If a trusted CDN/load balancer sits in front of Nginx, configure Nginx real-IP handling with only that provider's documented CIDRs before trusting its client address; never accept arbitrary client-supplied forwarding headers. Keep the application private behind the proxy.

## Data, uploads, and payment boundary

- Checkout recalculates prices and locks inventory in PostgreSQL, but production order placement returns `503` until an approved payment flow exists. Do not enable unpaid production orders.
- Product image uploads validate decoded JPEG/PNG/WebP content, byte size, and pixel count. Production Nginx caps request bodies at 12 MiB; the application default file cap is 10 MiB.
- Uploaded media is user-controlled content. Keep it in the dedicated media volume, back it up separately, and do not execute or serve uploads as application code.
- Product/order changes and administrative activity use audit records. PostgreSQL and MongoDB writes are separate systems, not one distributed transaction; monitor and reconcile audit-write warnings.
- Use least-privilege PostgreSQL and MongoDB identities. Do not use database-owner credentials for normal application traffic.

## Frontend policy

Firebase Hosting and the Nginx example send CSP, MIME-sniffing, frame, referrer, and permissions headers. The CSP permits Google Fonts, Google reCAPTCHA (`script-src` / `frame-src` / `style-src` / `img-src` / `connect-src` for `www.google.com/recaptcha` and `www.gstatic.com/recaptcha`), and the existing story-page Google-hosted images. Referrer-Policy is `strict-origin-when-cross-origin` so reCAPTCHA domain checks work. `style-src-attr 'unsafe-inline'` is the narrow exception needed by existing React inline style attributes; inline scripts remain disallowed. Reassess external assets and the exception before changing the UI. Production storefront builds require `VITE_RECAPTCHA_SITE_KEY`.

The administrator JWT is no longer stored in browser-readable storage. Customer tokens remain JavaScript-accessible by deliberate choice to preserve per-tab session isolation; an XSS could still steal them. Restrict access to the admin frontend at the network/identity layer as well as enforcing API permissions.

## Secrets and remaining work

Tracked source no longer needs hardcoded production credentials. The local backend `.env` is ignored and must never be copied into an image or committed. If a credential was ever committed or shared, rotate that credential with its provider; determine whether Git-history remediation is required separately. History was not rewritten.

Still required before any real launch: select domains and TLS termination, configure and test SMTP, provision external databases and least-privilege identities, establish backup/restore drills and monitoring, review the final CSP with browser tests, verify the admin network restriction, and run independent security testing. No legal/compliance certification is claimed.
