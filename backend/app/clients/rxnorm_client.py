from __future__ import annotations

from typing import Any

import httpx

from app.config import settings
from app.models.schemas import RxNormInfo


RXNORM_BASE = "https://rxnav.nlm.nih.gov/REST"


class RxNormClient:
    def __init__(self, timeout: float = settings.request_timeout_seconds):
        self.timeout = timeout

    async def normalize(self, drug_name: str) -> RxNormInfo:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{RXNORM_BASE}/Prescribe/rxcui.json",
                params={"name": drug_name, "search": "2"},
            )
            response.raise_for_status()
            ids = response.json().get("idGroup", {}).get("rxnormId", [])
            if not ids:
                return RxNormInfo(name=drug_name.strip(), synonyms=[])
            rxcui = ids[0]
            name = await self._rxnorm_name(client, rxcui) or drug_name.strip()
            synonyms = await self._synonyms(client, rxcui)
            return RxNormInfo(rxcui=rxcui, name=name, synonyms=synonyms)

    async def _rxnorm_name(self, client: httpx.AsyncClient, rxcui: str) -> str | None:
        response = await client.get(f"{RXNORM_BASE}/rxcui/{rxcui}/properties.json")
        if response.status_code == 404:
            return None
        response.raise_for_status()
        props: dict[str, Any] = response.json().get("properties", {})
        return props.get("name")

    async def _synonyms(self, client: httpx.AsyncClient, rxcui: str) -> list[str]:
        response = await client.get(f"{RXNORM_BASE}/rxcui/{rxcui}/allrelated.json")
        if response.status_code == 404:
            return []
        response.raise_for_status()
        groups = response.json().get("allRelatedGroup", {}).get("conceptGroup", [])
        names: set[str] = set()
        for group in groups:
            for concept in group.get("conceptProperties", []) or []:
                name = concept.get("name")
                if name:
                    names.add(name)
        return sorted(names)[:20]
