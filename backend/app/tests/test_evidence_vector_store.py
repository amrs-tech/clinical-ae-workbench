from __future__ import annotations

import asyncio

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.models.schemas import EvidenceChunk, SourceCitation
from app.services.evidence_vector_store import EvidenceVectorStoreError, PgVectorEvidenceStore, _cosine_score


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


def test_pgvector_store_uses_jsonb_fallback_when_pgvector_setup_fails(monkeypatch):
    store = PgVectorEvidenceStore(dimensions=3)

    def fail_pgvector():
        raise SQLAlchemyError("vector extension unavailable")

    monkeypatch.setattr(store, "_ensure_pgvector_ready", fail_pgvector)
    monkeypatch.setattr(store, "_ensure_jsonb_ready", lambda: None)

    store.check_ready()

    assert store.backend_name == "postgres_jsonb"


def test_pgvector_store_reports_pgvector_and_jsonb_setup_failures(monkeypatch):
    store = PgVectorEvidenceStore(dimensions=3)

    def fail_pgvector():
        raise SQLAlchemyError("vector extension unavailable")

    def fail_jsonb():
        raise SQLAlchemyError("create table denied")

    monkeypatch.setattr(store, "_ensure_pgvector_ready", fail_pgvector)
    monkeypatch.setattr(store, "_ensure_jsonb_ready", fail_jsonb)

    with pytest.raises(EvidenceVectorStoreError) as exc_info:
        store.check_ready()

    message = str(exc_info.value)
    assert "pgvector setup failed" in message
    assert "vector extension unavailable" in message
    assert "JSONB fallback setup failed" in message
    assert "create table denied" in message


def test_jsonb_fallback_sql_uses_dedicated_plain_postgres_table(monkeypatch):
    store = PgVectorEvidenceStore(dimensions=3)
    statements: list[str] = []

    class FakeSession:
        def execute(self, statement, *_, **__):
            statements.append(str(statement))

        def commit(self):
            return None

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

    monkeypatch.setattr("app.services.evidence_vector_store.SessionLocal", lambda: FakeSession())

    store._ensure_jsonb_ready()

    joined = "\n".join(statements)
    assert "document_chunk_jsonb" in joined
    assert " vector" not in joined
    assert "document_chunk (" not in joined


def test_cosine_score_ranks_similar_vectors_higher():
    query = [1.0, 0.0, 0.0]

    assert _cosine_score(query, [1.0, 0.0, 0.0]) > _cosine_score(query, [0.0, 1.0, 0.0])
