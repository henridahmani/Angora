"""Persistance locale : réglages, fournisseurs, clés, projets, notifications.

Deux fichiers JSON dans le dossier de données de l'utilisateur :
  - state.json   : réglages, surcharges de fournisseurs, projets, notifications
  - secrets.json : clés API (mode 600, jamais renvoyées à l'interface)

Les clés peuvent aussi venir de variables d'environnement (OPENAI_API_KEY, ...).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterable

from . import config
from .catalog import CATALOG, CATALOG_BY_ID, CATEGORIES

DEFAULT_SETTINGS: dict[str, Any] = {
    "theme": "auto",
    "zoom": 1.0,
    "loupe": False,
    "scan_enabled": True,
    "scan_hours": 24,
    "language": "fr",
}

PROTOCOLS = {"openai", "anthropic", "gemini", "ollama", "openai_images", "a1111", "pollinations"}
CAPABILITIES = {"chat", "image", "link"}
CATEGORY_IDS = {c["id"] for c in CATEGORIES}
_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def default_state() -> dict[str, Any]:
    return {
        "version": 1,
        "settings": dict(DEFAULT_SETTINGS),
        "providers": {},
        "custom": [],
        "notifications": [],
        "projects": [],
        "seen_updates": {},
        "last_scan": None,
        "last_scan_summary": None,
    }


class Store:
    MAX_NOTIFICATIONS = 200
    MAX_PROJECTS = 100

    def __init__(self, directory: str | Path | None = None):
        self.directory = Path(directory or config.data_dir())
        self.directory.mkdir(parents=True, exist_ok=True)
        self.state_path = self.directory / "state.json"
        self.secrets_path = self.directory / "secrets.json"
        self._lock = threading.RLock()
        self._state = self._load(self.state_path, default_state)
        self._secrets = self._load(self.secrets_path, dict)

    # ----------------------------------------------------------- bas niveau
    @staticmethod
    def _load(path: Path, factory):
        if not path.exists():
            return factory()
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (json.JSONDecodeError, OSError):
            path.replace(path.with_suffix(path.suffix + ".broken"))
            return factory()
        if not isinstance(data, dict):
            return factory()
        return data

    def _write(self, path: Path, data: dict[str, Any]) -> None:
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(path)

    def _save(self) -> None:
        self._write(self.state_path, self._state)

    def _save_secrets(self) -> None:
        self._write(self.secrets_path, self._secrets)

    # ------------------------------------------------------------- réglages
    def settings(self) -> dict[str, Any]:
        with self._lock:
            merged = dict(DEFAULT_SETTINGS)
            merged.update(self._state.get("settings", {}))
            return merged

    def update_settings(self, patch: dict[str, Any]) -> dict[str, Any]:
        allowed = set(DEFAULT_SETTINGS)
        with self._lock:
            current = self.settings()
            for key, value in patch.items():
                if key not in allowed:
                    continue
                if key == "zoom":
                    value = max(0.8, min(2.0, float(value)))
                if key == "scan_hours":
                    value = max(1, min(168, int(value)))
                if key in {"loupe", "scan_enabled"}:
                    value = bool(value)
                if key == "theme" and value not in {"auto", "light", "dark"}:
                    continue
                current[key] = value
            self._state["settings"] = current
            self._save()
            return current

    # -------------------------------------------------------- fournisseurs
    def _custom_providers(self) -> list[dict[str, Any]]:
        return list(self._state.get("custom", []))

    def _overrides(self) -> dict[str, dict[str, Any]]:
        return dict(self._state.get("providers", {}))

    def provider(self, provider_id: str) -> dict[str, Any] | None:
        with self._lock:
            base = dict(CATALOG_BY_ID.get(provider_id, {}))
            for custom in self._custom_providers():
                if custom.get("id") == provider_id:
                    base = dict(custom)
                    break
            if not base:
                return None
            base.update(self._overrides().get(provider_id, {}))
            base["id"] = provider_id
            key, source = self.key_for(base)
            base["has_key"] = bool(key)
            base["key_source"] = source
            base["key_hint"] = f"…{key[-4:]}" if key and len(key) > 8 else ("enregistrée" if key else "")
            return base

    def providers(self) -> list[dict[str, Any]]:
        with self._lock:
            result: list[dict[str, Any]] = []
            for entry in CATALOG:
                resolved = self.provider(entry["id"])
                if resolved:
                    result.append(resolved)
            known = {entry["id"] for entry in CATALOG}
            for custom in self._custom_providers():
                if custom["id"] in known:
                    continue
                resolved = self.provider(custom["id"])
                if resolved:
                    result.append(resolved)
            return result

    def key_for(self, spec: dict[str, Any]) -> tuple[str, str]:
        """Retourne (clé, origine). L'env var est prioritaire mais la clé
        enregistrée dans l'application peut la compléter."""
        with self._lock:
            env_key = spec.get("env_key")
            if env_key:
                value = os.environ.get(env_key, "").strip()
                if value:
                    return value, "env"
            stored = self._secrets.get(spec.get("id", ""), "")
            if stored:
                return stored, "store"
            return "", ""

    def set_key(self, provider_id: str, api_key: str) -> None:
        spec = self.provider(provider_id)
        if spec is None:
            raise KeyError("fournisseur inconnu")
        with self._lock:
            key = api_key.strip()
            if key:
                self._secrets[provider_id] = key
            else:
                self._secrets.pop(provider_id, None)
            self._save_secrets()

    def clear_key(self, provider_id: str) -> None:
        with self._lock:
            self._secrets.pop(provider_id, None)
            self._save_secrets()

    def save_provider(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Crée (ou met à jour) un fournisseur. Les fournisseurs du catalogue
        ne peuvent être que personnalisés (modèle, URL, activation)."""
        provider_id = str(payload.get("id") or "").strip().lower()
        if not _SLUG.match(provider_id):
            raise ValueError("identifiant invalide (a-z, 0-9, -, _, 2 à 41 caractères)")
        with self._lock:
            existing = CATALOG_BY_ID.get(provider_id)
            if existing:
                overrides = self._overrides()
                patch = {}
                for field in ("model", "base_url", "enabled"):
                    if field in payload:
                        patch[field] = payload[field]
                if payload.get("name"):
                    patch["name"] = str(payload["name"]).strip()
                overrides[provider_id] = {**overrides.get(provider_id, {}), **patch}
                self._state["providers"] = overrides
                self._save()
                return self.provider(provider_id)  # type: ignore[return-value]

            category = payload.get("category", "text")
            if category not in CATEGORY_IDS:
                raise ValueError("catégorie inconnue")
            capability = payload.get("capability", "chat")
            if capability not in CAPABILITIES:
                raise ValueError("capacité inconnue")
            protocol = payload.get("protocol", "openai")
            if protocol not in PROTOCOLS:
                raise ValueError("protocole inconnu")
            base_url = str(payload.get("base_url") or "").strip().rstrip("/")
            if not base_url:
                raise ValueError("une URL est nécessaire")
            if not base_url.startswith(("http://", "https://")):
                raise ValueError("l'URL doit commencer par http:// ou https://")
            spec = {
                "id": provider_id,
                "name": str(payload.get("name") or provider_id).strip(),
                "category": category,
                "capability": capability,
                "protocol": protocol,
                "base_url": base_url,
                "model": str(payload.get("model") or "local-model").strip(),
                "auth": payload.get("auth", "optional"),
                "env_key": None,
                "signup_url": "",
                "website": base_url,
                "description": str(payload.get("description") or "Fournisseur ajouté à la main."),
                "offline": bool(payload.get("offline", False)),
                "needs_base_url": False,
                "custom": True,
                "enabled": True,
            }
            custom = [p for p in self._custom_providers() if p["id"] != provider_id]
            custom.append(spec)
            self._state["custom"] = custom
            self._save()
            return self.provider(provider_id)  # type: ignore[return-value]

    def delete_provider(self, provider_id: str) -> bool:
        with self._lock:
            if provider_id in CATALOG_BY_ID:
                raise ValueError("les fournisseurs du catalogue ne peuvent pas être supprimés")
            custom = [p for p in self._custom_providers() if p["id"] != provider_id]
            if len(custom) == len(self._custom_providers()):
                return False
            self._state["custom"] = custom
            self._secrets.pop(provider_id, None)
            self._save()
            self._save_secrets()
            return True

    # ------------------------------------------------------- notifications
    def add_notification(
        self,
        kind: str,
        title: str,
        body: str = "",
        url: str = "",
        dedupe_key: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock:
            items = self._state.setdefault("notifications", [])
            if dedupe_key and any(n.get("dedupe_key") == dedupe_key for n in items):
                return None
            notification = {
                "id": uuid.uuid4().hex[:12],
                "kind": kind,
                "title": title,
                "body": body,
                "url": url,
                "dedupe_key": dedupe_key,
                "created_at": _now_iso(),
                "read": False,
            }
            items.insert(0, notification)
            del items[self.MAX_NOTIFICATIONS :]
            self._save()
            return notification

    def notifications(self, limit: int = 50, unread_only: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._state.get("notifications", []))
            if unread_only:
                items = [n for n in items if not n.get("read")]
            return items[: max(1, limit)]

    def unread_count(self) -> int:
        with self._lock:
            return sum(1 for n in self._state.get("notifications", []) if not n.get("read"))

    def mark_notification(self, notification_id: str, read: bool = True) -> bool:
        with self._lock:
            for notification in self._state.get("notifications", []):
                if notification["id"] == notification_id:
                    notification["read"] = read
                    self._save()
                    return True
            return False

    def mark_all_read(self) -> int:
        with self._lock:
            count = 0
            for notification in self._state.get("notifications", []):
                if not notification.get("read"):
                    notification["read"] = True
                    count += 1
            self._save()
            return count

    def delete_notification(self, notification_id: str) -> bool:
        with self._lock:
            items = self._state.get("notifications", [])
            kept = [n for n in items if n["id"] != notification_id]
            if len(kept) == len(items):
                return False
            self._state["notifications"] = kept
            self._save()
            return True

    def clear_notifications(self) -> None:
        with self._lock:
            self._state["notifications"] = []
            self._save()

    # ------------------------------------------------------------- projets
    def add_project(self, project: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            project = {**project, "id": project.get("id") or uuid.uuid4().hex[:12], "created_at": _now_iso()}
            projects = self._state.setdefault("projects", [])
            projects.insert(0, project)
            del projects[self.MAX_PROJECTS :]
            self._save()
            return project

    def projects(self) -> list[dict[str, Any]]:
        with self._lock:
            result = []
            for project in self._state.get("projects", []):
                result.append(
                    {
                        "id": project["id"],
                        "title": project.get("title") or "Conseil sans titre",
                        "prompt": project.get("prompt", ""),
                        "created_at": project.get("created_at"),
                        "participants": [a.get("name") for a in project.get("answers", [])],
                        "answer_count": len(project.get("answers", [])),
                    }
                )
            return result

    def project(self, project_id: str) -> dict[str, Any] | None:
        with self._lock:
            for project in self._state.get("projects", []):
                if project["id"] == project_id:
                    return project
            return None

    def delete_project(self, project_id: str) -> bool:
        with self._lock:
            projects = self._state.get("projects", [])
            kept = [p for p in projects if p["id"] != project_id]
            if len(kept) == len(projects):
                return False
            self._state["projects"] = kept
            self._save()
            return True

    # ------------------------------------------------------------ veille IA
    def seen_update(self, key: str) -> bool:
        with self._lock:
            return key in self._state.get("seen_updates", {})

    def mark_update_seen(self, keys: Iterable[str]) -> None:
        with self._lock:
            seen = self._state.setdefault("seen_updates", {})
            stamp = _now_iso()
            for key in keys:
                seen[key] = stamp
            if len(seen) > 2000:
                recent = sorted(seen.items(), key=lambda item: item[1], reverse=True)[:1500]
                seen = dict(recent)
                self._state["seen_updates"] = seen
            self._save()

    def record_scan(self, summary: dict[str, Any]) -> None:
        with self._lock:
            self._state["last_scan"] = summary.get("finished_at") or _now_iso()
            self._state["last_scan_summary"] = summary
            self._save()

    def last_scan(self) -> dict[str, Any] | None:
        with self._lock:
            return self._state.get("last_scan_summary")

    # -------------------------------------------------------------- divers
    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "directory": str(self.directory),
                "providers": len(self._state.get("custom", [])) + len(CATALOG),
                "projects": len(self._state.get("projects", [])),
                "unread": self.unread_count(),
                "last_scan": self._state.get("last_scan"),
            }
