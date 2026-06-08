from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import enforce_no_pii
from app.models.schemas import LabelSearchRequest, LabelSearchResponse
from app.services.label_service import LabelService


router = APIRouter(prefix="/api/label", tags=["labels"])


@router.post("/search", response_model=LabelSearchResponse)
async def search_labels(payload: LabelSearchRequest):
    enforce_no_pii(payload)
    return await LabelService().search(payload)
