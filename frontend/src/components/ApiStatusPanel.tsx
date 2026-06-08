"use client";

import { useEffect, useState } from "react";
import { Activity, Loader2 } from "lucide-react";
import { health } from "@/lib/api";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";

export function ApiStatusPanel() {
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    health()
      .then(setStatus)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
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
        {loading && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Checking backend...
          </p>
        )}
        {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}
        {status && <pre className="rounded-lg bg-muted p-4 text-sm">{JSON.stringify(status, null, 2)}</pre>}
      </section>
      <DisclaimerBanner />
    </div>
  );
}
