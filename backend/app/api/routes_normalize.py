from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import enforce_no_pii
from app.models.schemas import DrugNormalizeRequest, DrugNormalizeResponse
from app.services.drug_normalization_service import DrugNormalizationService


router = APIRouter(prefix="/api", tags=["normalization"])


@router.post("/normalize-drug", response_model=DrugNormalizeResponse)
async def normalize_drug(payload: DrugNormalizeRequest):
    enforce_no_pii(payload)
    return await DrugNormalizationService().normalize(payload.drug_name)
