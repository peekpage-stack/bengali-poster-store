"""
PeekPage Windows 11 Backup Agent — Prerequisite Tool Health Reporter
--------------------------------------------------------------------
Reuses `backup/common/platform_detect.py` to report native Windows tool status
(Restic, pg_dump, pg_restore, mongodump) without requiring Bash or WSL.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

_BACKUP_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKUP_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKUP_ROOT))

from common.platform_detect import inspect_backup_tools  # noqa: E402

LOGGER = logging.getLogger('peekpage.windows_agent')


def _read_configured_restic_binary() -> str:
    cfg_path = Path(__file__).resolve().parent / 'agent_config.json'
    if not cfg_path.is_file():
        return ''
    try:
        data = json.loads(cfg_path.read_text(encoding='utf-8'))
        return str(data.get('encryption', {}).get('restic_binary', '') or '').strip()
    except (OSError, json.JSONDecodeError):
        return ''


def get_windows_tool_health() -> dict[str, Any]:
    raw = inspect_backup_tools(restic_configured_path=_read_configured_restic_binary())
    restic_ok = bool(raw['restic']['installed'])
    pg_dump_ok = bool(raw['pg_dump']['installed'])
    pg_restore_ok = bool(raw['pg_restore']['installed'])
    pg_compat = bool(raw['pg_restore']['compatible_with_pg_dump'])
    verification_ready = restic_ok and pg_dump_ok and pg_restore_ok and pg_compat

    if raw['_paths']['restic']:
        LOGGER.info('Restic detected at: %s (v%s)', raw['_paths']['restic'], raw['restic']['version'])

    return {
        'os': raw['os'],
        'bash_required': False,
        'restic': raw['restic'],
        'pg_dump': raw['pg_dump'],
        'pg_restore': raw['pg_restore'],
        'mongodump': raw['mongodump'],
        'windows_verification_ready': verification_ready,
    }


def print_tool_readiness_report() -> dict[str, Any]:
    raw = inspect_backup_tools(restic_configured_path=_read_configured_restic_binary())
    info = get_windows_tool_health()
    print('')
    print('PEEKPAGE BACKUP ENGINE HEALTH')
    print(f"Operating System:      {info['os']['display_name']}")
    print('Linux Bash Required:   NO (native Windows mode)')
    if info['restic']['installed']:
        print(f"Restic:                INSTALLED ({info['restic']['version']})")
        print(f"  -> Path:             {raw['_paths']['restic']}")
    elif info['restic'].get('status') == 'BROKEN':
        print(f"Restic:                BROKEN ({info['restic']['error']})")
    else:
        print('Restic:                MISSING')
    print(f"PostgreSQL pg_dump:    {'INSTALLED (' + info['pg_dump']['version'] + ')' if info['pg_dump']['installed'] else 'MISSING'}")
    print(f"PostgreSQL pg_restore: {'INSTALLED (' + info['pg_restore']['version'] + ')' if info['pg_restore']['installed'] else 'MISSING'}")
    if info['pg_dump']['installed'] and info['pg_restore']['installed'] and not info['pg_restore']['compatible_with_pg_dump']:
        print('WARNING: pg_dump and pg_restore major versions do not match!')
    print(f"Windows Verification:  {'READY' if info['windows_verification_ready'] else 'PREREQUISITES MISSING'}")
    if not info['restic']['installed']:
        print(f"  -> Install Restic:      {info['restic']['install_command']}  ({info['restic']['install_url']})")
    if not info['pg_dump']['installed'] or not info['pg_restore']['installed']:
        print(f"  -> Install PG tools:    {info['pg_dump']['install_command']}  ({info['pg_dump']['install_url']})")
    print('')
    return info
