from __future__ import annotations

import json
import uuid
from typing import Protocol

from app.config import settings
from app.models.database import SQLALCHEMY_AVAILABLE, SessionLocal
from app.models.schemas import EvidenceChunk, SourceCitation

try:
    from sqlalchemy import text as sqlalchemy_text
    from sqlalchemy.exc import SQLAlchemyError
except ModuleNotFoundError:  # pragma: no cover - lets non-Evidence routes import before dependency install.
    sqlalchemy_text = None
    SQLAlchemyError = Exception


class EvidenceVectorStoreError(RuntimeError):
    pass


class EvidenceVectorStore(Protocol):
    async def upsert_chunks(self, chunks: list[EvidenceChunk], embeddings: list[list[float]], query_signature: str) -> None:
        ...

    async def search(self, query_embedding: list[float], query_signature: str, limit: int) -> list[tuple[str, float]]:
        ...


class PgVectorEvidenceStore:
    def __init__(self, dimensions: int = settings.rag_embedding_dimensions):
        self.dimensions = dimensions
        self._ready = False

    async def upsert_chunks(self, chunks: list[EvidenceChunk], embeddings: list[list[float]], query_signature: str) -> None:
        if len(chunks) != len(embeddings):
            raise EvidenceVectorStoreError("Chunk and embedding counts do not match.")
        for index, embedding in enumerate(embeddings):
            _validate_vector(embedding, self.dimensions, f"chunk {index + 1}")
        self._ensure_ready()
        assert SessionLocal is not None
        try:
            with SessionLocal() as session:
                for chunk, embedding in zip(chunks, embeddings, strict=True):
                    metadata = dict(chunk.metadata)
                    metadata["query_signature"] = query_signature
                    session.execute(
                        sqlalchemy_text(
                            """
                            INSERT INTO document_chunk
                                (id, source_type, source_id, title, chunk_text, metadata, embedding)
                            VALUES
                                (:id, :source_type, :source_id, :title, :chunk_text, CAST(:metadata AS jsonb), CAST(:embedding AS vector))
                            ON CONFLICT (source_id) DO UPDATE SET
                                source_type = EXCLUDED.source_type,
                                title = EXCLUDED.title,
                                chunk_text = EXCLUDED.chunk_text,
                                metadata = EXCLUDED.metadata,
                                embedding = EXCLUDED.embedding
                            """
                        ),
                        {
                            "id": str(uuid.uuid4()),
                            "source_type": chunk.source_type,
                            "source_id": chunk.id,
                            "title": chunk.title,
                            "chunk_text": chunk.text,
                            "metadata": json.dumps(metadata),
                            "embedding": _vector_literal(embedding),
                        },
                    )
                session.commit()
        except SQLAlchemyError as exc:
            raise EvidenceVectorStoreError("Could not store evidence vectors in PostgreSQL.") from exc

    async def search(self, query_embedding: list[float], query_signature: str, limit: int) -> list[tuple[str, float]]:
        _validate_vector(query_embedding, self.dimensions, "question")
        self._ensure_ready()
        assert SessionLocal is not None
        try:
            with SessionLocal() as session:
                rows = session.execute(
                    sqlalchemy_text(
                        """
                        SELECT source_id, 1 - (embedding <=> CAST(:embedding AS vector)) AS score
                        FROM document_chunk
                        WHERE metadata->>'query_signature' = :query_signature
                          AND embedding IS NOT NULL
                        ORDER BY embedding <=> CAST(:embedding AS vector)
                        LIMIT :limit
                        """
                    ),
                    {
                        "embedding": _vector_literal(query_embedding),
                        "query_signature": query_signature,
                        "limit": limit,
                    },
                ).all()
        except SQLAlchemyError as exc:
            raise EvidenceVectorStoreError("Could not search evidence vectors in PostgreSQL.") from exc
        return [(str(row.source_id), float(row.score or 0.0)) for row in rows]

    def check_ready(self) -> None:
        self._ensure_ready()

    def _ensure_ready(self) -> None:
        if self._ready:
            return
        if not SQLALCHEMY_AVAILABLE or SessionLocal is None:
            raise EvidenceVectorStoreError("SQLAlchemy is not available for pgvector retrieval.")
        if sqlalchemy_text is None:
            raise EvidenceVectorStoreError("SQLAlchemy is not available for pgvector retrieval.")
        try:
            with SessionLocal() as session:
                session.execute(sqlalchemy_text("CREATE EXTENSION IF NOT EXISTS vector"))
                session.execute(
                    sqlalchemy_text(
                        f"""
                        CREATE TABLE IF NOT EXISTS document_chunk (
                            id uuid PRIMARY KEY,
                            source_type text NOT NULL,
                            source_id text NOT NULL UNIQUE,
                            title text NOT NULL,
                            chunk_text text NOT NULL,
                            metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
                            embedding vector({self.dimensions})
                        )
                        """
                    )
                )
                session.execute(
                    sqlalchemy_text(
                        f"""
                        DO $$
                        BEGIN
                            IF EXISTS (
                                SELECT 1
                                FROM information_schema.columns
                                WHERE table_schema = 'public'
                                  AND table_name = 'document_chunk'
                                  AND column_name = 'embedding'
                                  AND udt_name <> 'vector'
                            ) THEN
                                ALTER TABLE document_chunk
                                ALTER COLUMN embedding TYPE vector({self.dimensions})
                                USING NULL;
                            END IF;
                        END $$;
                        """
                    )
                )
                session.execute(
                    sqlalchemy_text(
                        """
                        CREATE UNIQUE INDEX IF NOT EXISTS document_chunk_source_id_unique_idx
                        ON document_chunk (source_id)
                        """
                    )
                )
                session.execute(
                    sqlalchemy_text(
                        """
                        CREATE INDEX IF NOT EXISTS document_chunk_query_signature_idx
                        ON document_chunk ((metadata->>'query_signature'))
                        """
                    )
                )
                session.execute(
                    sqlalchemy_text(
                        """
                        CREATE INDEX IF NOT EXISTS document_chunk_embedding_idx
                        ON document_chunk USING ivfflat (embedding vector_cosine_ops)
                        WITH (lists = 100)
                        """
                    )
                )
                session.commit()
        except SQLAlchemyError as exc:
            raise EvidenceVectorStoreError("PostgreSQL pgvector is not ready for Evidence Q&A.") from exc
        self._ready = True


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{value:.8f}" for value in values) + "]"


def _validate_vector(values: list[float], dimensions: int, label: str) -> None:
    if not values:
        raise EvidenceVectorStoreError(f"The {label} embedding is empty.")
    if len(values) != dimensions:
        raise EvidenceVectorStoreError(
            f"The {label} embedding has {len(values)} dimensions; expected {dimensions}."
        )


def dedupe_citations(chunks: list[EvidenceChunk]) -> list[SourceCitation]:
    seen: set[tuple[str, str, str]] = set()
    citations: list[SourceCitation] = []
    for chunk in chunks:
        citation = chunk.citation
        key = (citation.type, citation.title, citation.url)
        if key in seen:
            continue
        seen.add(key)
        citations.append(citation)
    return citations
