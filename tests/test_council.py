import json

import httpx
import pytest

from agora import council


def participant(provider_id, model):
    return {
        "spec": {
            "id": provider_id,
            "name": provider_id.upper(),
            "protocol": "openai",
            "base_url": f"https://{provider_id}.test/v1",
            "model": model,
            "auth": "required",
        },
        "key": "cle",
    }


class FakeWorld:
    """Petit monde HTTP : répond « réponse de <modèle> », sauf pour les modèles
    listés dans `broken` qui renvoient une erreur 500."""

    def __init__(self, broken=()):
        self.broken = set(broken)
        self.calls = []
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(self._handle))

    def _handle(self, request):
        body = json.loads(request.content)
        self.calls.append({"model": body["model"], "messages": body["messages"]})
        if body["model"] in self.broken:
            return httpx.Response(500, json={"error": {"message": "serveur cassé"}})
        return httpx.Response(
            200, json={"choices": [{"message": {"content": f"réponse de {body['model']}"}}]}
        )

    def models_called(self):
        return [call["model"] for call in self.calls]


async def test_council_single_round():
    world = FakeWorld()
    participants = [participant("alpha", "modele-a"), participant("beta", "modele-b")]
    president = participant("gamma", "modele-synthese")

    result = await council.run_council(
        "Comment ranger un atelier ?",
        participants,
        synthesizer=president,
        rounds=1,
        client=world.client,
    )

    assert [answer["name"] for answer in result["answers"]] == ["ALPHA", "BETA"]
    assert result["answers"][0]["text"] == "réponse de modele-a"
    assert result["answers"][0]["error"] is None
    assert result["synthesis"] == "réponse de modele-synthese"
    assert result["synthesis_provider"] == "GAMMA"
    assert result["rounds"] == 1
    assert result["duration"] >= 0
    assert world.models_called().count("modele-a") == 1

    synthesis_call = next(call for call in world.calls if call["model"] == "modele-synthese")
    assert synthesis_call["messages"][0]["role"] == "system"
    assert "réponse de modele-a" in synthesis_call["messages"][1]["content"]
    assert "réponse de modele-b" in synthesis_call["messages"][1]["content"]


async def test_council_two_rounds_share_answers():
    world = FakeWorld()
    participants = [participant("alpha", "modele-a"), participant("beta", "modele-b")]

    result = await council.run_council(
        "Question",
        participants,
        synthesizer=participant("gamma", "modele-synthese"),
        rounds=2,
        client=world.client,
    )

    assert result["rounds"] == 2
    assert world.models_called().count("modele-a") == 2
    assert world.models_called().count("modele-synthese") == 1
    review_calls = [call for call in world.calls if call["messages"][0]["role"] == "system"]
    review_text = review_calls[0]["messages"][1]["content"]
    assert "Réponses des autres participants" in review_text
    assert "réponse de modele-b" in review_text


async def test_failing_participant_does_not_block_others():
    world = FakeWorld(broken={"modele-casse"})
    participants = [participant("alpha", "modele-casse"), participant("beta", "modele-b")]

    result = await council.run_council("Question", participants, client=world.client)

    assert result["answers"][0]["error"] is not None
    assert "500" in result["answers"][0]["error"]
    assert result["answers"][1]["text"] == "réponse de modele-b"
    # Sans président choisi, la première IA disponible préside.
    assert result["synthesis"] == "réponse de modele-b"
    assert result["synthesis_provider"] == "BETA"


async def test_synthesis_failure_falls_back_to_local_digest():
    world = FakeWorld(broken={"modele-casse"})
    participants = [participant("alpha", "modele-a")]
    president = participant("gamma", "modele-casse")

    result = await council.run_council(
        "Quelle farine choisir ?", participants, synthesizer=president, client=world.client
    )

    assert result["synthesis_error"]
    assert result["synthesis_provider"] == "Synthèse automatique locale"
    assert "Quelle farine choisir ?" in result["synthesis"]
    assert "réponse de modele-a" in result["synthesis"]


async def test_local_digest_when_everything_fails():
    world = FakeWorld(broken={"modele-casse"})
    participants = [participant("alpha", "modele-casse")]

    result = await council.run_council("Question", participants, client=world.client)
    assert "Aucune réponse exploitable" in result["synthesis"]


async def test_empty_council_is_rejected():
    with pytest.raises(ValueError):
        await council.run_council("Question", [])
