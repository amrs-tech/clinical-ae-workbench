from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.api.dependencies import enforce_no_pii
from app.config import settings
from app.models.schemas import EvidenceAskRequest, EvidenceAskResponse, EvidenceProviderMetadata, EvidenceStatusResponse
from app.security.ai_guard import (
    EVIDENCE_QA_GUARDRAIL_ERROR_MESSAGE,
    EvidenceQuestionRejectedError,
    enforce_evidence_question_guardrails,
)
from app.services.evidence_provider import ConfiguredEvidenceProvider, EvidenceProviderError
from app.services.evidence_service import EvidenceService
from app.services.evidence_vector_store import EvidenceVectorStoreError, PgVectorEvidenceStore


router = APIRouter(prefix="/api/evidence", tags=["evidence"])
logger = logging.getLogger(__name__)


@router.get("/status", response_model=EvidenceStatusResponse)
def evidence_status():
    provider_error: str | None = None
    try:
        provider = ConfiguredEvidenceProvider.create()
        provider_meta = provider.metadata()
    except EvidenceProviderError as exc:
        provider_meta = EvidenceProviderMetadata(configured=False)
        provider_error = str(exc)

    vector_store_error: str | None = None
    vector_store_ready = False
    vector_store_backend: str | None = None
    try:
        vector_store = PgVectorEvidenceStore()
        vector_store.check_ready()
        vector_store_ready = True
        vector_store_backend = vector_store.backend_name
    except EvidenceVectorStoreError as exc:
        vector_store_error = str(exc)

    ready = settings.evidence_qa_enabled and provider_meta.configured and vector_store_ready
    if ready:
        message = "Evidence Q&A is ready."
    elif not settings.evidence_qa_enabled:
        message = "Evidence Q&A is disabled by configuration."
    elif not provider_meta.configured:
        message = "Evidence Q&A provider is not configured."
    else:
        message = "Evidence Q&A vector search is not ready."

    return EvidenceStatusResponse(
        enabled=settings.evidence_qa_enabled,
        ready=ready,
        provider=provider_meta,
        provider_error=provider_error,
        vector_store_ready=vector_store_ready,
        vector_store_backend=vector_store_backend,
        vector_store_error=vector_store_error,
        message=message,
    )


@router.post("/ask", response_model=EvidenceAskResponse)
async def ask_evidence(payload: EvidenceAskRequest):
    enforce_no_pii(payload)
    try:
        enforce_evidence_question_guardrails(payload)
    except EvidenceQuestionRejectedError as exc:
        raise HTTPException(status_code=400, detail={"error": EVIDENCE_QA_GUARDRAIL_ERROR_MESSAGE}) from exc
    try:
        return await EvidenceService().ask(payload)
    except EvidenceVectorStoreError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "Evidence vector search is not available. Please check PostgreSQL vector-store configuration."},
        ) from exc
    except EvidenceProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail={"error": "The configured evidence answer provider could not generate a valid response."},
        ) from exc
    except Exception as exc:
        logger.exception("Evidence Q&A failed unexpectedly.")
        raise HTTPException(
            status_code=500,
            detail={"error": "Evidence Q&A encountered a server error. Please retry later or check backend logs."},
        ) from exc
