from __future__ import annotations

import asyncio

import pytest

from app.models.schemas import EvidenceChunk, SourceCitation
from app.services.evidence_vector_store import EvidenceVectorStoreError, PgVectorEvidenceStore


def test_pgvector_store_rejects_empty_chunk_embedding_before_db_access():
    store = PgVectorEvidenceStore(dimensions=3)
    chunk = EvidenceChunk(
        id="chunk-test",
        source_type="openFDA_event",
        title="Test chunk",
        text="Public evidence text",
        citation=SourceCitation(type="openFDA_event", title="query", url="https://api.fda.gov/drug/event.json"),
    )

    with pytest.raises(EvidenceVectorStoreError, match="empty"):
        asyncio.run(store.upsert_chunks([chunk], [[]], "signature"))


def test_pgvector_store_rejects_wrong_question_embedding_dimensions_before_db_access():
    store = PgVectorEvidenceStore(dimensions=3)

    with pytest.raises(EvidenceVectorStoreError, match="expected 3"):
        asyncio.run(store.search([0.1, 0.2], "signature", 8))
