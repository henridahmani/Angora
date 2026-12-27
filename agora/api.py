"""API HTTP d'Agora et service des fichiers de l'interface."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
import os
import re
import secrets as pysecrets
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import config, connectors, council, updates
from .catalog import CATEGORIES
from .connectors import ConnectorError
from .store import Store

logger = logging.getLogger("agora")
_SIZE = re.compile(r"^\d{2,4}x\d{2,4}$")
_ROLES = {"system", "user", "assistant"}


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=40000)


class ChatRequest(BaseModel):
    provider_id: str
    messages: list[Message] = Field(min_length=1, max_length=60)
    temperature: float | None = Field(default=None, ge=0, le=2)


class ImageRequest(BaseModel):
    provider_id: str
    prompt: str = Field(min_length=1, max_length=4000)
    size: str = "1024x1024"

    @field_validator("size")
    @classmethod
    def _check_size(cls, value: str) -> str:
        if not _SIZE.match(value):
            raise ValueError("format de taille attendu : 1024x1024")
        return value


class CouncilRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=20000)
    provider_ids: list[str] = Field(min_length=1, max_length=8)
    synthesizer_id: str | None = None
    rounds: int = Field(default=1, ge=1, le=2)


class ProviderPayload(BaseModel):
    id: str
    name: str | None = None
    category: str | None = None
    capability: str | None = None
    protocol: str | None = None
    base_url: str | None = None
    model: str | None = None
    description: str | None = None
    offline: bool | None = None
    enabled: bool | None = None


class KeyPayload(BaseModel):
    api_key: str = Field(default="", max_length=500)


class SettingsPayload(BaseModel):
    theme: Literal["auto", "light", "dark"] | None = None
    zoom: float | None = None
    loupe: bool | None = None
    scan_enabled: bool | None = None
    scan_hours: int | None = None


def _require_provider(store: Store, provider_id: str) -> dict[str, Any]:
    spec = store.provider(provider_id)
    if spec is None:
        raise HTTPException(status_code=404, detail="Fournisseur inconnu.")
    return spec


def _entry(store: Store, provider_id: str) -> dict[str, Any]:
    spec = _require_provider(store, provider_id)
    key, _ = store.key_for(spec)
    return {"spec": spec, "key": key}


def _seconds_until_due(store: Store) -> float:
    settings = store.settings()
    last = store.last_scan() or {}
    finished = last.get("finished_at")
    interval = max(1, int(settings.get("scan_hours", 24))) * 3600
    if not finished:
        return 5.0
    try:
        moment = datetime.strptime(finished, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return 5.0
    elapsed = (datetime.now(timezone.utc) - moment).total_seconds()
    return max(60.0, interval - elapsed)


async def _scheduler(store: Store) -> None:
    """Veille périodique en tâche de fond. La durée d'attente est recalculée à
    chaque réveil pour prendre en compte les changements de réglages."""
    while True:
        try:
            settings = store.settings()
            wait = _seconds_until_due(store) if settings.get("scan_enabled") else 900.0
            await asyncio.sleep(min(wait, 3600.0))
            if not store.settings().get("scan_enabled"):
                continue
            if _seconds_until_due(store) > 60:
                continue
            logger.info("Veille automatique des IA open source")
            await updates.scan(store)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - la veille ne doit jamais tuer le serveur
            logger.exception("La veille automatique a échoué")


def create_app(store: Store | None = None, *, start_scheduler: bool = True) -> FastAPI:
    store = store or Store()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        task = None
        if start_scheduler:
            task = asyncio.create_task(_scheduler(store))
        yield
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="Agora", version=config.VERSION, lifespan=lifespan)
    app.state.store = store

    password = os.environ.get("AGORA_PASSWORD", "").strip()
    if password:

        @app.middleware("http")
        async def require_password(request: Request, call_next):
            header = request.headers.get("authorization", "")
            if header.startswith("Basic "):
                try:
                    decoded = base64.b64decode(header[6:]).decode("utf-8", "ignore")
                except ValueError:
                    decoded = ""
                _, _, given = decoded.partition(":")
                if pysecrets.compare_digest(given.encode("utf-8"), password.encode("utf-8")):
                    return await call_next(request)
            return Response(
                "Mot de passe requis pour accéder à Agora.",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="Agora", charset="UTF-8"'},
            )

    # ------------------------------------------------------------- divers
    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "version": config.VERSION, "name": config.APP_NAME}

    @app.get("/api/meta")
    async def meta() -> dict[str, Any]:
        return {
            "name": config.APP_NAME,
            "version": config.VERSION,
            "categories": CATEGORIES,
            "offline_mode": True,
            "data_dir": str(store.directory),
        }

    @app.get("/api/stats")
    async def stats() -> dict[str, Any]:
        return store.stats()

    # -------------------------------------------------------- fournisseurs
    @app.get("/api/providers")
    async def list_providers() -> dict[str, Any]:
        return {"providers": store.providers()}

    @app.post("/api/providers")
    async def save_provider(payload: ProviderPayload) -> dict[str, Any]:
        data = {key: value for key, value in payload.model_dump().items() if value is not None}
        try:
            return {"provider": store.save_provider(data)}
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/providers/{provider_id}")
    async def delete_provider(provider_id: str) -> dict[str, Any]:
        try:
            removed = store.delete_provider(provider_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not removed:
            raise HTTPException(status_code=404, detail="Fournisseur introuvable.")
        return {"deleted": provider_id}

    @app.put("/api/providers/{provider_id}/key")
    async def set_key(provider_id: str, payload: KeyPayload) -> dict[str, Any]:
        _require_provider(store, provider_id)
        store.set_key(provider_id, payload.api_key)
        spec = _require_provider(store, provider_id)
        return {"provider": spec}

    @app.delete("/api/providers/{provider_id}/key")
    async def delete_key(provider_id: str) -> dict[str, Any]:
        _require_provider(store, provider_id)
        store.clear_key(provider_id)
        return {"provider": _require_provider(store, provider_id)}

    @app.post("/api/providers/{provider_id}/test")
    async def test_provider(provider_id: str) -> dict[str, Any]:
        entry = _entry(store, provider_id)
        try:
            message = await connectors.probe(entry["spec"], entry["key"])
        except ConnectorError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - message clair pour l'utilisateur
            raise HTTPException(status_code=502, detail=f"Test impossible : {exc}") from exc
        return {"ok": True, "message": message}

    # ------------------------------------------------------------ chat / images
    @app.post("/api/chat")
    async def chat(payload: ChatRequest) -> dict[str, Any]:
        entry = _entry(store, payload.provider_id)
        if entry["spec"].get("capability") != "chat":
            raise HTTPException(status_code=400, detail="Cette IA ne propose pas de conversation texte.")
        messages = [message.model_dump() for message in payload.messages]
        try:
            text = await connectors.chat(
                entry["spec"], entry["key"], messages, temperature=payload.temperature
            )
        except ConnectorError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"provider_id": payload.provider_id, "name": entry["spec"]["name"], "text": text}

    @app.post("/api/images")
    async def images(payload: ImageRequest) -> dict[str, Any]:
        entry = _entry(store, payload.provider_id)
        if entry["spec"].get("capability") != "image":
            raise HTTPException(status_code=400, detail="Cette IA ne génère pas d'images.")
        try:
            results = await connectors.generate_image(
                entry["spec"], entry["key"], payload.prompt, size=payload.size
            )
        except ConnectorError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"provider_id": payload.provider_id, "images": results}

    # ------------------------------------------------------------- conseil
    @app.post("/api/council")
    async def run_council(payload: CouncilRequest) -> dict[str, Any]:
        ids = list(dict.fromkeys(payload.provider_ids))
        entries = [_entry(store, provider_id) for provider_id in ids]
        for entry in entries:
            if entry["spec"].get("capability") != "chat":
                raise HTTPException(
                    status_code=400, detail=f"{entry['spec']['name']} ne dialogue pas en texte."
                )
        synthesizer = _entry(store, payload.synthesizer_id) if payload.synthesizer_id else None
        try:
            result = await council.run_council(
                payload.prompt, entries, synthesizer=synthesizer, rounds=payload.rounds
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        project = store.add_project(
            {
                "title": payload.prompt.strip().splitlines()[0][:80],
                "prompt": payload.prompt,
                "rounds": result["rounds"],
                "answers": result["answers"],
                "synthesis": result["synthesis"],
                "synthesis_provider": result["synthesis_provider"],
                "synthesis_error": result["synthesis_error"],
                "duration": result["duration"],
            }
        )
        return {"project": project}

    # ------------------------------------------------------------ projets
    @app.get("/api/projects")
    async def list_projects() -> dict[str, Any]:
        return {"projects": store.projects()}

    @app.get("/api/projects/{project_id}")
    async def get_project(project_id: str) -> dict[str, Any]:
        project = store.project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Projet introuvable.")
        return {"project": project}

    @app.delete("/api/projects/{project_id}")
    async def delete_project(project_id: str) -> dict[str, Any]:
        if not store.delete_project(project_id):
            raise HTTPException(status_code=404, detail="Projet introuvable.")
        return {"deleted": project_id}

    @app.get("/api/projects/{project_id}/export", response_class=PlainTextResponse)
    async def export_project(project_id: str) -> PlainTextResponse:
        project = store.project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Projet introuvable.")
        lines = [
            f"# {project.get('title') or 'Conseil Agora'}",
            "",
            f"_{project.get('created_at', '')}_",
            "",
            "## Question",
            "",
            project.get("prompt", ""),
            "",
            "## Réponses des IA",
            "",
        ]
        for answer in project.get("answers", []):
            lines += [f"### {answer.get('name')}", ""]
            lines += [answer.get("text") or f"Erreur : {answer.get('error')}", ""]
        lines += [
            "## Synthèse",
            "",
            f"_{project.get('synthesis_provider') or 'Agora'}_",
            "",
            project.get("synthesis", ""),
            "",
        ]
        return PlainTextResponse(
            "\n".join(lines),
            headers={"Content-Disposition": f'attachment; filename="agora-{project_id}.md"'},
        )

    # ------------------------------------------------------- notifications
    @app.get("/api/notifications")
    async def list_notifications(limit: int = 50, unread_only: bool = False) -> dict[str, Any]:
        return {
            "notifications": store.notifications(limit=limit, unread_only=unread_only),
            "unread": store.unread_count(),
        }

    @app.post("/api/notifications/read-all")
    async def read_all() -> dict[str, Any]:
        return {"updated": store.mark_all_read()}

    @app.post("/api/notifications/{notification_id}/read")
    async def read_notification(notification_id: str) -> dict[str, Any]:
        if not store.mark_notification(notification_id):
            raise HTTPException(status_code=404, detail="Notification introuvable.")
        return {"ok": True, "unread": store.unread_count()}

    @app.delete("/api/notifications/{notification_id}")
    async def drop_notification(notification_id: str) -> dict[str, Any]:
        if not store.delete_notification(notification_id):
            raise HTTPException(status_code=404, detail="Notification introuvable.")
        return {"deleted": notification_id}

    @app.delete("/api/notifications")
    async def clear_notifications() -> dict[str, Any]:
        store.clear_notifications()
        return {"ok": True}

    # -------------------------------------------------------------- veille
    @app.get("/api/updates")
    async def updates_state() -> dict[str, Any]:
        return {
            "last_scan": store.last_scan(),
            "settings": store.settings(),
            "watched_repos": [repo for repo, _ in updates.WATCHED_REPOS],
            "topics": list(updates.TOPICS),
        }

    @app.post("/api/updates/scan")
    async def scan_updates() -> dict[str, Any]:
        try:
            summary = await updates.scan(store)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Scan manuel en échec")
            raise HTTPException(
                status_code=502, detail=f"La veille a échoué : {exc}. Réessaie plus tard."
            ) from exc
        return {"scan": summary}

    # ------------------------------------------------------------ réglages
    @app.get("/api/settings")
    async def get_settings() -> dict[str, Any]:
        return {"settings": store.settings()}

    @app.put("/api/settings")
    async def put_settings(payload: SettingsPayload) -> dict[str, Any]:
        patch = {key: value for key, value in payload.model_dump().items() if value is not None}
        return {"settings": store.update_settings(patch)}

    # ------------------------------------------------------------- statique
    web = config.web_dir()
    if web.exists():
        app.mount("/", StaticFiles(directory=str(web), html=True), name="web")

    return app


# Instance d'import : sans veille, pour les tests et les scripts.
app = create_app(start_scheduler=False)
