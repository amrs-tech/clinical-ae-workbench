from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime
from typing import Any

import httpx

from app.config import settings


EVENT_ENDPOINT = "https://api.fda.gov/drug/event.json"
LABEL_ENDPOINT = "https://api.fda.gov/drug/label.json"

FIELD_MAP = {
    "drug": "patient.drug.medicinalproduct",
    "reaction": "patient.reaction.reactionmeddrapt",
    "reaction_exact": "patient.reaction.reactionmeddrapt.exact",
    "seriousness": "serious",
    "outcome": "patient.reaction.reactionoutcome",
    "receivedate": "receivedate",
    "country": "occurcountry",
    "country_exact": "occurcountry.exact",
    "sex": "patient.patientsex",
    "age_group": "patient.patientagegroup",
    "co_reported_drug": "patient.drug.medicinalproduct.exact",
}

GROUP_BY_COUNT_FIELD = {
    "reaction": FIELD_MAP["reaction_exact"],
    "seriousness": FIELD_MAP["seriousness"],
    "year": FIELD_MAP["receivedate"],
    "country": FIELD_MAP["country_exact"],
    "sex": FIELD_MAP["sex"],
    "co_reported_drug": FIELD_MAP["co_reported_drug"],
}

SEX_MAP = {"male": "1", "m": "1", "female": "2", "f": "2", "unknown": "0"}
SERIOUSNESS_MAP = {"serious": "1", "yes": "1", "true": "1", "non_serious": "2", "non-serious": "2", "no": "2"}
AGE_BUCKET_MAP = {
    "neonate": "1",
    "infant": "2",
    "child": "3",
    "adolescent": "4",
    "adult": "5",
    "elderly": "6",
}


class OpenFdaError(RuntimeError):
    pass


def _clean_term(term: str) -> str:
    return term.strip().replace("\\", " ").replace('"', " ")


def quoted(field: str, value: str) -> str:
    return f'{field}:"{_clean_term(value)}"'


def date_to_openfda(value: str) -> str:
    return datetime.strptime(value, "%Y-%m-%d").strftime("%Y%m%d")


def build_event_search(
    drug_name: str | None = None,
    event_term: str | None = None,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    sex: str | None = None,
    age_bucket: str | None = None,
    country: str | None = None,
    seriousness: str | None = None,
) -> str | None:
    terms: list[str] = []
    if drug_name:
        terms.append(quoted(FIELD_MAP["drug"], drug_name.upper()))
    if event_term:
        terms.append(quoted(FIELD_MAP["reaction"], event_term.upper()))
    if date_from or date_to:
        start = date_to_openfda(date_from) if date_from else "19000101"
        end = date_to_openfda(date_to) if date_to else "21001231"
        terms.append(f"{FIELD_MAP['receivedate']}:[{start} TO {end}]")
    if sex:
        sex_value = SEX_MAP.get(sex.lower(), sex)
        terms.append(quoted(FIELD_MAP["sex"], sex_value))
    if age_bucket:
        age_value = AGE_BUCKET_MAP.get(age_bucket.lower(), age_bucket)
        terms.append(quoted(FIELD_MAP["age_group"], age_value))
    if country:
        terms.append(quoted(FIELD_MAP["country"], country.upper()))
    if seriousness:
        serious_value = SERIOUSNESS_MAP.get(seriousness.lower(), seriousness)
        terms.append(quoted(FIELD_MAP["seriousness"], serious_value))
    return " AND ".join(terms) if terms else None


def build_count_params(search: str | None, count_field: str, limit: int = 20) -> dict[str, Any]:
    params: dict[str, Any] = {"count": count_field, "limit": limit}
    if search:
        params["search"] = search
    return params


def normalize_count_rows(raw_rows: list[dict[str, Any]], *, year_mode: bool = False) -> list[dict[str, int | str]]:
    if not year_mode:
        return [
            {"label": str(row.get("term", "Unknown") or "Unknown"), "count": int(row.get("count", 0))}
            for row in raw_rows
        ]
    counter: Counter[str] = Counter()
    for row in raw_rows:
        term = str(row.get("term", ""))
        if len(term) >= 4 and term[:4].isdigit():
            counter[term[:4]] += int(row.get("count", 0))
    return [{"label": year, "count": count} for year, count in sorted(counter.items())]


class OpenFdaClient:
    def __init__(self, api_key: str | None = settings.openfda_api_key, timeout: float = settings.request_timeout_seconds):
        self.api_key = api_key
        self.timeout = timeout

    async def _get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        safe_params = dict(params)
        if self.api_key:
            safe_params["api_key"] = self.api_key
        last_error: Exception | None = None
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(3):
                try:
                    response = await client.get(url, params=safe_params)
                    if response.status_code == 404:
                        return {"meta": {"results": {"total": 0}}, "results": []}
                    response.raise_for_status()
                    return response.json()
                except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.TransportError) as exc:
                    last_error = exc
                    if attempt < 2:
                        await asyncio.sleep(0.25 * (attempt + 1))
        raise OpenFdaError(f"openFDA request failed: {last_error}") from last_error

    async def event_total(self, search: str | None = None) -> int:
        params: dict[str, Any] = {"limit": 1}
        if search:
            params["search"] = search
        data = await self._get(EVENT_ENDPOINT, params)
        return int(data.get("meta", {}).get("results", {}).get("total", 0))

    async def event_count(self, search: str | None, count_field: str, limit: int = 20) -> list[dict[str, Any]]:
        data = await self._get(EVENT_ENDPOINT, build_count_params(search, count_field, limit))
        return data.get("results", [])

    async def event_samples(self, search: str | None, limit: int = 5) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"limit": limit, "sort": "receivedate:desc"}
        if search:
            params["search"] = search
        data = await self._get(EVENT_ENDPOINT, params)
        return data.get("results", [])

    async def label_search(self, search: str, limit: int = 5) -> list[dict[str, Any]]:
        data = await self._get(LABEL_ENDPOINT, {"search": search, "limit": limit})
        return data.get("results", [])
