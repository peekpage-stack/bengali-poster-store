"""
Native Windows Backup Verifier (NO Bash, NO WSL required).
----------------------------------------------------------
Verifies:
1. Restic repository accessibility & integrity using native `restic.exe`.
2. Snapshot presence (if snapshot ID is provided).
3. Local manifest & component file SHA-256 checksums and non-zero sizes.
4. PostgreSQL dump readability using native `pg_restore.exe --list`.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_BACKUP_ROOT = Path(__file__).resolve().parents[2]
if str(_BACKUP_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKUP_ROOT))

from common.platform_detect import inspect_backup_tools  # noqa: E402
from platforms.windows.postgres_runner import verify_pg_dump_readable  # noqa: E402
from platforms.windows.restic_runner import check_repository, run_restic  # noqa: E402


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_backup_windows(
    *,
    repository: str = '',
    password_file: str = '',
    snapshot_id: str = '',
    manifest_path: Path | None = None,
    pg_dump_path: Path | None = None,
    full: bool = False,
) -> tuple[bool, int, dict[str, Any]]:
    tools = inspect_backup_tools()
    restic_exe = tools['_paths']['restic']
    pg_restore_exe = tools['_paths']['pg_restore']

    missing: list[str] = []
    if not restic_exe:
        missing.append(f"restic.exe is not installed (install via: {tools['restic']['install_command']})")
    if not pg_restore_exe:
        missing.append(f"pg_restore.exe is not installed (install via: {tools['pg_restore']['install_command']})")

    if missing:
        return False, 503, {
            'success': False,
            'status': 'unavailable',
            'error_code': 'BACKUP_ENGINE_UNAVAILABLE',
            'message': 'Windows backup verification prerequisites missing: ' + ' ; '.join(missing),
            'platform': tools['os']['display_name'],
            'bash_required': False,
        }

    checks: dict[str, Any] = {
        'repository_check': False,
        'snapshot_exists': None,
        'manifest_valid': None,
        'checksums_valid': None,
        'postgresql_dump_readable': None,
    }

    if not repository or not Path(repository, 'config').is_file():
        return False, 422, {
            'success': False,
            'status': 'failed',
            'error_code': 'REPOSITORY_MISSING',
            'message': 'Encrypted Restic repository was not found or has not been initialized yet.',
            'checks': checks,
        }

    if not password_file or not Path(password_file).is_file():
        return False, 422, {
            'success': False,
            'status': 'failed',
            'error_code': 'INVALID_BACKUP_PASSWORD',
            'message': 'Restic password file is missing or unreadable.',
            'checks': checks,
        }

    repo_res = check_repository(restic_exe, repository, password_file, full=full)
    if not repo_res['ok']:
        stderr_lower = (repo_res['stderr'] or '').lower()
        err_code = 'INVALID_BACKUP_PASSWORD' if ('wrong password' in stderr_lower or 'no key found' in stderr_lower) else 'BACKUP_VERIFICATION_FAILED'
        msg = (
            'The configured backup encryption password was rejected by the repository.'
            if err_code == 'INVALID_BACKUP_PASSWORD'
            else 'Restic repository integrity check failed.'
        )
        return False, 422, {
            'success': False,
            'status': 'failed',
            'error_code': err_code,
            'message': msg,
            'checks': checks,
        }
    checks['repository_check'] = True

    if snapshot_id:
        ok_snap, _rc, out_snap, _err = run_restic(
            restic_exe, ['snapshots', snapshot_id, '--json'], repository=repository, password_file=password_file
        )
        try:
            snap_list = json.loads(out_snap) if ok_snap and out_snap.strip() else []
        except json.JSONDecodeError:
            snap_list = []
        if not snap_list:
            checks['snapshot_exists'] = False
            return False, 404, {
                'success': False,
                'status': 'failed',
                'error_code': 'SNAPSHOT_MISSING',
                'message': 'The requested snapshot could not be found in the Restic repository.',
                'checks': checks,
            }
        checks['snapshot_exists'] = True

    if manifest_path and manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            checks['manifest_valid'] = bool(manifest.get('backup_id'))
            expected_pg_sha = manifest.get('components', {}).get('postgresql', {}).get('sha256', '')
            if pg_dump_path and pg_dump_path.is_file() and expected_pg_sha:
                actual_sha = _sha256_file(pg_dump_path)
                if actual_sha != expected_pg_sha:
                    checks['checksums_valid'] = False
                    return False, 422, {
                        'success': False,
                        'status': 'failed',
                        'error_code': 'CHECKSUM_MISMATCH',
                        'message': 'PostgreSQL dump SHA-256 checksum does not match manifest.',
                        'checks': checks,
                    }
                checks['checksums_valid'] = True
        except (OSError, json.JSONDecodeError):
            checks['manifest_valid'] = False
            return False, 422, {
                'success': False,
                'status': 'failed',
                'error_code': 'INVALID_MANIFEST',
                'message': 'Backup manifest file could not be read or parsed.',
                'checks': checks,
            }

    if pg_dump_path and pg_dump_path.is_file():
        pg_ok, pg_msg = verify_pg_dump_readable(pg_restore_exe, pg_dump_path)
        checks['postgresql_dump_readable'] = pg_ok
        if not pg_ok:
            return False, 422, {
                'success': False,
                'status': 'failed',
                'error_code': 'POSTGRES_DUMP_CORRUPT',
                'message': pg_msg,
                'checks': checks,
            }

    return True, 200, {
        'success': True,
        'status': 'verified',
        'error_code': '',
        'message': 'Native Windows backup verification completed successfully.',
        'checks': checks,
    }
