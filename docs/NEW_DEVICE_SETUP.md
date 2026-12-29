# PeekPage — New Windows 11 Device Setup Checklist

Compact checklist for moving PeekPage to a new Windows 11 PC. For detailed commands and explanations, see [Section 11 of PROJECT_SETUP_AND_EXECUTION_GUIDE.md](PROJECT_SETUP_AND_EXECUTION_GUIDE.md#11-complete-new-device-setup-guide).

## 1. Install Prerequisites

- [ ] **Git** — `git --version`
- [ ] **Python 3.11+** (check *Add python.exe to PATH*) — `python --version`
- [ ] **Node.js 20.19+ LTS** — `node --version`
- [ ] **PostgreSQL** — running on port `5432`
- [ ] **MongoDB Community Server** — running on port `27017`
- [ ] **Optional (backups only):** Restic (`winget install --id restic.restic -e`) and PostgreSQL `pg_dump.exe` / `pg_restore.exe`

## 2. Clone & Configure

- [ ] `git clone <YOUR_GIT_REPOSITORY_URL>` (**NEEDS CONFIRMATION**)
- [ ] Create PostgreSQL user & database (`bengali_poster_db`)
- [ ] `backend`: create `.venv`, install `requirements.txt`, copy `.env.example` → `.env`, generate **two separate** 50+ char keys for `DJANGO_SECRET_KEY` and `ADMIN_JWT_SIGNING_KEY`
- [ ] `backend`: run `python manage.py migrate` (or restore `.dump` backup)
- [ ] `backend`: run `python manage.py create_mongo_admin`
- [ ] Copy/restore `backend/media/` poster images (if migrating an existing store)
- [ ] `customer-frontend`: copy `.env.example` → `.env`, run `npm.cmd install`
- [ ] `admin-panel`: copy `.env.example` → `.env`, run `npm.cmd install`
- [ ] *(Optional backups)* Run `backup\windows-agent\install_and_start.bat` and pair in Admin Panel with the 6-digit terminal token

## 3. Never Commit / Always Transfer Separately

- **Never commit:** `.env`, `.venv/`, `node_modules/`, `backend/media/`, backup repos, `*.restic-password`, `*.pgpass`, `*.log`
- **Transfer securely:** PostgreSQL dump, MongoDB dump (if needed), `backend/media/` images, offline Restic recovery password

## 4. Verify

- [ ] Backend `/health/ready/` is healthy
- [ ] Customer frontend loads at `http://localhost:5173`
- [ ] Admin Panel logs in at `http://localhost:5174`
- [ ] Product images, cart, orders, and Backup & Recovery page all load properly
