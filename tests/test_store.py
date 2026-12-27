import json
import os
import stat

import pytest

from agora.catalog import CATALOG, CATEGORIES
from agora.store import Store, default_state


def test_catalog_is_coherent():
    ids = [provider["id"] for provider in CATALOG]
    assert len(ids) == len(set(ids))
    categories = {category["id"] for category in CATEGORIES}
    for provider in CATALOG:
        assert provider["category"] in categories
        assert provider["capability"] in {"chat", "image", "link"}
        assert provider["name"]
        if provider["capability"] != "link":
            assert provider["protocol"] in {
                "openai",
                "anthropic",
                "gemini",
                "ollama",
                "openai_images",
                "a1111",
                "pollinations",
            }


def test_providers_are_resolved_without_secrets(store):
    providers = store.providers()
    assert len(providers) >= 20
    openai = next(provider for provider in providers if provider["id"] == "openai")
    assert openai["has_key"] is False
    assert openai["key_source"] == ""
    for provider in providers:
        assert "api_key" not in provider
        assert "key" not in provider
        assert provider["key_source"] in {"", "env", "store"}
    assert "OPENAI_API_KEY" in json.dumps(providers)  # le nom de la variable, pas sa valeur

    store.set_key("openai", "sk-ultra-secret-42")
    assert "sk-ultra-secret-42" not in json.dumps(store.providers())


def test_key_lifecycle(store):
    store.set_key("openai", "sk-test-1234567890")
    provider = store.provider("openai")
    assert provider["has_key"] is True
    assert provider["key_source"] == "store"
    assert provider["key_hint"] == "…7890"
    assert "sk-test-1234567890" not in json.dumps(provider)

    secrets_path = store.secrets_path
    assert json.loads(secrets_path.read_text())["openai"] == "sk-test-1234567890"
    if os.name != "nt":
        assert stat.S_IMODE(secrets_path.stat().st_mode) == 0o600

    store.clear_key("openai")
    assert store.provider("openai")["has_key"] is False


def test_env_key_takes_precedence(store, monkeypatch):
    store.set_key("openai", "sk-stored")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-from-env")
    provider = store.provider("openai")
    assert provider["key_source"] == "env"
    assert provider["key_hint"] == "…-env"


def test_custom_provider_roundtrip(store):
    created = store.save_provider(
        {
            "id": "mon-ia",
            "name": "Mon IA",
            "base_url": "http://localhost:9000/v1",
            "model": "mon-modele",
            "category": "text",
            "capability": "chat",
            "protocol": "openai",
        }
    )
    assert created["custom"] is True
    assert store.provider("mon-ia")["name"] == "Mon IA"
    assert any(provider["id"] == "mon-ia" for provider in store.providers())

    store.set_key("mon-ia", "secret")
    assert store.provider("mon-ia")["has_key"] is True

    assert store.delete_provider("mon-ia") is True
    assert store.provider("mon-ia") is None
    assert store.delete_provider("mon-ia") is False


def test_custom_provider_validation(store):
    with pytest.raises(ValueError):
        store.save_provider({"id": "Étiquette", "base_url": "http://x"})
    with pytest.raises(ValueError):
        store.save_provider({"id": "sans-url", "base_url": ""})
    with pytest.raises(ValueError):
        store.save_provider({"id": "mauvais-protocole", "base_url": "http://x", "protocol": "ftp"})
    with pytest.raises(ValueError):
        store.save_provider({"id": "mauvaise-categorie", "base_url": "http://x", "category": "cuisine"})


def test_catalog_provider_can_be_tuned_but_not_deleted(store):
    store.save_provider({"id": "ollama", "model": "qwen2.5", "base_url": "http://127.0.0.1:11434"})
    assert store.provider("ollama")["model"] == "qwen2.5"
    with pytest.raises(ValueError):
        store.delete_provider("ollama")


def test_settings_are_clamped(store):
    settings = store.update_settings({"zoom": 99, "scan_hours": 0, "theme": "neon", "inconnu": 1})
    assert settings["zoom"] == 2.0
    assert settings["scan_hours"] == 1
    assert settings["theme"] == "auto"
    assert "inconnu" not in settings


def test_notifications_dedupe_and_read(store):
    first = store.add_notification("update", "Nouvelle IA", "corps", dedupe_key="u:1")
    assert first is not None
    assert store.add_notification("update", "Doublon", dedupe_key="u:1") is None
    assert store.unread_count() == 1

    assert store.mark_notification(first["id"]) is True
    assert store.unread_count() == 0
    assert store.mark_all_read() == 0
    assert store.notifications(limit=5)[0]["id"] == first["id"]
    assert store.delete_notification(first["id"]) is True
    assert store.notifications(unread_only=True) == []


def test_notifications_are_capped(store):
    for index in range(Store.MAX_NOTIFICATIONS + 5):
        store.add_notification("system", f"n{index}")
    assert len(store.notifications(limit=10_000)) == Store.MAX_NOTIFICATIONS


def test_projects_storage(store):
    project = store.add_project({"title": "T", "prompt": "Q", "answers": [{"name": "A"}]})
    assert store.project(project["id"])["title"] == "T"
    summaries = store.projects()
    assert summaries[0]["answer_count"] == 1
    assert "answers" not in summaries[0]
    assert store.delete_project(project["id"]) is True
    assert store.project(project["id"]) is None


def test_seen_updates_persist(tmp_path):
    directory = tmp_path / "data"
    store = Store(directory)
    assert store.seen_update("gh:a/b") is False
    store.mark_update_seen(["gh:a/b", "hf:model"])
    assert store.seen_update("gh:a/b") is True

    reloaded = Store(directory)
    assert reloaded.seen_update("hf:model") is True


def test_corrupted_state_is_recovered(tmp_path):
    directory = tmp_path / "data"
    directory.mkdir()
    (directory / "state.json").write_text("{ pas du json")
    store = Store(directory)
    assert store.settings()["theme"] == "auto"
    assert (directory / "state.json.broken").exists()
    assert store.providers()


def test_default_state_has_expected_shape():
    state = default_state()
    assert set(state) >= {"settings", "providers", "custom", "notifications", "projects"}
