from __future__ import annotations

from app.clients.rxnorm_client import RxNormClient
from app.models.schemas import DrugNormalizeResponse, RxNormInfo


class DrugNormalizationService:
    def __init__(self, client: RxNormClient | None = None):
        self.client = client or RxNormClient()

    async def normalize(self, drug_name: str) -> DrugNormalizeResponse:
        try:
            rxnorm = await self.client.normalize(drug_name)
        except Exception:
            rxnorm = RxNormInfo(name=drug_name.strip(), synonyms=[])
        return DrugNormalizeResponse(input=drug_name, rxnorm=rxnorm)
