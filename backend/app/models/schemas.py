from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


REQUIRED_MEDICAL_DISCLAIMER = (
    "FAERS/openFDA reports are spontaneous reports and do not prove causality. "
    "Counts are not incidence rates because total drug exposure is unknown. "
    "Reports may be incomplete, duplicated, biased, or confounded. "
    "This tool is for research and education, not medical advice. "
    "Consult a qualified clinician for medical decisions."
)


class ErrorResponse(BaseModel):
    error: str


class RxNormInfo(BaseModel):
    rxcui: str | None = None
    name: str | None = None
    synonyms: list[str] = Field(default_factory=list)


class DrugNormalizeRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)


class DrugNormalizeResponse(BaseModel):
    input: str
    rxnorm: RxNormInfo


class AdverseEventSearchRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)
    event_term: str | None = Field(default=None, max_length=160)
    date_from: str | None = None
    date_to: str | None = None
    sex: str | None = None
    age_bucket: str | None = None
    country: str | None = None
    seriousness: str | None = None

    @field_validator("event_term", "date_from", "date_to", "sex", "age_bucket", "country", "seriousness")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class CountRow(BaseModel):
    label: str
    count: int


class SourceCitation(BaseModel):
    type: Literal["openFDA_event", "openFDA_label", "PubMed"]
    title: str
    url: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class SampleReportMetadata(BaseModel):
    safetyreportid: str | None = None
    receivedate: str | None = None
    occurcountry: str | None = None
    serious: str | None = None
    reactions: list[str] = Field(default_factory=list)
    drugs: list[str] = Field(default_factory=list)


class AdverseEventSearchResponse(BaseModel):
    drug_name: str
    normalized_drug_name: str | None = None
    event_term: str | None = None
    total_matching_reports: int
    top_reaction_terms: list[CountRow] = Field(default_factory=list)
    seriousness_breakdown: list[CountRow] = Field(default_factory=list)
    outcome_breakdown: list[CountRow] = Field(default_factory=list)
    reporting_trend: list[CountRow] = Field(default_factory=list)
    top_co_reported_drugs: list[CountRow] = Field(default_factory=list)
    sample_reports: list[SampleReportMetadata] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)


class AggregateRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)
    event_term: str | None = Field(default=None, max_length=160)
    group_by: Literal["reaction", "seriousness", "year", "country", "sex", "co_reported_drug"]


class LabelSearchRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)
    event_term: str | None = Field(default=None, max_length=160)


class LabelRecord(BaseModel):
    set_id: str | None = None
    brand_name: list[str] = Field(default_factory=list)
    generic_name: list[str] = Field(default_factory=list)
    sections: dict[str, list[str]] = Field(default_factory=dict)
    matched_terms: list[str] = Field(default_factory=list)
    excerpts: list[str] = Field(default_factory=list)
    source: str = "openFDA drug label"


class LabelSearchResponse(BaseModel):
    drug_name: str
    event_term: str | None = None
    labels: list[LabelRecord] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class PubMedSearchRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)
    event_term: str = Field(min_length=1, max_length=160)
    limit: int = Field(default=10, ge=1, le=20)


class PubMedArticle(BaseModel):
    pmid: str
    title: str
    journal: str | None = None
    year: str | None = None
    abstract: str | None = None
    url: str


class PubMedSearchResponse(BaseModel):
    query: str
    articles: list[PubMedArticle] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class SignalRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)
    event_term: str = Field(min_length=1, max_length=160)


class SignalResponse(BaseModel):
    a: int
    b: int
    c: int
    d: int
    prr: float | None
    ror: float | None
    interpretation: str
    limitations: list[str]
    citations: list[SourceCitation] = Field(default_factory=list)


class BriefGenerateRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)
    event_term: str = Field(min_length=1, max_length=160)
    include_pubmed: bool = True
    include_label: bool = True
    include_signal_metrics: bool = True


class ReportExportRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)
    event_term: str = Field(min_length=1, max_length=160)
    date_from: str | None = None
    date_to: str | None = None
    sex: str | None = None
    age_bucket: str | None = None
    country: str | None = None
    seriousness: str | None = None

    @field_validator("date_from", "date_to", "sex", "age_bucket", "country", "seriousness")
    @classmethod
    def blank_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class BriefGenerateResponse(BaseModel):
    brief_markdown: str
    citations: list[SourceCitation]
    disclaimer: str = REQUIRED_MEDICAL_DISCLAIMER


class EvidenceAskRequest(BaseModel):
    drug_name: str = Field(min_length=1, max_length=120)
    event_term: str = Field(min_length=1, max_length=160)
    question: str = Field(min_length=1, max_length=600)
    include_openfda: bool = True
    include_label: bool = True
    include_pubmed: bool = True
    include_signal_metrics: bool = True


class EvidenceProviderMetadata(BaseModel):
    provider: str | None = None
    model: str | None = None
    embedding_model: str | None = None
    configured: bool = False


class EvidenceChunk(BaseModel):
    id: str
    source_type: str
    title: str
    text: str
    citation: SourceCitation
    score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceAskResponse(BaseModel):
    answer_markdown: str
    retrieved_chunks: list[EvidenceChunk] = Field(default_factory=list)
    citations: list[SourceCitation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    disclaimer: str = REQUIRED_MEDICAL_DISCLAIMER
    provider: EvidenceProviderMetadata


class EvidenceStatusResponse(BaseModel):
    enabled: bool
    ready: bool
    provider: EvidenceProviderMetadata
    provider_error: str | None = None
    vector_store_ready: bool
    vector_store_backend: str | None = None
    vector_store_error: str | None = None
    message: str
