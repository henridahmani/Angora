import base64
import json

import httpx
import pytest

from agora import connectors
from agora.connectors import ConnectorError


def make_client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def openai_spec(**overrides):
    spec = {
        "id": "test",
        "name": "Test",
        "protocol": "openai",
        "base_url": "https://api.test/v1",
        "model": "modele-test",
        "auth": "required",
    }
    spec.update(overrides)
    return spec


MESSAGES = [{"role": "system", "content": "Sois bref."}, {"role": "user", "content": "Salut"}]


async def test_openai_chat_builds_request():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "  Bonjour  "}}]})

    text = await connectors.chat(openai_spec(), "cle-123", MESSAGES, client=make_client(handler))
    assert text == "Bonjour"
    assert seen["url"] == "https://api.test/v1/chat/completions"
    assert seen["auth"] == "Bearer cle-123"
    assert seen["body"]["model"] == "modele-test"
    assert seen["body"]["messages"] == MESSAGES
    assert "temperature" not in seen["body"]


async def test_openai_optional_auth_sends_no_header():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    spec = openai_spec(auth="optional", base_url="http://localhost:8080/v1")
    assert await connectors.chat(spec, "", MESSAGES, client=make_client(handler)) == "ok"
    assert seen["auth"] is None


async def test_openai_handles_content_parts():
    def handler(request):
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}}]},
        )

    assert await connectors.chat(openai_spec(), "k", MESSAGES, client=make_client(handler)) == "ab"


async def test_openai_error_is_translated():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "Incorrect API key provided"}})

    with pytest.raises(ConnectorError) as error:
        await connectors.chat(openai_spec(), "mauvaise", MESSAGES, client=make_client(handler))
    message = str(error.value)
    assert "401" in message
    assert "clé invalide" in message
    assert "Incorrect API key" in message


async def test_missing_key_is_explained():
    with pytest.raises(ConnectorError, match="clé API"):
        await connectors.chat(openai_spec(), "", MESSAGES)


async def test_connection_error_is_explained():
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(ConnectorError, match="injoignable"):
        await connectors.chat(openai_spec(), "k", MESSAGES, client=make_client(handler))


async def test_timeout_is_explained():
    def handler(request):
        raise httpx.ReadTimeout("trop long", request=request)

    with pytest.raises(ConnectorError, match="répondu à temps"):
        await connectors.chat(openai_spec(), "k", MESSAGES, client=make_client(handler))


async def test_anthropic_chat():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-api-key")
        seen["version"] = request.headers.get("anthropic-version")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"content": [{"type": "text", "text": "Bon"}, {"type": "text", "text": "jour"}]},
        )

    spec = {"id": "claude", "name": "Claude", "protocol": "anthropic", "base_url": "https://api.anthropic.com", "model": "claude-x"}
    text = await connectors.chat(spec, "sk-ant", MESSAGES, client=make_client(handler))
    assert text == "Bonjour"
    assert seen["url"] == "https://api.anthropic.com/v1/messages"
    assert seen["key"] == "sk-ant"
    assert seen["version"] == "2023-06-01"
    assert seen["body"]["system"] == "Sois bref."
    assert seen["body"]["messages"] == [{"role": "user", "content": "Salut"}]
    assert seen["body"]["max_tokens"] == 2048


async def test_gemini_chat():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "Salut "}, {"text": "à toi"}]}}]},
        )

    spec = {
        "id": "gemini",
        "name": "Gemini",
        "protocol": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "model": "gemini-2.0-flash",
    }
    text = await connectors.chat(spec, "AIza", MESSAGES, client=make_client(handler))
    assert text == "Salut à toi"
    assert "models/gemini-2.0-flash:generateContent" in seen["url"]
    assert seen["key"] == "AIza"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "Sois bref."
    assert seen["body"]["contents"][0]["parts"][0]["text"] == "Salut"


async def test_ollama_chat():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "Coucou"}})

    spec = {"id": "ollama", "name": "Ollama", "protocol": "ollama", "base_url": "http://localhost:11434", "model": "llama3.2", "auth": "none"}
    text = await connectors.chat(spec, "", MESSAGES, client=make_client(handler))
    assert text == "Coucou"
    assert seen["url"] == "http://localhost:11434/api/chat"
    assert seen["body"]["stream"] is False
    assert seen["body"]["model"] == "llama3.2"


async def test_ollama_down_gives_actionable_message():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    spec = {"id": "ollama", "name": "Ollama", "protocol": "ollama", "base_url": "http://localhost:11434", "model": "llama3.2", "auth": "none"}
    with pytest.raises(ConnectorError, match="ollama serve"):
        await connectors.chat(spec, "", MESSAGES, client=make_client(handler))


async def test_openai_image_generation_b64():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(b"png").decode()}]})

    spec = {"id": "img", "name": "Images", "protocol": "openai_images", "base_url": "https://api.test/v1", "model": "gpt-image-1", "auth": "required"}
    images = await connectors.generate_image(spec, "k", "un chat", size="512x512", client=make_client(handler))
    assert images == ["data:image/png;base64," + base64.b64encode(b"png").decode()]
    assert seen["url"].endswith("/images/generations")
    assert seen["body"]["size"] == "512x512"


async def test_a1111_image_generation():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"images": ["QUJD"]})

    spec = {"id": "sd", "name": "SD", "protocol": "a1111", "base_url": "http://localhost:7860", "auth": "none"}
    images = await connectors.generate_image(spec, "", "une forêt", size="512x768", client=make_client(handler))
    assert images == ["data:image/png;base64,QUJD"]
    assert seen["url"] == "http://localhost:7860/sdapi/v1/txt2img"
    assert (seen["body"]["width"], seen["body"]["height"]) == (512, 768)


async def test_pollinations_image_generation():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, content=b"jpegdata", headers={"content-type": "image/jpeg"})

    spec = {"id": "poll", "name": "Pollinations", "protocol": "pollinations", "base_url": "https://image.pollinations.ai", "auth": "none"}
    images = await connectors.generate_image(spec, "", "un chat bleu", size="512x512", client=make_client(handler))
    assert images[0].startswith("data:image/jpeg;base64,")
    assert "prompt/un%20chat%20bleu" in seen["url"]


async def test_probe_messages():
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    message = await connectors.probe(openai_spec(), "k", client=make_client(handler))
    assert "Connexion réussie" in message
    assert "OK" in message

    link_spec = {"id": "l", "name": "Lien", "capability": "link"}
    assert "navigateur" in await connectors.probe(link_spec, "")

    image_spec = {"id": "i", "name": "Image", "capability": "image", "auth": "required"}
    with pytest.raises(ConnectorError):
        await connectors.probe(image_spec, "")
