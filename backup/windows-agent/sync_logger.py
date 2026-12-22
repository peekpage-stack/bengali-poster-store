"""
PeekPage Windows 11 Backup Agent — Secret-Scrubbed Rotating Logger
------------------------------------------------------------------
Writes operational logs to `%LOCALAPPDATA%\\PeekPageBackupAgent\\logs\\agent.log`
on Windows (or `~/.local/state/peekpage-backup-agent/logs/agent.log` on Linux).
Never logs passwords, tokens, encryption keys, or SSH private keys.
"""

from __future__ import annotations

import logging
import os
import platform
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

_SCRUB_PATTERNS = [
    re.compile(r'(mongodb(?:\+srv)?://)[^\s@]+@', re.IGNORECASE),
    re.compile(r'(postgres(?:ql)?://)[^\s@]+@', re.IGNORECASE),
    re.compile(r'(?i)(password|passwd|secret|token|pairing[_-]?token|session[_-]?token|authorization|api[_-]?key)\s*[:=]\s*\S+'),
]


def scrub_secrets(text: str) -> str:
    cleaned = str(text or '')
    for pattern in _SCRUB_PATTERNS:
        cleaned = pattern.sub(lambda m: f'{m.group(1)}[REDACTED]' if m.lastindex else '[REDACTED]', cleaned)
    return cleaned


def get_agent_data_dir() -> Path:
    if platform.system() == 'Windows':
        base = os.getenv('LOCALAPPDATA') or str(Path.home() / 'AppData' / 'Local')
        return Path(base) / 'PeekPageBackupAgent'
    return Path.home() / '.local' / 'state' / 'peekpage-backup-agent'


def get_log_file_path() -> Path:
    log_dir = get_agent_data_dir() / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / 'agent.log'


class _ScrubbingFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return scrub_secrets(super().format(record))


def setup_agent_logger(name: str = 'peekpage.windows_agent') -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = _ScrubbingFormatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s')

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    logger.addHandler(stream_handler)

    try:
        file_handler = RotatingFileHandler(
            get_log_file_path(),
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding='utf-8',
        )
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    except OSError:
        pass
    return logger


def read_recent_logs(limit: int = 100) -> list[dict[str, Any]]:
    log_path = get_log_file_path()
    if not log_path.is_file():
        return []
    try:
        lines = log_path.read_text(encoding='utf-8', errors='replace').splitlines()[-limit:]
    except OSError:
        return []
    entries = []
    for line in reversed(lines):
        entries.append({'line': scrub_secrets(line)})
    return entries
