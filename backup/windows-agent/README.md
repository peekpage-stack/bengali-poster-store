# PeekPage Windows 11 Backup Agent

One-click, localhost-only Python backup agent for **Windows 11 local folders** and **USB pendrives** using **temporary 6-digit terminal pairing** (no permanent token in `.env`).

## One-Click Setup & Start

Simply **double-click**:

```text
backup\windows-agent\install_and_start.bat
```

It automatically:
1. Detects Python 3 and checks its version.
2. Creates/reuses the dedicated virtual environment (`backup\windows-agent\.venv\`).
3. Installs dependencies from `requirements.txt` if missing.
4. Validates `agent_config.json`.
5. Generates a **fresh random 6-digit pairing token** in memory (via Python's `secrets` module) and displays it in the terminal.
6. Starts the agent on `http://127.0.0.1:8765` and keeps the window open.

## Connecting from the PeekPage Admin Panel

1. Open **Admin Panel → Backup & Recovery**.
2. Enter the **6-digit pairing token** shown in the agent terminal.
3. Click **Connect Agent**.
4. Django verifies the token with the local agent and receives a **high-entropy temporary session credential** stored strictly server-side (never exposed to browser JS or storage).
5. The 6-digit pairing token is immediately invalidated (single-use, 5-minute expiry, 5-attempt lockout).

To refresh an expired pairing token while the agent is running, type **`r` + Enter** in the agent terminal window.

## Other Scripts

- `install.bat` — Install/verify environment and dependencies without starting.
- `start_agent.bat` — Start the already-installed agent.
- `stop_agent.bat` — Safely stop **only** the PeekPage Windows Backup Agent (verifies PID command line before stopping).

## Security Summary

- Zero permanent agent tokens in `.env`, `agent_config.json`, `localStorage`, `sessionStorage`, or frontend code.
- Both the 6-digit pairing token and the 384-bit Bearer session credential live in memory only and vanish on shutdown.
- Bound strictly to `127.0.0.1:8765` (localhost-only).
- Logs (secret-scrubbed): `%LOCALAPPDATA%\PeekPageBackupAgent\logs\agent.log`
