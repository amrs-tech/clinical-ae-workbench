from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import enforce_no_pii
from app.models.schemas import BriefGenerateRequest, BriefGenerateResponse
from app.services.brief_service import BriefService


router = APIRouter(prefix="/api/brief", tags=["brief"])


@router.post("/generate", response_model=BriefGenerateResponse)
async def generate_brief(payload: BriefGenerateRequest):
    enforce_no_pii(payload)
    return await BriefService().generate(payload)
