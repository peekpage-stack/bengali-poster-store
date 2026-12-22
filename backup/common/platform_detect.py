"""
PeekPage — Cross-Platform OS & Backup Tool Detector
----------------------------------------------------
Automatically distinguishes Windows 10/11 development hosts from Ubuntu/Linux
production VPS hosts. Discovers native executables (`restic`, `pg_dump`,
`pg_restore`, `mongodump`) via PATH, configurable env vars, and standard
Windows PostgreSQL install directories — never requiring Bash on Windows.
"""

from __future__ import annotations

import logging
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger('peekpage.backup.tools')
OFFICIAL_RESTIC_URL = 'https://github.com/restic/restic/releases'
OFFICIAL_POSTGRES_WINDOWS_URL = 'https://www.postgresql.org/download/windows/'


def detect_os_info() -> dict[str, str]:
    sys_name = platform.system()
    release = platform.release()
    if sys_name == 'Windows':
        label = 'Windows 11' if sys.getwindowsversion().build >= 22000 else f'Windows {release}' if hasattr(sys, 'getwindowsversion') else f'Windows {release}'
        return {'system': 'Windows', 'mode': 'windows_native', 'display_name': label}
    if sys_name == 'Linux':
        return {'system': 'Linux', 'mode': 'linux_vps', 'display_name': f'Linux ({release})'}
    return {'system': sys_name, 'mode': 'posix', 'display_name': f'{sys_name} {release}'}


def _parse_version_string(text: str) -> str:
    match = re.search(r'(\d+\.\d+(?:\.\d+)?)', str(text or ''))
    return match.group(1) if match else ''


def _probe_version(binary_path: str, version_arg: str) -> str:
    try:
        completed = subprocess.run(
            [binary_path, version_arg],
            shell=False,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        output = (completed.stdout or completed.stderr or '').strip()
        return _parse_version_string(output) or output.splitlines()[0][:60] if output else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def _windows_postgres_bin_candidates() -> list[Path]:
    """Scans standard Windows PostgreSQL installation directories (newest version first)."""
    candidates: list[Path] = []
    configured = os.getenv('PEEKPAGE_POSTGRES_BIN_DIR', '').strip()
    if configured:
        candidates.append(Path(configured))
    for base in (Path(r'C:\Program Files\PostgreSQL'), Path(r'C:\Program Files (x86)\PostgreSQL')):
        if not base.is_dir():
            continue
        try:
            versions = sorted(base.iterdir(), key=lambda p: p.name, reverse=True)
            for ver_dir in versions:
                bin_dir = ver_dir / 'bin'
                if bin_dir.is_dir():
                    candidates.append(bin_dir)
        except OSError:
            continue
    return candidates


def find_executable(name: str, *, env_override: str = '', extra_dirs: list[Path] | None = None) -> str | None:
    """Finds an executable safely via env override, PATH, or standard install directories."""
    if env_override:
        override_val = os.getenv(env_override, '').strip()
        if override_val and Path(override_val).is_file():
            return str(Path(override_val).resolve())

    exe_name = f'{name}.exe' if platform.system() == 'Windows' and not name.lower().endswith('.exe') else name
    found = shutil.which(exe_name) or shutil.which(name)
    if found:
        return found

    if extra_dirs:
        for directory in extra_dirs:
            candidate = directory / exe_name
            if candidate.is_file():
                return str(candidate)
    return None


def _validate_restic_executable(binary_path: str) -> tuple[bool, str, str]:
    """
    Validates a candidate Restic executable by running `[binary_path, 'version']`
    with `shell=False`. Returns `(is_valid, version, error_reason)`.
    """
    try:
        completed = subprocess.run(
            [binary_path, 'version'],
            shell=False,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, '', f'Failed to execute Restic candidate ({type(exc).__name__}).'

    output = (completed.stdout or completed.stderr or '').strip()
    if completed.returncode != 0:
        return False, '', f'Restic executable exited with code {completed.returncode}.'
    if 'restic' not in output.lower():
        return False, '', 'Executable did not report a valid Restic version.'
    return True, _parse_version_string(output), ''


def _restic_candidate_paths(configured_path: str = '') -> list[str]:
    """
    Collects candidate Restic executable paths in deterministic priority order
    without caching so agent restarts and refreshes always pick up new installs.
    """
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(path_val: str | Path | None) -> None:
        if not path_val:
            return
        raw = str(path_val).strip()
        if not raw:
            return
        p = Path(os.path.expanduser(raw))
        if not p.is_file():
            return
        resolved = str(p.resolve())
        key = resolved.lower() if platform.system() == 'Windows' else resolved
        if key not in seen:
            seen.add(key)
            candidates.append(resolved)

    # 1. Explicit configured path (only if it points to a file, not bare 'restic')
    if configured_path and configured_path.strip().lower() not in ('restic', 'restic.exe'):
        _add(configured_path)

    # 2. Environment variables (no permanent auth token required!)
    _add(os.getenv('RESTIC_PATH', ''))
    _add(os.getenv('PEEKPAGE_RESTIC_PATH', ''))

    # 3. PATH lookup
    for name in (('restic.exe', 'restic') if platform.system() == 'Windows' else ('restic',)):
        found = shutil.which(name)
        if found:
            _add(found)

    # 4. Windows-specific WinGet & standard install locations (including version-suffixed binaries)
    if platform.system() == 'Windows':
        local_app_data = os.getenv('LOCALAPPDATA') or str(Path.home() / 'AppData' / 'Local')
        winget_links = Path(local_app_data) / 'Microsoft' / 'WinGet' / 'Links'
        if winget_links.is_dir():
            for match in sorted(winget_links.glob('restic*.exe'), reverse=True):
                _add(match)

        winget_packages = Path(local_app_data) / 'Microsoft' / 'WinGet' / 'Packages'
        if winget_packages.is_dir():
            for pkg_dir in sorted(winget_packages.glob('restic.restic*'), reverse=True):
                if pkg_dir.is_dir():
                    for match in sorted(pkg_dir.glob('restic*.exe'), reverse=True):
                        _add(match)

        for extra_dir in (
            Path(r'C:\Program Files\WinGet\Links'),
            Path(r'C:\Program Files\restic'),
            Path(r'C:\ProgramData\chocolatey\bin'),
            Path(r'C:\restic'),
            Path.home() / 'scoop' / 'shims',
        ):
            if extra_dir.is_dir():
                for match in sorted(extra_dir.glob('restic*.exe'), reverse=True):
                    _add(match)

    return candidates


def find_restic_executable(configured_path: str = '') -> tuple[str | None, str, str]:
    """
    Locates and validates a working Restic executable.
    Returns `(absolute_path, version, error_reason)`.
    """
    candidates = _restic_candidate_paths(configured_path=configured_path)
    last_error = ''
    for candidate in candidates:
        ok, version, err = _validate_restic_executable(candidate)
        if ok:
            LOGGER.info('Detected working Restic executable: %s (version=%s)', candidate, version or 'unknown')
            return candidate, version, ''
        LOGGER.warning('Skipping non-working Restic candidate %s: %s', candidate, err)
        last_error = f'{err} ({candidate})'
    if not candidates:
        return None, '', ''
    return None, '', last_error


def inspect_backup_tools(restic_configured_path: str = '') -> dict[str, Any]:
    """Returns fresh, structured installation & version status for every backup executable."""
    os_info = detect_os_info()
    is_windows = os_info['system'] == 'Windows'
    pg_dirs = _windows_postgres_bin_candidates() if is_windows else []

    restic_path, restic_ver, restic_err = find_restic_executable(configured_path=restic_configured_path)
    pg_dump_path = find_executable('pg_dump', env_override='PEEKPAGE_PG_DUMP_PATH', extra_dirs=pg_dirs)
    pg_restore_path = find_executable('pg_restore', env_override='PEEKPAGE_PG_RESTORE_PATH', extra_dirs=pg_dirs)
    mongodump_path = find_executable('mongodump', env_override='PEEKPAGE_MONGODUMP_PATH')

    pg_dump_ver = _probe_version(pg_dump_path, '--version') if pg_dump_path else ''
    pg_restore_ver = _probe_version(pg_restore_path, '--version') if pg_restore_path else ''
    mongodump_ver = _probe_version(mongodump_path, '--version') if mongodump_path else ''

    # Major version compatibility check between pg_dump & pg_restore
    pg_compatible = True
    if pg_dump_ver and pg_restore_ver:
        pg_compatible = pg_dump_ver.split('.')[0] == pg_restore_ver.split('.')[0]

    restic_status = 'INSTALLED' if restic_path else ('BROKEN' if restic_err else 'MISSING')

    return {
        'os': os_info,
        'bash_required': not is_windows,
        'restic': {
            'installed': bool(restic_path),
            'status': restic_status,
            'version': restic_ver,
            'error': restic_err,
            'install_url': OFFICIAL_RESTIC_URL,
            'install_command': 'winget install --id restic.restic -e' if is_windows else 'sudo apt-get install -y restic',
        },
        'pg_dump': {
            'installed': bool(pg_dump_path),
            'version': pg_dump_ver,
            'install_url': OFFICIAL_POSTGRES_WINDOWS_URL,
            'install_command': 'winget install --id PostgreSQL.PostgreSQL.16 -e' if is_windows else 'sudo apt-get install -y postgresql-client',
        },
        'pg_restore': {
            'installed': bool(pg_restore_path),
            'version': pg_restore_ver,
            'compatible_with_pg_dump': pg_compatible,
            'install_url': OFFICIAL_POSTGRES_WINDOWS_URL,
            'install_command': 'winget install --id PostgreSQL.PostgreSQL.16 -e' if is_windows else 'sudo apt-get install -y postgresql-client',
        },
        'mongodump': {
            'installed': bool(mongodump_path),
            'version': mongodump_ver,
            'install_url': 'https://www.mongodb.com/try/download/database-tools',
        },
        # Internal resolved absolute paths (used by local Python runners & diagnostic logs)
        '_paths': {
            'restic': restic_path,
            'pg_dump': pg_dump_path,
            'pg_restore': pg_restore_path,
            'mongodump': mongodump_path,
        },
    }
