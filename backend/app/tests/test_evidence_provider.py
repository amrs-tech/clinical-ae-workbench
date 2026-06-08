from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import evidence_provider
from app.services.evidence_provider import ConfiguredEvidenceProvider, EvidenceProviderError, GeminiEvidenceProvider, NotConfiguredEvidenceProvider, _parse_answer_json


class FakeOpenAiProvider:
    name = "openai"

    def __init__(self, api_key):
        self.api_key = api_key


class FakeGeminiProvider:
    name = "gemini"

    def __init__(self, api_key):
        self.api_key = api_key


def test_configured_provider_prefers_openai(monkeypatch):
    monkeypatch.setattr(
        evidence_provider,
        "settings",
        SimpleNamespace(evidence_qa_enabled=True, openai_api_key="openai-key", gemini_api_key="gemini-key"),
    )
    monkeypatch.setattr(evidence_provider, "OpenAiEvidenceProvider", FakeOpenAiProvider)
    monkeypatch.setattr(evidence_provider, "GeminiEvidenceProvider", FakeGeminiProvider)

    provider = ConfiguredEvidenceProvider.create()

    assert provider.name == "openai"
    assert provider.api_key == "openai-key"


def test_configured_provider_uses_gemini_when_openai_empty(monkeypatch):
    monkeypatch.setattr(
        evidence_provider,
        "settings",
        SimpleNamespace(evidence_qa_enabled=True, openai_api_key=None, gemini_api_key="gemini-key"),
    )
    monkeypatch.setattr(evidence_provider, "OpenAiEvidenceProvider", FakeOpenAiProvider)
    monkeypatch.setattr(evidence_provider, "GeminiEvidenceProvider", FakeGeminiProvider)

    provider = ConfiguredEvidenceProvider.create()

    assert provider.name == "gemini"
    assert provider.api_key == "gemini-key"


def test_configured_provider_returns_disabled_when_no_keys(monkeypatch):
    monkeypatch.setattr(
        evidence_provider,
        "settings",
        SimpleNamespace(evidence_qa_enabled=True, openai_api_key=None, gemini_api_key=None),
    )

    provider = ConfiguredEvidenceProvider.create()

    assert isinstance(provider, NotConfiguredEvidenceProvider)
    assert provider.metadata().configured is False


def test_gemini_embed_texts_reads_embeddings_response_shape():
    provider = object.__new__(GeminiEvidenceProvider)
    provider.embedding_model = "models/gemini-embedding-001"
    provider.dimensions = 3
    provider.client = SimpleNamespace(
        models=SimpleNamespace(
            embed_content=lambda **_: SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.3])]
            )
        )
    )

    embeddings = provider._embed_texts_sync(["public evidence"])

    assert embeddings == [[0.1, 0.2, 0.3]]


def test_gemini_embed_texts_rejects_empty_embeddings():
    provider = object.__new__(GeminiEvidenceProvider)
    provider.embedding_model = "models/gemini-embedding-001"
    provider.dimensions = 3
    provider.client = SimpleNamespace(
        models=SimpleNamespace(embed_content=lambda **_: SimpleNamespace(embeddings=[]))
    )

    with pytest.raises(EvidenceProviderError, match="empty embedding"):
        provider._embed_texts_sync(["public evidence"])


def test_parse_answer_json_strips_internal_chunk_references():
    answer = _parse_answer_json(
        '{"answer_markdown":"Adults were the largest group [chunk-a4acf6ddec6a0ab1]. Elderly reports followed [chunk-test_123]."}'
    )

    assert "[chunk-" not in answer
    assert answer == "Adults were the largest group. Elderly reports followed."
