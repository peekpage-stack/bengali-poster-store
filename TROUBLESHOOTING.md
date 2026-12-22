# PeekPage — Quick Troubleshooting Guide

For full setup context, see [PROJECT_SETUP_AND_EXECUTION_GUIDE.md](PROJECT_SETUP_AND_EXECUTION_GUIDE.md#13-common-errors-and-troubleshooting).

| Problem | Likely Cause | Fix |
|---|---|---|
| `npm.ps1 cannot be loaded` | PowerShell execution policy | Use `npm.cmd` (e.g., `npm.cmd install`, `npm.cmd run dev`) |
| Port `8000` / `5173` / `5174` / `8765` in use | Old server still running | Close the old terminal or check PID with `Get-NetTCPConnection -LocalPort <port>` |
| PostgreSQL connection refused (`5432`) | Service stopped or wrong `.env` | `Get-Service *postgres*` → `Start-Service`; verify `backend/.env` |
| MongoDB timeout (`27017`) | MongoDB service stopped | `Start-Service MongoDB`; verify `MONGO_URI` in `backend/.env` |
| `ModuleNotFoundError` (Django) | Wrong Python interpreter | Run `.\.venv\Scripts\python.exe` inside `backend\` and reinstall `requirements.txt` |
| `ModuleNotFoundError: No module named 'uvicorn'` | Agent launched outside its `.venv` | Double-click `backup\windows-agent\install_and_start.bat` |
| Admin Panel login fails | Wrong credential store | Create/use MongoDB admin via `python manage.py create_mongo_admin` |
| CORS error in browser | Mismatched origin in `backend/.env` | Set `CUSTOMER_FRONTEND_URL=http://localhost:5173` and `ADMIN_FRONTEND_URL=http://localhost:5174` |
| `vite build` asks for `VITE_RECAPTCHA_SITE_KEY` | Missing site key in production build | Add `VITE_RECAPTCHA_SITE_KEY` to `customer-frontend/.env` |
| `403` on `127.0.0.1:8765/api/folder/select` | Agent not paired / session expired | Enter the fresh 6-digit token from the agent terminal in Admin Panel |
| `503` on `/api/admin-portal/backups/verify/` | Tool missing or agent offline | Start `install_and_start.bat` and inspect `http://127.0.0.1:8765/api/tools/health` |
| Restic reported missing after WinGet install | Agent started before install | Restart `install_and_start.bat` (auto-scans WinGet folder) or set `RESTIC_PATH` |
| `pg_dump` / `pg_restore` not found | PostgreSQL client tools missing | Confirm `C:\Program Files\PostgreSQL\<ver>\bin\pg_dump.exe` exists |
| VPS shows `Not Configured – VPS Not Deployed` | Normal local dev mode | No action needed until you deploy the Ubuntu VPS |
| USB drive not detected | Disconnected or non-removable | Reconnect pendrive and click **Detect USB Drives** |
