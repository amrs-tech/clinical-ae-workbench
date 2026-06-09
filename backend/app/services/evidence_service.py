from __future__ import annotations

import hashlib
import json

from app.config import settings
from app.clients.openfda_client import build_event_search
from app.models.schemas import (
    AdverseEventSearchRequest,
    EvidenceAskRequest,
    EvidenceAskResponse,
    EvidenceChunk,
    LabelSearchRequest,
    PubMedSearchRequest,
    REQUIRED_MEDICAL_DISCLAIMER,
    SignalRequest,
    SourceCitation,
)
from app.security.ai_guard import EvidenceAnswerRejectedError, UNSAFE_EVIDENCE_ANSWER_MESSAGE, validate_evidence_answer
from app.services.adverse_event_service import AdverseEventService
from app.services.evidence_provider import (
    ConfiguredEvidenceProvider,
    EvidenceProvider,
    EvidenceProviderNotConfigured,
    NotConfiguredEvidenceProvider,
)
from app.services.evidence_vector_store import EvidenceVectorStore, PgVectorEvidenceStore, dedupe_citations
from app.services.label_service import LabelService
from app.services.pubmed_service import PubMedService
from app.services.signal_service import SignalService


NOT_CONFIGURED_ANSWER = "Evidence Q&A is not configured. Add an OpenAI API key or Gemini API key to enable it."
NO_EVIDENCE_ANSWER = (
    "There is not enough retrieved public evidence to answer this question. "
    "Try a more specific drug and adverse-event term, or enable more evidence sources."
)


class EvidenceService:
    def __init__(
        self,
        provider: EvidenceProvider | NotConfiguredEvidenceProvider | None = None,
        vector_store: EvidenceVectorStore | None = None,
        adverse_events: AdverseEventService | None = None,
        labels: LabelService | None = None,
        pubmed: PubMedService | None = None,
        signal: SignalService | None = None,
    ):
        self.provider = provider or ConfiguredEvidenceProvider.create()
        self.vector_store = vector_store or PgVectorEvidenceStore()
        self.adverse_events = adverse_events or AdverseEventService()
        self.labels = labels or LabelService()
        self.pubmed = pubmed or PubMedService()
        self.signal = signal or SignalService()

    async def ask(self, request: EvidenceAskRequest) -> EvidenceAskResponse:
        provider_meta = self.provider.metadata()
        if not provider_meta.configured:
            return EvidenceAskResponse(
                answer_markdown=NOT_CONFIGURED_ANSWER,
                provider=provider_meta,
                limitations=[NOT_CONFIGURED_ANSWER],
            )

        chunks = await self._build_chunks(request)
        if not chunks:
            return EvidenceAskResponse(
                answer_markdown=NO_EVIDENCE_ANSWER,
                provider=provider_meta,
                limitations=[NO_EVIDENCE_ANSWER],
            )

        query_signature = _query_signature(request)
        embeddings = await self.provider.embed_texts([chunk.text for chunk in chunks])
        await self.vector_store.upsert_chunks(chunks, embeddings, query_signature)
        question_embedding = (await self.provider.embed_texts([request.question]))[0]
        matches = await self.vector_store.search(question_embedding, query_signature, settings.rag_top_k)
        chunk_by_id = {chunk.id: chunk for chunk in chunks}
        retrieved: list[EvidenceChunk] = []
        for chunk_id, score in matches:
            chunk = chunk_by_id.get(chunk_id)
            if chunk:
                retrieved.append(chunk.model_copy(update={"score": score}))

        if not retrieved:
            return EvidenceAskResponse(
                answer_markdown=NO_EVIDENCE_ANSWER,
                provider=provider_meta,
                limitations=[NO_EVIDENCE_ANSWER],
            )

        try:
            answer = validate_evidence_answer(await self.provider.generate_answer(request.question, retrieved))
            answer_blocked = False
        except EvidenceProviderNotConfigured:
            answer = NOT_CONFIGURED_ANSWER
            answer_blocked = False
        except EvidenceAnswerRejectedError:
            answer = UNSAFE_EVIDENCE_ANSWER_MESSAGE
            answer_blocked = True

        limitations = [
            "Answers are generated only from retrieved public evidence chunks.",
            "Vector retrieval can miss relevant public evidence if the source query is incomplete.",
            "The answer is not medical advice and must not be used for diagnosis, treatment, dosage, triage, patient-specific risk, incidence, or causality conclusions.",
        ]
        if answer_blocked:
            limitations.insert(0, "A generated answer was blocked because it appeared to violate Evidence Q&A safety rules.")

        return EvidenceAskResponse(
            answer_markdown=answer,
            retrieved_chunks=retrieved,
            citations=dedupe_citations(retrieved),
            limitations=limitations,
            disclaimer=REQUIRED_MEDICAL_DISCLAIMER,
            provider=provider_meta,
        )

    async def _build_chunks(self, request: EvidenceAskRequest) -> list[EvidenceChunk]:
        chunks: list[EvidenceChunk] = []
        if request.include_openfda:
            ae = await self.adverse_events.search(
                AdverseEventSearchRequest(drug_name=request.drug_name, event_term=request.event_term)
            )
            search = build_event_search(ae.normalized_drug_name or request.drug_name, request.event_term)
            age_groups = _age_group_rows(await self.adverse_events.aggregate_from_search(search, "age_group", limit=10))
            citation = ae.citations[0]
            chunks.append(
                _chunk(
                    source_type="openFDA_event",
                    title=f"openFDA adverse-event summary for {request.drug_name} and {request.event_term}",
                    text="\n".join(
                        [
                            f"Total matching public reports: {ae.total_matching_reports}.",
                            _rows_text("Top reaction terms", ae.top_reaction_terms),
                            _rows_text("Seriousness breakdown", ae.seriousness_breakdown),
                            _rows_text("Outcome breakdown", ae.outcome_breakdown),
                            _rows_text("Reporting trend", ae.reporting_trend),
                            _rows_text("Top co-reported drugs", ae.top_co_reported_drugs),
                            "Limitations: " + " ".join(ae.limitations),
                        ]
                    ),
                    citation=citation,
                    metadata={"drug_name": ae.drug_name, "event_term": ae.event_term},
                )
            )
            if age_groups:
                chunks.append(
                    _chunk(
                        source_type="openFDA_event",
                        title=f"openFDA age-group distribution for {request.drug_name} and {request.event_term}",
                        text=_rows_text("Age-group distribution in retrieved public reports", age_groups),
                        citation=citation,
                        metadata={"aggregate": "age_group"},
                    )
                )
            for index, report in enumerate(ae.sample_reports[:5], start=1):
                chunks.append(
                    _chunk(
                        source_type="openFDA_event",
                        title=f"openFDA sample report metadata {index}",
                        text=(
                            f"Safety report ID: {report.safetyreportid or 'unavailable'}. "
                            f"Received date: {report.receivedate or 'unavailable'}. "
                            f"Country: {report.occurcountry or 'unavailable'}. "
                            f"Serious: {report.serious or 'unavailable'}. "
                            f"Reactions: {', '.join(report.reactions) or 'unavailable'}. "
                            f"Drugs: {', '.join(report.drugs) or 'unavailable'}."
                        ),
                        citation=citation,
                        metadata={"report_index": index},
                    )
                )

        if request.include_label:
            labels = await self.labels.search(LabelSearchRequest(drug_name=request.drug_name, event_term=request.event_term))
            citation = labels.citations[0]
            for index, label in enumerate(labels.labels[:5], start=1):
                label_title = ", ".join(label.brand_name or label.generic_name) or "Retrieved FDA label"
                excerpts = "\n".join(label.excerpts) or _label_sections_text(label.sections)
                chunks.append(
                    _chunk(
                        source_type="openFDA_label",
                        title=f"FDA label evidence {index}: {label_title}",
                        text=(
                            f"Matched terms: {', '.join(label.matched_terms) or 'not clearly found'}. "
                            f"Relevant label text: {_clip(excerpts, 1800)}"
                        ),
                        citation=citation,
                        metadata={"set_id": label.set_id},
                    )
                )

        if request.include_pubmed:
            literature = await self.pubmed.search(
                PubMedSearchRequest(drug_name=request.drug_name, event_term=request.event_term, limit=10)
            )
            for article in literature.articles:
                citation = SourceCitation(
                    type="PubMed",
                    title=article.title,
                    url=article.url,
                    metadata={"pmid": article.pmid, "journal": article.journal, "year": article.year},
                )
                chunks.append(
                    _chunk(
                        source_type="PubMed",
                        title=f"PubMed PMID {article.pmid}: {article.title}",
                        text=(
                            f"Journal: {article.journal or 'unavailable'}. "
                            f"Year: {article.year or 'unavailable'}. "
                            f"Abstract: {_clip(article.abstract or 'Abstract unavailable.', 1800)}"
                        ),
                        citation=citation,
                        metadata={"pmid": article.pmid},
                    )
                )

        if request.include_signal_metrics:
            metrics = await self.signal.calculate(SignalRequest(drug_name=request.drug_name, event_term=request.event_term))
            citation = metrics.citations[0]
            chunks.append(
                _chunk(
                    source_type="signal_metric",
                    title=f"Signal metrics for {request.drug_name} and {request.event_term}",
                    text=(
                        f"A={metrics.a}, B={metrics.b}, C={metrics.c}, D={metrics.d}. "
                        f"PRR={metrics.prr if metrics.prr is not None else 'not calculable'}. "
                        f"ROR={metrics.ror if metrics.ror is not None else 'not calculable'}. "
                        f"Interpretation: {metrics.interpretation} "
                        f"Limitations: {' '.join(metrics.limitations)}"
                    ),
                    citation=citation,
                    metadata={"metric": "prr_ror"},
                )
            )

        return chunks


def _chunk(source_type: str, title: str, text: str, citation: SourceCitation, metadata: dict) -> EvidenceChunk:
    body = _clip(" ".join(text.split()), 2200)
    source_id = hashlib.sha256(
        json.dumps(
            {"source_type": source_type, "title": title, "text": body, "metadata": metadata},
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:16]
    return EvidenceChunk(
        id=f"chunk-{source_id}",
        source_type=source_type,
        title=title,
        text=body,
        citation=citation,
        metadata=metadata,
    )


def _query_signature(request: EvidenceAskRequest) -> str:
    payload = request.model_dump(exclude={"question"})
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _rows_text(label: str, rows) -> str:
    values = ", ".join(f"{row.label} ({row.count})" for row in rows[:10])
    return f"{label}: {values or 'no rows returned'}."


def _age_group_rows(rows):
    labels = {
        "1": "Neonate",
        "2": "Infant",
        "3": "Child",
        "4": "Adolescent",
        "5": "Adult",
        "6": "Elderly",
    }
    return [row.model_copy(update={"label": labels.get(row.label, row.label)}) for row in rows]


def _label_sections_text(sections: dict[str, list[str]]) -> str:
    values: list[str] = []
    for section, texts in sections.items():
        if texts:
            values.append(f"{section}: {' '.join(texts)}")
    return "\n".join(values) or "No relevant label section text returned."


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."
