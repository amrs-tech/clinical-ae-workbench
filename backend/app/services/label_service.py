from __future__ import annotations

import re

from app.clients.openfda_client import LABEL_ENDPOINT, OpenFdaClient, quoted
from app.models.schemas import LabelRecord, LabelSearchRequest, LabelSearchResponse, SourceCitation
from app.services.drug_normalization_service import DrugNormalizationService


LABEL_SECTIONS = (
    "boxed_warning",
    "warnings",
    "warnings_and_cautions",
    "adverse_reactions",
    "contraindications",
    "drug_interactions",
)

SYNONYM_HINTS = {
    "heart attack": ["myocardial infarction"],
    "high blood sugar": ["hyperglycemia"],
    "low blood sugar": ["hypoglycemia"],
    "kidney injury": ["acute kidney injury", "renal injury"],
}


class LabelService:
    def __init__(
        self,
        client: OpenFdaClient | None = None,
        normalizer: DrugNormalizationService | None = None,
    ):
        self.client = client or OpenFdaClient()
        self.normalizer = normalizer or DrugNormalizationService()

    async def search(self, request: LabelSearchRequest) -> LabelSearchResponse:
        normalized = await self.normalizer.normalize(request.drug_name)
        drug_name = normalized.rxnorm.name or request.drug_name
        search = (
            f"{quoted('openfda.generic_name', drug_name.upper())} OR "
            f"{quoted('openfda.brand_name', drug_name.upper())}"
        )
        raw_labels = await self.client.label_search(search, limit=5)
        labels = [self._record(label, request.event_term) for label in raw_labels]
        return LabelSearchResponse(
            drug_name=request.drug_name,
            event_term=request.event_term,
            labels=labels,
            citations=[
                SourceCitation(
                    type="openFDA_label",
                    title="openFDA Drug Label API query",
                    url=LABEL_ENDPOINT,
                    metadata={"search": search},
                )
            ],
            limitations=[
                "Label text comes from public SPL submissions and may vary across products, manufacturers, and dates.",
                "A missing match means the term was not clearly found in retrieved label sections, not that the event is absent from all labeling.",
            ],
        )

    def _record(self, raw: dict, event_term: str | None) -> LabelRecord:
        openfda = raw.get("openfda", {}) or {}
        sections = {section: raw.get(section, []) or [] for section in LABEL_SECTIONS}
        terms = self._terms(event_term)
        section_text = "\n".join(" ".join(values) for values in sections.values())
        matched = [term for term in terms if term.lower() in section_text.lower()]
        excerpts = self._excerpts(section_text, matched)
        return LabelRecord(
            set_id=raw.get("set_id") or raw.get("id"),
            brand_name=openfda.get("brand_name", []) or [],
            generic_name=openfda.get("generic_name", []) or [],
            sections=sections,
            matched_terms=matched,
            excerpts=excerpts,
        )

    def _terms(self, event_term: str | None) -> list[str]:
        if not event_term:
            return []
        base = event_term.strip()
        terms = [base]
        terms.extend(SYNONYM_HINTS.get(base.lower(), []))
        return list(dict.fromkeys(term for term in terms if term))

    def _excerpts(self, text: str, matched_terms: list[str]) -> list[str]:
        excerpts: list[str] = []
        for term in matched_terms:
            match = re.search(re.escape(term), text, flags=re.I)
            if not match:
                continue
            start = max(match.start() - 140, 0)
            end = min(match.end() + 140, len(text))
            excerpt = text[start:end].strip()
            excerpts.append(("..." if start else "") + excerpt + ("..." if end < len(text) else ""))
        return excerpts[:5]
