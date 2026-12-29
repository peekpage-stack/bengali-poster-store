# PeekPage — Complete Project Setup, Execution & New Device Installation Guide

> **Document Scope:** Verified beginner-friendly Windows 11 local development guide, architecture reference, backup/restore manual, and future Ubuntu VPS deployment checklist for the **PeekPage** (`bengali-poster-store`) project.
>
> **Important Security Notice:** All examples in this document use **placeholder values only**. Never commit real passwords, API keys, JWT signing keys, `.env` files, or backup encryption passwords to Git.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Complete Project Structure](#2-complete-project-structure)
3. [Software and Prerequisites](#3-software-and-prerequisites)
4. [Environment Variables and Configuration](#4-environment-variables-and-configuration)
5. [Database Setup (PostgreSQL & MongoDB)](#5-database-setup-postgresql--mongodb)
6. [Backend Setup and Execution](#6-backend-setup-and-execution)
7. [Customer Frontend Setup and Execution](#7-customer-frontend-setup-and-execution)
8. [Admin Panel Setup and Execution](#8-admin-panel-setup-and-execution)
9. [Windows Backup Agent Setup](#9-windows-backup-agent-setup)
10. [How to Run the Entire Project](#10-how-to-run-the-entire-project)
11. [Complete New Device Setup Guide](#11-complete-new-device-setup-guide)
12. [Database Backup and Restoration](#12-database-backup-and-restoration)
13. [Common Errors and Troubleshooting](#13-common-errors-and-troubleshooting)
14. [Development Workflow](#14-development-workflow)
15. [Production Deployment Preparation (Future Ubuntu VPS)](#15-production-deployment-preparation-future-ubuntu-vps)
16. [Security Checklist](#16-security-checklist)

---

## 1. Project Overview

**PeekPage** is a Bengali poster e-commerce web application built inside the `bengali-poster-store/` directory. It separates customer shopping, store administration, backend APIs, databases, and backup tooling into distinct components.

### Architecture Summary

| Component | Technology Stack | Purpose | Local URL / Port |
|---|---|---|---|
| **Customer Frontend** | React `19.3.1`, React Router `7.18.5`, Vite `8.3.6`, Tailwind CSS `3.4.19`, Axios `1.21.0` | Public storefront for browsing posters, cart, checkout, customer accounts, orders | `http://localhost:5173` |
| **Admin Panel** | React `18.3.1`, React Router `7.18.7`, Vite `8.4.5`, Tailwind CSS `3.4.19`, Axios `1.21.0` | Store dashboard for managing products, inventory, orders, payments, promotions, backups | `http://localhost:5174` |
| **Django Backend** | Python (`3.11+` recommended; `3.14.6` verified locally), Django `5.2.19`, DRF `3.18.3`, SimpleJWT `5.5.1` | REST API, business logic, auth, media handling, backup orchestration | `http://127.0.0.1:8000` |
| **PostgreSQL** | PostgreSQL (`19.0` client tools verified locally; any supported version compatible with `psycopg2-binary==2.9.13`) | Main relational database (customers, products, orders, inventory, payments, backup logs) | `127.0.0.1:5432` |
| **MongoDB** | MongoDB + PyMongo `4.20.2` + `bcrypt==5.0.0` | Exclusive store for Admin Panel authentication, roles, and admin audit logs | `127.0.0.1:27017` |
| **Windows Backup Agent** | FastAPI `0.168.4`, Uvicorn `0.58.0`, psutil `7.2.2`, requests `2.34.2`, pydantic `2.14.4` | Local Windows 11 helper for folder/USB selection, tool health, and local/USB encrypted backup sync | `http://127.0.0.1:8765` |

### How Components Communicate

```mermaid
flowchart LR
    Customer["Customer Browser\nhttp://localhost:5173"] -->|REST API JSON| Backend["Django Backend\nhttp://127.0.0.1:8000/api"]
    Admin["Admin Browser\nhttp://localhost:5174"] -->|REST API + Admin JWT| Backend
    Backend -->|psycopg2 / ORM| PG[("PostgreSQL\nbengali_poster_db\n:5432")]
    Backend -->|PyMongo| Mongo[("MongoDB\nadmin_portal_db\n:27017")]
    Backend -->|Local HTTP Proxy\n6-Digit Pairing Session| Agent["Windows Backup Agent\nhttp://127.0.0.1:8765"]
    Agent -->|Subprocess| Tools["Restic / pg_dump / pg_restore"]
    Agent --> LocalDir["Local Windows Folder\n(Encrypted Backup)"]
    Agent --> USB["USB Pendrive\n(Encrypted Backup)"]
    Backend -.->|Future Deployment Only| VPS["Ubuntu VPS Backup\n/var/backups/peekpage/"]
```

### Current Operating Mode: Pre-Deployment Local Development

- The Ubuntu VPS has **not** been deployed yet.
- The backup system automatically runs in **Local Development Mode** (`deployment_mode: "local_development"`).
- In the Admin Panel, the **VPS** backup destination is shown as **`Not Configured – VPS Not Deployed`** rather than a red error.
- **Local Windows** and **USB Pendrive** backups work independently without requiring SSH or a VPS connection.
- When you later install `/etc/peekpage-backup/backup.conf` on an Ubuntu VPS, the VPS backup workflow activates automatically.

---

## 2. Complete Project Structure

Actual project root: `bengali-poster-store/` (inside your workspace folder).

```text
bengali-poster-store/
├── README.md                          # Original short project overview
├── PROJECT_SETUP_AND_EXECUTION_GUIDE.md  # This master documentation file
├── QUICK_START.md                     # Fast daily startup cheat sheet
├── NEW_DEVICE_SETUP.md                # Compact new-PC migration checklist
├── TROUBLESHOOTING.md                 # Common errors & quick fixes
├── .gitignore                         # Ignores .env, .venv, node_modules, media, backups
│
├── customer-frontend/                 # React customer storefront (port 5173)
│   ├── .env.example                   # Frontend env template
│   ├── package.json                   # Dependencies & npm scripts
│   ├── vite.config.js                 # Vite config (requires VITE_RECAPTCHA_SITE_KEY on build)
│   └── src/                           # React source code
│
├── admin-panel/                       # React Admin Dashboard (port 5174)
│   ├── .env.example                   # Admin env template
│   ├── package.json                   # Dependencies & npm scripts
│   ├── vite.config.js                 # Vite config (port 5174)
│   └── src/
│       ├── pages/BackupRecoveryManager.jsx  # Backup & Recovery UI
│       └── services/backupApi.js      # Backup API client
│
├── backend/                           # Django REST API (port 8000)
│   ├── .env.example                   # Backend env template
│   ├── Dockerfile                     # Production container (python:3.11-slim)
│   ├── manage.py                      # Django CLI entry point
│   ├── requirements.txt               # Direct Python dependencies
│   ├── requirements.lock              # Locked dependency versions
│   ├── .venv/                         # Local Python virtual environment (ignored by Git)
│   ├── media/                         # Uploaded poster/product images (ignored by Git)
│   ├── config/
│   │   ├── settings.py                # Django, PostgreSQL, MongoDB, CORS, email settings
│   │   ├── urls.py                    # Root URL routing
│   │   └── health.py                  # /health/live/ and /health/ready/ endpoints
│   └── apps/
│       ├── accounts/                  # Customer accounts & auth
│       ├── admin_auth/                # MongoDB admin authentication & roles
│       ├── products/                  # Posters & categories (1 poster image per product)
│       ├── orders/                    # Customer orders & order items
│       ├── inventory/                 # Stock tracking
│       ├── payments/                  # Payment records
│       ├── promotions/                # Discounts/coupons
│       ├── notifications/             # App notifications
│       ├── site_content/              # Storefront content
│       ├── undo/                      # Undo actions
│       └── backups/                   # Backup API, jobs, pairing proxy, diagnostics
│
├── backup/                            # Dedicated backup & recovery system
│   ├── README.md                      # Backup subsystem overview
│   ├── common/                        # Shared OS detection & backup helpers
│   ├── config/
│   │   ├── backup_config.example      # Ubuntu VPS config template (/etc/peekpage-backup/backup.conf)
│   │   └── retention_config.example   # Snapshot retention policy template
│   ├── deploy/                        # Future Ubuntu VPS systemd units & Nginx deny snippet
│   ├── documentation/                 # Detailed backup/restore/security/DR docs
│   ├── local-sync/                    # Future pull-based VPS-to-local sync client
│   ├── logs/                          # Backup activity logs (ignored by Git)
│   ├── manifests/                     # Backup manifest directory
│   ├── platforms/
│   │   ├── windows/                   # Native Windows restic/postgres runners & verifier
│   │   └── linux/                     # Ubuntu VPS verifier & runners
│   ├── scripts/                       # Ubuntu VPS shell scripts (create, restore, verify, install_vps_config)
│   └── windows-agent/                 # Local Windows 11 Backup Agent (port 8765)
│       ├── .env.example               # Optional backend health URL override (no permanent token!)
│       ├── .gitignore                 # Ignores .venv, logs, tokens
│       ├── .venv/                     # Dedicated agent virtual environment (ignored by Git)
│       ├── agent_config.json          # Local agent settings
│       ├── requirements.txt           # Agent-only Python dependencies
│       ├── main.py                    # FastAPI server + 6-digit pairing token generator
│       ├── windows_tools.py           # Restic / pg_dump / pg_restore detection
│       ├── drive_detector.py          # USB removable drive detector
│       ├── folder_selector.py         # Native Windows folder picker & safety checks
│       ├── backup_sync.py             # Local & USB encrypted backup sync
│       ├── integrity_check.py         # Verification & checksum helpers
│       ├── sync_logger.py             # Secret-safe local logging
│       ├── install_and_start.bat      # Primary one-click installer & launcher
│       ├── install.bat                # Setup .venv & dependencies only
│       ├── start_agent.bat            # Start agent using existing .venv
│       └── stop_agent.bat             # Safely stop running agent
│
├── deploy/                            # Production Docker Compose & Nginx templates
│   ├── compose.yaml
│   ├── .env.production.example
│   └── nginx/peekpage.conf
└── docs/
    └── backup-restore.md              # Backup/restore reference notes
```

### Important Entry Points

- **Backend server:** `backend/manage.py runserver 127.0.0.1:8000`
- **Customer frontend:** `customer-frontend/` via `npm run dev`
- **Admin panel:** `admin-panel/` via `npm run dev`
- **Windows Backup Agent:** `backup/windows-agent/install_and_start.bat`
- **Health endpoints:**
  - `http://127.0.0.1:8000/health/live/`
  - `http://127.0.0.1:8000/health/ready/`
  - `http://127.0.0.1:8765/health` (when agent is running)
  - `http://127.0.0.1:8765/api/tools/health` (tool detection status)

---

## 3. Software and Prerequisites

The prerequisites below are grouped into three clear categories so beginners know what is strictly required right away.

### A. Required to Run the Application

| Software | Recommended Version | Official Download | Why Needed | Verify Command (PowerShell) |
|---|---|---|---|---|
| **Git** | Latest 2.x | https://git-scm.com/downloads/win | Clone repo & version control | `git --version` |
| **Python** | `3.11+` (Dockerfile uses `3.11-slim`; `3.14.6` verified locally) | https://www.python.org/downloads/windows/ | Django backend & Windows Backup Agent | `python --version` |
| **Node.js (with npm)** | `20.19+` LTS | https://nodejs.org/en/download | Customer frontend & Admin Panel | `node --version; npm.cmd --version` |
| **PostgreSQL** | `16`–`19` (`19.0` client tools verified locally) | https://www.postgresql.org/download/windows/ | Main application database | `psql --version` |
| **MongoDB Community Server** | `7.x` or `8.x` | https://www.mongodb.com/try/download/community | Admin Panel login, roles & audit logs | `Get-Service MongoDB` |
| **Modern Web Browser** | Chrome / Edge / Firefox | Built-in or vendor site | Accessing storefront & Admin Panel | Open `http://localhost:5173` |

> **Python Windows Installer Tip:** Check **"Add python.exe to PATH"** on the first screen of the Python installer.

> **PowerShell Tip:** If `npm` fails with a script execution policy error (`npm.ps1 cannot be loaded`), use `npm.cmd` instead (for example `npm.cmd install`, `npm.cmd run dev`).

### B. Required Only for Backup and Restoration

These are **external Windows executables**, **not** Python packages (do not put them in `requirements.txt`).

| Tool | Verified Local Status | Official Source / Install Command | Why Needed | Verify Command (PowerShell) |
|---|---|---|---|---|
| **Restic** | Installed (`v0.20.0`) via WinGet | `winget install --id restic.restic -e` or https://github.com/restic/restic/releases | Encrypted, deduplicated backup repository & verification | `restic version` *(or check agent `/api/tools/health`)* |
| **`pg_dump.exe`** | Installed (`v19.0`) in `C:\Program Files\PostgreSQL\19\bin\` | Included with PostgreSQL installer (Command Line Tools) | Creating consistent PostgreSQL dumps (`-Fc`) | `& "C:\Program Files\PostgreSQL\19\bin\pg_dump.exe" --version` |
| **`pg_restore.exe`** | Installed (`v19.0`) in `C:\Program Files\PostgreSQL\19\bin\` | Included with PostgreSQL installer (Command Line Tools) | Verifying & restoring PostgreSQL dumps | `& "C:\Program Files\PostgreSQL\19\bin\pg_restore.exe" --version` |
| **MongoDB Database Tools (`mongodump` / `mongorestore`)** | **MISSING locally** (`NEEDS CONFIRMATION` if you need local MongoDB dumps) | https://www.mongodb.com/try/download/database-tools | Backing up & restoring MongoDB admin collections | `mongodump --version` |

> **Note on WinGet Restic Detection:** WinGet may install Restic with a version-suffixed filename such as `restic_0.20.0_windows_amd64.exe` inside `%LOCALAPPDATA%\Microsoft\WinGet\Packages\restic.restic_*\`. The PeekPage Windows Backup Agent automatically detects both `PATH` entries and WinGet package directories, or you can set the optional `RESTIC_PATH` environment variable.

### C. Optional Development Tools

| Tool | Purpose | Download |
|---|---|---|
| **VS Code / Cursor** | Code editing & integrated terminals | https://code.visualstudio.com/ |
| **pgAdmin 4** | Visual PostgreSQL browser (usually bundled with PostgreSQL) | Included with PostgreSQL installer |
| **MongoDB Compass** | Visual MongoDB browser | https://www.mongodb.com/products/compass |
| **Postman / Insomnia** | Testing REST API endpoints manually | https://www.postman.com/downloads/ |

---

## 4. Environment Variables and Configuration

Never commit real `.env` files to Git. Every `.env.example` template below already exists in the repository.

### A. Backend: `backend/.env`

Copy from `backend/.env.example`.

| Variable | Required? | Default / Example (Placeholder) | Purpose |
|---|---|---|---|
| `APP_ENV` | Yes | `development` | `development` or `production` |
| `DJANGO_DEBUG` | Yes | `True` (prod: `False`) | Django debug mode |
| `DJANGO_SECRET_KEY` | Yes | `<50+ random chars>` | Django cryptographic signing key |
| `ADMIN_JWT_SIGNING_KEY` | Yes | `<different 50+ random chars>` | Signs Admin Panel JWT tokens |
| `DJANGO_ALLOWED_HOSTS` | Yes | `localhost,127.0.0.1` | Allowed host headers |
| `POSTGRES_DB` | Yes | `bengali_poster_db` | PostgreSQL database name |
| `POSTGRES_USER` | Yes | `peekpage_dev` | PostgreSQL role/username |
| `POSTGRES_PASSWORD` | Yes | `<your-postgres-password>` | PostgreSQL password |
| `POSTGRES_HOST` | Yes | `127.0.0.1` | PostgreSQL host |
| `POSTGRES_PORT` | Yes | `5432` | PostgreSQL port |
| `POSTGRES_SSLMODE` | Optional | `prefer` (prod: `verify-full` / `require`) | TLS mode for PostgreSQL |
| `POSTGRES_SSLROOTCERT` | Prod only | `""` | Path to PostgreSQL CA cert |
| `POSTGRES_CONNECT_TIMEOUT` | Optional | `5` | Connection timeout (seconds) |
| `POSTGRES_CONN_MAX_AGE` | Optional | `0` (prod: `60`) | Connection pooling lifetime |
| `MONGO_URI` | Yes | `mongodb://127.0.0.1:27017/` | MongoDB connection URI |
| `MONGO_DB_NAME` | Yes | `admin_portal_db` | MongoDB database for admin auth |
| `MONGO_CONNECT_TIMEOUT_MS` | Optional | `5000` | MongoDB timeout (ms) |
| `CUSTOMER_FRONTEND_URL` | Yes | `http://localhost:5173` | CORS & password-reset link origin |
| `ADMIN_FRONTEND_URL` | Yes | `http://localhost:5174` | CORS allowed origin for Admin Panel |
| `EMAIL_BACKEND` | Optional | `django.core.mail.backends.console.EmailBackend` | Prints emails in terminal during dev |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_TIMEOUT`, `DEFAULT_FROM_EMAIL` | Prod / SMTP | `EMAIL_PORT=587`, `EMAIL_USE_TLS=True` | SMTP email delivery settings |
| `PASSWORD_RESET_TIMEOUT` | Optional | `1800` | Reset link TTL (seconds) |
| `LOW_STOCK_THRESHOLD` | Optional | `5` | Low-inventory alert threshold |
| `MAX_PRODUCT_IMAGE_BYTES` | Optional | `10485760` (10 MB) | Max uploaded poster image size |
| `MAX_PRODUCT_IMAGE_PIXELS` | Optional | `40000000` | Max poster image pixel count |

**Generate secure keys in PowerShell (using backend Python):**

```powershell
# Working Directory: bengali-poster-store\backend
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```

Run it twice so `DJANGO_SECRET_KEY` and `ADMIN_JWT_SIGNING_KEY` have **two different** random values.

### B. Customer Frontend: `customer-frontend/.env`

Copy from `customer-frontend/.env.example`.

| Variable | Required? | Example (Placeholder) | Purpose |
|---|---|---|---|
| `VITE_API_URL` | Yes | `http://127.0.0.1:8000/api` | Django REST API base URL |
| `VITE_RECAPTCHA_SITE_KEY` | Build only (optional in `vite` dev) | `<google-recaptcha-v2-site-key>` | Public reCAPTCHA site key; `vite build` throws an error if missing |
| `VITE_SITE_URL` | Prod / sitemap | `https://your-real-domain.com` | Canonical HTTPS domain for `sitemap.xml` & SEO tags (**NEEDS CONFIRMATION** for production domain) |

### C. Admin Panel: `admin-panel/.env`

Copy from `admin-panel/.env.example`.

| Variable | Required? | Example (Placeholder) | Purpose |
|---|---|---|---|
| `VITE_API_URL` | Yes | `http://127.0.0.1:8000/api` | Django REST API base URL |
| `VITE_CUSTOMER_FRONTEND_URL` | Optional | `http://localhost:5173` | Link from Admin Panel to storefront |

### D. Windows Backup Agent: `backup/windows-agent/.env`

Copy from `backup/windows-agent/.env.example`.

| Variable | Required? | Example | Purpose |
|---|---|---|---|
| `PEEKPAGE_BACKEND_HEALTH_URL` | Optional | `http://127.0.0.1:8000/health/live/` | Backend liveness check URL |
| `RESTIC_PATH` | Optional | `C:\path\to\restic.exe` | Only needed if Restic is in a non-standard folder |

> **No Permanent Agent Token:** Do **not** add `PEEKPAGE_WINDOWS_AGENT_TOKEN` or any permanent token to `.env`. Authentication uses a **temporary 6-digit pairing token** generated in memory every time the Windows Backup Agent starts.

---

## 5. Database Setup (PostgreSQL & MongoDB)

PeekPage intentionally uses **two databases**:

- **PostgreSQL (`bengali_poster_db`)**: All e-commerce & application data — `accounts`, `products`, `orders`, `inventory`, `payments`, `promotions`, `notifications`, `undo`, `site_content`, `backups` (migrations `0001`–`0004`).
- **MongoDB (`admin_portal_db`)**: Exclusively Admin Panel authentication, roles, and audit logs:
  - `admin_users` (username, bcrypt password hash, role, status)
  - `admin_audit_logs` (admin action trail)
  - `admin_roles` (role definitions)

### A. PostgreSQL Setup (Windows 11)

1. Install PostgreSQL and note the `postgres` superuser password you set during installation.
2. Confirm the PostgreSQL service is running in PowerShell:
   ```powershell
   Get-Service *postgres*
   ```
3. Open **SQL Shell (psql)** or PowerShell and connect as `postgres`:
   ```powershell
   # Adjust version number if different from 19
   & "C:\Program Files\PostgreSQL\19\bin\psql.exe" -U postgres -h 127.0.0.1 -p 5432
   ```
4. Create the application database and dedicated user (replace `<STRONG_PASSWORD>` with your own password):
   ```sql
   CREATE USER peekpage_user WITH PASSWORD '<STRONG_PASSWORD>';
   CREATE DATABASE bengali_poster_db OWNER peekpage_user;
   GRANT ALL PRIVILEGES ON DATABASE bengali_poster_db TO peekpage_user;
   \q
   ```
5. Put `POSTGRES_DB=bengali_poster_db`, `POSTGRES_USER=peekpage_user`, and `POSTGRES_PASSWORD=<STRONG_PASSWORD>` into `backend/.env`.

### B. MongoDB Setup (Windows 11)

1. Install **MongoDB Community Server** as a Windows Service (default port `27017`).
2. Confirm the service is running in PowerShell:
   ```powershell
   Get-Service MongoDB
   ```
   If stopped:
   ```powershell
   Start-Service MongoDB
   ```
3. In local development, `backend/.env` uses:
   ```text
   MONGO_URI=mongodb://127.0.0.1:27017/
   MONGO_DB_NAME=admin_portal_db
   ```
4. MongoDB creates `admin_portal_db` and the `admin_users` collection automatically when you create your first admin account (see Section 6).

### C. Verify Database Connectivity

After setting up `backend/.env` and installing backend packages (Section 6):

```powershell
# Working Directory: bengali-poster-store\backend
.\.venv\Scripts\python.exe manage.py check
```

Then start the Django backend and open:
- `http://127.0.0.1:8000/health/live/` — confirms Django is running.
- `http://127.0.0.1:8000/health/ready/` — verifies database readiness.

---

## 6. Backend Setup and Execution

Open **PowerShell** and run each step in order.

1. **Go to the backend folder:**
   ```powershell
   cd "d:\Coding\projects\Bagui\Design 4\bengali-poster-store\backend"
   ```
   *(Replace the path prefix with your actual clone folder on another PC.)*

2. **Create a Python virtual environment (skip if `.venv` already exists):**
   ```powershell
   python -m venv .venv
   ```

3. **Activate the virtual environment:**
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script activation, you can skip activation and call `.\.venv\Scripts\python.exe` directly.)*

4. **Upgrade pip and install dependencies:**
   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```
   *(For reproducible pinned versions, you may also inspect `requirements.lock`.)*

5. **Create `backend/.env` from the template:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Open `backend/.env` and fill in `DJANGO_SECRET_KEY`, `ADMIN_JWT_SIGNING_KEY`, `POSTGRES_USER`, and `POSTGRES_PASSWORD`.

6. **Run PostgreSQL migrations:**
   ```powershell
   python manage.py migrate
   ```

7. **Create the MongoDB Admin Panel account:**
   ```powershell
   python manage.py create_mongo_admin
   ```
   - Prompts for username (or pass `--username your_admin`).
   - Password must be **12 to 72 UTF-8 bytes** (hashed with bcrypt, cost factor 12).
   - Creates the unique index `admin_username_unique` and inserts into `admin_portal_db.admin_users`.

8. **(Optional) Create a Django superuser for `/django-admin/`:**
   ```powershell
   python manage.py createsuperuser
   ```
   *(Note: This is separate from the MongoDB account used to log into the React Admin Panel.)*

9. **Start the Django development server:**
   ```powershell
   python manage.py runserver 127.0.0.1:8000
   ```

10. **Verify the backend:**
    - `http://127.0.0.1:8000/` — API root
    - `http://127.0.0.1:8000/health/live/` — Liveness check
    - `http://127.0.0.1:8000/health/ready/` — Readiness check

---

## 7. Customer Frontend Setup and Execution

Open a **new PowerShell terminal**.

1. **Go to the customer frontend folder:**
   ```powershell
   cd "d:\Coding\projects\Bagui\Design 4\bengali-poster-store\customer-frontend"
   ```

2. **Install Node dependencies:**
   ```powershell
   npm.cmd install
   ```

3. **Create `.env` from the template:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Verify `VITE_API_URL=http://127.0.0.1:8000/api`.

4. **Start the Vite dev server:**
   ```powershell
   npm.cmd run dev
   ```

5. **Open in browser:** `http://localhost:5173`

6. **Verify API communication:** Open browser DevTools (`F12` → Network tab), reload, and confirm requests go to `http://127.0.0.1:8000/api/...` without CORS or connection errors.

> **Production Build Note:** `npm.cmd run build` enforces that `VITE_RECAPTCHA_SITE_KEY` is set in `.env` (configured in `customer-frontend/vite.config.js`). Local `vite` dev mode does not require it.

---

## 8. Admin Panel Setup and Execution

Open a **new PowerShell terminal**.

1. **Go to the admin panel folder:**
   ```powershell
   cd "d:\Coding\projects\Bagui\Design 4\bengali-poster-store\admin-panel"
   ```

2. **Install Node dependencies:**
   ```powershell
   npm.cmd install
   ```

3. **Create `.env` from the template:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Verify:
   ```text
   VITE_API_URL=http://127.0.0.1:8000/api
   VITE_CUSTOMER_FRONTEND_URL=http://localhost:5173
   ```

4. **Start the Vite dev server:**
   ```powershell
   npm.cmd run dev
   ```

5. **Open in browser:** `http://localhost:5174`

6. **Log in:** Use the **MongoDB admin username and password** created with `python manage.py create_mongo_admin`. The backend authenticates against `admin_portal_db.admin_users` and returns an Admin JWT signed with `ADMIN_JWT_SIGNING_KEY`.

7. **Verify permissions:** Open **System Management → Backup & Recovery** to confirm authenticated admin API calls succeed.

---

## 9. Windows Backup Agent Setup

The Django backend cannot directly open native Windows folder pickers or inspect local USB pendrives safely from a remote VPS. The **Windows Backup Agent** runs locally on Windows 11 inside its **own dedicated virtual environment** (`backup/windows-agent/.venv/`).

### Quick One-Click Startup (Recommended)

In File Explorer, navigate to:

```text
bengali-poster-store\backup\windows-agent\
```

Double-click:

```text
install_and_start.bat
```

Or run it from PowerShell:

```powershell
# Working Directory: bengali-poster-store\backup\windows-agent
.\install_and_start.bat
```

What `install_and_start.bat` does automatically:
1. Detects Python.
2. Creates or reuses `backup\windows-agent\.venv\`.
3. Installs dependencies from `backup\windows-agent\requirements.txt`.
4. Detects `restic.exe` (including WinGet version-suffixed installs), `pg_dump.exe`, and `pg_restore.exe`.
5. Starts the local FastAPI agent on `http://127.0.0.1:8765`.
6. Generates and prints a **fresh random 6-digit pairing token** in the terminal.

### Other Agent Scripts

| Script | Purpose |
|---|---|
| `install_and_start.bat` | Full setup + start agent (recommended daily launcher) |
| `install.bat` | Creates `.venv` and installs dependencies without starting the server |
| `start_agent.bat` | Starts the agent using the existing `.venv` |
| `stop_agent.bat` | Safely stops the running agent process |

### Pairing the Agent with the Admin Panel

No permanent token is stored in `.env`. Every startup generates a **new, memory-only 6-digit numeric token** (`secrets.randbelow`):

- **Expires in:** 5 minutes
- **Single-use:** Invalidated immediately after successful pairing
- **Attempt limit:** 5 wrong attempts trigger a temporary lockout
- **Session:** After pairing, Django holds a high-entropy Bearer session token in server cache only (never in browser `localStorage`)

Steps:
1. Keep the `install_and_start.bat` terminal window open.
2. Copy the 6-digit pairing token printed in the terminal.
3. In the Admin Panel (`http://localhost:5174`), go to **Backup & Recovery**.
4. Enter the 6-digit token and click **Connect Agent**.
5. Once status shows **Connected**, you can select a local folder, detect USB drives, run backups, and verify snapshots.

### Checking Agent Health

- `http://127.0.0.1:8765/health` — agent liveness
- `http://127.0.0.1:8765/api/tools/health` — detected `restic`, `pg_dump`, `pg_restore`, and `mongodump` paths & versions

### Local Development Mode Behavior

- **VPS:** Shown as `Not Configured – VPS Not Deployed` (no SSH/SFTP attempted).
- **Local Windows:** Generates encrypted backup snapshots into your chosen folder and verifies them independently.
- **USB Pendrive:** Detects removable drives safely; if disconnected, only USB is marked `FAILED` or `SKIPPED` — your Local backup is unaffected.
- **Retry:** Failed destinations can be retried individually without rerunning successful ones.

---

## 10. How to Run the Entire Project

Start components in this exact order so dependencies are ready before clients connect.

| Step | Component | Working Directory | Command | Expected Local URL / Port |
|---|---|---|---|---|
| 1 | **PostgreSQL** | Windows Service | `Start-Service *postgres*` (if not auto-started) | `127.0.0.1:5432` |
| 2 | **MongoDB** | Windows Service | `Start-Service MongoDB` (if not auto-started) | `127.0.0.1:27017` |
| 3 | **Django Backend** | `bengali-poster-store\backend` | `.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000` | `http://127.0.0.1:8000` |
| 4 | **Customer Frontend** | `bengali-poster-store\customer-frontend` | `npm.cmd run dev` | `http://localhost:5173` |
| 5 | **Admin Panel** | `bengali-poster-store\admin-panel` | `npm.cmd run dev` | `http://localhost:5174` |
| 6 | **Windows Backup Agent** *(when running backups)* | `bengali-poster-store\backup\windows-agent` | `.\install_and_start.bat` (or double-click) | `http://127.0.0.1:8765` |

Keep Terminals 3, 4, 5 (and 6 when using backups) open while working.

### Quick Confirmation Checks

1. `http://127.0.0.1:8000/health/ready/` returns healthy status.
2. `http://localhost:5173` loads the PeekPage customer storefront and products.
3. `http://localhost:5174` loads the Admin Panel and lets you sign in with your MongoDB admin account.
4. *(If using backups)* `http://127.0.0.1:8765/health` responds and Admin Panel shows the agent connected after entering the 6-digit token.

---

## 11. Complete New Device Setup Guide

Use this section when setting up PeekPage on a **brand-new Windows 11 computer**.

### Step-by-Step Setup From Zero

1. **Install core tools:** Git, Python `3.11+` (check *Add to PATH*), Node.js `20.19+` LTS, PostgreSQL, and MongoDB Community Server.
2. **Clone the repository:**
   ```powershell
   git clone <YOUR_GIT_REPOSITORY_URL>
   cd bengali-poster-store
   ```
   *(Repository URL: **NEEDS CONFIRMATION**)*
3. **Open the folder** in VS Code or Cursor.
4. **Create PostgreSQL database & user** (`bengali_poster_db` + `peekpage_user`) as shown in Section 5A.
5. **Confirm MongoDB service** is running (`Get-Service MongoDB`).
6. **Set up Django backend:**
   - Create `backend\.venv`
   - Install `backend\requirements.txt`
   - Copy `backend\.env.example` → `backend\.env`
   - Generate **new** random `DJANGO_SECRET_KEY` and `ADMIN_JWT_SIGNING_KEY`
   - Run `python manage.py migrate`
   - Create an admin account with `python manage.py create_mongo_admin`
7. **Restore data (if migrating an existing store):**
   - Restore PostgreSQL dump (Section 12) **before** or right after migrations
   - Restore MongoDB dump if you need existing admin accounts/audit logs (**NEEDS CONFIRMATION** whether you have a MongoDB dump)
   - Copy `backend/media/` poster images from your old PC or encrypted backup
8. **Set up customer frontend:** Copy `.env.example` → `.env`, run `npm.cmd install`.
9. **Set up admin panel:** Copy `.env.example` → `.env`, run `npm.cmd install`.
10. **Set up backup tools (optional until needed):**
    - Install Restic: `winget install --id restic.restic -e`
    - Confirm `pg_dump.exe` and `pg_restore.exe` exist in `C:\Program Files\PostgreSQL\<ver>\bin\`
    - Double-click `backup\windows-agent\install_and_start.bat`
    - Pair the agent in Admin Panel and pick your local & USB backup folders
11. **Start all services** (Section 10) and run a full smoke test.

### What Goes in Git vs What Must Be Transferred/Recreated

| Category | Items | Action on New Device |
|---|---|---|
| **Committed to Git** | Source code, `requirements.txt`, `package.json`, `.env.example`, backup scripts, docs | Cloned automatically via `git clone` |
| **NEVER commit to Git** | `.env`, `.venv/`, `node_modules/`, `backend/media/`, `*.log`, `*.restic-password`, `*.pgpass`, backup repos/archives | Ignored by `.gitignore` |
| **Recreate manually** | `backend/.env`, `customer-frontend/.env`, `admin-panel/.env`, optional `backup/windows-agent/.env` | Copy from `.env.example` and fill values |
| **Regenerate fresh** | `DJANGO_SECRET_KEY`, `ADMIN_JWT_SIGNING_KEY`, local dev passwords | Generate with Python `secrets.token_urlsafe(50)` |
| **Transfer securely from old PC / backup** | PostgreSQL dump, MongoDB dump (if needed), `backend/media/` poster images, offline Restic recovery password | Copy via encrypted drive or Restic restore |

### NEW DEVICE INSTALLATION CHECKLIST

- [ ] Git installed and verified (`git --version`)
- [ ] Python `3.11+` installed and on `PATH` (`python --version`)
- [ ] Node.js `20.19+` LTS installed (`node --version`)
- [ ] PostgreSQL installed, running on `5432`, `bengali_poster_db` created
- [ ] MongoDB installed and running on `27017`
- [ ] Repository cloned & opened in IDE
- [ ] `backend/.venv` created and `requirements.txt` installed
- [ ] `backend/.env` created with fresh `DJANGO_SECRET_KEY` and `ADMIN_JWT_SIGNING_KEY`
- [ ] `python manage.py migrate` completed (or PostgreSQL dump restored)
- [ ] `python manage.py create_mongo_admin` completed
- [ ] `backend/media/` images copied/restored (if migrating existing catalog)
- [ ] `customer-frontend/.env` created and `npm.cmd install` completed
- [ ] `admin-panel/.env` created and `npm.cmd install` completed
- [ ] Restic installed (`winget install --id restic.restic -e`) *(if using backups)*
- [ ] `pg_dump.exe` & `pg_restore.exe` verified *(if using backups)*
- [ ] `backup/windows-agent/install_and_start.bat` runs and displays 6-digit pairing token *(if using backups)*
- [ ] Backend, customer frontend, and admin panel all start and pass smoke test
- [ ] Product images, login, cart, and Admin Panel pages all verified

---

## 12. Database Backup and Restoration

### A. Creating Backups

- **Recommended (Admin Panel):** Pair the Windows Backup Agent (Section 9), open **Backup & Recovery**, select **Local Computer** and/or **USB Pendrive**, and click **Start Selected Backups**. Backups are encrypted and verified automatically.
- **Manual PostgreSQL dump (PowerShell):**
  ```powershell
  & "C:\Program Files\PostgreSQL\19\bin\pg_dump.exe" -h 127.0.0.1 -p 5432 -U peekpage_user -Fc -d bengali_poster_db -f "peekpage_pg_backup.dump"
  ```
  *(You will be prompted for the PostgreSQL password; never pass passwords inline on the command line.)*
- **Manual MongoDB dump (requires `mongodump`):**
  ```powershell
  mongodump --uri="mongodb://127.0.0.1:27017/" --db="admin_portal_db" --out="mongo_backup"
  ```

### B. Restoring Data

> **Safety Warning:** Always restore into a test/empty database first when unsure, and keep your original backup copy untouched.

- **Restore PostgreSQL custom-format dump (`.dump`):**
  ```powershell
  & "C:\Program Files\PostgreSQL\19\bin\pg_restore.exe" -h 127.0.0.1 -p 5432 -U peekpage_user -d bengali_poster_db --clean --if-exists "peekpage_pg_backup.dump"
  ```
- **Restore MongoDB dump (requires `mongorestore`):**
  ```powershell
  mongorestore --uri="mongodb://127.0.0.1:27017/" --db="admin_portal_db" "mongo_backup\admin_portal_db"
  ```
- **Restore media files:** Copy backed-up poster images back into `bengali-poster-store\backend\media\`, preserving directory structure and filenames.

### C. Verify Restored Data

1. Run `python manage.py check` in `backend\`.
2. Open `http://127.0.0.1:8000/health/ready/`.
3. Log into the Admin Panel (`http://localhost:5174`) and verify products, poster images, orders, and inventory counts.
4. If restoration fails, inspect the exact `pg_restore` error message, confirm PostgreSQL user permissions and version compatibility, and do **not** delete the source `.dump` file.

---

## 13. Common Errors and Troubleshooting

| Error / Problem | Possible Cause | Solution |
|---|---|---|
| `npm.ps1 cannot be loaded` (PowerShell) | Windows execution policy blocks `.ps1` shims | Use `npm.cmd` instead of `npm` (e.g., `npm.cmd run dev`) |
| Port `8000`, `5173`, `5174`, or `8765` already in use | Previous terminal/server is still running | Close the old terminal or run `Get-NetTCPConnection -LocalPort 8000` to find the PID and stop it |
| `connection refused` on PostgreSQL (`5432`) | PostgreSQL service stopped or wrong port/host | Run `Get-Service *postgres*` and `Start-Service` if stopped; check `backend/.env` |
| `ServerSelectionTimeoutError` on MongoDB (`27017`) | MongoDB service is not running | Run `Start-Service MongoDB` and verify `MONGO_URI` in `backend/.env` |
| `ModuleNotFoundError` in Django backend | Wrong Python interpreter or missing install | Use `.\.venv\Scripts\python.exe` and run `pip install -r requirements.txt` |
| `ModuleNotFoundError: No module named 'uvicorn'` | Agent started with wrong Python instead of agent `.venv` | Run `backup\windows-agent\install_and_start.bat` |
| `Missing VITE_RECAPTCHA_SITE_KEY` on `vite build` | Production build requires reCAPTCHA site key | Add `VITE_RECAPTCHA_SITE_KEY` to `customer-frontend/.env` before running `npm.cmd run build` |
| CORS error between frontend & backend | Origin mismatch in `backend/.env` | Ensure `CUSTOMER_FRONTEND_URL=http://localhost:5173` and `ADMIN_FRONTEND_URL=http://localhost:5174` |
| Admin login fails | Using Django superuser instead of MongoDB admin | Run `python manage.py create_mongo_admin` and log in with those credentials |
| `Restic is not installed` after WinGet install | Agent started before install or version-suffixed exe | Restart `install_and_start.bat`; optionally set `RESTIC_PATH` to the exact `.exe` path |
| `pg_dump` / `pg_restore` not found | PostgreSQL `bin\` folder not on `PATH` | Agent auto-scans `C:\Program Files\PostgreSQL\*\bin\`; confirm Client Tools are installed |
| `403 Forbidden` on `127.0.0.1:8765/api/folder/select` | Agent not paired or session expired | Enter the fresh 6-digit token from the agent terminal in Admin Panel → **Connect Agent** |
| VPS shows `Not Configured – VPS Not Deployed` | Normal pre-deployment Local Development Mode | No action needed locally; configure `/etc/peekpage-backup/backup.conf` after VPS deployment |
| USB drive not detected | Pendrive disconnected or not removable storage | Reconnect USB pendrive and click **Detect USB Drives** in Admin Panel |
| `503` on `/api/admin-portal/backups/verify/` | Required backup tool or Windows Agent offline | Check `/api/tools/health`, start `install_and_start.bat`, and confirm pairing is active |

---

## 14. Development Workflow

1. **Daily startup:** Confirm PostgreSQL & MongoDB services → run Backend → Customer Frontend → Admin Panel (plus Windows Backup Agent only when running backups).
2. **Making frontend changes:** Edit files under `customer-frontend/src/` or `admin-panel/src/`; Vite hot-reloads automatically.
3. **Making backend changes:** Edit files under `backend/apps/`; Django `runserver` auto-reloads on save.
4. **Updating database models:**
   ```powershell
   # Working Directory: bengali-poster-store\backend
   .\.venv\Scripts\python.exe manage.py makemigrations
   .\.venv\Scripts\python.exe manage.py migrate
   ```
5. **Installing new dependencies:**
   - Backend: install into `backend\.venv`, update `backend\requirements.txt`.
   - Frontends: `npm.cmd install <pkg>` updates `package.json` and `package-lock.json`.
   - Backup Agent: install into `backup\windows-agent\.venv`, update `backup\windows-agent\requirements.txt`.
6. **Before committing to Git:** Run `git status` and confirm **no** `.env`, `.venv`, `node_modules`, `media/`, logs, or backup files are staged.
7. **After pulling updates on another device:** Re-run `pip install -r requirements.txt` / `npm.cmd install` / `python manage.py migrate` if dependencies or migrations changed.

---

## 15. Production Deployment Preparation (Future Ubuntu VPS)

When you are ready to deploy PeekPage to an Ubuntu VPS (**NEEDS CONFIRMATION:** VPS provider, IP/domain, managed vs self-hosted DBs, TLS cert method):

1. **Server prerequisites:** Ubuntu LTS VPS, firewall (`ufw`), Nginx, Docker Compose (see `deploy/compose.yaml` & `deploy/nginx/peekpage.conf`) or systemd + Gunicorn.
2. **Production environment:** Populate from `deploy/.env.production.example` with `APP_ENV=production`, `DJANGO_DEBUG=False`, strong unique keys, `POSTGRES_SSLMODE=verify-full`, TLS-enabled `MONGO_URI`, and real HTTPS origins.
3. **Databases:** Run PostgreSQL and MongoDB with least-privilege users, TLS, and restricted network access.
4. **Static & media files:** Configure persistent volume/storage for `backend/media/` and run `collectstatic`.
5. **Frontend builds:** Build `customer-frontend` (with `VITE_RECAPTCHA_SITE_KEY` & `VITE_SITE_URL`) and `admin-panel` with HTTPS `VITE_API_URL`.
6. **Protected VPS backup setup:**
   - Copy `backup/config/backup_config.example` to `/etc/peekpage-backup/backup.conf` using `backup/scripts/install_vps_config.sh` (`chmod 600`, owner `peekpage-backup`).
   - Store Restic password in `/etc/peekpage-backup/restic.pass` (`chmod 600`) and keep an offline recovery copy outside the VPS.
   - Install systemd timer/service from `backup/deploy/` for automatic daily 2:00 AM `Asia/Kolkata` backups.
   - Enable the Nginx deny snippet so `/var/backups/peekpage/` is never web-accessible.
7. **Hybrid sync:** Enable pull-based sync from the VPS to your Windows PC and USB drive using SSH key authentication and host-key verification.

---

## 16. Security Checklist

- [ ] Never commit `.env`, `.env.*` (except `.example`), keys, passwords, tokens, or backup repositories to Git.
- [ ] Use two **different** 50+ character secrets for `DJANGO_SECRET_KEY` and `ADMIN_JWT_SIGNING_KEY`.
- [ ] Keep `DJANGO_DEBUG=False` in production.
- [ ] Keep the Windows Backup Agent bound to `127.0.0.1:8765` only — never expose it to the public internet.
- [ ] Never add a permanent Windows Agent token to `.env` — always use the temporary 6-digit terminal pairing token.
- [ ] Keep an **offline copy** of your Restic encryption password separate from the backup repository.
- [ ] Never store plaintext production `.env` files inside unencrypted folders or public directories.
- [ ] Verify backups regularly; never assume a backup works without testing restoration.
- [ ] Review `git status` and `git diff` before every push.

---

## Items Marked NEEDS CONFIRMATION

- Production Git repository URL (for new-device `git clone`).
- Production domain names (`VITE_SITE_URL`, `DJANGO_ALLOWED_HOSTS`, `CUSTOMER_FRONTEND_URL`, `ADMIN_FRONTEND_URL`).
- Whether you want local MongoDB dumps (`mongodump` / `mongorestore` installed on this Windows PC).
- Future Ubuntu VPS hosting details (provider, IP, managed vs self-hosted PostgreSQL/MongoDB, SMTP provider, live Razorpay/payment credentials).
