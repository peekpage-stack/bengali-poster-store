# PeekPage — Environment, Installed Libraries & Dependency Audit

**Audit Date:** 2026-12-28  
**Project Root:** `d:\Coding\projects\Bagui\Design 4\bengali-poster-store`  
**Operating System:** Windows 11

> No secret values, passwords, tokens, or API keys are included anywhere in this document. Real `.env` files and existing business logic were left untouched.

---

## 1. Runtime & Tooling Summary

| Component | Version / Path | Status |
|---|---|---|
| **Python (backend `.venv`)** | `Python 3.14.6` | OK |
| **pip (backend `.venv`)** | `26.3.1` (`backend\.venv\Lib\site-packages\pip`) | OK |
| **Django** | `5.2.19` | OK (7 CVEs fixed in `5.2.20` — see §8) |
| **Node.js** | `v24.18.0` | OK |
| **npm** | `12.2.3` | OK |
| **Git** | `2.55.0.windows.3` | OK |
| **Backend Virtual Environment** | `backend\.venv\` | Active & consistent (`pip check`: no broken requirements) |
| **Total Installed Packages in `backend\.venv`** | **44** packages | Includes runtime + `pip-audit` dev deps |
| **Customer Frontend Package Manager** | `npm` (`package-lock.json`) | OK |
| **Admin Panel Package Manager** | `npm` (`package-lock.json`) | OK |

---

## 2. Python Backend Dependency Audit (`backend/`)

### Direct Runtime Imports Detected in Source Code
`PIL` (`Pillow`), `bcrypt`, `bson` (`pymongo`), `corsheaders` (`django-cors-headers`), `django` (`Django`), `dotenv` (`python-dotenv`), `jwt` (`PyJWT`), `pymongo`, `reportlab`, `rest_framework` (`djangorestframework`), `rest_framework_simplejwt` (`djangorestframework-simplejwt`).

### Verification by Capability
| Capability | Required Package(s) | Installed Version |
|---|---|---|
| Web Framework | `Django`, `asgiref`, `sqlparse`, `tzdata` | `5.2.19`, `3.13.0`, `0.6.1`, `2026.6` |
| REST API & CORS | `djangorestframework`, `django-cors-headers` | `3.18.3`, `4.9.0` |
| PostgreSQL Connectivity | `psycopg2-binary` | `2.9.13` |
| MongoDB Admin Auth (ONLY) | `pymongo`, `dnspython` | `4.20.2`, `2.9.2` |
| Password Hashing & JWT Security | `bcrypt`, `PyJWT`, `djangorestframework-simplejwt` | `5.0.0`, `2.15.1`, `5.5.1` |
| Image Upload & Validation | `Pillow` | `13.0.0` |
| Non-GST PDF Invoice Generation | `reportlab`, `charset-normalizer` | `5.2.0`, `3.5.3` |
| Env Loading & Static Files | `python-dotenv`, `whitenoise` | `1.2.4`, `6.12.0` |
| Production WSGI (Linux VPS) | `gunicorn` (`sys_platform != "win32"`) | Linux-only marker |
| **Razorpay SDK** | `razorpay` | **NOT INSTALLED** (not yet imported; `PaymentTransaction` model stores payment records) |
| **Background Queue (Celery/RQ)** | None required | Not used |

### Changes Made to Backend Dependency Files
- **Cleaned [requirements.txt](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/requirements.txt):** Removed `pip-audit` and its 20 transitive audit-only packages (`pip`, `boolean.py`, `CacheControl`, `cyclonedx-python-lib`, `defusedxml`, `filelock`, `license-expression`, `markdown-it-py`, `mdurl`, `msgpack`, `packageurl-python`, `packaging`, `pip-api`, `pip-requirements-parser`, `platformdirs`, `py-serializable`, `Pygments`, `requests`, `rich`, `sortedcontainers`, `tomli`, `tomli-w`, `urllib3`, `certifi`, `idna`, `pyparsing`). All runtime packages and `reportlab==5.2.0` remain pinned.
- **Created [requirements-dev.txt](file:///d:/Coding/projects/Bagui/Design%204/bengali-poster-store/backend/requirements-dev.txt):** References `-r requirements.txt` and declares `pip-audit==2.10.1` separately.
- **Missing from `requirements.txt` before this audit:** `reportlab==5.2.0` (now added).
- **Nothing uninstalled from `backend\.venv`.**

---

## 3. Customer Frontend Dependency Audit (`customer-frontend/`)

- **Package manager:** `npm` (existing `package-lock.json` preserved)
- **Source imports detected:** `axios`, `lucide-react`, `react`, `react-dom`, `react-router-dom`
- **Declared dependencies:**
  - `axios`: `^1.21.0` (installed `1.21.0`) — API requests
  - `lucide-react`: `^1.70.0` (installed `1.70.0`) — UI icons
  - `react`: `^19.3.1` (installed `19.3.1`)
  - `react-dom`: `^19.3.1` (installed `19.3.1`)
  - `react-router-dom`: `^7.18.5` (installed `7.18.5`) — routing
- **Dev dependencies:** `@eslint/js`, `@types/react`, `@types/react-dom`, `@vitejs/plugin-react`, `autoprefixer`, `eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-react-refresh`, `globals`, `postcss`, `tailwindcss` (`3.4.19`), `vite` (`^8.3.6`, installed `8.4.5`).
- **Missing dependencies:** None.
- **Unused dependencies:** None.
- **Animations / PDF download:** Pure CSS keyframes + native Blob download (`window.URL.createObjectURL`) — zero extra libraries needed.
- **Modifications:** None needed (lockfile preserved intact).

---

## 4. Admin Panel Dependency Audit (`admin-panel/`)

- **Package manager:** `npm` (existing `package-lock.json` preserved)
- **Source imports detected:** `axios`, `lucide-react`, `react`, `react-dom`, `react-router-dom`, plus Node built-ins `node:assert`, `node:test` in test script.
- **Declared dependencies:**
  - `axios`: `^1.21.0` (installed `1.21.0`)
  - `lucide-react`: `^0.462.0` (installed `0.462.0`)
  - `react`: `^18.3.1` (installed `18.3.1`)
  - `react-dom`: `^18.3.1` (installed `18.3.1`)
  - `react-router-dom`: `7.18.7` (installed `7.18.7`)
- **Dev dependencies:** `@vitejs/plugin-react` (`6.2.1`), `autoprefixer`, `postcss`, `tailwindcss` (`3.4.19`), `vite` (`^8.4.5`).
- **Note:** `admin-panel` runs React `18.3.1` while `customer-frontend` runs React `19.3.1`. Keep them independent as currently structured.
- **Missing / Unused dependencies:** None.
- **Modifications:** None needed (lockfile preserved intact).

---

## 5. Windows Backup Agent (`backup/windows-agent/`)

Separate `requirements.txt` already present and clean:
`fastapi>=0.115.0,<1.0.0`, `uvicorn[standard]>=0.30.0,<1.0.0`, `psutil>=6.0.0,<8.0.0`, `requests>=2.32.0,<3.0.0`, `pydantic>=2.7.0,<3.0.0`, `python-dotenv>=1.0.0,<2.0.0`.

---

## 6. System-Level Prerequisites Check (Windows 11)

| Tool | Status | Location / Action |
|---|---|---|
| `python` / `pip` | Installed | `Python 3.14.6` / `pip 26.3.1` |
| `node` / `npm` | Installed | `v24.18.0` / `12.2.3` |
| `git` | Installed | `2.55.0.windows.3` |
| `restic` | Installed & in `PATH` | `C:\Users\Priyamay\AppData\Local\Programs\Restic\restic.exe` |
| `psql`, `pg_dump`, `pg_dumpall`, `pg_restore` | Installed, **NOT in `PATH`** | `C:\Program Files\PostgreSQL\19\bin\` — add this directory to Windows `PATH` if running CLI commands directly |
| `mongod`, `mongosh`, `mongodump` | **Not found in `PATH` or default `Program Files\MongoDB`** | Required locally only if running local MongoDB server/backups (install MongoDB Community Server & Database Tools if needed) |

---

## 7. Environment Variable Audit (Names Only — No Secret Values)

### Files Present
- `backend\.env` — keys: `DEBUG`, `DJANGO_SECRET_KEY`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`, `MONGO_URI`, `MONGO_DB_NAME`, `STORAGE_BACKEND`
- `backend\.env.example` — updated with optional security & backup variable placeholders (names only)
- `customer-frontend\.env.example` — keys: `VITE_API_URL`, `VITE_RECAPTCHA_SITE_KEY`, `VITE_SITE_URL`
- `admin-panel\.env` & `admin-panel\.env.example` — keys: `VITE_API_URL` (plus commented `VITE_CUSTOMER_FRONTEND_URL`)
- `backup\windows-agent\.env` & `.env.example` — key: `PEEKPAGE_BACKEND_HEALTH_URL`

### Observations
- `backend\.env` uses legacy `DEBUG` (code reads `DJANGO_DEBUG` first, falling back to `DEBUG` in development). `STORAGE_BACKEND` is present in `.env` but unused by current `settings.py`.
- `customer-frontend\.env` is not present locally; create it from `customer-frontend\.env.example` on new devices if overriding defaults.
- **No secret values were printed or changed.**

---

## 8. Version Conflicts & Security Findings

### Dependency Conflicts
- `python -m pip check`: **No broken requirements found.**
- `npm ls --depth=0` (`customer-frontend` & `admin-panel`): **All declared dependencies satisfied cleanly.**

### Security Audit Results (Reported Only — Not Auto-Upgraded)
1. **Backend (`pip-audit` on `requirements.txt`):**
   - `Django==5.2.19` — **7 known CVEs** (`CVE-2026-132092`, `CVE-2026-132809`, `CVE-2026-115868`, `CVE-2026-127929`, `CVE-2026-124827`, `CVE-2026-119642`, `CVE-2026-125673`) — **fix version: `5.2.20`**.
   - `Pillow==13.0.0` — **1 known CVE** (`CVE-2026-137940`) — no fix version listed yet by `pip-audit`.
   - *Recommendation:* Schedule a controlled upgrade test to `Django==5.2.20` on a staging/dev branch and run the full Django test suite before deploying.
2. **Customer Frontend (`npm audit --omit=dev`):**
   - `axios 1.0.0 - 1.21.1` — **1 moderate vulnerability** (`GHSA-26pv-57r2-4g6r`: `allowAbsoluteUrls` bypass on slash-only `baseURL`). Fix available via `npm audit fix`.
3. **Admin Panel (`npm audit --omit=dev`):**
   - `axios 1.0.0 - 1.21.1` — **1 moderate vulnerability** (`GHSA-26pv-57r2-4g6r`). Fix available via `npm audit fix`.

---

## 9. Validation Commands Run

| Check | Result |
|---|---|
| `backend\.venv\Scripts\python.exe -m pip check` | **Passed** (`No broken requirements found.`) |
| `backend\.venv\Scripts\python.exe manage.py check` | **Passed** (`System check identified no issues (0 silenced).`) |
| `customer-frontend`: `npm ls --depth=0` | **Passed** |
| `customer-frontend`: `npm run build` | Verified separately (see run results) |
| `admin-panel`: `npm ls --depth=0` | **Passed** |
| `admin-panel`: `npm run build` | Verified separately (see run results) |

---

## 10. Files Modified / Created
- **Modified:** `backend/requirements.txt` (separated dev/audit packages; preserved all pinned runtime deps including `reportlab==5.2.0`)
- **Created:** `backend/requirements-dev.txt` (`-r requirements.txt` + `pip-audit==2.10.1`)
- **Modified:** `backend/.env.example` (added commented placeholders for optional security & backup env vars)
- **Created:** `PEEKPAGE_ENVIRONMENT_DEPENDENCY_AUDIT.md` (this report)

---

## 11. New Computer Setup Guide (Windows 11)

### Prerequisites
1. **Python 3.12–3.14** (add to `PATH`): https://www.python.org/downloads/windows/
2. **Node.js 22+ LTS (or 24)**: https://nodejs.org/
3. **PostgreSQL** (include command-line tools; optionally add `C:\Program Files\PostgreSQL\<ver>\bin` to `PATH`): https://www.postgresql.org/download/windows/
4. **MongoDB Community Server** (for admin authentication only) & **Database Tools** (for backups): https://www.mongodb.com/try/download/community
5. **Git**: https://git-scm.com/download/win
6. **Restic** (optional, for encrypted backups): `winget install --id restic.restic -e`

### 1. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
# Optional for security audits:
# python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit .env with your local PostgreSQL, MongoDB, and DJANGO_SECRET_KEY values
python manage.py check
python manage.py migrate
python manage.py runserver
```

### 2. Customer Frontend Setup
```powershell
cd customer-frontend
npm ci
Copy-Item .env.example .env
# Confirm VITE_API_URL=http://127.0.0.1:8000/api
npm run dev
```

### 3. Admin Panel Setup
```powershell
cd admin-panel
npm ci
Copy-Item .env.example .env
# Confirm VITE_API_URL=http://127.0.0.1:8000/api
npm run dev
```

### 4. Windows Backup Agent (Optional)
```powershell
cd backup\windows-agent
.\install_and_start.bat
```

---

## 12. Remaining Issues / Action Items
1. Test & apply patch upgrade `Django 5.2.19 -> 5.2.20` to resolve 7 known CVEs.
2. Monitor `Pillow 13.0.0` (`CVE-2026-137940`) for an upstream patched release.
3. Review & run `npm audit fix` for `axios` (`GHSA-26pv-57r2-4g6r`) in both frontends after testing API calls.
4. Add `C:\Program Files\PostgreSQL\19\bin` to Windows `PATH` if running `psql`/`pg_dump`/`pg_restore` from terminal.
5. Install `razorpay` only when ready to enable live online Razorpay payments.
