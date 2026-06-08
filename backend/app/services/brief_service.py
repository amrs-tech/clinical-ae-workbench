from __future__ import annotations

from app.models.schemas import (
    AdverseEventSearchRequest,
    BriefGenerateRequest,
    BriefGenerateResponse,
    LabelSearchRequest,
    PubMedSearchRequest,
    REQUIRED_MEDICAL_DISCLAIMER,
    SignalRequest,
    SourceCitation,
)
from app.services.adverse_event_service import AdverseEventService
from app.services.label_service import LabelService
from app.services.pubmed_service import PubMedService
from app.services.signal_service import SignalService


class LlmProvider:
    async def generate(self, prompt: str, citations: list[SourceCitation]) -> str:
        raise NotImplementedError("Optional LLM generation is intentionally not enabled for the MVP.")


class BriefService:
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

    async def generate(self, request: BriefGenerateRequest) -> BriefGenerateResponse:
        ae = await self.adverse_events.search(
            AdverseEventSearchRequest(drug_name=request.drug_name, event_term=request.event_term)
        )
        label = (
            await self.labels.search(LabelSearchRequest(drug_name=request.drug_name, event_term=request.event_term))
            if request.include_label
            else None
        )
        literature = (
            await self.pubmed.search(
                PubMedSearchRequest(drug_name=request.drug_name, event_term=request.event_term, limit=5)
            )
            if request.include_pubmed
            else None
        )
        metrics = (
            await self.signal.calculate(SignalRequest(drug_name=request.drug_name, event_term=request.event_term))
            if request.include_signal_metrics
            else None
        )
        citations: list[SourceCitation] = []
        citations.extend(ae.citations)
        if label:
            citations.extend(label.citations)
        if literature:
            citations.extend(literature.citations)
        if metrics:
            citations.extend(metrics.citations)
        brief = self._render(request, ae, label, literature, metrics)
        return BriefGenerateResponse(brief_markdown=brief, citations=citations, disclaimer=REQUIRED_MEDICAL_DISCLAIMER)

    def _render(self, request, ae, label, literature, metrics) -> str:
        top_events = ", ".join(f"{row.label} ({row.count})" for row in ae.top_reaction_terms[:5]) or "No rows returned"
        seriousness = ", ".join(f"{row.label} ({row.count})" for row in ae.seriousness_breakdown[:5]) or "No rows returned"
        label_match = "Label comparison was not requested."
        if label:
            matched = sorted({term for record in label.labels for term in record.matched_terms})
            label_match = (
                f"Listed/not clearly found in retrieved FDA label sections: matched terms include {', '.join(matched)}."
                if matched
                else "The adverse event term was not clearly found in the retrieved FDA label sections."
            )
        articles = "PubMed retrieval was not requested."
        if literature:
            articles = "\n".join(
                f"- PMID {article.pmid}: {article.title} ({article.year or 'year unavailable'})"
                for article in literature.articles[:5]
            ) or "No PubMed abstracts returned."
        signal = "Signal metrics were not requested."
        if metrics:
            signal = (
                f"A={metrics.a}, B={metrics.b}, C={metrics.c}, D={metrics.d}; "
                f"PRR={metrics.prr if metrics.prr is not None else 'not calculable'}, "
                f"ROR={metrics.ror if metrics.ror is not None else 'not calculable'}."
            )
        return "\n\n".join(
            [
                "# Safety Brief",
                f"## Summary\nPublic data were retrieved for a reported association between {request.drug_name} and {request.event_term}. This brief describes co-reported event information only and does not make a causality conclusion.",
                f"## Public Adverse-Event Report Findings\nTotal matching reports in the retrieved openFDA query: {ae.total_matching_reports}. Top reported reactions: {top_events}.",
                f"## Seriousness and Outcomes\nSeriousness breakdown from retrieved public reports: {seriousness}.",
                f"## FDA Label Comparison\n{label_match}",
                f"## Literature Context\n{articles}",
                f"## Signal Metrics\n{signal}",
                "## Key Limitations\n" + "\n".join(f"- {item}" for item in ae.limitations),
                "## Sources\n"
                + "\n".join(f"- [{citation.type}] {citation.title}: {citation.url}" for citation in self._brief_citations(ae, label, literature, metrics)),
                f"## Required Safety Disclaimer\n{REQUIRED_MEDICAL_DISCLAIMER}",
            ]
        )

    def _brief_citations(self, ae, label, literature, metrics):
        citations = list(ae.citations)
        if label:
            citations.extend(label.citations)
        if literature:
            citations.extend(literature.citations[:5])
        if metrics:
            citations.extend(metrics.citations)
        return citations
