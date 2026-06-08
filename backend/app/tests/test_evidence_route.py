from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.services import evidence_provider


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
