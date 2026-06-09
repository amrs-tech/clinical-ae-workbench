from __future__ import annotations

import asyncio
import zipfile
from io import BytesIO

from app.models.schemas import (
    AdverseEventSearchResponse,
    CountRow,
    LabelRecord,
    LabelSearchResponse,
    PubMedArticle,
    PubMedSearchResponse,
    ReportExportRequest,
    SignalResponse,
    SourceCitation,
)
from app.services.report_service import EXCEL_MEDIA_TYPE, PDF_MEDIA_TYPE, ReportService


EVENT_CITATION = SourceCitation(type="openFDA_event", title="event query", url="https://api.fda.gov/drug/event.json")
LABEL_CITATION = SourceCitation(type="openFDA_label", title="label query", url="https://api.fda.gov/drug/label.json")
PUBMED_CITATION = SourceCitation(type="PubMed", title="article", url="https://pubmed.ncbi.nlm.nih.gov/123/")


class FakeAdverseEvents:
    async def search(self, request):
        return AdverseEventSearchResponse(
            drug_name=request.drug_name,
            normalized_drug_name=request.drug_name,
            event_term=request.event_term,
            total_matching_reports=42,
            top_reaction_terms=[CountRow(label="HEADACHE", count=24)],
            seriousness_breakdown=[CountRow(label="Serious", count=4)],
            outcome_breakdown=[CountRow(label="Recovered", count=2)],
            reporting_trend=[CountRow(label="2024", count=12)],
            top_co_reported_drugs=[CountRow(label="PARACETAMOL", count=3)],
            limitations=["FAERS limitation"],
            citations=[EVENT_CITATION],
        )


class FakeLabels:
    async def search(self, request):
        return LabelSearchResponse(
            drug_name=request.drug_name,
            event_term=request.event_term,
            labels=[
                LabelRecord(
                    set_id="label-1",
                    brand_name=["Example"],
                    matched_terms=[request.event_term],
                    excerpts=["Headache appears in label text."],
                )
            ],
            limitations=["Label limitation"],
            citations=[LABEL_CITATION],
        )


class FakePubMed:
    async def search(self, request):
        return PubMedSearchResponse(
            query="query",
            articles=[
                PubMedArticle(
                    pmid="123",
                    title="Ondansetron and headache",
                    journal="Journal",
                    year="2025",
                    abstract="A public abstract.",
                    url=PUBMED_CITATION.url,
                )
            ],
            limitations=["PubMed limitation"],
            citations=[PUBMED_CITATION],
        )


class FakeSignal:
    async def calculate(self, request):
        return SignalResponse(
            a=1,
            b=2,
            c=3,
            d=4,
            prr=1.5,
            ror=0.75,
            interpretation="Exploratory metric only.",
            limitations=["Signal limitation"],
            citations=[EVENT_CITATION],
        )


def service():
    return ReportService(
        adverse_events=FakeAdverseEvents(),
        labels=FakeLabels(),
        pubmed=FakePubMed(),
        signal=FakeSignal(),
    )


def request():
    return ReportExportRequest(drug_name="ondansetron", event_term="headache")


def test_export_excel_returns_xlsx_workbook_with_expected_sheets():
    export = asyncio.run(service().export_excel(request()))

    assert export.media_type == EXCEL_MEDIA_TYPE
    assert export.filename == "clinical-ae-report-ondansetron-headache.xlsx"
    with zipfile.ZipFile(BytesIO(export.content)) as archive:
        names = set(archive.namelist())
        assert "xl/workbook.xml" in names
        assert "xl/worksheets/sheet1.xml" in names
        workbook = archive.read("xl/workbook.xml").decode("utf-8")
        first_sheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "Summary" in workbook
    assert "Signal" in workbook
    assert "Total matching public reports" in first_sheet
    assert "42" in first_sheet


def test_export_pdf_returns_pdf_report_bytes():
    export = asyncio.run(service().export_pdf(request()))

    assert export.media_type == PDF_MEDIA_TYPE
    assert export.filename == "clinical-ae-report-ondansetron-headache.pdf"
    assert export.content.startswith(b"%PDF-1.4")
    assert b"Clinical AE Workbench Report" in export.content
    assert b"Signal count matrix" in export.content
    assert b"Top reaction terms" in export.content
    assert b" re f" in export.content
