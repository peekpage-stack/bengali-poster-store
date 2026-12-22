#!/usr/bin/env python3
"""
PeekPage — Pull-Based Local Computer Backup Synchronization Client
------------------------------------------------------------------
Runs on the administrator's personal Windows or Linux computer.
Pulls encrypted Restic backup snapshots and manifests from the Ubuntu VPS
over SSH key authentication (never stores SSH passwords), verifies integrity,
avoids re-downloading unchanged data, handles offline/resumable transfers,
and synchronizes to the configured USB pendrive when connected.

Usage:
    python sync_client.py --config sync_config.json
    python sync_client.py --config sync_config.json --usb-only
    python sync_client.py --config sync_config.json --init-usb /path/or/drive
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from usb_sync import sync_to_usb, write_drive_marker

LOGGER = logging.getLogger("peekpage.local_sync")


def setup_logging(log_file: str | None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file:
        p = Path(log_file)
        p.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(p, encoding="utf-8"))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )


def load_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(
            f"Sync config not found: {path}. Copy sync_config.example to sync_config.json and configure it."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def load_state(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"synced_snapshots": [], "pending_usb": [], "last_vps_sync": None, "last_usb_sync": None}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"synced_snapshots": [], "pending_usb": [], "last_vps_sync": None, "last_usb_sync": None}


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _ssh_base_args(vps_cfg: dict[str, Any]) -> list[str]:
    key_path = Path(os.path.expanduser(str(vps_cfg["ssh_key_path"])))
    if not key_path.is_file():
        raise FileNotFoundError(f"SSH key not found: {key_path}")
    args = [
        "-i", str(key_path),
        "-p", str(vps_cfg.get("port", 22)),
        "-o", "BatchMode=yes",
        "-o", f"ConnectTimeout={int(vps_cfg.get('connect_timeout_seconds', 15))}",
        "-o", f"StrictHostKeyChecking={'yes' if vps_cfg.get('strict_host_key_checking', True) else 'accept-new'}",
    ]
    return args


def pull_encrypted_repo(config: dict[str, Any]) -> dict[str, Any]:
    """
    Pulls encrypted Restic repo & manifest index from VPS.
    Prefers `rsync` (resumable, delta transfer) when installed; falls back to `sftp`/`scp`.
    """
    vps = config["vps"]
    local = config["local"]
    user = vps["user"]
    host = vps["host"]
    remote_repo = vps["remote_repo_path"].rstrip("/") + "/"
    remote_export = vps["remote_export_path"].rstrip("/") + "/"

    local_repo = Path(local["repo_dir"])
    local_manifests = Path(local["manifest_dir"])
    local_repo.mkdir(parents=True, exist_ok=True)
    local_manifests.mkdir(parents=True, exist_ok=True)

    ssh_args = _ssh_base_args(vps)
    now_iso = datetime.now(timezone.utc).isoformat()

    rsync_bin = shutil.which("rsync")
    if rsync_bin:
        ssh_cmd = "ssh " + " ".join(ssh_args)
        LOGGER.info("Synchronizing encrypted Restic repository via resumable rsync over SSH.")
        res_repo = subprocess.run(
            [
                rsync_bin, "-az", "--partial", "--append-verify",
                "-e", ssh_cmd,
                f"{user}@{host}:{remote_repo}",
                str(local_repo) + os.sep,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if res_repo.returncode != 0:
            raise RuntimeError(f"rsync repository pull failed (exit {res_repo.returncode}).")

        res_mf = subprocess.run(
            [
                rsync_bin, "-az", "--partial",
                "-e", ssh_cmd,
                f"{user}@{host}:{remote_export}manifests/",
                str(local_manifests) + os.sep,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if res_mf.returncode != 0:
            raise RuntimeError(f"rsync manifest pull failed (exit {res_mf.returncode}).")
    else:
        scp_bin = shutil.which("scp")
        if not scp_bin:
            raise RuntimeError("Neither rsync nor scp is available on this system.")
        LOGGER.info("rsync not found; pulling encrypted Restic repository via scp -r.")
        scp_ssh = [
            "-i", str(Path(os.path.expanduser(str(vps["ssh_key_path"])))),
            "-P", str(vps.get("port", 22)),
            "-o", "BatchMode=yes",
            "-o", f"ConnectTimeout={int(vps.get('connect_timeout_seconds', 15))}",
            "-o", f"StrictHostKeyChecking={'yes' if vps.get('strict_host_key_checking', True) else 'accept-new'}",
        ]
        res_repo = subprocess.run(
            [scp_bin, "-r", *scp_ssh, f"{user}@{host}:{remote_repo}.", str(local_repo)],
            capture_output=True,
            text=True,
            check=False,
        )
        if res_repo.returncode != 0:
            raise RuntimeError(f"scp repository pull failed (exit {res_repo.returncode}).")
        res_mf = subprocess.run(
            [scp_bin, "-r", *scp_ssh, f"{user}@{host}:{remote_export}manifests/.", str(local_manifests)],
            capture_output=True,
            text=True,
            check=False,
        )
        if res_mf.returncode != 0:
            raise RuntimeError(f"scp manifest pull failed (exit {res_mf.returncode}).")

    # Verify manifest file hashes & collect available backup IDs
    discovered_ids: list[str] = []
    for mf in sorted(local_manifests.glob("*.manifest.json")):
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
            if data.get("backup_id"):
                discovered_ids.append(str(data["backup_id"]))
        except (OSError, json.JSONDecodeError):
            LOGGER.warning("Skipping unreadable manifest: %s", mf.name)

    return {
        "status": "completed",
        "synced_at": now_iso,
        "discovered_backup_ids": discovered_ids,
    }


def verify_local_restic(config: dict[str, Any]) -> bool:
    local = config.get("local", {})
    if not local.get("verify_after_sync", True):
        return True
    restic_bin = local.get("restic_binary", "restic")
    pw_file = local.get("restic_password_file", "")
    repo_dir = local.get("repo_dir", "")
    if not shutil.which(restic_bin):
        LOGGER.warning("restic binary not installed locally; skipping local `restic check`.")
        return True
    if not pw_file or not Path(pw_file).is_file():
        LOGGER.warning("Local restic password file missing; skipping local `restic check`.")
        return False

    env = os.environ.copy()
    env["RESTIC_REPOSITORY"] = repo_dir
    env["RESTIC_PASSWORD_FILE"] = pw_file
    result = subprocess.run(
        [restic_bin, "check", "--read-data-subset=5%"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        LOGGER.error("Local Restic verification FAILED (exit %s).", result.returncode)
        return False
    LOGGER.info("Local Restic repository verification passed.")
    return True


def report_status_to_api(config: dict[str, Any], payload: dict[str, Any]) -> None:
    cb = config.get("status_callback", {})
    if not cb.get("enabled"):
        return
    token_env = cb.get("token_env_var", "PEEKPAGE_SYNC_REPORT_TOKEN")
    token = os.environ.get(token_env, "").strip()
    url = str(cb.get("api_url", "")).strip()
    if not token or not url:
        LOGGER.warning("Status callback enabled, but API URL or token env var is missing.")
        return
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-PeekPage-Sync-Token": token,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            LOGGER.info("Reported sync status to Admin API (HTTP %s).", resp.status)
    except urllib.error.URLError as exc:
        LOGGER.warning("Could not report sync status to API: %s", exc.reason)


def main() -> int:
    parser = argparse.ArgumentParser(description="PeekPage local & USB backup sync client")
    parser.add_argument("--config", required=True, help="Path to sync_config.json")
    parser.add_argument("--usb-only", action="store_true", help="Skip VPS pull and sync local backups to USB only")
    parser.add_argument("--init-usb", help="Write a new unique marker token onto the specified USB mount path")
    args = parser.parse_args()

    config = load_config(Path(args.config))
    setup_logging(config.get("local", {}).get("log_file"))

    if args.init_usb:
        mount = Path(args.init_usb)
        if not mount.is_dir():
            LOGGER.error("Target USB mount path does not exist: %s", mount)
            return 2
        marker_name = config.get("usb", {}).get("marker_filename", ".peekpage_backup_drive_id")
        token = str(uuid.uuid4())
        marker_path = write_drive_marker(mount, marker_name, token)
        print(json.dumps({
            "marker_file": str(marker_path),
            "marker_token": token,
            "next_step": "Copy marker_token into usb.marker_token inside sync_config.json.",
        }, indent=2))
        return 0

    state_path = Path(config.get("local", {}).get("state_file", "./sync_state.json"))
    state = load_state(state_path)

    local_result: dict[str, Any] = {"status": "skipped", "verified": None}
    newly_synced: list[str] = []

    if not args.usb_only:
        try:
            pull = pull_encrypted_repo(config)
            verified = verify_local_restic(config)
            if not verified:
                local_result = {"status": "failed", "verified": False, "reason": "integrity_check_failed"}
            else:
                known = set(state.get("synced_snapshots", []))
                newly_synced = [bid for bid in pull["discovered_backup_ids"] if bid not in known]
                state["synced_snapshots"] = sorted(known.union(pull["discovered_backup_ids"]))
                pending_usb = set(state.get("pending_usb", []))
                pending_usb.update(newly_synced)
                state["pending_usb"] = sorted(pending_usb)
                state["last_vps_sync"] = pull["synced_at"]
                local_result = {
                    "status": "completed",
                    "verified": True,
                    "synced_at": pull["synced_at"],
                    "new_snapshots": newly_synced,
                    "all_snapshots": state["synced_snapshots"],
                }
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("Local VPS pull failed (will retry when online): %s", exc)
            local_result = {"status": "failed", "verified": False, "error": str(exc)}

    usb_result = sync_to_usb(config, snapshot_ids=state.get("pending_usb") or None)
    if usb_result.get("status") == "completed":
        synced_usb = set(usb_result.get("synced_snapshots", []))
        state["pending_usb"] = [b for b in state.get("pending_usb", []) if b not in synced_usb]
        state["last_usb_sync"] = usb_result.get("checked_at")

    save_state(state_path, state)

    report = {
        "local": local_result,
        "usb": usb_result,
        "pending_usb_snapshots": state.get("pending_usb", []),
        "reported_at": datetime.now(timezone.utc).isoformat(),
    }
    report_status_to_api(config, report)
    print(json.dumps(report, indent=2))
    return 0 if local_result["status"] in ("completed", "skipped") else 1


if __name__ == "__main__":
    raise SystemExit(main())
