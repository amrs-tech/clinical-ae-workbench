from __future__ import annotations

from fastapi.testclient import TestClient

from app.api import routes_reports
from app.main import app
from app.services.report_service import EXCEL_MEDIA_TYPE, PDF_MEDIA_TYPE, ReportExport


class FakeReportService:
    async def export_excel(self, _):
        return ReportExport(filename="report.xlsx", media_type=EXCEL_MEDIA_TYPE, content=b"excel-bytes")

    async def export_pdf(self, _):
        return ReportExport(filename="report.pdf", media_type=PDF_MEDIA_TYPE, content=b"%PDF-1.4 pdf-bytes")


def test_excel_report_route_returns_download_response(monkeypatch):
    monkeypatch.setattr(routes_reports, "ReportService", FakeReportService)
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post("/api/reports/excel", json={"drug_name": "ondansetron", "event_term": "headache"})

    assert response.status_code == 200
    assert response.content == b"excel-bytes"
    assert response.headers["content-type"] == EXCEL_MEDIA_TYPE
    assert response.headers["content-disposition"] == 'attachment; filename="report.xlsx"'


def test_pdf_report_route_returns_download_response(monkeypatch):
    monkeypatch.setattr(routes_reports, "ReportService", FakeReportService)
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post("/api/reports/pdf", json={"drug_name": "ondansetron", "event_term": "headache"})

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-1.4")
    assert response.headers["content-type"] == PDF_MEDIA_TYPE
    assert response.headers["content-disposition"] == 'attachment; filename="report.pdf"'


def test_report_route_rejects_pii():
    client = TestClient(app, raise_server_exceptions=False)

    response = client.post(
        "/api/reports/pdf",
        json={"drug_name": "ondansetron", "event_term": "headache", "country": "email: patient@example.com"},
    )

    assert response.status_code == 400
    assert "does not accept PHI or PII" in response.json()["detail"]["error"]
