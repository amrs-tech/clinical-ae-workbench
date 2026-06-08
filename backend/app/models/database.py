from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.config import settings

try:
    from sqlalchemy import Boolean, DateTime, String, Text, create_engine
    from sqlalchemy.dialects.postgresql import JSONB, UUID
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
    try:
        from pgvector.sqlalchemy import Vector
    except ModuleNotFoundError:  # pragma: no cover - optional until Evidence Q&A is installed.
        Vector = None
except ModuleNotFoundError:  # pragma: no cover - lets local unit tests run before dependency install.
    SQLALCHEMY_AVAILABLE = False
    Base = object  # type: ignore[assignment]
    SessionLocal = None
else:
    SQLALCHEMY_AVAILABLE = True

    class Base(DeclarativeBase):
        pass

    def utc_now() -> datetime:
        return datetime.now(timezone.utc)

    class QueryLog(Base):
        __tablename__ = "query_log"

        id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
        drug_name: Mapped[str] = mapped_column(Text)
        normalized_drug_name: Mapped[str | None] = mapped_column(Text, nullable=True)
        event_term: Mapped[str | None] = mapped_column(Text, nullable=True)
        filters: Mapped[dict] = mapped_column(JSONB, default=dict)
        contains_pii: Mapped[bool] = mapped_column(Boolean, default=False)
        result_summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    class CachedOpenFdaResponse(Base):
        __tablename__ = "cached_openfda_response"

        id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
        cache_key: Mapped[str] = mapped_column(Text, unique=True, index=True)
        endpoint: Mapped[str] = mapped_column(Text)
        query_hash: Mapped[str] = mapped_column(Text, index=True)
        response_json: Mapped[dict] = mapped_column(JSONB)
        created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
        expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    class PubMedArticleCache(Base):
        __tablename__ = "pubmed_article_cache"

        pmid: Mapped[str] = mapped_column(String(32), primary_key=True)
        title: Mapped[str] = mapped_column(Text)
        abstract: Mapped[str | None] = mapped_column(Text, nullable=True)
        journal: Mapped[str | None] = mapped_column(Text, nullable=True)
        year: Mapped[str | None] = mapped_column(String(16), nullable=True)
        url: Mapped[str] = mapped_column(Text)
        fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    class LabelCache(Base):
        __tablename__ = "label_cache"

        id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
        drug_name: Mapped[str] = mapped_column(Text, index=True)
        response_json: Mapped[dict] = mapped_column(JSONB)
        fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    class DocumentChunk(Base):
        __tablename__ = "document_chunk"

        id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
        source_type: Mapped[str] = mapped_column(Text, index=True)
        source_id: Mapped[str] = mapped_column(Text, index=True)
        title: Mapped[str] = mapped_column(Text)
        chunk_text: Mapped[str] = mapped_column(Text)
        metadata_json: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
        embedding: Mapped[list[float] | str | None] = mapped_column(
            Vector(settings.rag_embedding_dimensions) if Vector else Text,
            nullable=True,
        )

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
