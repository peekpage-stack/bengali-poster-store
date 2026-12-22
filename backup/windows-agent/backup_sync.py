"""
PeekPage Windows 11 Backup Agent — Resume-Safe Independent Sync Engine
----------------------------------------------------------------------
Synchronizes encrypted snapshots from either:
  1. Local source directory (`pull_source_dir`, useful for testing or pre-staged sync), OR
  2. Authenticated SSH pull from the Ubuntu VPS (`rsync` / `scp` with SSH key).

Copies atomically via `.peekpage_part` files, verifies SHA-256 checksums,
resumes interrupted transfers without overwriting valid existing backups,
and reports live measured bytes transferred back to the Django backend.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from integrity_check import sha256_file
from sync_logger import setup_agent_logger

LOGGER = setup_agent_logger('peekpage.windows_agent.sync')


def copy_file_resumable_verified(
    src: Path,
    dst: Path,
    *,
    verify_sha256: bool = True,
    on_bytes: Callable[[int], None] | None = None,
) -> tuple[bool, int]:
    """
    Skips unchanged files matching size (and SHA-256 when enabled).
    Writes into `.peekpage_part`, verifies checksum, and atomically replaces.
    """
    src_size = src.stat().st_size
    if dst.is_file() and dst.stat().st_size == src_size:
        if not verify_sha256 or sha256_file(src) == sha256_file(dst):
            return False, 0

    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(dst.name + '.peekpage_part')

    src_digest = hashlib.sha256()
    copied = 0
    with src.open('rb') as f_in, part.open('wb') as f_out:
        while True:
            chunk = f_in.read(1024 * 1024)
            if not chunk:
                break
            src_digest.update(chunk)
            f_out.write(chunk)
            copied += len(chunk)
            if on_bytes:
                on_bytes(len(chunk))
        f_out.flush()
        os.fsync(f_out.fileno())

    if verify_sha256:
        actual = sha256_file(part)
        if actual != src_digest.hexdigest():
            part.unlink(missing_ok=True)
            raise IOError(f'SHA-256 verification failed for {src.name}')

    os.replace(part, dst)
    return True, copied


def sync_directory_verified(
    src_dir: Path,
    dst_dir: Path,
    *,
    verify_sha256: bool = True,
    on_progress: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Synchronizes all files from `src_dir` to `dst_dir` with measured byte progress."""
    if not src_dir.is_dir():
        raise FileNotFoundError(f'Source directory not found: {src_dir}')

    all_files = [
        Path(root) / fname
        for root, _dirs, files in os.walk(src_dir)
        for fname in files
        if not fname.endswith('.peekpage_part')
    ]
    total_bytes = sum(f.stat().st_size for f in all_files)
    transferred = 0
    copied_files = 0
    skipped_files = 0

    def _tick(delta: int) -> None:
        nonlocal transferred
        transferred += delta
        if on_progress:
            on_progress(transferred, total_bytes, 'Transferring encrypted backup files...')

    for src in all_files:
        rel = src.relative_to(src_dir)
        dst = dst_dir / rel
        did_copy, _bytes = copy_file_resumable_verified(src, dst, verify_sha256=verify_sha256, on_bytes=_tick)
        if did_copy:
            copied_files += 1
        else:
            skipped_files += 1
            transferred += src.stat().st_size
            if on_progress:
                on_progress(transferred, total_bytes, 'Skipped unchanged verified file.')

    return {
        'total_bytes': total_bytes,
        'transferred_bytes': transferred,
        'copied_files': copied_files,
        'skipped_files': skipped_files,
    }


def pull_from_vps_ssh(vps_cfg: dict[str, Any], target_dir: Path) -> dict[str, Any]:
    """Pulls encrypted Restic repository from VPS over SSH key auth (no passwords)."""
    host = str(vps_cfg.get('ssh_host', '')).strip()
    user = str(vps_cfg.get('ssh_user', 'peekpage-sync')).strip()
    port = int(vps_cfg.get('ssh_port', 22))
    key_path = Path(os.path.expanduser(str(vps_cfg.get('ssh_key_path', '')))).resolve()
    remote_repo = str(vps_cfg.get('remote_repo_path', '')).rstrip('/') + '/'

    if not host or not key_path.is_file():
        raise RuntimeError('VPS SSH host or key file is not configured in agent_config.json.')

    target_dir.mkdir(parents=True, exist_ok=True)
    rsync_bin = shutil.which('rsync')
    if rsync_bin:
        ssh_cmd = f'ssh -i "{key_path}" -p {port} -o BatchMode=yes -o StrictHostKeyChecking=yes'
        cmd = [rsync_bin, '-az', '--partial', '--append-verify', '-e', ssh_cmd, f'{user}@{host}:{remote_repo}', str(target_dir) + os.sep]
    else:
        scp_bin = shutil.which('scp')
        if not scp_bin:
            raise RuntimeError('Neither rsync nor scp is available on Windows 11. Install OpenSSH Client or rsync.')
        cmd = [scp_bin, '-r', '-i', str(key_path), '-P', str(port), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', f'{user}@{host}:{remote_repo}.', str(target_dir)]

    res = subprocess.run(cmd, shell=False, capture_output=True, text=True, timeout=3600, check=False)
    if res.returncode != 0:
        raise RuntimeError(f'SSH sync transfer failed (exit {res.returncode}).')
    return {'status': 'completed', 'target_dir': str(target_dir)}
