"""Le Conseil : plusieurs IA travaillent sur la même question, puis synthèse.

Deux usages :
  - `rounds=1` : chaque IA répond en parallèle, puis une IA présidente synthétise.
  - `rounds=2` : deuxième tour de critique croisée avant la synthèse (les IA
    lisent les réponses des autres et amendent la leur).
"""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any

import httpx

from . import connectors
from .connectors import ConnectorError

SYNTH_SYSTEM = (
    "Tu présides un conseil d'intelligences artificielles. On te donne une question "
    "et les réponses de plusieurs IA. Rédige une synthèse en français, structurée avec "
    "ces trois titres : « Points d'accord », « Divergences », « Recommandation ». "
    "Sois concret, tranche quand c'est possible, et ne recopie pas les réponses."
)

REVIEW_SYSTEM = (
    "Tu participes à un conseil d'IA. Lis les réponses des autres participants, "
    "puis améliore la tienne : corrige les erreurs, ajoute ce qui manque et signale "
    "les désaccords importants. Réponds en français, sans préambule."
)


async def _ask(
    entry: dict[str, Any],
    messages: list[dict[str, str]],
    client: httpx.AsyncClient | None,
) -> dict[str, Any]:
    spec = entry["spec"]
    started = time.perf_counter()
    try:
        text = await connectors.chat(spec, entry.get("key", ""), messages, client=client)
        error = None
        if not text:
            text = "(réponse vide)"
    except ConnectorError as exc:
        text, error = "", str(exc)
    except httpx.HTTPError as exc:
        text, error = "", f"Problème réseau : {exc.__class__.__name__}"
    return {
        "provider_id": spec["id"],
        "name": spec.get("name", spec["id"]),
        "text": text,
        "error": error,
        "elapsed": round(time.perf_counter() - started, 2),
    }


def _transcript(answers: list[dict[str, Any]]) -> str:
    blocks = []
    for answer in answers:
        if answer.get("error") or not answer.get("text"):
            continue
        blocks.append(f"### {answer['name']}\n{answer['text']}")
    return "\n\n".join(blocks)


def local_digest(prompt: str, answers: list[dict[str, Any]]) -> str:
    """Synthèse de secours, sans IA : un résumé honnête quand aucun modèle ne
    peut présider (toutes les clés ont échoué, par exemple)."""
    ok = [a for a in answers if not a.get("error") and a.get("text")]
    if not ok:
        return (
            "Aucune réponse exploitable n'a été obtenue. Vérifie la connexion, les clés API "
            "ou le moteur local, puis relance le conseil."
        )
    lines = [f"Question : {prompt}", "", "Réponses reçues :"]
    for answer in ok:
        excerpt = " ".join(answer["text"].split())
        if len(excerpt) > 400:
            excerpt = excerpt[:400].rstrip() + "…"
        lines.append(f"- {answer['name']} ({answer['elapsed']} s) : {excerpt}")
    lines += [
        "",
        "Synthèse automatique indisponible (aucune IA présidente joignable).",
        "Les réponses ci-dessus sont conservées telles quelles : compare-les pour trancher.",
    ]
    return "\n".join(lines)


async def run_council(
    prompt: str,
    participants: list[dict[str, Any]],
    *,
    synthesizer: dict[str, Any] | None = None,
    rounds: int = 1,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Fait débattre les IA. `participants` = [{"spec": ..., "key": ...}]."""
    if not participants:
        raise ValueError("Choisis au moins une IA pour le conseil.")
    rounds = 2 if int(rounds) >= 2 else 1
    started = time.time()

    base_messages = [{"role": "user", "content": prompt}]
    answers = list(await asyncio.gather(*[_ask(p, base_messages, client) for p in participants]))

    if rounds == 2:
        transcript = _transcript(answers)
        review_messages = [
            {"role": "system", "content": REVIEW_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Question posée :\n{prompt}\n\nRéponses des autres participants :\n{transcript}\n\n"
                    "Donne maintenant ta réponse finale, améliorée."
                ),
            },
        ]
        answers = list(await asyncio.gather(*[_ask(p, review_messages, client) for p in participants]))

    synthesis: str | None = None
    synthesis_error: str | None = None
    synthesis_provider: str | None = None

    ok = [answer for answer in answers if not answer.get("error") and answer.get("text")]
    if ok:
        president = synthesizer
        if president is None:
            first = participants[[a["provider_id"] for a in answers].index(ok[0]["provider_id"])]
            president = first
        messages = [
            {"role": "system", "content": SYNTH_SYSTEM},
            {
                "role": "user",
                "content": f"Question du conseil :\n{prompt}\n\nRéponses des participants :\n\n{_transcript(ok)}",
            },
        ]
        try:
            synthesis = await connectors.chat(president["spec"], president.get("key", ""), messages, client=client)
            synthesis_provider = president["spec"].get("name", president["spec"]["id"])
        except (ConnectorError, httpx.HTTPError) as exc:
            synthesis_error = str(exc)

    if not synthesis:
        synthesis = local_digest(prompt, answers)
        synthesis_provider = synthesis_provider or "Synthèse automatique locale"

    return {
        "id": uuid.uuid4().hex[:12],
        "prompt": prompt,
        "rounds": rounds,
        "answers": answers,
        "synthesis": synthesis,
        "synthesis_provider": synthesis_provider,
        "synthesis_error": synthesis_error,
        "duration": round(time.time() - started, 2),
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
