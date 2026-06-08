from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.api.dependencies import enforce_no_pii
from app.models.schemas import EvidenceAskRequest, EvidenceAskResponse
from app.services.evidence_provider import EvidenceProviderError
from app.services.evidence_service import EvidenceService
from app.services.evidence_vector_store import EvidenceVectorStoreError


router = APIRouter(prefix="/api/evidence", tags=["evidence"])
logger = logging.getLogger(__name__)


@router.post("/ask", response_model=EvidenceAskResponse)
async def ask_evidence(payload: EvidenceAskRequest):
    enforce_no_pii(payload)
    try:
        return await EvidenceService().ask(payload)
    except EvidenceVectorStoreError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "Evidence vector search is not available. Please check pgvector configuration."},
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
