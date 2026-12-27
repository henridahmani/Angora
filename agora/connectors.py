"""Connexions réseau : parler aux IA, en ligne comme en local.

Chaque fournisseur du catalogue utilise un « protocole » :
  - openai      : /chat/completions (OpenAI, Groq, Mistral, Perplexity, LM Studio...)
  - anthropic   : /v1/messages
  - gemini      : generativelanguage.googleapis.com
  - ollama      : /api/chat (moteur local)
  - openai_images, a1111, pollinations : génération d'images

Le client HTTP peut être injecté (`client=`) pour les tests.
"""

from __future__ import annotations

import base64
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator
from urllib.parse import quote

import httpx

DEFAULT_TIMEOUT = httpx.Timeout(120.0, connect=10.0)


class ConnectorError(RuntimeError):
    """Erreur lisible destinée à l'interface."""


@asynccontextmanager
async def _client(client: httpx.AsyncClient | None = None) -> AsyncIterator[httpx.AsyncClient]:
    if client is not None:
        yield client
        return
    async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as created:
        yield created


def _clean_base(spec: dict[str, Any]) -> str:
    base = str(spec.get("base_url") or "").strip().rstrip("/")
    if not base:
        raise ConnectorError(
            f"{spec.get('name', 'Ce fournisseur')} n'a pas d'URL d'API. Ajoute-la dans les réglages."
        )
    return base


def _auth_headers(spec: dict[str, Any], key: str) -> dict[str, str]:
    if spec.get("auth") == "none":
        return {}
    if not key:
        if spec.get("auth") == "optional":
            return {}
        raise ConnectorError(
            f"Il manque la clé API de {spec.get('name', 'ce fournisseur')}. "
            "Clique sur « Connecter » et colle ta clé."
        )
    return {"Authorization": f"Bearer {key}"}


def _error_message(response: httpx.Response, spec: dict[str, Any]) -> str:
    name = spec.get("name", "Le fournisseur")
    detail = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                detail = str(error.get("message") or "")
            elif isinstance(error, str):
                detail = error
            detail = detail or str(payload.get("message") or payload.get("detail") or "")
    except ValueError:
        detail = response.text[:300]
    hints = {
        401: "clé invalide ou expirée",
        403: "accès refusé (clé sans droits ou modèle interdit)",
        404: "URL ou modèle introuvable",
        429: "trop de requêtes / quota atteint",
    }
    hint = hints.get(response.status_code, "réponse inattendue")
    base = f"{name} a refusé la requête ({response.status_code} : {hint})"
    return f"{base}. {detail}".strip()


def _check(response: httpx.Response, spec: dict[str, Any]) -> dict[str, Any]:
    if response.status_code >= 400:
        raise ConnectorError(_error_message(response, spec))
    try:
        data = response.json()
    except ValueError as exc:
        raise ConnectorError(f"{spec.get('name', 'Le fournisseur')} a renvoyé une réponse illisible.") from exc
    if not isinstance(data, dict):
        raise ConnectorError(f"{spec.get('name', 'Le fournisseur')} a renvoyé un format inattendu.")
    return data


def _split_system(messages: list[dict[str, str]]) -> tuple[str, list[dict[str, str]]]:
    system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
    rest = [{"role": m["role"], "content": m["content"]} for m in messages if m.get("role") != "system"]
    return system, rest


async def chat(
    spec: dict[str, Any],
    key: str,
    messages: list[dict[str, str]],
    *,
    client: httpx.AsyncClient | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str:
    """Envoie une conversation et renvoie le texte de la réponse."""
    protocol = spec.get("protocol", "openai")
    async with _client(client) as http:
        try:
            if protocol == "openai":
                return await _chat_openai(http, spec, key, messages, temperature, max_tokens)
            if protocol == "anthropic":
                return await _chat_anthropic(http, spec, key, messages, max_tokens)
            if protocol == "gemini":
                return await _chat_gemini(http, spec, key, messages, temperature, max_tokens)
            if protocol == "ollama":
                return await _chat_ollama(http, spec, messages, temperature)
        except httpx.TimeoutException as exc:
            raise ConnectorError(
                f"{spec.get('name', 'Le fournisseur')} n'a pas répondu à temps. "
                "Réessaie, ou choisis un modèle plus léger."
            ) from exc
        except httpx.ConnectError as exc:
            raise ConnectorError(
                f"{spec.get('name', 'Le fournisseur')} est injoignable ({spec.get('base_url', '')}). "
                "Vérifie que le service tourne, l'URL et la connexion internet."
            ) from exc
    raise ConnectorError(f"Protocole de conversation non pris en charge : {protocol}")


async def _chat_openai(
    http: httpx.AsyncClient,
    spec: dict[str, Any],
    key: str,
    messages: list[dict[str, str]],
    temperature: float | None,
    max_tokens: int | None,
) -> str:
    url = f"{_clean_base(spec)}/chat/completions"
    body: dict[str, Any] = {"model": spec.get("model") or "local-model", "messages": messages}
    if temperature is not None:
        body["temperature"] = temperature
    if max_tokens is not None:
        body["max_tokens"] = max_tokens
    headers = {"Content-Type": "application/json", **_auth_headers(spec, key)}
    response = await http.post(url, json=body, headers=headers)
    data = _check(response, spec)
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ConnectorError(f"{spec.get('name')} a renvoyé une réponse sans texte.") from exc
    content = message.get("content")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return (content or "").strip()


async def _chat_anthropic(
    http: httpx.AsyncClient,
    spec: dict[str, Any],
    key: str,
    messages: list[dict[str, str]],
    max_tokens: int | None,
) -> str:
    if not key:
        raise ConnectorError("Il manque la clé API d'Anthropic.")
    system, rest = _split_system(messages)
    body: dict[str, Any] = {
        "model": spec.get("model") or "claude-sonnet-4-5",
        "max_tokens": max_tokens or 2048,
        "messages": rest,
    }
    if system:
        body["system"] = system
    headers = {
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    response = await http.post(f"{_clean_base(spec)}/v1/messages", json=body, headers=headers)
    data = _check(response, spec)
    blocks = data.get("content") or []
    text = "".join(block.get("text", "") for block in blocks if isinstance(block, dict))
    return text.strip()


async def _chat_gemini(
    http: httpx.AsyncClient,
    spec: dict[str, Any],
    key: str,
    messages: list[dict[str, str]],
    temperature: float | None,
    max_tokens: int | None,
) -> str:
    if not key:
        raise ConnectorError("Il manque la clé API Google AI Studio.")
    system, rest = _split_system(messages)
    model = spec.get("model") or "gemini-2.0-flash"
    url = f"{_clean_base(spec)}/models/{model}:generateContent"
    contents = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in rest
    ]
    body: dict[str, Any] = {"contents": contents}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    generation: dict[str, Any] = {}
    if temperature is not None:
        generation["temperature"] = temperature
    if max_tokens is not None:
        generation["maxOutputTokens"] = max_tokens
    if generation:
        body["generationConfig"] = generation
    response = await http.post(url, json=body, headers={"x-goog-api-key": key})
    data = _check(response, spec)
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ConnectorError(
            "Gemini n'a renvoyé aucun texte (contenu bloqué ou modèle indisponible)."
        ) from exc
    return "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()


async def _chat_ollama(
    http: httpx.AsyncClient,
    spec: dict[str, Any],
    messages: list[dict[str, str]],
    temperature: float | None,
) -> str:
    url = f"{_clean_base(spec)}/api/chat"
    body: dict[str, Any] = {
        "model": spec.get("model") or "llama3.2",
        "messages": messages,
        "stream": False,
    }
    if temperature is not None:
        body["options"] = {"temperature": temperature}
    try:
        response = await http.post(url, json=body)
    except httpx.ConnectError as exc:
        raise ConnectorError(
            "Ollama ne répond pas. Lance « ollama serve » puis vérifie que le modèle est installé "
            f"(ollama pull {spec.get('model') or 'llama3.2'})."
        ) from exc
    data = _check(response, spec)
    message = data.get("message") or {}
    return str(message.get("content") or "").strip()


async def generate_image(
    spec: dict[str, Any],
    key: str,
    prompt: str,
    *,
    size: str = "1024x1024",
    client: httpx.AsyncClient | None = None,
) -> list[str]:
    """Renvoie une liste d'images, sous forme d'URL ou de data-URL."""
    protocol = spec.get("protocol")
    async with _client(client) as http:
        if protocol == "openai_images":
            return await _image_openai(http, spec, key, prompt, size)
        if protocol == "a1111":
            return await _image_a1111(http, spec, prompt, size)
        if protocol == "pollinations":
            return await _image_pollinations(http, spec, prompt, size)
    raise ConnectorError(
        f"{spec.get('name')} n'est pas un générateur d'images utilisable directement."
    )


async def _image_openai(
    http: httpx.AsyncClient,
    spec: dict[str, Any],
    key: str,
    prompt: str,
    size: str,
) -> list[str]:
    body = {"model": spec.get("model") or "gpt-image-1", "prompt": prompt, "n": 1, "size": size}
    headers = {"Content-Type": "application/json", **_auth_headers(spec, key)}
    response = await http.post(f"{_clean_base(spec)}/images/generations", json=body, headers=headers)
    data = _check(response, spec)
    images: list[str] = []
    for item in data.get("data") or []:
        if item.get("url"):
            images.append(item["url"])
        elif item.get("b64_json"):
            images.append(f"data:image/png;base64,{item['b64_json']}")
    if not images:
        raise ConnectorError("Aucune image renvoyée par le service.")
    return images


async def _image_a1111(http: httpx.AsyncClient, spec: dict[str, Any], prompt: str, size: str) -> list[str]:
    try:
        width, height = (int(part) for part in size.split("x", 1))
    except ValueError:
        width, height = 512, 512
    body = {"prompt": prompt, "width": width, "height": height, "steps": 25}
    try:
        response = await http.post(f"{_clean_base(spec)}/sdapi/v1/txt2img", json=body)
    except httpx.ConnectError as exc:
        raise ConnectorError(
            "Stable Diffusion WebUI ne répond pas. Lance-le avec l'option --api."
        ) from exc
    data = _check(response, spec)
    images = [f"data:image/png;base64,{b64}" for b64 in data.get("images") or []]
    if not images:
        raise ConnectorError("Stable Diffusion n'a renvoyé aucune image.")
    return images


async def _image_pollinations(http: httpx.AsyncClient, spec: dict[str, Any], prompt: str, size: str) -> list[str]:
    try:
        width, height = (int(part) for part in size.split("x", 1))
    except ValueError:
        width, height = 1024, 1024
    url = f"{_clean_base(spec)}/prompt/{quote(prompt[:900])}"
    params = {"width": width, "height": height, "nologo": "true", "model": spec.get("model") or "flux"}
    response = await http.get(url, params=params, timeout=httpx.Timeout(180.0, connect=10.0))
    if response.status_code >= 400 or not response.content:
        raise ConnectorError(f"Pollinations a refusé la génération ({response.status_code}).")
    mime = response.headers.get("content-type", "image/jpeg").split(";")[0]
    encoded = base64.b64encode(response.content).decode("ascii")
    return [f"data:{mime};base64,{encoded}"]


async def probe(spec: dict[str, Any], key: str, *, client: httpx.AsyncClient | None = None) -> str:
    """Petit test de connexion non destructif."""
    capability = spec.get("capability", "chat")
    if capability == "chat":
        reply = await chat(
            spec,
            key,
            [{"role": "user", "content": "Réponds uniquement par le mot OK."}],
            client=client,
            max_tokens=16,
        )
        return f"Connexion réussie. Réponse : {reply[:80] or '(vide)'}"
    if capability == "image":
        if spec.get("auth") == "required" and not key:
            raise ConnectorError("Ajoute d'abord une clé API.")
        return "Réglage enregistré. Lance une génération pour vérifier le rendu."
    return "Ce fournisseur s'ouvre dans le navigateur : aucune clé nécessaire."
