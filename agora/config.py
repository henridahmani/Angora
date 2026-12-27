"""Chemins, version et petits utilitaires de configuration."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Agora"
APP_SLUG = "agora"
VERSION = "1.0.0"


def data_dir() -> Path:
    """Dossier de données de l'utilisateur (state.json, secrets.json)."""
    override = os.environ.get("AGORA_HOME")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "Agora"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Agora"
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "agora"


def bundled_dir() -> Path:
    """Racine des ressources (PyInstaller extrait tout dans sys._MEIPASS)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def web_dir() -> Path:
    return bundled_dir() / "web"


def is_loopback(host: str) -> bool:
    return host in {"127.0.0.1", "localhost", "::1"}
