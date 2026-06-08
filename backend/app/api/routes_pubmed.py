from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import enforce_no_pii
from app.models.schemas import PubMedSearchRequest, PubMedSearchResponse
from app.services.pubmed_service import PubMedService


router = APIRouter(prefix="/api/pubmed", tags=["pubmed"])


@router.post("/search", response_model=PubMedSearchResponse)
async def search_pubmed(payload: PubMedSearchRequest):
    enforce_no_pii(payload)
    return await PubMedService().search(payload)
