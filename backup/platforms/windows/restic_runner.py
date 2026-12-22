"""
Native Windows Restic Runner (no Bash, no WSL, shell=False).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any


def run_restic(
    restic_exe: str,
    args: list[str],
    *,
    repository: str,
    password_file: str,
    timeout: int = 600,
) -> tuple[bool, int, str, str]:
    if not restic_exe or not Path(restic_exe).is_file():
        return False, 127, '', 'restic.exe is not installed or path is invalid.'
    if not repository:
        return False, 2, '', 'Restic repository path is not configured.'
    if not password_file or not Path(password_file).is_file():
        return False, 2, '', 'Restic password file is missing or unreadable.'

    env = os.environ.copy()
    env['RESTIC_REPOSITORY'] = str(repository)
    env['RESTIC_PASSWORD_FILE'] = str(password_file)

    completed = subprocess.run(
        [restic_exe, *args],
        shell=False,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    return completed.returncode == 0, completed.returncode, completed.stdout, completed.stderr


def check_repository(restic_exe: str, repository: str, password_file: str, *, full: bool = False) -> dict[str, Any]:
    args = ['check', '--read-data'] if full else ['check', '--read-data-subset=10%']
    ok, rc, out, err = run_restic(restic_exe, args, repository=repository, password_file=password_file, timeout=1800)
    return {
        'ok': ok,
        'exit_code': rc,
        'stdout': out,
        'stderr': err,
    }
