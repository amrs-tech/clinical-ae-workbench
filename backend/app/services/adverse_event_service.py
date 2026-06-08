from __future__ import annotations

import asyncio
from typing import Any

from app.clients.openfda_client import (
    EVENT_ENDPOINT,
    FIELD_MAP,
    GROUP_BY_COUNT_FIELD,
    OpenFdaClient,
    build_event_search,
    normalize_count_rows,
)
from app.models.schemas import (
    AdverseEventSearchRequest,
    AdverseEventSearchResponse,
    AggregateRequest,
    CountRow,
    SampleReportMetadata,
    SourceCitation,
)
from app.services.drug_normalization_service import DrugNormalizationService


DEFAULT_LIMITATIONS = [
    "FAERS/openFDA reports are spontaneous reports and do not prove causality.",
    "Counts are not incidence rates because total drug exposure is unknown.",
    "Reports may be incomplete, duplicated, biased, or confounded.",
]


class AdverseEventService:
    def __init__(
        self,
        client: OpenFdaClient | None = None,
        normalizer: DrugNormalizationService | None = None,
    ):
        self.client = client or OpenFdaClient()
        self.normalizer = normalizer or DrugNormalizationService()

    async def search(self, request: AdverseEventSearchRequest) -> AdverseEventSearchResponse:
        normalized = await self.normalizer.normalize(request.drug_name)
        normalized_name = normalized.rxnorm.name or request.drug_name
        search = build_event_search(
            normalized_name,
            request.event_term,
            date_from=request.date_from,
            date_to=request.date_to,
            sex=request.sex,
            age_bucket=request.age_bucket,
            country=request.country,
            seriousness=request.seriousness,
        )
        total, top_reactions, seriousness, outcomes, trend, co_drugs, raw_samples = await asyncio.gather(
            self.client.event_total(search),
            self.aggregate_from_search(search, "reaction", limit=10),
            self.aggregate_from_search(search, "seriousness", limit=10),
            self.aggregate_from_search(search, "outcome", limit=10),
            self.aggregate_from_search(search, "year", limit=100),
            self.aggregate_from_search(search, "co_reported_drug", limit=10),
            self.client.event_samples(search, limit=5),
        )
        samples = [self._sample_metadata(item) for item in raw_samples]
        return AdverseEventSearchResponse(
            drug_name=request.drug_name,
            normalized_drug_name=normalized_name,
            event_term=request.event_term,
            total_matching_reports=total,
            top_reaction_terms=top_reactions,
            seriousness_breakdown=seriousness,
            outcome_breakdown=outcomes,
            reporting_trend=trend,
            top_co_reported_drugs=co_drugs,
            sample_reports=samples,
            limitations=DEFAULT_LIMITATIONS,
            citations=[
                SourceCitation(
                    type="openFDA_event",
                    title="openFDA Drug Adverse Event API query",
                    url=EVENT_ENDPOINT,
                    metadata={"search": search},
                )
            ],
        )

    async def aggregate(self, request: AggregateRequest) -> list[CountRow]:
        normalized = await self.normalizer.normalize(request.drug_name)
        drug_name = normalized.rxnorm.name or request.drug_name
        search = build_event_search(drug_name, request.event_term)
        return await self.aggregate_from_search(search, request.group_by)

    async def aggregate_from_search(self, search: str | None, group_by: str, limit: int = 20) -> list[CountRow]:
        count_field = GROUP_BY_COUNT_FIELD.get(group_by, FIELD_MAP.get(group_by, group_by))
        rows = await self.client.event_count(search, count_field, limit=limit)
        normalized = normalize_count_rows(rows, year_mode=group_by == "year")
        return [CountRow(label=str(row["label"]), count=int(row["count"])) for row in normalized]

    def _sample_metadata(self, item: dict[str, Any]) -> SampleReportMetadata:
        patient = item.get("patient", {}) or {}
        reactions = [
            reaction.get("reactionmeddrapt")
            for reaction in patient.get("reaction", []) or []
            if reaction.get("reactionmeddrapt")
        ]
        drugs = [
            drug.get("medicinalproduct")
            for drug in patient.get("drug", []) or []
            if drug.get("medicinalproduct")
        ]
        return SampleReportMetadata(
            safetyreportid=item.get("safetyreportid"),
            receivedate=item.get("receivedate"),
            occurcountry=item.get("occurcountry"),
            serious=item.get("serious"),
            reactions=reactions[:8],
            drugs=drugs[:8],
        )
