# VPS deployment preparation

This is a future deployment runbook. No VPS, DNS, production service, or production database was provisioned or changed.

## Architecture and prerequisites

- Build the Django API image from `backend/`; it runs Gunicorn as UID/GID 10001, uses WhiteNoise for collected Django static assets, and persists uploads in a separate volume.
- Run PostgreSQL and MongoDB as separately provisioned services with private network access, TLS, backups, and least-privilege application users. The Compose example intentionally does not create either database.
- Terminate TLS at a trusted Nginx reverse proxy. Bind the API container to `127.0.0.1:8000`; do not publish it directly to the Internet.
- Build the React storefront and admin panel as static assets. Restrict the admin frontend by VPN, a trusted IP allowlist, or an identity-aware access gateway in addition to its API authorization.
- Use a supported Node version satisfying the pinned Vite release (Node 20.19+; the current local Windows environment uses a newer Node version). Pin production base-image digests and update them through a tested patch process.

## Configuration and build

1. Choose and verify `api`, `shop`, and `admin` hostnames and HTTPS origins. Set the same values in Django environment variables, frontend build variables, the Firebase CSP (if used), and `deploy/nginx/peekpage.conf`.
2. Create a protected `deploy/.env.production` from `deploy/.env.production.example` on the future host. Replace every placeholder. Keep it out of Git, image layers, build logs, and support tickets. Use a secret manager where available.
3. Configure `DJANGO_SECRET_KEY` and `ADMIN_JWT_SIGNING_KEY` as distinct random secrets of at least 50 characters. Configure explicit `DJANGO_ALLOWED_HOSTS`, database hosts/users/passwords, TLS, frontend origins, MongoDB URI, and real SMTP credentials. Do not copy values from any local `.env`.
4. Prefer `POSTGRES_SSLMODE=verify-full` with a trusted `POSTGRES_SSLROOTCERT`; production rejects non-TLS PostgreSQL modes. MongoDB TLS is forced by the application. Restrict database roles to the required database and operations.
   The Compose sample mounts `/etc/peekpage/postgres-ca.pem` read-only at `/run/secrets/postgres-ca.pem`; install the database CA at that host path or deliberately adjust the mount and environment variable together.
5. Build the API image (do not run this command from this handover):

   ```sh
   docker compose -f deploy/compose.yaml build
   ```

   The build context excludes environment files and uploaded media. The Dockerfile fails if static collection fails; it does not migrate a database or create an administrator.
6. Configure frontend build environments. `VITE_API_URL` is public browser configuration, not a secret. The admin panel also uses `VITE_CUSTOMER_FRONTEND_URL`.

   ```sh
   npm --prefix customer-frontend ci
   npm --prefix customer-frontend run build
   npm --prefix admin-panel ci
   npm --prefix admin-panel run build
   ```

   Publish the resulting static directories only through the selected trusted hosting/proxy. This runbook does not invoke Firebase deploy or publish any build.

## First-start operations

Perform these only after reviewing a deployment plan, taking a database backup, and verifying the target is not a production database by mistake:

1. Apply reviewed migrations using the dedicated migration procedure:

   ```sh
   docker compose -f deploy/compose.yaml run --rm api python manage.py migrate
   docker compose -f deploy/compose.yaml run --rm api python manage.py createcachetable django_cache
   ```

   `createcachetable` is required once for shared production DRF throttling.
2. Create the first MongoDB administrator interactively and manually:

   ```sh
   docker compose -f deploy/compose.yaml run --rm api python manage.py create_mongo_admin
   ```

   Do not pipe a password or pass one as a command argument. The command does not run at startup.
3. Start the API only after secrets and external database access are verified. The Compose readiness health check requires PostgreSQL. MongoDB health is exercised by administrator endpoints; readiness does not disclose or probe MongoDB.
4. Test customer/admin login, password reset and actual email delivery, public/admin API permissions, upload handling, order tracking, token refresh/logout, and backups in a non-production environment.

## Reverse proxy and host-specific steps

- Install `deploy/nginx/peekpage-proxy-headers.conf` as `/etc/nginx/snippets/peekpage-proxy-headers.conf`; then validate with `nginx -t` before reload. The snippet overwrites `X-Forwarded-For` and sets the trusted scheme.
- Replace all `example.com` names, TLS certificate paths, and media paths. Acquire and verify certificates separately; no certificate is included or requested here.
- The admin static-site location is deliberately fail-closed to localhost in the sample. Replace it with actual VPN/approved CIDRs or an identity-aware proxy before administrator access. If a CDN/load balancer is in front of Nginx, trust only its documented source CIDRs in Nginx real-IP configuration.
- Nginx body limit is 12 MiB, slightly above the app's 10 MiB image limit so the serializer can return a clear validation response. Set an appropriate request timeout and rate limits for the actual traffic.
- Firebase Hosting's customer CSP contains `api.example.com` and the existing Google font/story image hosts. Update CSP and allowed resources deliberately; it does not configure the API, admin host, or database.
- HSTS starts at 300 seconds with subdomains and preload disabled. Raise the value only after HTTPS is stable across all affected hosts.
- The sample access log omits URL paths, query strings, and referrers to reduce reset-token and personal-data leakage. Keep proxy and application logs access-controlled and define retention.

## Local Windows development

Development remains the default. Copy `backend/.env.example` to `backend/.env`, fill in local PostgreSQL connection values, and run Django with the repository's existing virtual environment. Frontends use their `.env.example` `VITE_API_URL`; run Vite on the existing local ports. Production TLS, domains, SMTP, and proxy settings are not required for local development.
