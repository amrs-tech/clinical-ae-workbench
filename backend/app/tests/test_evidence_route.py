from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api import routes_evidence
from app.main import app
from app.services import evidence_provider
from app.services.evidence_vector_store import EvidenceVectorStoreError


def test_evidence_ask_returns_not_configured_without_provider_keys(monkeypatch):
    monkeypatch.setattr(
        evidence_provider,
        "settings",
        SimpleNamespace(evidence_qa_enabled=True, openai_api_key=None, gemini_api_key=None),
    )
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post(
        "/api/evidence/ask",
        json={
            "drug_name": "semaglutide",
            "event_term": "pancreatitis",
            "question": "What does the retrieved evidence say?",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["provider"]["configured"] is False
    assert "Evidence Q&A is not configured" in body["answer_markdown"]


def test_evidence_ask_rejects_pii_before_provider_work():
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post(
        "/api/evidence/ask",
        json={
            "drug_name": "semaglutide",
            "event_term": "pancreatitis",
            "question": "Does this relate to patient@example.com?",
        },
    )

    assert response.status_code == 400
    assert "does not accept PHI or PII" in response.json()["detail"]["error"]


def test_evidence_ask_vector_error_keeps_cors_headers(monkeypatch):
    class FailingEvidenceService:
        async def ask(self, _):
            raise EvidenceVectorStoreError("pgvector unavailable")

    monkeypatch.setattr(routes_evidence, "EvidenceService", FailingEvidenceService)
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post(
        "/api/evidence/ask",
        headers={"Origin": "http://localhost:3000"},
        json={
            "drug_name": "semaglutide",
            "event_term": "pancreatitis",
            "question": "What does the retrieved evidence say?",
        },
    )

    assert response.status_code == 503
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.json()["detail"]["error"] == "Evidence vector search is not available. Please check pgvector configuration."


def test_evidence_ask_unexpected_error_keeps_cors_headers(monkeypatch):
    class FailingEvidenceService:
        async def ask(self, _):
            raise RuntimeError("unexpected")

    monkeypatch.setattr(routes_evidence, "EvidenceService", FailingEvidenceService)
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post(
        "/api/evidence/ask",
        headers={"Origin": "http://localhost:3000"},
        json={
            "drug_name": "semaglutide",
            "event_term": "pancreatitis",
            "question": "What does the retrieved evidence say?",
        },
    )

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert response.json()["detail"]["error"] == "Evidence Q&A encountered a server error. Please retry later or check backend logs."
