import base64
import json

from fastapi.testclient import TestClient

from agora import connectors, updates
from agora.api import create_app


def test_health_and_meta(client):
    assert client.get("/api/health").json()["status"] == "ok"
    meta = client.get("/api/meta").json()
    assert meta["name"] == "Agora"
    assert len(meta["categories"]) >= 5
    assert meta["data_dir"]


def test_interface_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Agora" in response.text
    assert "manifest.webmanifest" in response.text


def test_providers_endpoint_never_leaks_keys(client):
    client.put("/api/providers/openai/key", json={"api_key": "sk-super-secret-1234"})
    providers = client.get("/api/providers").json()["providers"]
    openai = next(provider for provider in providers if provider["id"] == "openai")
    assert openai["has_key"] is True
    assert openai["key_hint"] == "…1234"
    assert "sk-super-secret-1234" not in json.dumps(providers)

    removed = client.delete("/api/providers/openai/key").json()
    assert removed["provider"]["has_key"] is False


def test_unknown_provider_returns_404(client):
    assert client.get("/api/providers").status_code == 200
    response = client.post("/api/chat", json={"provider_id": "inconnu", "messages": [{"role": "user", "content": "a"}]})
    assert response.status_code == 404


def test_custom_provider_crud(client):
    payload = {
        "id": "ma-machine",
        "name": "Ma machine",
        "base_url": "http://localhost:9100/v1",
        "model": "mon-modele",
        "category": "text",
        "capability": "chat",
        "protocol": "openai",
    }
    created = client.post("/api/providers", json=payload)
    assert created.status_code == 200
    assert created.json()["provider"]["custom"] is True

    invalid = client.post("/api/providers", json={"id": "x", "base_url": "pas-une-url"})
    assert invalid.status_code == 400

    assert client.delete("/api/providers/ma-machine").status_code == 200
    assert client.delete("/api/providers/openai").status_code == 400


def test_chat_route(client, monkeypatch):
    async def fake_chat(spec, key, messages, **kwargs):
        return f"{spec['name']} dit : {messages[-1]['content']}"

    monkeypatch.setattr(connectors, "chat", fake_chat)
    response = client.post(
        "/api/chat",
        json={"provider_id": "openai", "messages": [{"role": "user", "content": "bonjour"}]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["text"] == "ChatGPT (OpenAI) dit : bonjour"
    assert body["name"] == "ChatGPT (OpenAI)"


def test_chat_rejects_wrong_capability(client):
    response = client.post(
        "/api/chat",
        json={"provider_id": "pollinations", "messages": [{"role": "user", "content": "un chat"}]},
    )
    assert response.status_code == 400

    response = client.post(
        "/api/images",
        json={"provider_id": "openai", "prompt": "un chat"},
    )
    assert response.status_code == 400


def test_chat_validates_payload(client):
    assert client.post("/api/chat", json={"provider_id": "openai", "messages": []}).status_code == 422
    assert (
        client.post(
            "/api/chat",
            json={"provider_id": "openai", "messages": [{"role": "robot", "content": "a"}]},
        ).status_code
        == 422
    )


def test_conversation_error_is_reported(client, monkeypatch):
    async def failing_chat(spec, key, messages, **kwargs):
        raise connectors.ConnectorError("Clé refusée pour la démonstration.")

    monkeypatch.setattr(connectors, "chat", failing_chat)
    response = client.post(
        "/api/chat",
        json={"provider_id": "openai", "messages": [{"role": "user", "content": "bonjour"}]},
    )
    assert response.status_code == 502
    assert "Clé refusée" in response.json()["detail"]


def test_council_creates_project_and_export(client, monkeypatch):
    async def fake_chat(spec, key, messages, **kwargs):
        if "présides" in messages[0]["content"]:
            return "synthèse commune"
        return f"avis de {spec['name']}"

    monkeypatch.setattr(connectors, "chat", fake_chat)
    response = client.post(
        "/api/council",
        json={"prompt": "Faut-il un chat ou un chien ?", "provider_ids": ["openai", "anthropic", "mistral"]},
    )
    assert response.status_code == 200
    project = response.json()["project"]
    assert len(project["answers"]) == 3
    assert project["synthesis"] == "synthèse commune"

    listing = client.get("/api/projects").json()["projects"]
    assert listing[0]["id"] == project["id"]
    assert listing[0]["answer_count"] == 3

    detail = client.get(f"/api/projects/{project['id']}").json()["project"]
    assert detail["prompt"] == "Faut-il un chat ou un chien ?"

    export = client.get(f"/api/projects/{project['id']}/export")
    assert export.status_code == 200
    assert "## Synthèse" in export.text
    assert "synthèse commune" in export.text
    assert "attachment" in export.headers["content-disposition"]

    assert client.delete(f"/api/projects/{project['id']}").status_code == 200
    assert client.get(f"/api/projects/{project['id']}").status_code == 404


def test_council_validates_input(client):
    assert client.post("/api/council", json={"prompt": "", "provider_ids": ["openai"]}).status_code == 422
    assert client.post("/api/council", json={"prompt": "a", "provider_ids": []}).status_code == 422
    response = client.post("/api/council", json={"prompt": "a", "provider_ids": ["pollinations"]})
    assert response.status_code == 400


def test_settings_roundtrip(client):
    response = client.put("/api/settings", json={"scan_hours": 12, "scan_enabled": False, "zoom": 1.25})
    settings = response.json()["settings"]
    assert settings["scan_hours"] == 12
    assert settings["scan_enabled"] is False
    assert settings["zoom"] == 1.25
    assert client.get("/api/settings").json()["settings"]["scan_hours"] == 12


def test_notifications_endpoints(client):
    store = client.app.state.store
    store.add_notification("update", "Une nouveauté", "corps", url="https://example.org")
    listing = client.get("/api/notifications").json()
    assert listing["unread"] == 1
    notification_id = listing["notifications"][0]["id"]

    assert client.post(f"/api/notifications/{notification_id}/read").json()["unread"] == 0
    assert client.post("/api/notifications/read-all").status_code == 200
    assert client.delete(f"/api/notifications/{notification_id}").status_code == 200
    assert client.delete("/api/notifications").status_code == 200
    assert client.get("/api/notifications").json()["notifications"] == []


def test_scan_endpoint(client, monkeypatch):
    async def fake_scan(store, **kwargs):
        return {
            "started_at": "2026-01-01T10:00:00Z",
            "finished_at": "2026-01-01T10:00:05Z",
            "items": [],
            "found": 4,
            "new_count": 2,
            "errors": [],
        }

    monkeypatch.setattr(updates, "scan", fake_scan)
    response = client.post("/api/updates/scan")
    assert response.status_code == 200
    assert response.json()["scan"]["new_count"] == 2

    state = client.get("/api/updates").json()
    assert state["settings"]["scan_enabled"] is True
    assert state["watched_repos"]
    assert "llm" in state["topics"]


def test_images_route(client, monkeypatch):
    async def fake_image(spec, key, prompt, size="1024x1024", **kwargs):
        return [f"data:image/png;base64,SIZE={size}"]

    monkeypatch.setattr(connectors, "generate_image", fake_image)
    response = client.post(
        "/api/images",
        json={"provider_id": "pollinations", "prompt": "une montagne", "size": "512x768"},
    )
    assert response.status_code == 200
    assert response.json()["images"] == ["data:image/png;base64,SIZE=512x768"]

    bad_size = client.post("/api/images", json={"provider_id": "pollinations", "prompt": "x", "size": "énorme"})
    assert bad_size.status_code == 422


def test_stats(client):
    stats = client.get("/api/stats").json()
    assert stats["providers"] >= 20
    assert "directory" in stats


def test_optional_password_protects_every_route(store, monkeypatch):
    monkeypatch.setenv("AGORA_PASSWORD", "sésame-ouvert")

    def credentials(password):
        token = base64.b64encode(f"agora:{password}".encode()).decode()
        return {"Authorization": f"Basic {token}"}

    app = create_app(store, start_scheduler=False)
    with TestClient(app) as protected:
        assert protected.get("/api/health").status_code == 401
        assert protected.get("/api/health", headers=credentials("mauvais")).status_code == 401
        assert protected.get("/api/health", headers=credentials("sésame-ouvert")).status_code == 200
        assert protected.get("/", headers=credentials("sésame-ouvert")).status_code == 200
