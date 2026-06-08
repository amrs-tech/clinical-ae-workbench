import { Ban, CheckCircle2 } from "lucide-react";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";

export function SafetyPage() {
  return (
    <div className="grid gap-5">
      <section className="panel grid gap-5 p-5 md:p-6">
        <div>
          <p className="field-label">Medical safety boundaries</p>
          <h1 className="mt-2 text-2xl font-semibold">Research and education, not medical advice</h1>
        </div>
        <div className="data-grid">
          <BoundaryCard
            icon={CheckCircle2}
            title="Allowed Language"
            text="Reported association, potential signal, co-reported event, mentioned in public adverse-event reports, and listed or not clearly found in retrieved FDA label sections."
          />
          <BoundaryCard
            icon={Ban}
            title="Blocked Claims"
            text="Diagnosis, treatment recommendations, dosage recommendations, emergency triage decisions, patient-specific risk conclusions, and causality conclusions."
          />
        </div>
      </section>
      <DisclaimerBanner />
    </div>
  );
}

function BoundaryCard({ icon: Icon, title, text }: { icon: typeof CheckCircle2; title: string; text: string }) {
  return (
    <div className="mini-card">
      <Icon className="h-5 w-5 text-primary" aria-hidden="true" />
      <h2 className="mt-3 font-semibold">{title}</h2>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">{text}</p>
    </div>
  );
}
