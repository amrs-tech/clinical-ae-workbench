import type {
  AggregateRequest,
  AdverseEventSearchRequest,
  AdverseEventSearchResponse,
  BriefResponse,
  CountRow,
  DrugNormalizeResponse,
  EvidenceAskRequest,
  EvidenceAskResponse,
  EvidenceStatusResponse,
  LabelSearchResponse,
  PubMedSearchResponse,
  ReportExportRequest,
  SignalResponse
} from "@/lib/types";

function resolveApiBase() {
  const configuredBase = import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/+$/, "");
  if (configuredBase) {
    if (!import.meta.env.DEV && typeof window !== "undefined" && configuredBase === window.location.origin) {
      return { error: "VITE_API_BASE_URL points to the frontend URL. Set it to your deployed backend URL." };
    }
    return { base: configuredBase };
  }
  if (import.meta.env.DEV) return { base: "http://localhost:8000" };
  return { error: "VITE_API_BASE_URL is not configured. Set it to your deployed backend URL." };
}

const API_BASE = resolveApiBase();

function apiUrl(path: string) {
  if (API_BASE.error) throw new Error(API_BASE.error);
  return `${API_BASE.base}${path}`;
}

export function getApiBaseStatus() {
  return API_BASE;
}

function getErrorMessage(body: unknown, fallback: string) {
  if (!body || typeof body !== "object") return fallback;
  const record = body as Record<string, unknown>;
  if (typeof record.error === "string") return record.error;
  if (record.detail && typeof record.detail === "object" && !Array.isArray(record.detail)) {
    const detail = record.detail as Record<string, unknown>;
    if (typeof detail.error === "string") return detail.error;
  }
  if (typeof record.detail === "string") return record.detail;
  if (Array.isArray(record.detail)) return "The request was rejected. Check the query fields and try again.";
  return fallback;
}

async function postJson<T>(path: string, payload: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store",
    signal
  });
  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const body = await response.json();
      message = getErrorMessage(body, message);
    } catch {
      // Keep the status message when the server returns a non-JSON error.
    }
    throw new Error(message);
  }
  return response.json();
}

async function postBlob(path: string, payload: unknown): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(apiUrl(path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store"
  });
  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const body = await response.json();
      message = getErrorMessage(body, message);
    } catch {
      // Keep the status message when the server returns a non-JSON error.
    }
    throw new Error(message);
  }
  return {
    blob: await response.blob(),
    filename: getDownloadFilename(response.headers.get("content-disposition")) ?? "clinical-ae-report"
  };
}

function getDownloadFilename(contentDisposition: string | null) {
  const match = contentDisposition?.match(/filename="?([^";]+)"?/i);
  return match?.[1];
}

export async function health() {
  const response = await fetch(apiUrl("/health"), { cache: "no-store" });
  if (!response.ok) throw new Error(`Health check failed with ${response.status}`);
  return response.json();
}

export async function evidenceStatus() {
  const response = await fetch(apiUrl("/api/evidence/status"), { cache: "no-store" });
  if (!response.ok) throw new Error(`Evidence status check failed with ${response.status}`);
  return response.json() as Promise<EvidenceStatusResponse>;
}

export function normalizeDrug(payload: { drug_name: string }, signal?: AbortSignal) {
  return postJson<DrugNormalizeResponse>("/api/normalize-drug", payload, signal);
}

export function searchAdverseEvents(payload: AdverseEventSearchRequest, signal?: AbortSignal) {
  return postJson<AdverseEventSearchResponse>("/api/adverse-events/search", payload, signal);
}

export function aggregateAdverseEvents(payload: AggregateRequest, signal?: AbortSignal) {
  return postJson<CountRow[]>("/api/adverse-events/aggregate", payload, signal);
}

export function searchLabels(payload: { drug_name: string; event_term?: string | null }, signal?: AbortSignal) {
  return postJson<LabelSearchResponse>("/api/label/search", payload, signal);
}

export function searchPubMed(payload: { drug_name: string; event_term: string; limit?: number }, signal?: AbortSignal) {
  return postJson<PubMedSearchResponse>("/api/pubmed/search", payload, signal);
}

export function calculateSignal(payload: { drug_name: string; event_term: string }, signal?: AbortSignal) {
  return postJson<SignalResponse>("/api/signal/calculate", payload, signal);
}

export function generateBrief(payload: {
  drug_name: string;
  event_term: string;
  include_pubmed: boolean;
  include_label: boolean;
  include_signal_metrics: boolean;
}, signal?: AbortSignal) {
  return postJson<BriefResponse>("/api/brief/generate", payload, signal);
}

export function askEvidence(payload: EvidenceAskRequest, signal?: AbortSignal) {
  return postJson<EvidenceAskResponse>("/api/evidence/ask", payload, signal);
}

export function downloadReport(payload: ReportExportRequest, format: "excel" | "pdf") {
  return postBlob(`/api/reports/${format}`, payload);
}
