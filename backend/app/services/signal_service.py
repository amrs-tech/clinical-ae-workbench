from __future__ import annotations

import asyncio

from app.clients.openfda_client import EVENT_ENDPOINT, OpenFdaClient, build_event_search
from app.models.schemas import SignalRequest, SignalResponse, SourceCitation
from app.services.drug_normalization_service import DrugNormalizationService


SIGNAL_LIMITATIONS = [
    "These are exploratory pharmacovigilance metrics and do not prove causality.",
    "Results depend on query quality, duplicate/incomplete reports, confounding, reporting behavior, and database coverage.",
    "Counts are not incidence rates because total drug exposure is unknown.",
]


def safe_prr(a: int, b: int, c: int, d: int) -> float | None:
    if a + b == 0 or c + d == 0 or c == 0:
        return None
    numerator = a / (a + b)
    denominator = c / (c + d)
    if denominator == 0:
        return None
    return numerator / denominator


def safe_ror(a: int, b: int, c: int, d: int) -> float | None:
    if b == 0 or c == 0 or d == 0:
        return None
    return (a / b) / (c / d)


def compute_metrics(a: int, b: int, c: int, d: int) -> tuple[float | None, float | None]:
    prr = safe_prr(a, b, c, d)
    ror = safe_ror(a, b, c, d)
    return (round(prr, 4) if prr is not None else None, round(ror, 4) if ror is not None else None)


class SignalService:
    def __init__(
        self,
        client: OpenFdaClient | None = None,
        normalizer: DrugNormalizationService | None = None,
    ):
        self.client = client or OpenFdaClient()
        self.normalizer = normalizer or DrugNormalizationService()

    async def calculate(self, request: SignalRequest) -> SignalResponse:
        normalized = await self.normalizer.normalize(request.drug_name)
        drug_name = normalized.rxnorm.name or request.drug_name
        drug_search = build_event_search(drug_name)
        event_search = build_event_search(event_term=request.event_term)
        both_search = build_event_search(drug_name, request.event_term)
        a, drug_total, event_total, universe_total = await asyncio.gather(
            self.client.event_total(both_search),
            self.client.event_total(drug_search),
            self.client.event_total(event_search),
            self.client.event_total(None),
        )
        b = max(drug_total - a, 0)
        c = max(event_total - a, 0)
        d = max(universe_total - a - b - c, 0)
        prr, ror = compute_metrics(a, b, c, d)
        interpretation = (
            "Exploratory disproportionality metrics were calculated from public report counts. "
            "A higher value can suggest a potential reporting signal, but it does not prove causality."
        )
        return SignalResponse(
            a=a,
            b=b,
            c=c,
            d=d,
            prr=prr,
            ror=ror,
            interpretation=interpretation,
            limitations=SIGNAL_LIMITATIONS,
            citations=[
                SourceCitation(
                    type="openFDA_event",
                    title="openFDA Drug Adverse Event API signal count queries",
                    url=EVENT_ENDPOINT,
                    metadata={
                        "drug_search": drug_search,
                        "event_search": event_search,
                        "both_search": both_search,
                    },
                )
            ],
        )
