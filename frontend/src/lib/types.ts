export type CountRow = {
  label: string;
  count: number;
};

export type AggregateGroup =
  | "reaction"
  | "seriousness"
  | "year"
  | "country"
  | "sex"
  | "co_reported_drug";

export type Citation = {
  type: "openFDA_event" | "openFDA_label" | "PubMed";
  title: string;
  url: string;
  metadata: Record<string, unknown>;
};

export type SampleReportMetadata = {
  safetyreportid?: string | null;
  receivedate?: string | null;
  occurcountry?: string | null;
  serious?: string | null;
  reactions: string[];
  drugs: string[];
};

export type AdverseEventSearchRequest = {
  drug_name: string;
  event_term?: string | null;
  date_from?: string | null;
  date_to?: string | null;
  sex?: string | null;
  age_bucket?: string | null;
  country?: string | null;
  seriousness?: string | null;
};

export type AggregateRequest = {
  drug_name: string;
  event_term?: string | null;
  group_by: AggregateGroup;
};

export type DrugNormalizeResponse = {
  input: string;
  rxnorm: {
    rxcui?: string | null;
    name?: string | null;
    synonyms: string[];
  };
};

export type AdverseEventSearchResponse = {
  drug_name: string;
  normalized_drug_name?: string | null;
  event_term?: string | null;
  total_matching_reports: number;
  top_reaction_terms: CountRow[];
  seriousness_breakdown: CountRow[];
  outcome_breakdown: CountRow[];
  reporting_trend: CountRow[];
  top_co_reported_drugs: CountRow[];
  sample_reports: SampleReportMetadata[];
  limitations: string[];
  citations: Citation[];
};

export type LabelRecord = {
  set_id?: string | null;
  brand_name: string[];
  generic_name: string[];
  sections: Record<string, string[]>;
  matched_terms: string[];
  excerpts: string[];
  source: string;
};

export type LabelSearchResponse = {
  drug_name: string;
  event_term?: string | null;
  labels: LabelRecord[];
  citations: Citation[];
  limitations: string[];
};

export type PubMedArticle = {
  pmid: string;
  title: string;
  journal?: string | null;
  year?: string | null;
  abstract?: string | null;
  url: string;
};

export type PubMedSearchResponse = {
  query: string;
  articles: PubMedArticle[];
  citations: Citation[];
  limitations: string[];
};

export type SignalResponse = {
  a: number;
  b: number;
  c: number;
  d: number;
  prr: number | null;
  ror: number | null;
  interpretation: string;
  limitations: string[];
  citations: Citation[];
};

export type BriefResponse = {
  brief_markdown: string;
  citations: Citation[];
  disclaimer: string;
};

export type ReportExportRequest = {
  drug_name: string;
  event_term: string;
  date_from?: string | null;
  date_to?: string | null;
  sex?: string | null;
  age_bucket?: string | null;
  country?: string | null;
  seriousness?: string | null;
};

export type EvidenceAskRequest = {
  drug_name: string;
  event_term: string;
  question: string;
  include_openfda: boolean;
  include_label: boolean;
  include_pubmed: boolean;
  include_signal_metrics: boolean;
};

export type EvidenceProviderMetadata = {
  provider?: string | null;
  model?: string | null;
  embedding_model?: string | null;
  configured: boolean;
};

export type EvidenceChunk = {
  id: string;
  source_type: string;
  title: string;
  text: string;
  citation: Citation;
  score?: number | null;
  metadata: Record<string, unknown>;
};

export type EvidenceAskResponse = {
  answer_markdown: string;
  retrieved_chunks: EvidenceChunk[];
  citations: Citation[];
  limitations: string[];
  disclaimer: string;
  provider: EvidenceProviderMetadata;
};

export type EvidenceStatusResponse = {
  enabled: boolean;
  ready: boolean;
  provider: EvidenceProviderMetadata;
  provider_error?: string | null;
  vector_store_ready: boolean;
  vector_store_backend?: string | null;
  vector_store_error?: string | null;
  message: string;
};
