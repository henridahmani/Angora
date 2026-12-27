import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Les variables d'environnement ne doivent pas influencer les tests.
_ENV_KEYS = [
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "PERPLEXITY_API_KEY",
    "MISTRAL_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
    "DEEPSEEK_API_KEY",
    "HF_TOKEN",
    "OPENHANDS_API_KEY",
    "CODESTRAL_API_KEY",
    "GITHUB_TOKEN",
    "AGORA_PASSWORD",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def store(tmp_path):
    from agora.store import Store

    return Store(tmp_path / "agora-data")


@pytest.fixture
def client(store):
    from fastapi.testclient import TestClient

    from agora.api import create_app

    app = create_app(store, start_scheduler=False)
    with TestClient(app) as test_client:
        yield test_client
