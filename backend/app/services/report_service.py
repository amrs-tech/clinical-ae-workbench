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
            content=_build_pdf_report(bundle),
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


def _build_pdf_report(bundle: ReportBundle) -> bytes:
    renderer = PdfReportRenderer(bundle)
    renderer.render()
    return _pdf_from_page_streams(renderer.page_streams)


class PdfReportRenderer:
    width = 612
    height = 792
    margin = 44
    primary = (0.05, 0.45, 0.43)
    ink = (0.06, 0.10, 0.18)
    muted = (0.30, 0.37, 0.47)
    border = (0.78, 0.84, 0.88)
    fill = (0.94, 0.97, 0.97)
    soft_fill = (0.98, 0.99, 0.99)
    accent = (0.91, 0.48, 0.18)

    def __init__(self, bundle: ReportBundle):
        self.bundle = bundle
        self.page_streams: list[str] = []
        self.commands: list[str] = []
        self.y = self.height - self.margin
        self.page_number = 0

    def render(self) -> None:
        self._new_page()
        self._cover()
        self._metric_overview()
        self._signal_matrix()
        self._bar_section("Top reaction terms", self.bundle.adverse_events.top_reaction_terms[:8])
        self._bar_section("Seriousness breakdown", self.bundle.adverse_events.seriousness_breakdown[:6])
        self._bar_section("Reporting trend", self.bundle.adverse_events.reporting_trend[-10:])
        self._labels()
        self._pubmed()
        self._limitations_and_citations()
        self._finish_page()

    def _new_page(self) -> None:
        if self.commands:
            self._footer()
            self.page_streams.append("\n".join(self.commands))
        self.page_number += 1
        self.commands = []
        self.y = self.height - self.margin
        self._page_background()

    def _finish_page(self) -> None:
        if self.commands:
            self._footer()
            self.page_streams.append("\n".join(self.commands))
            self.commands = []

    def _ensure(self, height: float) -> None:
        if self.y - height < 70:
            self._new_page()

    def _page_background(self) -> None:
        self._fill_color(*self.soft_fill)
        self._rect(0, 0, self.width, self.height, fill=True)
        self._fill_color(1, 1, 1)
        self._stroke_color(*self.border)
        self._rect(28, 28, self.width - 56, self.height - 56, fill=True, stroke=True)

    def _cover(self) -> None:
        request = self.bundle.request
        self._fill_color(*self.primary)
        self._rect(self.margin, self.y - 78, self.width - self.margin * 2, 78, fill=True)
        self._text("Clinical AE Workbench Report", self.margin + 20, self.y - 30, size=18, bold=True, color=(1, 1, 1))
        self._text(
            f"{request.drug_name} + {request.event_term}",
            self.margin + 20,
            self.y - 55,
            size=13,
            color=(0.88, 1, 0.98),
        )
        self.y -= 104
        self._text("Generated from public pharmacovigilance sources", self.margin, self.y, size=9, bold=True, color=self.muted)
        self.y -= 17
        self._wrapped_text(
            f"Generated at UTC: {self.bundle.generated_at.isoformat(timespec='seconds')}. "
            "This report summarizes retrieved public openFDA/FAERS, FDA label, PubMed, and disproportionality signal data.",
            self.margin,
            self.y,
            width=500,
            size=9,
            color=self.muted,
        )
        self.y -= 45
        self._callout("Important limitation", REQUIRED_MEDICAL_DISCLAIMER)

    def _metric_overview(self) -> None:
        ae = self.bundle.adverse_events
        signal = self.bundle.signal
        self._section("Snapshot")
        values = [
            ("Matching reports", f"{ae.total_matching_reports:,}", "Public reports matching drug + AE"),
            ("PRR", _metric(signal.prr), "Reporting proportion comparison"),
            ("ROR", _metric(signal.ror), "Reporting odds comparison"),
        ]
        x = self.margin
        card_width = 166
        for label, value, helper in values:
            self._metric_card(x, self.y - 72, card_width, 70, label, value, helper)
            x += card_width + 14
        self.y -= 92

    def _signal_matrix(self) -> None:
        signal = self.bundle.signal
        self._ensure(180)
        self._section("Signal count matrix")
        self._wrapped_text(
            "These counts form the 2x2 table used for PRR and ROR. They are public report counts, not patient counts or incidence rates.",
            self.margin,
            self.y,
            width=500,
            size=9,
            color=self.muted,
        )
        self.y -= 38
        x = self.margin
        y = self.y - 112
        cell_w = 128
        cell_h = 52
        cells = [
            ("A", "Drug + event", signal.a, self.primary),
            ("B", "Drug + other events", signal.b, self.accent),
            ("C", "Other drugs + event", signal.c, self.accent),
            ("D", "Other drugs + other events", signal.d, self.muted),
        ]
        for index, (letter, label, value, color) in enumerate(cells):
            col = index % 2
            row = index // 2
            self._matrix_cell(x + col * (cell_w + 16), y + (1 - row) * (cell_h + 12), cell_w, cell_h, letter, label, value, color)
        self._formula_box(x + 284, y + 64, "PRR", "A/(A+B) vs C/(C+D)", _metric(signal.prr))
        self._formula_box(x + 284, y, "ROR", "(A/B) vs (C/D)", _metric(signal.ror))
        self.y -= 138

    def _bar_section(self, title: str, rows: list[CountRow]) -> None:
        self._ensure(100 + max(len(rows), 1) * 22)
        self._section(title)
        if not rows:
            self._text("No rows returned.", self.margin, self.y, size=9, color=self.muted)
            self.y -= 22
            return
        max_count = max(row.count for row in rows) or 1
        for row in rows:
            label = _clip(row.label, 38)
            self._text(label, self.margin, self.y, size=8.5, color=self.ink)
            bar_x = self.margin + 190
            bar_w = 290 * (row.count / max_count)
            self._fill_color(0.88, 0.94, 0.94)
            self._rect(bar_x, self.y - 7, 290, 8, fill=True)
            self._fill_color(*self.primary)
            self._rect(bar_x, self.y - 7, max(bar_w, 1.5), 8, fill=True)
            self._text(f"{row.count:,}", bar_x + 300, self.y - 1, size=8.5, color=self.muted)
            self.y -= 21
        self.y -= 8

    def _labels(self) -> None:
        self._ensure(135)
        self._section("FDA label evidence")
        labels = self.bundle.labels.labels[:4]
        if not labels:
            self._text("No label records returned.", self.margin, self.y, size=9, color=self.muted)
            self.y -= 20
            return
        for label in labels:
            self._ensure(74)
            name = ", ".join(label.brand_name or label.generic_name) or "Retrieved label"
            self._text(name, self.margin, self.y, size=9.5, bold=True, color=self.ink)
            self.y -= 14
            if label.matched_terms:
                self._text(f"Matched terms: {', '.join(label.matched_terms)}", self.margin, self.y, size=8.5, color=self.primary)
                self.y -= 13
            excerpt = _clip(" ".join(label.excerpts) or _section_text(label.sections), 340)
            self._wrapped_text(excerpt or "No excerpt returned.", self.margin, self.y, width=500, size=8.5, color=self.muted)
            self.y -= 38

    def _pubmed(self) -> None:
        self._ensure(120)
        self._section("PubMed context")
        articles = self.bundle.pubmed.articles[:6]
        if not articles:
            self._text("No PubMed articles returned.", self.margin, self.y, size=9, color=self.muted)
            self.y -= 20
            return
        for article in articles:
            self._ensure(48)
            self._text(f"{article.year or 'Year unavailable'} | PMID {article.pmid}", self.margin, self.y, size=8.5, bold=True, color=self.primary)
            self.y -= 13
            self._wrapped_text(article.title, self.margin, self.y, width=505, size=8.6, color=self.ink)
            self.y -= 28

    def _limitations_and_citations(self) -> None:
        self._ensure(150)
        self._section("Limitations and source trail")
        for source, limitation in _limitations_rows(self.bundle)[:8]:
            self._wrapped_text(f"{source}: {limitation}", self.margin, self.y, width=505, size=8.3, color=self.muted)
            self.y -= 25
        self.y -= 3
        self._text("Citations", self.margin, self.y, size=10, bold=True, color=self.ink)
        self.y -= 16
        for citation in _dedupe_citations(self.bundle)[:8]:
            self._wrapped_text(f"{citation.type}: {citation.title} - {citation.url}", self.margin, self.y, width=505, size=8.1, color=self.muted)
            self.y -= 23

    def _callout(self, title: str, body: str) -> None:
        height = 82
        self._ensure(height)
        self._fill_color(1, 0.98, 0.92)
        self._stroke_color(0.92, 0.72, 0.36)
        self._rect(self.margin, self.y - height, self.width - self.margin * 2, height, fill=True, stroke=True)
        self._text(title, self.margin + 14, self.y - 20, size=10, bold=True, color=self.ink)
        self._wrapped_text(body, self.margin + 14, self.y - 36, width=485, size=8.2, color=self.muted)
        self.y -= height + 20

    def _section(self, title: str) -> None:
        self._ensure(48)
        self._text(title, self.margin, self.y, size=12, bold=True, color=self.ink)
        self._fill_color(*self.primary)
        self._rect(self.margin, self.y - 7, 34, 2, fill=True)
        self.y -= 24

    def _metric_card(self, x: float, y: float, width: float, height: float, label: str, value: str, helper: str) -> None:
        self._fill_color(*self.fill)
        self._stroke_color(*self.border)
        self._rect(x, y, width, height, fill=True, stroke=True)
        self._text(label, x + 12, y + height - 18, size=7.5, bold=True, color=self.muted)
        self._text(value, x + 12, y + height - 42, size=17, bold=True, color=self.ink)
        self._text(helper, x + 12, y + 12, size=7.4, color=self.muted)

    def _matrix_cell(self, x: float, y: float, width: float, height: float, letter: str, label: str, value: int, color: tuple[float, float, float]) -> None:
        self._fill_color(1, 1, 1)
        self._stroke_color(*self.border)
        self._rect(x, y, width, height, fill=True, stroke=True)
        self._fill_color(*color)
        self._rect(x, y + height - 18, 24, 18, fill=True)
        self._text(letter, x + 8, y + height - 13, size=8, bold=True, color=(1, 1, 1))
        self._text(label, x + 32, y + height - 13, size=7.5, bold=True, color=self.muted)
        self._text(f"{value:,}", x + 12, y + 15, size=14, bold=True, color=self.ink)

    def _formula_box(self, x: float, y: float, title: str, formula: str, value: str) -> None:
        self._fill_color(0.97, 0.98, 0.99)
        self._stroke_color(*self.border)
        self._rect(x, y, 196, 52, fill=True, stroke=True)
        self._text(title, x + 12, y + 35, size=8, bold=True, color=self.primary)
        self._text(formula, x + 12, y + 22, size=7.5, color=self.muted)
        self._text(value, x + 140, y + 17, size=13, bold=True, color=self.ink)

    def _footer(self) -> None:
        self._stroke_color(0.88, 0.91, 0.94)
        self.commands.append("44 48 m 568 48 l S")
        self._text("Public spontaneous-report data. Not medical advice.", self.margin, 34, size=7.4, color=self.muted)
        self._text(f"Page {self.page_number}", 532, 34, size=7.4, color=self.muted)

    def _wrapped_text(self, text: str, x: float, y: float, width: int, size: float = 9, color: tuple[float, float, float] | None = None) -> None:
        chars = max(28, int(width / (size * 0.52)))
        for index, line in enumerate(_wrap_text(text, chars)[:6]):
            self._text(line, x, y - index * (size + 3), size=size, color=color or self.ink)

    def _text(
        self,
        text: str,
        x: float,
        y: float,
        size: float = 9,
        bold: bool = False,
        color: tuple[float, float, float] | None = None,
    ) -> None:
        self._fill_color(*(color or self.ink))
        font = "F2" if bold else "F1"
        self.commands.append(f"BT /{font} {size:.1f} Tf {x:.1f} {y:.1f} Td ({_pdf_escape(_ascii_text(text))}) Tj ET")

    def _rect(self, x: float, y: float, width: float, height: float, fill: bool = False, stroke: bool = False) -> None:
        op = "B" if fill and stroke else "f" if fill else "S"
        self.commands.append(f"{x:.1f} {y:.1f} {width:.1f} {height:.1f} re {op}")

    def _fill_color(self, r: float, g: float, b: float) -> None:
        self.commands.append(f"{r:.3f} {g:.3f} {b:.3f} rg")

    def _stroke_color(self, r: float, g: float, b: float) -> None:
        self.commands.append(f"{r:.3f} {g:.3f} {b:.3f} RG")


def _pdf_from_page_streams(page_streams: list[str]) -> bytes:
    objects: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
    ]
    page_ids: list[int] = []
    for stream in page_streams:
        page_id = len(objects) + 1
        content_id = len(objects) + 2
        page_ids.append(page_id)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>".encode("ascii")
        )
        content = stream.encode("latin-1", errors="replace")
        objects.append(f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"\nendstream")
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    return _pdf_file(objects)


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


def _ascii_text(text: str) -> str:
    return text.encode("latin-1", errors="replace").decode("latin-1")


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
