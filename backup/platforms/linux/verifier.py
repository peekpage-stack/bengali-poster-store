"""
Linux VPS Backup Verifier Adapter
---------------------------------
Preserves the existing Ubuntu VPS shell verification pipeline (`verify_backup.sh`).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any


def verify_backup_linux(script_path: Path, config_file: str, backup_id: str, *, full: bool = False) -> tuple[bool, int, str, str]:
    bash_bin = shutil.which('bash')
    if not bash_bin:
        return False, 127, '', 'bash is not installed on Linux host.'
    cmd = [bash_bin, str(script_path), '--config', config_file, '--backup-id', backup_id]
    if full:
        cmd.append('--full')
    completed = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=1800, check=False)
    return completed.returncode == 0, completed.returncode, completed.stdout, completed.stderr
