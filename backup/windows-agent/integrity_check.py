"""
PeekPage Windows 11 Backup Agent — Integrity Verification Helper
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

_BACKUP_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKUP_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKUP_ROOT))

from common.platform_detect import find_restic_executable  # noqa: E402


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_manifest_file(manifest_path: Path) -> tuple[bool, dict[str, Any]]:
    try:
        data = json.loads(manifest_path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        return False, {'error_code': 'INVALID_MANIFEST', 'message': f'Manifest unreadable: {exc}'}
    if not data.get('backup_id'):
        return False, {'error_code': 'INVALID_MANIFEST', 'message': 'Manifest missing backup_id.'}
    return True, data


def run_restic_check(repo_dir: Path, password_file: str, restic_bin: str = 'restic') -> tuple[bool, str]:
    resolved_exe, _version, err_reason = find_restic_executable(configured_path=restic_bin)
    if not resolved_exe:
        return False, err_reason or 'Restic executable is not installed or failed validation.'
    if not password_file or not Path(password_file).is_file():
        return False, 'Restic password file not configured on Windows agent.'
    if not (repo_dir / 'config').is_file():
        return False, 'Encrypted Restic repository is not initialized at destination.'

    env = os.environ.copy()
    env['RESTIC_REPOSITORY'] = str(repo_dir)
    env['RESTIC_PASSWORD_FILE'] = str(password_file)
    completed = subprocess.run(
        [resolved_exe, 'check', '--read-data-subset=5%'],
        shell=False,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    if completed.returncode != 0:
        return False, 'Restic integrity check failed.'
    return True, 'Restic integrity check passed.'
