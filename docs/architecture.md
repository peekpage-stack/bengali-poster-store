# Application architecture

```mermaid
flowchart LR
  customer[Customer browser<br/>React + Vite]
  admin[Restricted admin browser<br/>React + Vite]
  proxy[HTTPS reverse proxy<br/>Nginx]
  api[Django REST API<br/>Gunicorn + WhiteNoise]
  pg[(PostgreSQL<br/>customers, catalog, orders)]
  mongo[(MongoDB<br/>admin accounts, audit logs)]
  media[(Persistent media storage)]
  smtp[Configured SMTP provider]

  customer -->|HTTPS + customer JWT| proxy
  admin -->|HTTPS + HttpOnly admin cookie + CSRF token| proxy
  proxy --> api
  api -->|ORM + TLS| pg
  api -->|PyMongo + TLS in production| mongo
  api --> media
  api -->|password reset messages| smtp
```

## Trust boundaries

- Customer and administrator React apps are public JavaScript clients. Validation in either frontend is for UX only; Django serializers, pricing services, ownership filters, and permission classes enforce the trusted rules.
- The reverse proxy is the only public entry point in the example. It terminates HTTPS, applies body/rate limits, and sanitizes forwarded headers. The Django container binds to loopback.
- PostgreSQL is the source of truth for customers, products, prices, orders, stock, and order history. MongoDB stores administrator identities and administrative audit entries. Cross-database actions cannot be committed atomically; failures must be monitored and reconciled.
- Uploaded product artwork is stored separately from source code and databases. It is validated as an image before use and must be included in backup/restore.
- Django customer tokens and custom administrator tokens have separate claims and authorization paths. The admin JWT is held in an HttpOnly cookie and unsafe admin requests require CSRF validation; administrator permissions also check the live MongoDB account role/status and token version.
- Password reset email uses a configured customer frontend origin, not the request `Host` header.

## Runtime configuration

`config.settings` selects local development by default and production only with `APP_ENV=production`. The single module validates production secrets, allowed origins/hosts, database transport, email configuration, TLS/proxy flags, upload limits, token lifetimes, and production cache behavior. Keep the environment-specific settings in secret-managed deployment variables rather than source-controlled files.

Production order creation is intentionally unavailable until a payment flow is designed, integrated, tested, and approved. Checkout preview remains available to authenticated customers.
