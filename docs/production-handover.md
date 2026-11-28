# Production handover checklist

This checklist is intentionally not marked complete. Completing it does not itself constitute deployment approval, a penetration test, or a security certification.

## Code and configuration

- [ ] Review the Stage 10 diff and all migrations.
- [ ] Confirm no `.env`, private key, credential, or production data is tracked or present in build contexts.
- [ ] Generate distinct production Django and admin JWT keys; store them in the approved secret manager.
- [ ] Set explicit non-wildcard hosts and HTTPS customer/admin origins.
- [ ] Replace every `example.com` and certificate/media/IP placeholder in CSP, Firebase Hosting, Nginx, and environment configuration.
- [ ] Verify CSP with current customer and admin builds; review the inline-style exception and external Google assets.
- [ ] Configure production PostgreSQL TLS CA verification and MongoDB TLS, and create least-privilege users.
- [ ] Verify administrator auth cookies are Secure/HttpOnly in production and unsafe requests reject missing or invalid CSRF tokens.
- [ ] Configure production SMTP and successfully deliver a password-reset test email.
- [ ] Keep checkout disabled until a payment flow is approved and reconciled with order/inventory state.

## Platform and operations

- [ ] Select and patch a supported VPS/container host; pin base-image digests.
- [ ] Configure DNS, certificates, firewall, private database networks, and trusted-proxy source ranges.
- [ ] Replace the Nginx admin localhost-only allowlist with a verified VPN/IP/identity-aware policy.
- [ ] Create the PostgreSQL cache table for shared throttling.
- [ ] Set media persistence, encrypted database/media backups, retention, monitoring, alerts, and tested restore procedures.
- [ ] Establish log retention and access controls; verify reset tokens, authorization headers, secrets, and customer PII are not logged.
- [ ] Establish patch cadence, incident contacts, credential rotation, rollback owner, RPO/RTO, and release approval.

## Verification

- [ ] Backend checks, migration drift check, and targeted/full tests pass in CI.
- [ ] Frontend lint/build and full dependency audits pass.
- [ ] Production `manage.py check --deploy` has no unresolved warnings.
- [ ] Browser tests cover storefront, customer session isolation, checkout-disabled state, admin access, image handling, and CSP.
- [ ] Endpoint authorization/ownership matrix is exercised with customer, admin, inactive, wrong-purpose-token, and unauthenticated requests.
- [ ] PostgreSQL, MongoDB, SMTP, proxy, Docker, backup/restore, and health-check behavior are tested in staging.
- [ ] Obtain an independent security review before a public launch; the internal review and automated checks are not a penetration test.
