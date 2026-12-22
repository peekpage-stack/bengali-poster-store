#!/usr/bin/env python3
"""
PeekPage Windows 11 Python Backup Agent (FastAPI, localhost-only)
-----------------------------------------------------------------
Securely connects the administrator's Windows 11 computer and USB pendrive
with the PeekPage Backup & Recovery backend.

Authentication architecture:
- NO permanent agent token in `.env`, config files, or source code.
- On every startup, generates a cryptographically secure random 6-digit
  pairing token (`secrets.randbelow`) stored ONLY in memory and displayed
  ONLY in the terminal window.
- Pairing token expires after 5 minutes, allows at most 5 attempts before a
  short lockout, and is single-use (invalidated immediately after pairing).
- After successful pairing, issues a 384-bit Bearer session credential kept
  ONLY in memory (agent RAM + trusted Django backend server memory/cache).
- Never exposes pairing or session tokens in logs, browser storage, or URLs.
- Binds strictly to `127.0.0.1` (localhost-only) and never accepts arbitrary
  shell commands.
"""

from __future__ import annotations

import atexit
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


def _require_dependency(module_name: str, install_hint: str) -> None:
    try:
        __import__(module_name)
    except ModuleNotFoundError:
        sys.stderr.write(
            f'\n[ERROR] Required package "{module_name}" is not installed in:\n'
            f'  {sys.executable}\n'
            f'{install_hint}\n'
            'Double-click backup\\windows-agent\\install_and_start.bat or run:\n'
            '  "backup\\windows-agent\\.venv\\Scripts\\python.exe" -m pip install -r backup\\windows-agent\\requirements.txt\n\n'
        )
        raise SystemExit(1)


_require_dependency('requests', 'Requests is not installed. Run the Windows Backup Agent installer.')
_require_dependency('uvicorn', 'Uvicorn is not installed. Run the Windows Backup Agent installer.')
_require_dependency('fastapi', 'FastAPI is not installed. Run the Windows Backup Agent installer.')
_require_dependency('pydantic', 'Pydantic is not installed. Run the Windows Backup Agent installer.')
_require_dependency('psutil', 'psutil is not installed. Run the Windows Backup Agent installer.')
_require_dependency('dotenv', 'python-dotenv is not installed. Run the Windows Backup Agent installer.')

import requests
import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backup_sync import pull_from_vps_ssh, sync_directory_verified
from drive_detector import detect_removable_drives, find_verified_usb, register_usb_marker
from folder_selector import open_native_folder_dialog, test_folder_access
from integrity_check import run_restic_check
from sync_logger import get_agent_data_dir, read_recent_logs, scrub_secrets, setup_agent_logger
from windows_tools import get_windows_tool_health, print_tool_readiness_report

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / '.env'
if ENV_PATH.is_file():
    load_dotenv(ENV_PATH, override=False)

CONFIG_PATH = Path(os.getenv('PEEKPAGE_AGENT_CONFIG', str(BASE_DIR / 'agent_config.json')))
PID_FILE = get_agent_data_dir() / 'agent.pid'
LOGGER = setup_agent_logger()
PAIRING_TOKEN_RE = re.compile(r'^[0-9]{6}$')

_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.is_file():
        raise FileNotFoundError(f'Agent config missing: {CONFIG_PATH}')
    return json.loads(CONFIG_PATH.read_text(encoding='utf-8'))


def save_config(cfg: dict[str, Any]) -> None:
    tmp = CONFIG_PATH.with_suffix('.tmp')
    tmp.write_text(json.dumps(cfg, indent=2), encoding='utf-8')
    os.replace(tmp, CONFIG_PATH)


def _get_allowed_origins(cfg: dict[str, Any]) -> list[str]:
    configured = cfg.get('agent', {}).get('allowed_origins')
    if isinstance(configured, list) and configured:
        return [str(o).rstrip('/') for o in configured if str(o).strip() and str(o).strip() != '*']
    return ['http://localhost:5174', 'http://127.0.0.1:5174']


def _check_django_reachable(cfg: dict[str, Any]) -> bool:
    health_url = os.getenv('PEEKPAGE_BACKEND_HEALTH_URL', '').strip()
    if not health_url:
        report_url = str(cfg.get('vps', {}).get('api_report_url', '')).strip()
        if report_url.startswith(('http://127.0.0.1', 'http://localhost', 'https://')):
            parts = urlsplit(report_url)
            health_url = f'{parts.scheme}://{parts.netloc}/health/live/'
    if not health_url:
        return False
    try:
        resp = requests.get(health_url, timeout=0.6)
        return resp.status_code < 500
    except requests.RequestException:
        return False


def _print_pairing_banner(token: str, host: str, port: int, ttl_seconds: int, *, refreshed: bool = False) -> None:
    """Prints the temporary 6-digit pairing token ONLY to stdout (never to log files)."""
    minutes = max(1, round(ttl_seconds / 60))
    title = 'NEW PAIRING TOKEN GENERATED' if refreshed else 'ADMIN PAIRING REQUIRED'
    print('')
    print('----------------------------------------')
    print(f'        {title}')
    print('----------------------------------------')
    print('')
    print('Your 6-Digit Pairing Token:')
    print('')
    print(f'              {token}')
    print('')
    print('Enter this token in the PeekPage Admin Panel.')
    print(f'Token expires in: {minutes} minutes')
    print('')
    print(f'Agent URL: http://{host}:{port}')
    print('Status: WAITING FOR ADMIN CONNECTION')
    print('')
    print('Type "r" + Enter in this window to generate')
    print('a fresh pairing token if the current one expires.')
    print('----------------------------------------')
    sys.stdout.flush()


class PairingManager:
    """
    Thread-safe, memory-only temporary 6-digit pairing + high-entropy session store.
    Nothing secret is ever written to disk, `.env`, or log files.
    """

    def __init__(self, *, pairing_ttl: int = 300, max_attempts: int = 5, lockout_seconds: int = 60, session_ttl: int = 7200) -> None:
        self._lock = threading.Lock()
        self.pairing_ttl = max(60, int(pairing_ttl))
        self.max_attempts = max(1, int(max_attempts))
        self.lockout_seconds = max(10, int(lockout_seconds))
        self.session_ttl = max(300, int(session_ttl))

        self._pairing_token: str | None = None
        self._pairing_expires_at: float = 0.0
        self._pairing_used: bool = False
        self._failed_attempts: int = 0
        self._locked_until: float = 0.0

        self._session_token: str | None = None
        self._session_expires_at: float = 0.0
        self._paired_admin: str = ''
        self._paired_at: str = ''

    def generate_new_token(self) -> str:
        """Generates a fresh 6-digit numeric token (leading zeroes allowed) using `secrets`."""
        with self._lock:
            token = f'{secrets.randbelow(1_000_000):06d}'
            self._pairing_token = token
            self._pairing_expires_at = time.monotonic() + self.pairing_ttl
            self._pairing_used = False
            self._failed_attempts = 0
            self._locked_until = 0.0
            # Issuing a new pairing token invalidates any prior session
            self._session_token = None
            self._session_expires_at = 0.0
            self._paired_admin = ''
            self._paired_at = ''
            return token

    def get_public_status(self) -> dict[str, Any]:
        """Returns safe status metadata — NEVER returns the pairing or session token."""
        with self._lock:
            now = time.monotonic()
            if self._session_token and now < self._session_expires_at:
                return {
                    'connection_status': 'CONNECTED',
                    'connected': True,
                    'paired_admin': self._paired_admin,
                    'paired_at': self._paired_at,
                    'session_expires_in_seconds': max(0, int(self._session_expires_at - now)),
                    'pairing_expires_in_seconds': 0,
                    'lockout_seconds_remaining': 0,
                    'attempts_remaining': 0,
                }
            # Expire stale session cleanly
            if self._session_token and now >= self._session_expires_at:
                self._session_token = None
                self._paired_admin = ''
                self._paired_at = ''

            if self._locked_until > now:
                return {
                    'connection_status': 'LOCKED',
                    'connected': False,
                    'paired_admin': '',
                    'paired_at': '',
                    'session_expires_in_seconds': 0,
                    'pairing_expires_in_seconds': 0,
                    'lockout_seconds_remaining': max(1, int(self._locked_until - now)),
                    'attempts_remaining': 0,
                }

            if self._pairing_token and not self._pairing_used:
                remaining = int(self._pairing_expires_at - now)
                if remaining > 0:
                    return {
                        'connection_status': 'WAITING_FOR_PAIRING',
                        'connected': False,
                        'paired_admin': '',
                        'paired_at': '',
                        'session_expires_in_seconds': 0,
                        'pairing_expires_in_seconds': remaining,
                        'lockout_seconds_remaining': 0,
                        'attempts_remaining': max(0, self.max_attempts - self._failed_attempts),
                    }
                return {
                    'connection_status': 'PAIRING_EXPIRED',
                    'connected': False,
                    'paired_admin': '',
                    'paired_at': '',
                    'session_expires_in_seconds': 0,
                    'pairing_expires_in_seconds': 0,
                    'lockout_seconds_remaining': 0,
                    'attempts_remaining': 0,
                }

            return {
                'connection_status': 'DISCONNECTED',
                'connected': False,
                'paired_admin': '',
                'paired_at': '',
                'session_expires_in_seconds': 0,
                'pairing_expires_in_seconds': 0,
                'lockout_seconds_remaining': 0,
                'attempts_remaining': 0,
            }

    def attempt_pair(self, supplied_token: str, admin_username: str = 'admin') -> tuple[bool, int, dict[str, Any]]:
        """Validates a 6-digit pairing token with lockout, expiration, and single-use guarantees."""
        candidate = str(supplied_token or '').strip()
        if not PAIRING_TOKEN_RE.fullmatch(candidate):
            return False, 400, {
                'success': False,
                'error_code': 'INVALID_TOKEN_FORMAT',
                'detail': 'Pairing token must be exactly 6 numeric digits.',
            }

        with self._lock:
            now = time.monotonic()

            if self._locked_until > now:
                retry_after = max(1, int(self._locked_until - now))
                LOGGER.warning('Rejected pairing attempt while locked (%ss remaining).', retry_after)
                return False, 429, {
                    'success': False,
                    'error_code': 'PAIRING_LOCKED',
                    'detail': f'Too many incorrect pairing attempts. Try again in {retry_after} seconds.',
                    'retry_after_seconds': retry_after,
                }

            if self._pairing_used or not self._pairing_token:
                LOGGER.warning('Rejected pairing attempt: token already used or unavailable.')
                return False, 403, {
                    'success': False,
                    'error_code': 'PAIRING_TOKEN_USED',
                    'detail': 'This pairing token has already been used or invalidated. Generate a new token in the agent terminal or restart the agent.',
                }

            if now >= self._pairing_expires_at:
                LOGGER.warning('Rejected pairing attempt: token expired.')
                return False, 403, {
                    'success': False,
                    'error_code': 'PAIRING_TOKEN_EXPIRED',
                    'detail': 'The 6-digit pairing token has expired. Type "r" + Enter in the agent terminal or restart the agent to get a new token.',
                }

            if not hmac.compare_digest(self._pairing_token, candidate):
                self._failed_attempts += 1
                remaining = max(0, self.max_attempts - self._failed_attempts)
                if self._failed_attempts >= self.max_attempts:
                    self._locked_until = now + self.lockout_seconds
                    self._failed_attempts = 0
                    LOGGER.warning('Pairing locked for %ss after repeated failed attempts.', self.lockout_seconds)
                    return False, 429, {
                        'success': False,
                        'error_code': 'PAIRING_LOCKED',
                        'detail': f'Too many incorrect attempts. Pairing locked for {self.lockout_seconds} seconds.',
                        'retry_after_seconds': self.lockout_seconds,
                    }
                LOGGER.warning('Rejected incorrect pairing token (%s attempts remaining).', remaining)
                return False, 403, {
                    'success': False,
                    'error_code': 'INVALID_PAIRING_TOKEN',
                    'detail': f'Incorrect pairing token. {remaining} attempt(s) remaining.',
                    'attempts_remaining': remaining,
                }

            # SUCCESS: Immediately invalidate single-use pairing token & mint 384-bit session credential
            self._pairing_token = None
            self._pairing_used = True
            self._pairing_expires_at = 0.0
            self._failed_attempts = 0
            self._locked_until = 0.0

            session_token = secrets.token_urlsafe(48)
            self._session_token = session_token
            self._session_expires_at = now + self.session_ttl
            self._paired_admin = str(admin_username or 'admin')[:100]
            self._paired_at = datetime.now(timezone.utc).isoformat()
            LOGGER.info('Admin paired successfully (admin=%s). Pairing token invalidated.', self._paired_admin)

            return True, 200, {
                'success': True,
                'paired': True,
                'connection_status': 'CONNECTED',
                'session_token': session_token,
                'expires_in_seconds': self.session_ttl,
                'paired_admin': self._paired_admin,
                'paired_at': self._paired_at,
            }

    def validate_session(self, supplied_session_token: str) -> bool:
        with self._lock:
            now = time.monotonic()
            if not self._session_token or now >= self._session_expires_at:
                if self._session_token and now >= self._session_expires_at:
                    self._session_token = None
                    self._paired_admin = ''
                    self._paired_at = ''
                    LOGGER.info('Authenticated agent session expired.')
                return False
            if not supplied_session_token:
                return False
            return hmac.compare_digest(self._session_token, supplied_session_token)

    def get_active_session_token(self) -> str | None:
        with self._lock:
            if self._session_token and time.monotonic() < self._session_expires_at:
                return self._session_token
            return None

    def clear_all(self) -> None:
        """Wipes pairing token and authenticated session from memory on shutdown."""
        with self._lock:
            self._pairing_token = None
            self._pairing_used = True
            self._session_token = None
            self._paired_admin = ''
            self._paired_at = ''

    def disconnect_and_reissue(self) -> str:
        """Invalidates active session and generates a brand-new 6-digit pairing token."""
        LOGGER.info('Admin disconnected; invalidating session and rotating pairing token.')
        return self.generate_new_token()


def _write_pid_file() -> None:
    try:
        PID_FILE.parent.mkdir(parents=True, exist_ok=True)
        PID_FILE.write_text(str(os.getpid()), encoding='utf-8')
    except OSError as exc:
        LOGGER.warning('Could not write PID file: %s', type(exc).__name__)


def _remove_pid_file() -> None:
    try:
        if PID_FILE.is_file() and PID_FILE.read_text(encoding='utf-8').strip() == str(os.getpid()):
            PID_FILE.unlink(missing_ok=True)
    except OSError:
        pass


_startup_cfg = load_config()
_agent_cfg = _startup_cfg.get('agent', {})
PAIRING = PairingManager(
    pairing_ttl=int(_agent_cfg.get('pairing_ttl_seconds', 300)),
    max_attempts=int(_agent_cfg.get('max_pairing_attempts', 5)),
    lockout_seconds=int(_agent_cfg.get('pairing_lockout_seconds', 60)),
    session_ttl=int(_agent_cfg.get('session_ttl_seconds', 7200)),
)


def require_agent_session(
    request: Request,
    authorization: str = Header(default='', alias='Authorization'),
) -> None:
    cfg = load_config()
    allowed_origins = _get_allowed_origins(cfg)
    origin = request.headers.get('origin', '').rstrip('/')
    if origin and origin not in allowed_origins:
        LOGGER.warning('Blocked request from unauthorized origin "%s" on %s', origin, request.url.path)
        raise HTTPException(
            status_code=403,
            detail='Request origin is not authorized to access the Windows Backup Agent.',
        )

    scheme, _, bearer_token = authorization.partition(' ')
    if scheme.lower() != 'bearer' or not PAIRING.validate_session(bearer_token.strip()):
        LOGGER.warning('Rejected unauthenticated %s request (agent session missing or expired).', request.url.path)
        raise HTTPException(
            status_code=403,
            detail='Windows Backup Agent is not paired or the session has expired. Enter the 6-digit pairing token in the Admin Panel.',
        )


app = FastAPI(title='PeekPage Windows 11 Backup Agent', version='2.0.0')
app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(_startup_cfg),
    allow_credentials=False,
    allow_methods=['GET', 'POST', 'PUT', 'OPTIONS'],
    allow_headers=['Content-Type', 'Authorization'],
)


@app.exception_handler(HTTPException)
async def structured_http_exception_handler(_request: Request, exc: HTTPException):
    code_map = {
        400: 'INVALID_REQUEST',
        401: 'UNAUTHORIZED',
        403: 'AGENT_PAIRING_REQUIRED',
        404: 'NOT_FOUND',
        429: 'PAIRING_LOCKED',
        503: 'AGENT_UNAVAILABLE',
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={
            'success': False,
            'error_code': code_map.get(exc.status_code, 'AGENT_ERROR'),
            'detail': exc.detail,
        },
    )


class PairRequest(BaseModel):
    pairing_token: str
    admin_username: str = 'admin'


class FolderTestRequest(BaseModel):
    path: str = ''
    create_if_missing: bool = False


class UsbSelectRequest(BaseModel):
    drive_letter: str
    drive_id: str = ''
    label: str = ''
    folder_name: str = 'PeekPage_Backups'
    register_marker: bool = False


class SyncRequest(BaseModel):
    backup_id: str = ''
    snapshot_id: str = ''
    job_id: str = ''
    destination_folder: str = ''
    usb_drive_id: str = ''
    usb_drive_letter: str = ''


def _report_to_backend(cfg: dict[str, Any], payload: dict[str, Any]) -> None:
    url = str(cfg.get('vps', {}).get('api_report_url', '')).strip()
    session_token = PAIRING.get_active_session_token()
    if not url or not session_token:
        return
    try:
        requests.post(
            url,
            json=payload,
            headers={'Authorization': f'Bearer {session_token}'},
            timeout=10,
        )
    except requests.RequestException as exc:
        LOGGER.warning('Could not report status to Django API: %s', type(exc).__name__)


def _update_job(job_id: str, **updates: Any) -> dict[str, Any]:
    with _JOBS_LOCK:
        job = _JOBS.setdefault(job_id, {'job_id': job_id})
        job.update(updates)
        job['updated_at'] = datetime.now(timezone.utc).isoformat()
        return dict(job)


def _run_sync_worker(job_id: str, destination: str, req: SyncRequest) -> None:
    cfg = load_config()
    now_iso = datetime.now(timezone.utc).isoformat()
    _update_job(job_id, status='running', started_at=now_iso, current_step=f'Preparing {destination.upper()} sync...')
    LOGGER.info('Starting %s sync job=%s backup_id=%s', destination, job_id, req.backup_id)

    try:
        if destination == 'local':
            target_str = req.destination_folder or cfg.get('local', {}).get('selected_folder', '')
            access = test_folder_access(
                target_str,
                min_free_gb=float(cfg.get('local', {}).get('min_free_gb', 2)),
                create_if_missing=True,
            )
            if not access['accessible']:
                raise RuntimeError(access['message'])
            target_dir = Path(access['path'])
            free_key = 'local_available_bytes'
            free_val = access.get('free_bytes')
        else:
            usb_cfg = cfg.get('usb', {})
            drive, reason = find_verified_usb(
                expected_drive_id=req.usb_drive_id or usb_cfg.get('selected_drive_id', ''),
                expected_marker_token=usb_cfg.get('marker_token', ''),
                preferred_letter=req.usb_drive_letter or usb_cfg.get('selected_drive_letter', ''),
                marker_filename=usb_cfg.get('marker_filename', '.peekpage_backup_drive_id'),
            )
            if drive is None:
                raise RuntimeError(reason)
            raw_folder = req.destination_folder or usb_cfg.get('selected_folder') or str(Path(drive['mount_path']) / 'PeekPage_Backups')
            access = test_folder_access(
                raw_folder,
                min_free_gb=float(usb_cfg.get('min_free_gb', 2)),
                create_if_missing=True,
            )
            if not access['accessible']:
                raise RuntimeError(access['message'])
            target_dir = Path(access['path'])
            free_key = 'usb_available_bytes'
            free_val = access.get('free_bytes')

        pull_source = str(cfg.get('vps', {}).get('pull_source_dir', '')).strip()
        local_repo = str(cfg.get('local', {}).get('selected_folder', '')).strip()
        verify_sha = bool(cfg.get('encryption', {}).get('verify_after_sync', True))
        ssh_host = str(cfg.get('vps', {}).get('ssh_host', '')).strip()
        ssh_key_raw = str(cfg.get('vps', {}).get('ssh_key_path', '')).strip()
        vps_ssh_ready = bool(ssh_host and ssh_key_raw and Path(os.path.expanduser(ssh_key_raw)).is_file())

        if destination == 'usb' and local_repo and Path(local_repo).is_dir() and Path(local_repo).resolve() != target_dir.resolve():
            result = sync_directory_verified(
                Path(local_repo),
                target_dir,
                verify_sha256=verify_sha,
                on_progress=lambda done, total, step: _update_job(
                    job_id,
                    transfer_size_bytes=done,
                    progress_percent=int((done / total) * 100) if total > 0 else None,
                    current_step=step,
                ),
            )
            transferred = result['transferred_bytes']
        elif pull_source and Path(pull_source).is_dir():
            result = sync_directory_verified(
                Path(pull_source),
                target_dir,
                verify_sha256=verify_sha,
                on_progress=lambda done, total, step: _update_job(
                    job_id,
                    transfer_size_bytes=done,
                    progress_percent=int((done / total) * 100) if total > 0 else None,
                    current_step=step,
                ),
            )
            transferred = result['transferred_bytes']
        elif vps_ssh_ready:
            # Never attempt SSH/SFTP when VPS is not deployed/configured (Local Development Mode)
            pull_from_vps_ssh(cfg['vps'], target_dir / 'restic-repo')
            transferred = None
        else:
            raise RuntimeError(
                'No local encrypted backup source configured yet. Set encryption.restic_password_file and vps.pull_source_dir (or deploy VPS and configure SSH) — never stores unencrypted dumps as final backups.'
            )

        enc_cfg = cfg.get('encryption', {})
        verified = False
        if (target_dir / 'restic-repo' / 'config').is_file():
            if not enc_cfg.get('restic_password_file'):
                raise RuntimeError('Encrypted repository found, but encryption.restic_password_file is not configured; cannot verify backup.')
            ok_check, check_msg = run_restic_check(
                target_dir / 'restic-repo',
                enc_cfg['restic_password_file'],
                enc_cfg.get('restic_binary', 'restic'),
            )
            if not ok_check:
                raise RuntimeError(check_msg)
            verified = True
        elif verify_sha and transferred is not None:
            # SHA-256 verification already ran for every copied encrypted file
            verified = True

        finished = datetime.now(timezone.utc).isoformat()
        state = _update_job(
            job_id,
            status='completed',
            verified=verified,
            progress_percent=100,
            transfer_size_bytes=transferred,
            current_step=(
                f'{destination.upper()} backup completed and verified.'
                if verified
                else f'{destination.upper()} backup copied (verification pending).'
            ),
            finished_at=finished,
            error_code='',
            error_message='',
        )
        LOGGER.info('Completed %s sync job=%s (verified=%s)', destination, job_id, verified)
        _report_to_backend(cfg, {
            'job_id': job_id,
            'status': 'completed',
            'verified': verified,
            'progress_percent': 100,
            'transfer_size_bytes': transferred,
            'current_step': state['current_step'],
            free_key: free_val,
        })
    except Exception as exc:  # noqa: BLE001
        err_msg = scrub_secrets(str(exc))
        err_code = 'USB_DISCONNECTED' if destination == 'usb' and ('not connected' in err_msg.lower() or 'no usb' in err_msg.lower()) else f'{destination.upper()}_SYNC_FAILED'
        _update_job(
            job_id,
            status='failed',
            progress_percent=None,
            error_code=err_code,
            error_message=err_msg,
            current_step=err_msg,
            finished_at=datetime.now(timezone.utc).isoformat(),
        )
        LOGGER.error('Failed %s sync job=%s code=%s error=%s', destination, job_id, err_code, err_msg)
        _report_to_backend(cfg, {
            'job_id': job_id,
            'status': 'failed',
            'error_code': err_code,
            'error_message': err_msg,
            'current_step': err_msg,
        })


def _build_health_payload() -> dict[str, Any]:
    cfg = load_config()
    pstatus = PAIRING.get_public_status()
    return {
        'status': 'ok',
        'service': 'peekpage-windows-agent',
        'config_loaded': CONFIG_PATH.is_file(),
        'django_reachable': _check_django_reachable(cfg),
        'host': cfg.get('agent', {}).get('host', '127.0.0.1'),
        'port': int(cfg.get('agent', {}).get('port', 8765)),
        'tools': get_windows_tool_health(),
        **pstatus,
    }


@app.get('/health')
def health_root():
    return _build_health_payload()


@app.get('/api/health')
def health():
    return _build_health_payload()


@app.get('/api/tools/health')
def tools_health():
    return get_windows_tool_health()


@app.post('/api/pair')
def pair_with_token(req: PairRequest):
    ok, code, payload = PAIRING.attempt_pair(req.pairing_token, admin_username=req.admin_username)
    if not ok:
        return JSONResponse(status_code=code, content=payload)
    cfg = load_config()
    payload['agent_address'] = f"{cfg.get('agent', {}).get('host', '127.0.0.1')}:{int(cfg.get('agent', {}).get('port', 8765))}"
    return payload


@app.post('/api/disconnect', dependencies=[Depends(require_agent_session)])
def disconnect_agent():
    cfg = load_config()
    host = cfg.get('agent', {}).get('host', '127.0.0.1')
    port = int(cfg.get('agent', {}).get('port', 8765))
    new_token = PAIRING.disconnect_and_reissue()
    _print_pairing_banner(new_token, host, port, PAIRING.pairing_ttl, refreshed=True)
    return {
        'success': True,
        'disconnected': True,
        'connection_status': 'WAITING_FOR_PAIRING',
    }


@app.get('/api/status', dependencies=[Depends(require_agent_session)])
def get_status():
    cfg = load_config()
    local_folder = cfg.get('local', {}).get('selected_folder', '')
    usb_drives = detect_removable_drives(cfg.get('usb', {}).get('marker_filename', '.peekpage_backup_drive_id'))
    return {
        **PAIRING.get_public_status(),
        'local_folder': local_folder,
        'local_access': test_folder_access(local_folder) if local_folder else None,
        'usb_drives_count': len(usb_drives),
        'selected_usb': {
            'drive_letter': cfg.get('usb', {}).get('selected_drive_letter', ''),
            'drive_id': cfg.get('usb', {}).get('selected_drive_id', ''),
            'label': cfg.get('usb', {}).get('selected_drive_label', ''),
            'folder': cfg.get('usb', {}).get('selected_folder', ''),
        },
        'active_jobs': [j for j in _JOBS.values() if j.get('status') in ('queued', 'running')],
    }


@app.post('/api/folder/select', dependencies=[Depends(require_agent_session)])
def select_local_folder():
    cfg = load_config()
    current = cfg.get('local', {}).get('selected_folder', '')
    selected = open_native_folder_dialog(initial_dir=current)
    if not selected:
        return {'selected': False, 'message': 'Folder selection cancelled.'}
    check = test_folder_access(selected, min_free_gb=float(cfg.get('local', {}).get('min_free_gb', 2)), create_if_missing=True)
    if not check['accessible']:
        raise HTTPException(status_code=400, detail=check['message'])
    cfg.setdefault('local', {})['selected_folder'] = check['path']
    save_config(cfg)
    LOGGER.info('Local backup folder updated.')
    return {'selected': True, **check}


@app.post('/api/folder/test', dependencies=[Depends(require_agent_session)])
def test_local_folder(req: FolderTestRequest):
    cfg = load_config()
    target = req.path or cfg.get('local', {}).get('selected_folder', '')
    return test_folder_access(target, min_free_gb=float(cfg.get('local', {}).get('min_free_gb', 2)), create_if_missing=req.create_if_missing)


@app.get('/api/usb/drives', dependencies=[Depends(require_agent_session)])
def list_usb_drives():
    cfg = load_config()
    marker_name = cfg.get('usb', {}).get('marker_filename', '.peekpage_backup_drive_id')
    drives = detect_removable_drives(marker_filename=marker_name)
    return {
        'drives': drives,
        'count': len(drives),
        'message': '' if drives else 'No USB backup drive detected. Connect your pendrive and try again.',
    }


@app.post('/api/usb/select', dependencies=[Depends(require_agent_session)])
def select_usb_drive(req: UsbSelectRequest):
    cfg = load_config()
    usb_cfg = cfg.setdefault('usb', {})
    drives = detect_removable_drives(usb_cfg.get('marker_filename', '.peekpage_backup_drive_id'))
    match = next(
        (d for d in drives if d['drive_letter'].lower() == req.drive_letter.rstrip('\\/').lower() or (req.drive_id and d['drive_id'].lower() == req.drive_id.lower())),
        None,
    )
    if not match:
        raise HTTPException(status_code=404, detail='Selected USB drive is not currently connected.')

    safe_sub = req.folder_name.strip().replace('..', '').strip('\\/') or 'PeekPage_Backups'
    target_path = str(Path(match['mount_path']) / safe_sub)
    check = test_folder_access(target_path, min_free_gb=float(usb_cfg.get('min_free_gb', 2)), create_if_missing=True)
    if not check['accessible']:
        raise HTTPException(status_code=400, detail=check['message'])

    if req.register_marker:
        marker_info = register_usb_marker(match['mount_path'], usb_cfg.get('marker_filename', '.peekpage_backup_drive_id'))
        usb_cfg['marker_token'] = marker_info['marker_token']

    usb_cfg['selected_drive_letter'] = match['drive_letter']
    usb_cfg['selected_drive_id'] = match['drive_id']
    usb_cfg['selected_drive_label'] = match['label']
    usb_cfg['selected_folder'] = check['path']
    save_config(cfg)
    LOGGER.info('USB backup drive selected (%s).', match['drive_letter'])
    return {'selected': True, 'drive': match, 'access': check}


@app.post('/api/usb/test', dependencies=[Depends(require_agent_session)])
def test_usb_drive():
    cfg = load_config()
    usb_cfg = cfg.get('usb', {})
    drive, reason = find_verified_usb(
        expected_drive_id=usb_cfg.get('selected_drive_id', ''),
        expected_marker_token=usb_cfg.get('marker_token', ''),
        preferred_letter=usb_cfg.get('selected_drive_letter', ''),
        marker_filename=usb_cfg.get('marker_filename', '.peekpage_backup_drive_id'),
    )
    if not drive:
        return {'accessible': False, 'connected': False, 'message': reason}
    target = usb_cfg.get('selected_folder') or str(Path(drive['mount_path']) / 'PeekPage_Backups')
    access = test_folder_access(target, min_free_gb=float(usb_cfg.get('min_free_gb', 2)), create_if_missing=True)
    return {'connected': True, 'drive': drive, **access}


@app.post('/api/sync/local', status_code=202, dependencies=[Depends(require_agent_session)])
def start_local_sync(req: SyncRequest):
    job_id = req.job_id or f'local-{uuid.uuid4().hex[:10]}'
    state = _update_job(
        job_id,
        destination='local',
        backup_id=req.backup_id,
        status='queued',
        progress_percent=None,
        current_step='Local backup sync queued.',
        _request=req.model_dump(),
    )
    threading.Thread(target=_run_sync_worker, args=(job_id, 'local', req), daemon=True).start()
    return {'accepted': True, 'job_id': job_id, 'job': {k: v for k, v in state.items() if not k.startswith('_')}}


@app.post('/api/sync/usb', status_code=202, dependencies=[Depends(require_agent_session)])
def start_usb_sync(req: SyncRequest):
    job_id = req.job_id or f'usb-{uuid.uuid4().hex[:10]}'
    state = _update_job(
        job_id,
        destination='usb',
        backup_id=req.backup_id,
        status='queued',
        progress_percent=None,
        current_step='USB backup sync queued.',
        _request=req.model_dump(),
    )
    threading.Thread(target=_run_sync_worker, args=(job_id, 'usb', req), daemon=True).start()
    return {'accepted': True, 'job_id': job_id, 'job': {k: v for k, v in state.items() if not k.startswith('_')}}


@app.post('/api/sync/retry/{job_id}', status_code=202, dependencies=[Depends(require_agent_session)])
def retry_sync_job(job_id: str):
    existing = _JOBS.get(job_id)
    if not existing:
        raise HTTPException(status_code=404, detail='Job not found.')
    raw_req = existing.get('_request') or {}
    req = SyncRequest(**raw_req)
    dest = existing.get('destination', 'local')
    new_id = f'retry-{dest}-{uuid.uuid4().hex[:8]}'
    state = _update_job(
        new_id,
        destination=dest,
        backup_id=req.backup_id,
        status='queued',
        progress_percent=None,
        current_step=f'Retry queued for {dest.upper()}.',
        retry_of_job_id=job_id,
        _request=raw_req,
    )
    threading.Thread(target=_run_sync_worker, args=(new_id, dest, req), daemon=True).start()
    return {'accepted': True, 'job_id': new_id, 'job': {k: v for k, v in state.items() if not k.startswith('_')}}


@app.get('/api/jobs', dependencies=[Depends(require_agent_session)])
def list_jobs():
    return {'jobs': [{k: v for k, v in j.items() if not k.startswith('_')} for j in _JOBS.values()]}


@app.get('/api/jobs/{job_id}', dependencies=[Depends(require_agent_session)])
def get_job(job_id: str):
    job = _JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail='Job not found.')
    return {k: v for k, v in job.items() if not k.startswith('_')}


@app.get('/api/logs', dependencies=[Depends(require_agent_session)])
def get_logs(limit: int = 100):
    return {'logs': read_recent_logs(min(500, max(1, limit)))}


def _terminal_token_refresh_loop(host: str, port: int) -> None:
    """Allows generating a fresh 6-digit pairing token from the terminal (type 'r' + Enter)."""
    if not sys.stdin or sys.stdin.closed or not sys.stdin.isatty():
        return
    for line in sys.stdin:
        cmd = line.strip().lower()
        if cmd in ('r', 'new', 'refresh', 'token'):
            new_token = PAIRING.generate_new_token()
            _print_pairing_banner(new_token, host, port, PAIRING.pairing_ttl, refreshed=True)


def main() -> None:
    cfg = load_config()
    host = cfg.get('agent', {}).get('host', '127.0.0.1')
    port = int(cfg.get('agent', {}).get('port', 8765))
    if host not in ('127.0.0.1', 'localhost'):
        raise RuntimeError('Security policy: Windows backup agent must bind to localhost/127.0.0.1 only.')

    django_ok = _check_django_reachable(cfg)
    _write_pid_file()
    atexit.register(_remove_pid_file)
    atexit.register(PAIRING.clear_all)

    initial_token = PAIRING.generate_new_token()

    print('========================================')
    print('       PEEKPAGE BACKUP ENGINE')
    print('========================================')
    print('')
    print(f'[OK] Backup environment initialized (Python {sys.version.split()[0]})')
    print('[OK] Dependencies verified')
    print(f'[OK] Backup configuration loaded ({CONFIG_PATH.name})')
    print(f'[{"OK" if django_ok else "WARN"}] Django backend ' + ('reachable' if django_ok else 'not reachable yet'))
    print_tool_readiness_report()
    _print_pairing_banner(initial_token, host, port, PAIRING.pairing_ttl, refreshed=False)

    threading.Thread(target=_terminal_token_refresh_loop, args=(host, port), daemon=True).start()
    LOGGER.info('Starting PeekPage Windows 11 Backup Agent on http://%s:%s (awaiting 6-digit pairing)', host, port)
    try:
        uvicorn.run(app, host=host, port=port, log_level='info')
    finally:
        PAIRING.clear_all()
        LOGGER.info('PeekPage Windows 11 Backup Agent stopped; pairing & session invalidated.')
        _remove_pid_file()


if __name__ == '__main__':
    main()
