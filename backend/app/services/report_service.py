from __future__ import annotations

import asyncio
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from xml.sax.saxutils import escape

from app.models.schemas import (
    AdverseEventSearchRequest,
    AdverseEventSearchResponse,
    CountRow,
    LabelSearchRequest,
    LabelSearchResponse,
    PubMedSearchRequest,
    PubMedSearchResponse,
    REQUIRED_MEDICAL_DISCLAIMER,
    ReportExportRequest,
    SignalRequest,
    SignalResponse,
    SourceCitation,
)
from app.services.adverse_event_service import AdverseEventService
from app.services.label_service import LabelService
from app.services.pubmed_service import PubMedService
from app.services.signal_service import SignalService


EXCEL_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_MEDIA_TYPE = "application/pdf"


@dataclass(frozen=True)
class ReportExport:
    filename: str
    media_type: str
    content: bytes


@dataclass(frozen=True)
class ReportBundle:
    request: ReportExportRequest
    generated_at: datetime
    adverse_events: AdverseEventSearchResponse
    labels: LabelSearchResponse
    pubmed: PubMedSearchResponse
    signal: SignalResponse


class ReportService:
    def __init__(
        self,
        adverse_events: AdverseEventService | None = None,
        labels: LabelService | None = None,
        pubmed: PubMedService | None = None,
        signal: SignalService | None = None,
    ):
        self.adverse_events = adverse_events or AdverseEventService()
        self.labels = labels or LabelService()
        self.pubmed = pubmed or PubMedService()
        self.signal = signal or SignalService()

    async def export_excel(self, request: ReportExportRequest) -> ReportExport:
        bundle = await self._collect(request)
        return ReportExport(
            filename=f"{_filename_prefix(request)}.xlsx",
            media_type=EXCEL_MEDIA_TYPE,
            content=_build_xlsx(_workbook_rows(bundle)),
        )

    async def export_pdf(self, request: ReportExportRequest) -> ReportExport:
        bundle = await self._collect(request)
        return ReportExport(
            filename=f"{_filename_prefix(request)}.pdf",
            media_type=PDF_MEDIA_TYPE,
            content=_build_pdf(_pdf_lines(bundle)),
        )

    async def _collect(self, request: ReportExportRequest) -> ReportBundle:
        adverse_request = AdverseEventSearchRequest(
            drug_name=request.drug_name,
            event_term=request.event_term,
            date_from=request.date_from,
            date_to=request.date_to,
            sex=request.sex,
            age_bucket=request.age_bucket,
            country=request.country,
            seriousness=request.seriousness,
        )
        adverse_events, labels, pubmed, signal = await asyncio.gather(
            self.adverse_events.search(adverse_request),
            self.labels.search(LabelSearchRequest(drug_name=request.drug_name, event_term=request.event_term)),
            self.pubmed.search(PubMedSearchRequest(drug_name=request.drug_name, event_term=request.event_term, limit=10)),
            self.signal.calculate(SignalRequest(drug_name=request.drug_name, event_term=request.event_term)),
        )
        return ReportBundle(
            request=request,
            generated_at=datetime.now(UTC),
            adverse_events=adverse_events,
            labels=labels,
            pubmed=pubmed,
            signal=signal,
        )


def _workbook_rows(bundle: ReportBundle) -> list[tuple[str, list[list[Any]]]]:
    ae = bundle.adverse_events
    signal = bundle.signal
    filters = [
        ("Date from", bundle.request.date_from),
        ("Date to", bundle.request.date_to),
        ("Sex", bundle.request.sex),
        ("Age bucket", bundle.request.age_bucket),
        ("Country", bundle.request.country),
        ("Seriousness", bundle.request.seriousness),
    ]
    sheets: list[tuple[str, list[list[Any]]]] = [
        (
            "Summary",
            [
                ["Field", "Value"],
                ["Drug", bundle.request.drug_name],
                ["Adverse event", bundle.request.event_term],
                ["Generated at UTC", bundle.generated_at.isoformat(timespec="seconds")],
                ["Normalized drug", ae.normalized_drug_name or ""],
                ["Total matching public reports", ae.total_matching_reports],
                ["PRR", _metric(signal.prr)],
                ["ROR", _metric(signal.ror)],
                ["Interpretation", signal.interpretation],
                ["Disclaimer", REQUIRED_MEDICAL_DISCLAIMER],
                *[[label, value or ""] for label, value in filters],
            ],
        ),
        (
            "Signal",
            [
                ["Cell", "Meaning", "Count"],
                ["A", "Reports mentioning both selected drug and selected adverse event", signal.a],
                ["B", "Reports mentioning selected drug with other adverse events", signal.b],
                ["C", "Reports mentioning selected adverse event with other drugs", signal.c],
                ["D", "Reports mentioning other drugs with other adverse events", signal.d],
                ["PRR", "A / (A + B) compared with C / (C + D)", _metric(signal.prr)],
                ["ROR", "(A / B) compared with (C / D)", _metric(signal.ror)],
            ],
        ),
        ("Top reactions", _count_rows(ae.top_reaction_terms)),
        ("Seriousness", _count_rows(ae.seriousness_breakdown)),
        ("Outcomes", _count_rows(ae.outcome_breakdown)),
        ("Trend", _count_rows(ae.reporting_trend)),
        ("Co-reported drugs", _count_rows(ae.top_co_reported_drugs)),
        (
            "Sample reports",
            [
                ["Safety report ID", "Received date", "Country", "Serious", "Reactions", "Drugs"],
                *[
                    [
                        report.safetyreportid or "",
                        report.receivedate or "",
                        report.occurcountry or "",
                        report.serious or "",
                        ", ".join(report.reactions),
                        ", ".join(report.drugs),
                    ]
                    for report in ae.sample_reports
                ],
            ],
        ),
        (
            "FDA labels",
            [
                ["Label", "Set ID", "Matched terms", "Excerpt"],
                *[
                    [
                        ", ".join(label.brand_name or label.generic_name) or "Retrieved label",
                        label.set_id or "",
                        ", ".join(label.matched_terms),
                        " ".join(label.excerpts) or _section_text(label.sections),
                    ]
                    for label in bundle.labels.labels
                ],
            ],
        ),
        (
            "PubMed",
            [
                ["PMID", "Year", "Journal", "Title", "URL", "Abstract"],
                *[
                    [
                        article.pmid,
                        article.year or "",
                        article.journal or "",
                        article.title,
                        article.url,
                        article.abstract or "",
                    ]
                    for article in bundle.pubmed.articles
                ],
            ],
        ),
        ("Limitations", [["Source", "Limitation"], *_limitations_rows(bundle)]),
        ("Citations", [["Type", "Title", "URL"], *_citation_rows(bundle)]),
    ]
    return [(name, rows if len(rows) > 1 else rows + [["No rows returned", ""]]) for name, rows in sheets]


def _pdf_lines(bundle: ReportBundle) -> list[str]:
    ae = bundle.adverse_events
    signal = bundle.signal
    lines = [
        "Clinical AE Workbench Report",
        f"Drug: {bundle.request.drug_name}",
        f"Adverse event: {bundle.request.event_term}",
        f"Generated at UTC: {bundle.generated_at.isoformat(timespec='seconds')}",
        "",
        "Important limitation",
        REQUIRED_MEDICAL_DISCLAIMER,
        "",
        "Public adverse-event summary",
        f"Total matching public reports: {ae.total_matching_reports:,}",
        f"Normalized drug name: {ae.normalized_drug_name or 'Unavailable'}",
        "",
        "Signal metrics",
        f"PRR: {_metric(signal.prr)}",
        f"ROR: {_metric(signal.ror)}",
        f"A: {signal.a:,} - drug + event reports",
        f"B: {signal.b:,} - drug + other event reports",
        f"C: {signal.c:,} - other drugs + event reports",
        f"D: {signal.d:,} - other drugs + other event reports",
        f"Interpretation: {signal.interpretation}",
        "",
        "Top reaction terms",
        *_count_lines(ae.top_reaction_terms),
        "",
        "Seriousness breakdown",
        *_count_lines(ae.seriousness_breakdown),
        "",
        "Reporting trend",
        *_count_lines(ae.reporting_trend[:12]),
        "",
        "FDA label matches",
    ]
    for label in bundle.labels.labels[:5]:
        lines.append(f"- {', '.join(label.brand_name or label.generic_name) or 'Retrieved label'}")
        if label.matched_terms:
            lines.append(f"  Matched terms: {', '.join(label.matched_terms)}")
        excerpt = " ".join(label.excerpts) or _section_text(label.sections)
        if excerpt:
            lines.append(f"  Excerpt: {_clip(excerpt, 500)}")
    if not bundle.labels.labels:
        lines.append("- No label records returned.")
    lines.extend(["", "PubMed articles"])
    for article in bundle.pubmed.articles[:10]:
        lines.append(f"- {article.year or 'Year unavailable'} | PMID {article.pmid} | {article.title}")
        lines.append(f"  {article.url}")
    if not bundle.pubmed.articles:
        lines.append("- No PubMed articles returned.")
    lines.extend(["", "Limitations"])
    lines.extend(f"- {source}: {limitation}" for source, limitation in _limitations_rows(bundle))
    lines.extend(["", "Citations"])
    lines.extend(f"- {citation.type}: {citation.title} ({citation.url})" for citation in _dedupe_citations(bundle))
    return lines


def _count_rows(rows: list[CountRow]) -> list[list[Any]]:
    return [["Label", "Count"], *[[row.label, row.count] for row in rows]]


def _count_lines(rows: list[CountRow]) -> list[str]:
    if not rows:
        return ["- No rows returned."]
    return [f"- {row.label}: {row.count:,}" for row in rows[:10]]


def _limitations_rows(bundle: ReportBundle) -> list[list[str]]:
    rows: list[list[str]] = []
    rows.extend(["openFDA adverse events", item] for item in bundle.adverse_events.limitations)
    rows.extend(["FDA labels", item] for item in bundle.labels.limitations)
    rows.extend(["PubMed", item] for item in bundle.pubmed.limitations)
    rows.extend(["Signal metrics", item] for item in bundle.signal.limitations)
    return rows


def _citation_rows(bundle: ReportBundle) -> list[list[str]]:
    return [[citation.type, citation.title, citation.url] for citation in _dedupe_citations(bundle)]


def _dedupe_citations(bundle: ReportBundle) -> list[SourceCitation]:
    citations: list[SourceCitation] = []
    seen: set[tuple[str, str, str]] = set()
    for source in (bundle.adverse_events, bundle.labels, bundle.pubmed, bundle.signal):
        for citation in source.citations:
            key = (citation.type, citation.title, citation.url)
            if key not in seen:
                seen.add(key)
                citations.append(citation)
    return citations


def _build_xlsx(sheets: list[tuple[str, list[list[Any]]]]) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _content_types_xml(len(sheets)))
        archive.writestr("_rels/.rels", _root_rels_xml())
        archive.writestr("xl/workbook.xml", _workbook_xml([name for name, _ in sheets]))
        archive.writestr("xl/_rels/workbook.xml.rels", _workbook_rels_xml(len(sheets)))
        for index, (_, rows) in enumerate(sheets, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _worksheet_xml(rows))
    return output.getvalue()


def _content_types_xml(sheet_count: int) -> str:
    sheets = "".join(
        f'<Override PartName="/xl/worksheets/sheet{index}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for index in range(1, sheet_count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        f"{sheets}</Types>"
    )


def _root_rels_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>'
    )


def _workbook_xml(sheet_names: list[str]) -> str:
    sheets = "".join(
        f'<sheet name="{escape(_sheet_name(name))}" sheetId="{index}" r:id="rId{index}"/>'
        for index, name in enumerate(sheet_names, start=1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{sheets}</sheets></workbook>"
    )


def _workbook_rels_xml(sheet_count: int) -> str:
    relationships = "".join(
        f'<Relationship Id="rId{index}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{index}.xml"/>'
        for index in range(1, sheet_count + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{relationships}</Relationships>"
    )


def _worksheet_xml(rows: list[list[Any]]) -> str:
    body = []
    for row_index, row in enumerate(rows, start=1):
        cells = "".join(_cell_xml(row_index, column_index, value) for column_index, value in enumerate(row, start=1))
        body.append(f'<row r="{row_index}">{cells}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(body)}</sheetData></worksheet>"
    )


def _cell_xml(row_index: int, column_index: int, value: Any) -> str:
    ref = f"{_column_name(column_index)}{row_index}"
    if isinstance(value, bool):
        return f'<c r="{ref}" t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, int | float) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    text = escape(str(value or ""))[:32767]
    return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'


def _column_name(index: int) -> str:
    name = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        name = chr(65 + remainder) + name
    return name


def _build_pdf(lines: list[str]) -> bytes:
    pages = _paginate_pdf_lines(lines)
    objects: list[bytes] = []
    page_ids = [4 + index * 2 for index in range(len(pages))]
    content_ids = [5 + index * 2 for index in range(len(pages))]
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for page_id, content_id, page_lines in zip(page_ids, content_ids, pages, strict=True):
        content = _pdf_content(page_lines)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        objects.append(f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"\nendstream")
    return _pdf_file(objects)


def _paginate_pdf_lines(lines: list[str]) -> list[list[str]]:
    wrapped: list[str] = []
    for line in lines:
        wrapped.extend(_wrap_text(line, 96) or [""])
    pages = [wrapped[index : index + 52] for index in range(0, len(wrapped), 52)]
    return pages or [["No report content."]]


def _wrap_text(text: str, width: int) -> list[str]:
    if len(text) <= width:
        return [text]
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        next_value = f"{current} {word}".strip()
        if len(next_value) > width and current:
            lines.append(current)
            current = word
        else:
            current = next_value
    if current:
        lines.append(current)
    return lines


def _pdf_content(lines: list[str]) -> bytes:
    commands = ["BT", "/F1 10 Tf", "13 TL", "50 750 Td"]
    for index, line in enumerate(lines):
        if index:
            commands.append("T*")
        commands.append(f"({_pdf_escape(line)}) Tj")
    commands.append("ET")
    return "\n".join(commands).encode("latin-1", errors="replace")


def _pdf_file(objects: list[bytes]) -> bytes:
    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(f"{index} 0 obj\n".encode("ascii"))
        output.write(obj)
        output.write(b"\nendobj\n")
    xref_offset = output.tell()
    output.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.write(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.write(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return output.getvalue()


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _section_text(sections: dict[str, list[str]]) -> str:
    return " ".join(f"{name}: {' '.join(values)}" for name, values in sections.items() if values)


def _metric(value: float | None) -> str:
    return "Unavailable" if value is None else f"{value:.2f}"


def _sheet_name(name: str) -> str:
    return re.sub(r"[\[\]\*:/\\?]", " ", name)[:31] or "Sheet"


def _filename_prefix(request: ReportExportRequest) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", f"{request.drug_name}-{request.event_term}").strip("-").lower()
    return f"clinical-ae-report-{slug or 'query'}"


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."
