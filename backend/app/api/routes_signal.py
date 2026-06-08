from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import enforce_no_pii
from app.models.schemas import SignalRequest, SignalResponse
from app.services.signal_service import SignalService


router = APIRouter(prefix="/api/signal", tags=["signal"])


@router.post("/calculate", response_model=SignalResponse)
async def calculate_signal(payload: SignalRequest):
    enforce_no_pii(payload)
    return await SignalService().calculate(payload)
