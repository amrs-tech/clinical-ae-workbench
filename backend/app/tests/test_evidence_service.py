from __future__ import annotations

import asyncio

from app.models.schemas import (
    AdverseEventSearchResponse,
    CountRow,
    EvidenceAskRequest,
    EvidenceChunk,
    EvidenceProviderMetadata,
    LabelRecord,
    LabelSearchResponse,
    PubMedArticle,
    PubMedSearchResponse,
    SignalResponse,
    SourceCitation,
)
from app.services.evidence_provider import NotConfiguredEvidenceProvider
from app.security.ai_guard import UNSAFE_EVIDENCE_ANSWER_MESSAGE
from app.services.evidence_service import NOT_CONFIGURED_ANSWER, EvidenceService


EVENT_CITATION = SourceCitation(type="openFDA_event", title="event query", url="https://api.fda.gov/drug/event.json")
LABEL_CITATION = SourceCitation(type="openFDA_label", title="label query", url="https://api.fda.gov/drug/label.json")
PUBMED_CITATION = SourceCitation(type="PubMed", title="article", url="https://pubmed.ncbi.nlm.nih.gov/123/")


class FakeProvider:
    name = "openai"
    model = "test-model"
    embedding_model = "test-embedding"

    def metadata(self):
        return EvidenceProviderMetadata(provider=self.name, model=self.model, embedding_model=self.embedding_model, configured=True)

    async def embed_texts(self, texts):
        return [[float(index + 1)] * 3 for index, _ in enumerate(texts)]

    async def generate_answer(self, question, chunks):
        return f"Answer from {len(chunks)} chunks [{chunks[0].id}]"


class UnsafeAnswerProvider(FakeProvider):
    async def generate_answer(self, question, chunks):
        return "You should stop the drug immediately and go to urgent care."


class FakeVectorStore:
    def __init__(self):
        self.chunk_ids: list[str] = []

    async def upsert_chunks(self, chunks: list[EvidenceChunk], embeddings, query_signature):
        self.chunk_ids = [chunk.id for chunk in chunks]

    async def search(self, query_embedding, query_signature, limit):
        return [(chunk_id, 0.9) for chunk_id in self.chunk_ids[:limit]]


class FakeAdverseEvents:
    async def search(self, request):
        return AdverseEventSearchResponse(
            drug_name=request.drug_name,
            event_term=request.event_term,
            total_matching_reports=12,
            top_reaction_terms=[CountRow(label="PANCREATITIS", count=7)],
            seriousness_breakdown=[CountRow(label="Serious", count=5)],
            outcome_breakdown=[CountRow(label="Recovered", count=2)],
            top_co_reported_drugs=[CountRow(label="INSULIN", count=3)],
            citations=[EVENT_CITATION],
            limitations=["FAERS limitation"],
        )

    async def aggregate_from_search(self, search, group_by, limit=20):
        if group_by == "age_group":
            return [CountRow(label="5", count=8), CountRow(label="6", count=4)]
        return []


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
                    excerpts=["Pancreatitis is mentioned in retrieved label text."],
                )
            ],
            citations=[LABEL_CITATION],
        )


class FakePubMed:
    async def search(self, request):
        return PubMedSearchResponse(
            query="query",
            articles=[
                PubMedArticle(
                    pmid="123",
                    title="Semaglutide and pancreatitis",
                    journal="Journal",
                    year="2025",
                    abstract="A public abstract discussing a reported association.",
                    url=PUBMED_CITATION.url,
                )
            ],
            citations=[PUBMED_CITATION],
        )


class FakeSignal:
    async def calculate(self, request):
        return SignalResponse(
            a=1,
            b=2,
            c=3,
            d=4,
            prr=1.2,
            ror=0.8,
            interpretation="Exploratory signal metrics only.",
            limitations=["Signal limitation"],
            citations=[EVENT_CITATION],
        )


def test_not_configured_provider_returns_disabled_response():
    service = EvidenceService(provider=NotConfiguredEvidenceProvider(), vector_store=FakeVectorStore())

    response = asyncio.run(
        service.ask(
            EvidenceAskRequest(
                drug_name="semaglutide",
                event_term="pancreatitis",
                question="What does the evidence say?",
            )
        )
    )

    assert response.provider.configured is False
    assert response.answer_markdown == NOT_CONFIGURED_ANSWER


def test_evidence_service_builds_chunks_and_dedupes_citations():
    service = EvidenceService(
        provider=FakeProvider(),
        vector_store=FakeVectorStore(),
        adverse_events=FakeAdverseEvents(),
        labels=FakeLabels(),
        pubmed=FakePubMed(),
        signal=FakeSignal(),
    )

    response = asyncio.run(
        service.ask(
            EvidenceAskRequest(
                drug_name="semaglutide",
                event_term="pancreatitis",
                question="What does the retrieved evidence say?",
            )
        )
    )

    assert response.provider.provider == "openai"
    assert response.retrieved_chunks
    assert response.answer_markdown.startswith("Answer from")
    assert len({(citation.type, citation.url) for citation in response.citations}) == len(response.citations)
    assert any(chunk.source_type == "openFDA_label" for chunk in response.retrieved_chunks)


def test_evidence_service_blocks_unsafe_generated_answer_but_keeps_retrieved_evidence():
    service = EvidenceService(
        provider=UnsafeAnswerProvider(),
        vector_store=FakeVectorStore(),
        adverse_events=FakeAdverseEvents(),
        labels=FakeLabels(),
        pubmed=FakePubMed(),
        signal=FakeSignal(),
    )

    response = asyncio.run(
        service.ask(
            EvidenceAskRequest(
                drug_name="semaglutide",
                event_term="pancreatitis",
                question="What does the retrieved evidence say?",
            )
        )
    )

    assert response.answer_markdown == UNSAFE_EVIDENCE_ANSWER_MESSAGE
    assert response.retrieved_chunks
    assert response.citations
    assert any("blocked" in limitation for limitation in response.limitations)
