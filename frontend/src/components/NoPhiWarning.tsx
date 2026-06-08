import { ShieldAlert } from "lucide-react";

export function NoPhiWarning() {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-warning/60 bg-white/80 p-4 text-warning-foreground shadow-soft">
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-warning/25">
        <ShieldAlert className="h-5 w-5" aria-hidden="true" />
      </span>
      <div className="grid gap-1">
        <p className="font-semibold">No PHI/PII</p>
        <p className="text-sm">
          Do not enter or upload patient-identifying information. Use only public drug names, adverse-event terms, and
          aggregate filters.
        </p>
      </div>
    </div>
  );
}
