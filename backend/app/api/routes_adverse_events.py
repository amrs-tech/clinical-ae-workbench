from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import enforce_no_pii
from app.models.schemas import AdverseEventSearchRequest, AdverseEventSearchResponse, AggregateRequest, CountRow
from app.services.adverse_event_service import AdverseEventService


router = APIRouter(prefix="/api/adverse-events", tags=["adverse-events"])


@router.post("/search", response_model=AdverseEventSearchResponse)
async def search_adverse_events(payload: AdverseEventSearchRequest):
    enforce_no_pii(payload)
    return await AdverseEventService().search(payload)


@router.post("/aggregate", response_model=list[CountRow])
async def aggregate_adverse_events(payload: AggregateRequest):
    enforce_no_pii(payload)
    return await AdverseEventService().aggregate(payload)
