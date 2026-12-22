"""
PeekPage Windows 11 Backup Agent — Safe Folder Selector & Validator
-------------------------------------------------------------------
Provides native Windows folder picking (`tkinter.filedialog.askdirectory`),
path traversal protection, accessibility write/delete probe, and free space checks.
"""

from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path
from typing import Any


def validate_destination_path(raw_path: str) -> tuple[bool, str, Path | None]:
    """Blocks empty paths, null bytes, control chars, and path traversal segments."""
    value = str(raw_path or '').strip()
    if not value:
        return False, 'Folder path cannot be empty.', None
    if '\x00' in value or '\n' in value or '\r' in value:
        return False, 'Folder path contains invalid characters.', None
    if '..' in value.replace('\\', '/').split('/'):
        return False, 'Path traversal segments (..) are not allowed.', None
    try:
        resolved = Path(value).expanduser().resolve()
    except (OSError, ValueError) as exc:
        return False, f'Invalid folder path: {exc}', None
    return True, str(resolved), resolved


def test_folder_access(raw_path: str, *, min_free_gb: float = 1.0, create_if_missing: bool = False) -> dict[str, Any]:
    """Verifies existence, write/delete access via a temporary probe file, and disk space."""
    ok, msg_or_path, path = validate_destination_path(raw_path)
    if not ok or path is None:
        return {
            'accessible': False,
            'path': raw_path,
            'error_code': 'INVALID_PATH',
            'message': msg_or_path,
        }

    if not path.exists():
        if create_if_missing:
            try:
                path.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                return {
                    'accessible': False,
                    'path': str(path),
                    'error_code': 'CANNOT_CREATE_FOLDER',
                    'message': f'Could not create destination folder: {exc}',
                }
        else:
            return {
                'accessible': False,
                'path': str(path),
                'error_code': 'FOLDER_NOT_FOUND',
                'message': 'Selected folder does not exist yet.',
            }

    if not path.is_dir():
        return {
            'accessible': False,
            'path': str(path),
            'error_code': 'NOT_A_DIRECTORY',
            'message': 'Selected path is not a folder.',
        }

    probe = path / f'.peekpage_write_probe_{uuid.uuid4().hex}.tmp'
    try:
        probe.write_text('ok', encoding='utf-8')
        probe.unlink(missing_ok=True)
    except OSError as exc:
        return {
            'accessible': False,
            'path': str(path),
            'error_code': 'FOLDER_NOT_WRITABLE',
            'message': f'Folder is not writable: {exc}',
        }

    usage = shutil.disk_usage(path)
    free_gb = round(usage.free / (1024 ** 3), 2)
    if free_gb < min_free_gb:
        return {
            'accessible': False,
            'path': str(path),
            'free_bytes': usage.free,
            'total_bytes': usage.total,
            'free_gb': free_gb,
            'error_code': 'INSUFFICIENT_SPACE',
            'message': f'Only {free_gb} GB free (minimum required: {min_free_gb} GB).',
        }

    return {
        'accessible': True,
        'path': str(path),
        'free_bytes': usage.free,
        'total_bytes': usage.total,
        'used_bytes': usage.used,
        'free_gb': free_gb,
        'message': f'Folder is writable with {free_gb} GB available.',
    }


def open_native_folder_dialog(initial_dir: str = '') -> str | None:
    """
    Opens native Windows 11 folder chooser dialog.
    Tries tkinter first; if unavailable or called off the main GUI thread on
    Windows, falls back cleanly to Windows Forms FolderBrowserDialog via PowerShell
    (using no interpolated user input).
    """
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes('-topmost', True)
        except Exception:
            pass
        selected = filedialog.askdirectory(
            initialdir=initial_dir if initial_dir and os.path.isdir(initial_dir) else None,
            title='Select PeekPage Backup Folder',
            mustexist=False,
        )
        root.destroy()
        return selected or None
    except Exception:
        if os.name != 'nt':
            return None
        import subprocess
        ps_script = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$dlg = New-Object System.Windows.Forms.FolderBrowserDialog; "
            "$dlg.Description = 'Select PeekPage Backup Folder'; "
            "$dlg.ShowNewFolderButton = $true; "
            "if ($dlg.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { "
            "[Console]::Out.Write($dlg.SelectedPath) }"
        )
        completed = subprocess.run(
            ['powershell', '-NoProfile', '-STA', '-Command', ps_script],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        value = completed.stdout.strip()
        return value or None
