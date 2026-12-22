"""
PeekPage Windows 11 Backup Agent — Removable USB Drive Detector
---------------------------------------------------------------
Uses `psutil` and Windows Win32 APIs (`ctypes.windll.kernel32`) to detect
connected USB pendrives with drive letter, volume label, unique volume serial,
and available storage. Never formats or deletes any USB files.
"""

from __future__ import annotations

import ctypes
import platform
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

try:
    import psutil
except ImportError:  # pragma: no cover
    psutil = None

DRIVE_REMOVABLE = 2


def _windows_drive_type(root: str) -> int:
    try:
        return int(ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)))
    except Exception:
        return 0


def _windows_volume_info(root: str) -> tuple[str, str]:
    """Returns (volume_label, serial_hex) on Windows via GetVolumeInformationW."""
    label_buf = ctypes.create_unicode_buffer(256)
    fs_buf = ctypes.create_unicode_buffer(256)
    serial = ctypes.c_uint32(0)
    max_comp = ctypes.c_uint32(0)
    flags = ctypes.c_uint32(0)
    try:
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(root),
            label_buf,
            len(label_buf),
            ctypes.byref(serial),
            ctypes.byref(max_comp),
            ctypes.byref(flags),
            fs_buf,
            len(fs_buf),
        )
        if ok:
            raw_hex = f'{serial.value:08X}'
            formatted = f'{raw_hex[:4]}-{raw_hex[4:]}'
            return label_buf.value or 'Removable Drive', formatted
    except Exception:
        pass
    return 'Removable Drive', ''


def _linux_mount_uuid(mount_path: str) -> str:
    try:
        res = subprocess.run(
            ['findmnt', '-n', '-o', 'UUID', '--target', mount_path],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def detect_removable_drives(marker_filename: str = '.peekpage_backup_drive_id') -> list[dict[str, Any]]:
    """Lists all currently connected removable USB drives with capacity and identity."""
    drives: list[dict[str, Any]] = []
    if psutil is None:
        return drives

    is_windows = platform.system() == 'Windows'
    for part in psutil.disk_partitions(all=False):
        mount = part.mountpoint
        if is_windows:
            if _windows_drive_type(mount) != DRIVE_REMOVABLE and 'removable' not in (part.opts or '').lower():
                continue
            label, serial = _windows_volume_info(mount)
        else:
            if not any(mount.startswith(prefix) for prefix in ('/media/', '/run/media/', '/mnt/')):
                continue
            label = Path(mount).name or 'Removable Drive'
            serial = _linux_mount_uuid(mount)

        try:
            usage = shutil.disk_usage(mount)
        except OSError:
            continue

        marker_path = Path(mount) / marker_filename
        has_marker = marker_path.is_file()
        marker_token = ''
        if has_marker:
            try:
                marker_token = marker_path.read_text(encoding='utf-8').strip()
            except OSError:
                marker_token = ''

        drives.append({
            'drive_letter': mount.rstrip('\\/') if is_windows else mount,
            'mount_path': mount,
            'label': label,
            'filesystem': part.fstype or 'unknown',
            'drive_id': serial,
            'total_bytes': usage.total,
            'free_bytes': usage.free,
            'used_bytes': usage.used,
            'free_gb': round(usage.free / (1024 ** 3), 2),
            'total_gb': round(usage.total / (1024 ** 3), 2),
            'has_peekpage_marker': has_marker,
            'marker_present': bool(marker_token),
        })
    return drives


def find_verified_usb(
    *,
    expected_drive_id: str = '',
    expected_marker_token: str = '',
    preferred_letter: str = '',
    marker_filename: str = '.peekpage_backup_drive_id',
) -> tuple[dict[str, Any] | None, str]:
    """
    Matches the configured USB drive safely even if Windows changes its drive letter.
    Verifies unique volume serial AND/OR marker token so another drive is never used accidentally.
    """
    drives = detect_removable_drives(marker_filename=marker_filename)
    if not drives:
        return None, 'No USB backup drive detected. Connect your pendrive and try again.'

    for d in drives:
        id_match = bool(expected_drive_id) and d['drive_id'].lower() == expected_drive_id.lower()
        marker_ok = True
        if expected_marker_token:
            marker_path = Path(d['mount_path']) / marker_filename
            if not marker_path.is_file():
                marker_ok = False
            else:
                try:
                    marker_ok = marker_path.read_text(encoding='utf-8').strip() == expected_marker_token.strip()
                except OSError:
                    marker_ok = False

        if expected_drive_id and expected_marker_token:
            if id_match and marker_ok:
                return d, 'connected'
        elif expected_drive_id and id_match:
            return d, 'connected'
        elif expected_marker_token and marker_ok:
            return d, 'connected'
        elif not expected_drive_id and not expected_marker_token and preferred_letter:
            if d['drive_letter'].lower() == preferred_letter.rstrip('\\/').lower():
                return d, 'connected'

    return None, 'Configured USB backup drive is not connected (drive identity mismatch or unplugged).'


def register_usb_marker(mount_path: str, marker_filename: str = '.peekpage_backup_drive_id') -> dict[str, str]:
    """Creates a unique marker file on the chosen USB drive without formatting or deleting anything."""
    token = str(uuid.uuid4())
    marker_path = Path(mount_path) / marker_filename
    marker_path.write_text(token + '\n', encoding='utf-8')
    return {'marker_file': str(marker_path), 'marker_token': token}
