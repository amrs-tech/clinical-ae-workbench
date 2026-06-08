"use client";

import { useEffect, useState } from "react";
import { Activity, Loader2 } from "lucide-react";
import { evidenceStatus, getApiBaseStatus, health } from "@/lib/api";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";
import type { EvidenceStatusResponse } from "@/lib/types";

export function ApiStatusPanel() {
  const apiBase = getApiBaseStatus();
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [evidence, setEvidence] = useState<EvidenceStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [evidenceError, setEvidenceError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [evidenceLoading, setEvidenceLoading] = useState(true);

  useEffect(() => {
    health()
      .then(setStatus)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
    evidenceStatus()
      .then(setEvidence)
      .catch((err: Error) => setEvidenceError(err.message))
      .finally(() => setEvidenceLoading(false));
  }, []);

  return (
    <div className="grid gap-5">
      <section className="panel grid gap-4 p-5">
        <div className="flex items-center gap-2">
          <Activity className="h-5 w-5 text-primary" aria-hidden="true" />
          <div>
            <p className="field-label">Developer API status</p>
            <h1 className="mt-2 text-2xl font-semibold">Backend health</h1>
          </div>
        </div>
        <div className="rounded-lg border border-border bg-muted/45 p-4 text-sm">
          <p className="field-label">Configured API base</p>
          <p className="mt-2 break-all font-mono">
            {"base" in apiBase ? apiBase.base : apiBase.error}
          </p>
        </div>
        {loading && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Checking backend...
          </p>
        )}
        {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}
        {status && <pre className="rounded-lg bg-muted p-4 text-sm">{JSON.stringify(status, null, 2)}</pre>}
      </section>
      <section className="panel grid gap-4 p-5">
        <div className="flex items-center gap-2">
          <Activity className="h-5 w-5 text-primary" aria-hidden="true" />
          <div>
            <p className="field-label">Evidence Q&A status</p>
            <h2 className="mt-2 text-xl font-semibold">Provider and vector search</h2>
          </div>
        </div>
        {evidenceLoading && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Checking Evidence Q&A...
          </p>
        )}
        {evidenceError && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">{evidenceError}</div>
        )}
        {evidence && <pre className="rounded-lg bg-muted p-4 text-sm">{JSON.stringify(evidence, null, 2)}</pre>}
      </section>
      <DisclaimerBanner />
    </div>
  );
}
