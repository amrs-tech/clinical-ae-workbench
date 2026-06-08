from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


def normalize_database_url(database_url: str) -> str:
    """Use the installed psycopg3 driver for provider URLs without a driver name."""
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    return database_url


def parse_cors_origins(raw_origins: str) -> tuple[str, ...]:
    origins: list[str] = []
    for origin in raw_origins.split(","):
        normalized = origin.strip()
        if not normalized:
            continue
        if normalized != "*":
            normalized = normalized.rstrip("/")
        if normalized:
            origins.append(normalized)
    return tuple(dict.fromkeys(origins))


@dataclass(frozen=True)
class Settings:
    app_name: str = "Public Drug Adverse Event RAG"
    environment: str = os.getenv("ENVIRONMENT", "development")
    cors_origins: tuple[str, ...] = parse_cors_origins(os.getenv("CORS_ORIGINS", "http://localhost:3000"))
    database_url: str = normalize_database_url(
        os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://adverse_event:adverse_event@localhost:5432/adverse_event_rag",
        )
    )
    openfda_api_key: str | None = os.getenv("OPENFDA_API_KEY") or None
    ncbi_api_key: str | None = os.getenv("NCBI_API_KEY") or None
    ncbi_tool: str = os.getenv("NCBI_TOOL", "public-drug-adverse-event-rag")
    ncbi_email: str | None = os.getenv("NCBI_EMAIL") or None
    request_timeout_seconds: float = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "12"))
    evidence_qa_enabled: bool = os.getenv("EVIDENCE_QA_ENABLED", "true").strip().lower() not in {
        "0",
        "false",
        "no",
    }
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY") or None
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-5-mini")
    openai_embedding_model: str = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    gemini_api_key: str | None = os.getenv("GEMINI_API_KEY") or None
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    gemini_embedding_model: str = os.getenv("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001")
    rag_top_k: int = int(os.getenv("RAG_TOP_K", "8"))
    rag_embedding_dimensions: int = int(os.getenv("RAG_EMBEDDING_DIMENSIONS", "768"))


settings = Settings()
