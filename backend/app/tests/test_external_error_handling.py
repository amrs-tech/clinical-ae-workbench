from __future__ import annotations

from fastapi.testclient import TestClient

from app.clients.openfda_client import OpenFdaError
from app.main import app


def test_openfda_errors_return_502(monkeypatch):
    async def fail_event_total(self, search=None):
        raise OpenFdaError("openFDA request failed: test failure")

    monkeypatch.setattr("app.clients.openfda_client.OpenFdaClient.event_total", fail_event_total)

    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        "/api/adverse-events/search",
        json={"drug_name": "semaglutide", "event_term": "pancreatitis"},
    )

    assert response.status_code == 502
    assert "openFDA public data service" in response.json()["error"]
