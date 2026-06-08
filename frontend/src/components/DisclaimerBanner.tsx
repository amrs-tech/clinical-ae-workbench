import { AlertTriangle } from "lucide-react";

export function DisclaimerBanner() {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-border bg-white/82 p-4 text-sm leading-6 text-muted-foreground shadow-soft">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-accent/10">
        <AlertTriangle className="h-5 w-5 text-accent" aria-hidden="true" />
      </span>
      <p>
        FAERS/openFDA reports are spontaneous reports and do not prove causality. Counts are not incidence rates because
        total drug exposure is unknown. Reports may be incomplete, duplicated, biased, or confounded. This tool is for
        research and education, not medical advice. Consult a qualified clinician for medical decisions.
      </p>
    </div>
  );
}
