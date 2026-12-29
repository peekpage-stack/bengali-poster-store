# PeekPage — Quick Start Cheat Sheet

For full step-by-step instructions, see [PROJECT_SETUP_AND_EXECUTION_GUIDE.md](PROJECT_SETUP_AND_EXECUTION_GUIDE.md).

## Daily Startup Order (Windows 11)

Open separate **PowerShell** windows (or double-click the agent `.bat` file).

| Step | Component | Working Directory | Command | URL / Port |
|---|---|---|---|---|
| 1 | PostgreSQL | Windows Service | `Start-Service *postgres*` | `127.0.0.1:5432` |
| 2 | MongoDB | Windows Service | `Start-Service MongoDB` | `127.0.0.1:27017` |
| 3 | Django Backend | `bengali-poster-store\backend` | `.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000` | `http://127.0.0.1:8000` |
| 4 | Customer Frontend | `bengali-poster-store\customer-frontend` | `npm.cmd run dev` | `http://localhost:5173` |
| 5 | Admin Panel | `bengali-poster-store\admin-panel` | `npm.cmd run dev` | `http://localhost:5174` |
| 6 | Windows Backup Agent *(optional, for backups)* | `bengali-poster-store\backup\windows-agent` | `.\install_and_start.bat` | `http://127.0.0.1:8765` |

## Quick Checks

- Backend readiness: `http://127.0.0.1:8000/health/ready/`
- Customer store: `http://localhost:5173`
- Admin Panel: `http://localhost:5174` (log in with MongoDB admin created via `manage.py create_mongo_admin`)
- Backup Agent health: `http://127.0.0.1:8765/health` (enter the 6-digit token from the terminal in Admin Panel → **Backup & Recovery**)
- Note: In **Local Development Mode**, VPS backup showing `Not Configured – VPS Not Deployed` is expected and normal.
