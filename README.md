# PeekPage / Bengali Poster Store

PeekPage is a Bengali poster storefront with a React customer app, a React admin panel, and a Django REST API. PostgreSQL stores customer/catalog/order data; MongoDB stores administrator accounts and administrative audit records.

## Components

- `customer-frontend/` — React + Vite storefront, using the Django API for active product and order data.
- `admin-panel/` — React + Vite administrator dashboard.
- `backend/` — Django REST Framework API and management commands.
- `deploy/` — Example future VPS Compose/Nginx configuration. These files are templates, not a deployment.
- `docs/` — Security, authorization, architecture, backup/restore, testing/rollback, and handover guidance.

## Local Windows development

Prerequisites: Python 3.11, Node.js 20.19 or newer, PostgreSQL, and MongoDB. Configure only local development services; no production domain, SMTP account, or TLS certificate is needed.

### Backend

From PowerShell:

```powershell
cd backend
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Edit the ignored `backend/.env` with local PostgreSQL connection values. Do not commit it. The default local email backend prints password-reset messages to the Django console. Create an administrator explicitly when needed:

```powershell
.\.venv\Scripts\python.exe manage.py create_mongo_admin
```

The command prompts for credentials without echoing the password.

### Customer storefront

In another PowerShell window:

```powershell
cd customer-frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

The local Vite origin is `http://localhost:5173`.

### Administrator panel

In another PowerShell window:

```powershell
cd admin-panel
Copy-Item .env.example .env
npm ci
npm run dev
```

The local Vite origin is `http://localhost:5174`. Sign in with an administrator provisioned in MongoDB; there is no public demo/bootstrap account. Both frontend `.env` files accept `VITE_API_URL=http://127.0.0.1:8000/api`. The admin panel may set `VITE_CUSTOMER_FRONTEND_URL` to change its storefront link.

## Validation

See [testing and rollback](docs/testing-and-rollback.md) for backend tests, migration checks, frontend builds/audits, staging gates, and recovery principles. Production order creation is intentionally disabled until an approved payment flow is implemented.

## Deployment status

This repository contains deployment preparation only. No cloud/VPS infrastructure, DNS, production service, or production database was provisioned or changed. Read the [security guide](docs/security.md), [authorization matrix](docs/authorization-matrix.md), [deployment runbook](docs/deployment.md), [backup/restore guide](docs/backup-restore.md), [architecture](docs/architecture.md), and [handover checklist](docs/production-handover.md) before considering a future release.
