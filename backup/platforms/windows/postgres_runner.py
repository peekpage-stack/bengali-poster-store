"""
Native Windows PostgreSQL Client Tools Runner (`pg_dump.exe` / `pg_restore.exe`).
Uses argument lists (`shell=False`) and `PGPASSFILE` — never CLI passwords.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any


def verify_pg_dump_readable(pg_restore_exe: str, dump_file: Path) -> tuple[bool, str]:
    if not pg_restore_exe or not Path(pg_restore_exe).is_file():
        return False, 'pg_restore.exe is not installed.'
    if not dump_file.is_file():
        return False, f'PostgreSQL dump file not found: {dump_file.name}'
    if dump_file.stat().st_size <= 0:
        return False, f'PostgreSQL dump file is empty: {dump_file.name}'

    completed = subprocess.run(
        [pg_restore_exe, '--list', str(dump_file)],
        shell=False,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if completed.returncode != 0:
        return False, (completed.stderr or 'pg_restore --list failed.').strip()[:300]
    return True, 'PostgreSQL dump table of contents verified.'


def create_pg_dump(
    pg_dump_exe: str,
    *,
    host: str,
    port: int,
    dbname: str,
    user: str,
    output_file: Path,
    pgpass_file: str = '',
) -> dict[str, Any]:
    if not pg_dump_exe or not Path(pg_dump_exe).is_file():
        return {'ok': False, 'error': 'pg_dump.exe is not installed.'}
    env = os.environ.copy()
    if pgpass_file and Path(pgpass_file).is_file():
        env['PGPASSFILE'] = str(pgpass_file)

    output_file.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [
            pg_dump_exe,
            f'--host={host}',
            f'--port={port}',
            f'--username={user}',
            f'--dbname={dbname}',
            '--format=custom',
            '--no-password',
            f'--file={output_file}',
        ],
        shell=False,
        env=env,
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    return {
        'ok': completed.returncode == 0,
        'exit_code': completed.returncode,
        'size_bytes': output_file.stat().st_size if output_file.is_file() else 0,
        'error': (completed.stderr or '').strip()[:400],
    }
