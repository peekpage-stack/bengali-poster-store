#!/usr/bin/env python3
"""
PeekPage — Verified USB Pendrive Synchronization Module
-------------------------------------------------------
Safely copies encrypted Restic repository data and manifests from the local
computer to a pre-registered, uniquely identified USB backup drive.

Security & safety guarantees:
- Never formats or deletes files on the USB drive.
- Never assumes any random connected USB drive is the backup target.
- Verifies drive identity using marker file token AND optional OS volume serial / UUID.
- Copies via temp file + SHA-256 verification + atomic rename (resume-safe).
- Tracks pending snapshots cleanly when the USB drive is disconnected.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger("peekpage.usb_sync")


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _get_windows_volume_serial(drive_root: Path) -> str | None:
    """Returns volume serial number on Windows via `vol` without elevated rights."""
    drive_letter = str(drive_root).rstrip("\\/")
    if not drive_letter.endswith(":"):
        return None
    try:
        completed = subprocess.run(
            ["cmd", "/c", f"vol {drive_letter}"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        for line in completed.stdout.splitlines():
            if "Serial Number is" in line:
                return line.split("Serial Number is", 1)[1].strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def _get_linux_mount_uuid(mount_path: Path) -> str | None:
    """Returns filesystem UUID on Linux via `findmnt` if available."""
    try:
        completed = subprocess.run(
            ["findmnt", "-n", "-o", "UUID", "--target", str(mount_path)],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        value = completed.stdout.strip()
        return value or None
    except (OSError, subprocess.SubprocessError):
        return None


def _candidate_roots(usb_cfg: dict[str, Any]) -> list[Path]:
    candidates: list[Path] = []
    if platform.system() == "Windows":
        for raw in usb_cfg.get("mount_candidates_windows", []):
            p = Path(raw)
            if p.exists():
                candidates.append(p)
    else:
        for base in usb_cfg.get("mount_candidates_linux", ["/media", "/mnt", "/run/media"]):
            base_path = Path(base)
            if not base_path.exists():
                continue
            candidates.append(base_path)
            for child in base_path.iterdir():
                if child.is_dir():
                    candidates.append(child)
                    for nested in child.iterdir():
                        if nested.is_dir():
                            candidates.append(nested)
    return candidates


def detect_verified_usb_drive(usb_cfg: dict[str, Any]) -> tuple[Path | None, str]:
    """
    Finds and cryptographically/uniquely verifies the configured USB drive.
    Returns (mount_root, reason).
    """
    if not usb_cfg.get("enabled", True):
        return None, "usb_disabled"

    marker_name = usb_cfg.get("marker_filename", ".peekpage_backup_drive_id")
    expected_token = str(usb_cfg.get("marker_token", "")).strip()
    expected_drive_id = str(usb_cfg.get("expected_drive_id", "")).strip()

    if not expected_token or expected_token.startswith("REPLACE_WITH_"):
        return None, "usb_marker_token_unconfigured"

    for root in _candidate_roots(usb_cfg):
        marker_path = root / marker_name
        if not marker_path.is_file():
            continue
        try:
            content = marker_path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if content != expected_token:
            LOGGER.warning("Found marker at %s, but token mismatch; ignoring drive.", root)
            continue

        if expected_drive_id and not expected_drive_id.startswith("REPLACE_WITH_"):
            actual_id = (
                _get_windows_volume_serial(root)
                if platform.system() == "Windows"
                else _get_linux_mount_uuid(root)
            )
            if actual_id and actual_id.lower() != expected_drive_id.lower():
                LOGGER.warning("Drive ID mismatch at %s (expected configured ID).", root)
                continue

        return root, "connected"

    return None, "disconnected"


def copy_file_verified(
    src: Path,
    dst: Path,
    *,
    verify_sha256: bool = True,
) -> tuple[bool, str]:
    """
    Resume-safe atomic copy:
    - Skips copying if destination exists with matching size (and hash if enabled).
    - Writes to `.part` file first, verifies SHA-256, then atomically replaces.
    - Never overwrites a valid existing file with a corrupted copy.
    """
    if dst.exists() and dst.stat().st_size == src.stat().st_size:
        if not verify_sha256:
            return False, "skipped"
        if sha256_file(src) == sha256_file(dst):
            return False, "skipped"

    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".peekpage_tmp")

    src_hash = hashlib.sha256()
    with src.open("rb") as f_in, tmp.open("wb") as f_out:
        while True:
            chunk = f_in.read(1024 * 1024)
            if not chunk:
                break
            src_hash.update(chunk)
            f_out.write(chunk)
        f_out.flush()
        os.fsync(f_out.fileno())

    if verify_sha256:
        tmp_hash = sha256_file(tmp)
        if tmp_hash != src_hash.hexdigest():
            tmp.unlink(missing_ok=True)
            raise IOError(f"Checksum mismatch while copying {src.name} to USB.")

    os.replace(tmp, dst)
    return True, "copied"


def sync_to_usb(
    config: dict[str, Any],
    snapshot_ids: list[str] | None = None,
) -> dict[str, Any]:
    """
    Synchronizes local encrypted repository + manifests to the verified USB drive.
    Returns structured status dict safe for logging and reporting.
    """
    usb_cfg = config.get("usb", {})
    local_cfg = config.get("local", {})
    now_iso = datetime.now(timezone.utc).isoformat()

    mount_root, reason = detect_verified_usb_drive(usb_cfg)
    if mount_root is None:
        return {
            "usb_connected": False,
            "status": "pending" if reason == "disconnected" else "disconnected",
            "reason": reason,
            "checked_at": now_iso,
            "copied_files": 0,
            "skipped_files": 0,
            "bytes_copied": 0,
            "synced_snapshots": [],
        }

    # Check USB free space
    min_free_bytes = int(usb_cfg.get("min_free_gb", 2)) * 1024 * 1024 * 1024
    usage = shutil.disk_usage(mount_root)
    if usage.free < min_free_bytes:
        return {
            "usb_connected": True,
            "status": "failed",
            "reason": "insufficient_usb_space",
            "free_bytes": usage.free,
            "checked_at": now_iso,
            "copied_files": 0,
            "skipped_files": 0,
            "bytes_copied": 0,
            "synced_snapshots": [],
        }

    local_repo = Path(local_cfg.get("repo_dir", ""))
    local_manifests = Path(local_cfg.get("manifest_dir", ""))
    subdir = usb_cfg.get("backup_subdir", "PeekPageBackups")
    target_base = mount_root / subdir
    target_repo = target_base / "restic-repo"
    target_manifests = target_base / "manifests"
    verify_sha = bool(usb_cfg.get("verify_sha256_after_copy", True))

    copied_files = 0
    skipped_files = 0
    bytes_copied = 0
    synced_snapshots: list[str] = []

    try:
        if local_repo.is_dir():
            for root_str, _dirs, files in os.walk(local_repo):
                rel = Path(root_str).relative_to(local_repo)
                for filename in files:
                    if filename.endswith(".peekpage_tmp"):
                        continue
                    src = Path(root_str) / filename
                    dst = target_repo / rel / filename
                    did_copy, _action = copy_file_verified(src, dst, verify_sha256=verify_sha)
                    if did_copy:
                        copied_files += 1
                        bytes_copied += src.stat().st_size
                    else:
                        skipped_files += 1

        if local_manifests.is_dir():
            for mf in sorted(local_manifests.glob("*.manifest.json")):
                dst = target_manifests / mf.name
                did_copy, _action = copy_file_verified(mf, dst, verify_sha256=verify_sha)
                if did_copy:
                    copied_files += 1
                    bytes_copied += mf.stat().st_size
                else:
                    skipped_files += 1
                try:
                    data = json.loads(mf.read_text(encoding="utf-8"))
                    bid = data.get("backup_id")
                    if bid and (not snapshot_ids or bid in snapshot_ids):
                        synced_snapshots.append(bid)
                except (OSError, json.JSONDecodeError):
                    pass

        return {
            "usb_connected": True,
            "status": "completed",
            "reason": "synced",
            "checked_at": now_iso,
            "copied_files": copied_files,
            "skipped_files": skipped_files,
            "bytes_copied": bytes_copied,
            "synced_snapshots": synced_snapshots,
        }
    except (OSError, IOError) as exc:
        LOGGER.error("USB synchronization failed: %s", exc)
        return {
            "usb_connected": True,
            "status": "failed",
            "reason": type(exc).__name__,
            "error": "USB transfer interrupted or verification failed; existing valid copies preserved.",
            "checked_at": now_iso,
            "copied_files": copied_files,
            "skipped_files": skipped_files,
            "bytes_copied": bytes_copied,
            "synced_snapshots": synced_snapshots,
        }


def write_drive_marker(mount_path: Path, marker_filename: str, marker_token: str) -> Path:
    """Helper used during one-time USB registration (never called automatically)."""
    marker = mount_path / marker_filename
    marker.write_text(marker_token.strip() + "\n", encoding="utf-8")
    return marker
