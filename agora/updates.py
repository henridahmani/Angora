"""Veille automatique : chercher les nouvelles IA open source.

Trois sources publiques, sans dépendance :
  - GitHub  : dépôts récents par thème (topic:llm, topic:text-to-image, ...)
  - GitHub  : dernières versions des projets suivis (Ollama, ComfyUI, ...)
  - Hugging Face : modèles qui montent (text-generation, text-to-image, ...)

Chaque découverte est dédoublonnée et transformée en notification.
"""

from __future__ import annotations

import os
import re
import time
from typing import Any

import httpx

from .store import Store

GITHUB_API = "https://api.github.com"
HF_API = "https://huggingface.co/api"

TOPICS: dict[str, str] = {
    "llm": "text",
    "text-to-image": "image",
    "text-to-video": "video",
    "text-to-speech": "audio",
    "local-llm": "text",
}

WATCHED_REPOS: list[tuple[str, str]] = [
    ("ollama/ollama", "text"),
    ("ggml-org/llama.cpp", "text"),
    ("vllm-project/vllm", "text"),
    ("huggingface/transformers", "text"),
    ("open-webui/open-webui", "text"),
    ("comfyanonymous/ComfyUI", "image"),
    ("AUTOMATIC1111/stable-diffusion-webui", "image"),
    ("Wan-Video/Wan2.1", "video"),
    ("openai/whisper", "audio"),
    ("hexgrad/kokoro", "audio"),
    ("All-Hands-AI/OpenHands", "code"),
    ("langgenius/dify", "code"),
]

HF_FILTERS: dict[str, str] = {
    "text-generation": "text",
    "text-to-image": "image",
    "text-to-video": "video",
    "automatic-speech-recognition": "audio",
}

TIMEOUT = httpx.Timeout(25.0, connect=8.0)


def _headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Agora-AI-Hub"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _error_text(label: str, exc: Exception) -> str:
    response = getattr(exc, "response", None)
    if response is not None:
        status = response.status_code
        if status in (403, 429):
            return f"{label} : limite de requêtes atteinte (ajoute GITHUB_TOKEN pour l'éviter)"
        if status >= 500:
            return f"{label} : service indisponible ({status})"
        return f"{label} : réponse {status}"
    if isinstance(exc, httpx.TimeoutException):
        return f"{label} : délai dépassé"
    if isinstance(exc, httpx.HTTPError):
        return f"{label} : problème réseau"
    return f"{label} : réponse illisible"


def _plain(text: str | None) -> str:
    """Débarrasse un corps Markdown des liens, titres et puces."""
    raw = text or ""
    raw = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", raw)
    raw = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = re.sub(r"(?m)^\s*[-*+]\s+", "• ", raw)
    raw = re.sub(r"[#`_>]", "", raw)
    return " ".join(raw.split())


def _short(text: str | None, limit: int = 220) -> str:
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else flat[:limit].rstrip() + "…"


async def _github_topic(http: httpx.AsyncClient, topic: str, category: str, errors: list[str]) -> list[dict[str, Any]]:
    params = {
        "q": f"topic:{topic} stars:>200",
        "sort": "updated",
        "order": "desc",
        "per_page": 8,
    }
    try:
        response = await http.get(f"{GITHUB_API}/search/repositories", params=params, headers=_headers())
        response.raise_for_status()
        items = response.json().get("items", [])
    except (httpx.HTTPError, ValueError) as exc:
        errors.append(_error_text(f"GitHub (thème {topic})", exc))
        return []
    found = []
    for repo in items:
        found.append(
            {
                "key": f"gh:{repo['full_name']}",
                "source": "GitHub",
                "category": category,
                "title": repo["full_name"],
                "url": repo["html_url"],
                "description": _short(repo.get("description")),
                "meta": f"⭐ {repo.get('stargazers_count', 0)} · mis à jour {str(repo.get('updated_at', ''))[:10]}",
            }
        )
    return found


async def _github_release(http: httpx.AsyncClient, repo: str, category: str, errors: list[str]) -> list[dict[str, Any]]:
    try:
        response = await http.get(f"{GITHUB_API}/repos/{repo}/releases/latest", headers=_headers())
        if response.status_code == 404:
            return []
        response.raise_for_status()
        release = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        errors.append(_error_text("GitHub (versions)", exc))
        return []
    tag = release.get("tag_name", "")
    return [
        {
            "key": f"release:{repo}:{tag}",
            "source": "GitHub",
            "category": category,
            "title": f"{repo} {tag}".strip(),
            "url": release.get("html_url", f"https://github.com/{repo}/releases"),
            "description": _short(_plain(release.get("body") or release.get("name")) or "Nouvelle version publiée."),
            "meta": f"publié le {str(release.get('published_at', ''))[:10]}",
        }
    ]


async def _huggingface(http: httpx.AsyncClient, pipeline: str, category: str, errors: list[str]) -> list[dict[str, Any]]:
    params = {
        "filter": pipeline,
        "sort": "trendingScore",
        "direction": -1,
        "limit": 6,
    }
    try:
        response = await http.get(f"{HF_API}/models", params=params)
        response.raise_for_status()
        models = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        errors.append(_error_text(f"Hugging Face ({pipeline})", exc))
        return []
    found = []
    for model in models if isinstance(models, list) else []:
        model_id = model.get("id", "")
        if not model_id:
            continue
        found.append(
            {
                "key": f"hf:{model_id}",
                "source": "Hugging Face",
                "category": category,
                "title": model_id,
                "url": f"https://huggingface.co/{model_id}",
                "description": _short(
                    ", ".join(model.get("tags", [])[:8]) or f"Pipeline {pipeline}"
                ),
                "meta": f"❤️ {model.get('likes', 0)} · ⬇️ {model.get('downloads', 0)}",
            }
        )
    return found


def _new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True)


async def scan(
    store: Store,
    *,
    client: httpx.AsyncClient | None = None,
    notify: bool = True,
) -> dict[str, Any]:
    """Cherche les nouveautés. `notify=False` pour un simple aperçu."""
    started_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    errors: list[str] = []

    async def collect(http: httpx.AsyncClient) -> list[dict[str, Any]]:
        import asyncio

        tasks = []
        for topic, category in TOPICS.items():
            tasks.append(_github_topic(http, topic, category, errors))
        for repo, category in WATCHED_REPOS:
            tasks.append(_github_release(http, repo, category, errors))
        for pipeline, category in HF_FILTERS.items():
            tasks.append(_huggingface(http, pipeline, category, errors))
        chunks = await asyncio.gather(*tasks)
        unique: dict[str, dict[str, Any]] = {}
        for chunk in chunks:
            for item in chunk:
                unique.setdefault(item["key"], item)
        return list(unique.values())

    if client is not None:
        items = await collect(client)
    else:
        async with _new_client() as http:
            items = await collect(http)

    new_items = [item for item in items if not store.seen_update(item["key"])]
    first_run = store.last_scan() is None
    store.mark_update_seen(item["key"] for item in items)

    if notify:
        if first_run and items:
            store.add_notification(
                kind="system",
                title="Veille installée",
                body=(
                    f"{len(items)} projets et modèles open source sont désormais suivis. "
                    "Agora te préviendra ici à chaque nouveauté."
                ),
                dedupe_key="scan:first-run",
            )
        else:
            for item in new_items:
                store.add_notification(
                    kind="update",
                    title=f"Nouvelle IA repérée : {item['title']}",
                    body=f"{item['description']}\n{item['meta']}",
                    url=item["url"],
                    dedupe_key=f"update:{item['key']}",
                )
            if new_items:
                store.add_notification(
                    kind="system",
                    title=f"Veille terminée : {len(new_items)} nouveauté(s)",
                    body="Ouvre l'onglet « Nouveautés » pour voir la liste et connecter une IA en un clic.",
                )
        if not items and errors:
            store.add_notification(
                kind="error",
                title="Veille impossible pour le moment",
                body="Aucune source n'a répondu. Vérifie ta connexion internet, puis relance le scan.",
                dedupe_key=f"scan_error:{time.strftime('%Y-%m-%d')}",
            )

    errors = list(dict.fromkeys(errors))
    summary = {
        "started_at": started_at,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "items": new_items,
        "found": len(items),
        "new_count": len(new_items),
        "errors": errors,
    }
    store.record_scan(summary)
    return summary
