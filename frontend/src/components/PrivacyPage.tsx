import { Database, ShieldCheck, ShieldX } from "lucide-react";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";
import { NoPhiWarning } from "@/components/NoPhiWarning";

export function PrivacyPage() {
  return (
    <div className="grid gap-5">
      <NoPhiWarning />
      <section className="panel grid gap-5 p-5 md:p-6">
        <div>
          <p className="field-label">Privacy and safety policy</p>
          <h1 className="mt-2 text-2xl font-semibold">Designed for public data only</h1>
          <p className="mt-3 max-w-4xl text-sm leading-6 text-muted-foreground">
            This console rejects obvious PHI/PII patterns before public API calls and does not include patient uploads,
            patient profiles, clinical records, or messaging features.
          </p>
        </div>
        <div className="data-grid">
          <PolicyCard
            icon={ShieldX}
            title="Not Accepted"
            text="Patient names, dates of birth, addresses, phone numbers, emails, MRNs, insurance IDs, Aadhaar numbers, SSNs, hospital IDs, and exact clinical record details."
          />
          <PolicyCard
            icon={ShieldCheck}
            title="Accepted"
            text="Non-identifying public-data queries such as drug names, adverse-event terms, aggregate filters, years, country codes, and seriousness filters."
          />
          <PolicyCard
            icon={Database}
            title="Stored Analytics"
            text="Only non-identifying query analytics and aggregate result metadata are intended for persistence. Rejected PII-like raw text must not be persisted."
          />
        </div>
      </section>
      <DisclaimerBanner />
    </div>
  );
}

function PolicyCard({ icon: Icon, title, text }: { icon: typeof ShieldCheck; title: string; text: string }) {
  return (
    <div className="mini-card">
      <Icon className="h-5 w-5 text-primary" aria-hidden="true" />
      <h2 className="mt-3 font-semibold">{title}</h2>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">{text}</p>
    </div>
  );
}
