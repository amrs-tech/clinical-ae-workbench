from __future__ import annotations

import asyncio

from app.models.schemas import AdverseEventSearchRequest, DrugNormalizeResponse, RxNormInfo
from app.services.adverse_event_service import AdverseEventService


class FakeOpenFdaClient:
    def __init__(self):
        self.count_calls: list[tuple[str | None, str, int]] = []

    async def event_total(self, search=None):
        return 7

    async def event_count(self, search, count_field, limit=20):
        self.count_calls.append((search, count_field, limit))
        return []

    async def event_samples(self, search, limit=5):
        return []


class FakeNormalizer:
    async def normalize(self, drug_name):
        return DrugNormalizeResponse(input=drug_name, rxnorm=RxNormInfo(name=drug_name, synonyms=[]))


def test_search_uses_openfda_safe_trend_limit():
    client = FakeOpenFdaClient()
    service = AdverseEventService(client=client, normalizer=FakeNormalizer())

    asyncio.run(service.search(AdverseEventSearchRequest(drug_name="semaglutide", event_term="pancreatitis")))

    receivedate_calls = [call for call in client.count_calls if call[1] == "receivedate"]
    assert receivedate_calls
    assert receivedate_calls[0][2] == 100
