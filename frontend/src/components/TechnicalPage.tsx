import {
  BookOpenCheck,
  BrainCircuit,
  DatabaseZap,
  FileSearch,
  FileText,
  Network,
  ShieldCheck,
  Workflow
} from "lucide-react";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";
import { NoPhiWarning } from "@/components/NoPhiWarning";

export function TechnicalPage() {
  return (
    <div className="grid gap-5">
      <section className="console-hero">
        <div className="grid gap-4">
          <span className="soft-badge">
            <Workflow className="h-4 w-4" aria-hidden="true" />
            Technical overview
          </span>
          <div>
            <p className="field-label">How the app works</p>
            <h1 className="mt-2 max-w-4xl text-3xl font-semibold leading-tight text-[hsl(var(--ink))] sm:text-4xl">
              Public drug-safety retrieval, aggregation, label comparison, and controlled Evidence Q&A
            </h1>
            <p className="mt-3 max-w-4xl text-sm leading-6 text-muted-foreground sm:text-base">
              This application is a no-PHI public-data pharmacovigilance console. It retrieves public evidence from
              openFDA, FDA label records, RxNorm, and PubMed, then presents charts, tables, signal metrics, citations,
              a deterministic safety brief, and controlled LLM Evidence Q&A when a provider key is configured.
            </p>
          </div>
        </div>
      </section>

      <NoPhiWarning />

      <section className="data-grid">
        <AnswerCard
          icon={BrainCircuit}
          title="Is an LLM used?"
          answer="Only in the optional Evidence Q&A tab."
          text="OpenAI is the primary provider. Gemini is used only when the OpenAI key is empty and a Gemini key is present. Existing dashboard, retrieval, signal, label, literature, and deterministic brief flows do not call an LLM."
        />
        <AnswerCard
          icon={Network}
          title="Is this RAG?"
          answer="Evidence Q&A uses controlled vector RAG."
          text="Retrieved public evidence is chunked, embedded, stored in local Postgres pgvector, filtered by the active query, and passed to the selected LLM only after vector search."
        />
        <AnswerCard
          icon={ShieldCheck}
          title="Does it handle patient data?"
          answer="No. It is public-data only."
          text="The backend runs a PII guard before public API calls and rejects obvious patient-identifying patterns. The app is not designed for uploads, records, diagnosis, treatment, or patient-specific risk conclusions."
        />
      </section>

      <section className="panel grid gap-5 p-5 md:p-6">
        <SectionTitle icon={DatabaseZap} title="Data Sources Used" />
        <div className="technical-grid">
          <SourceCard
            title="openFDA Drug Adverse Event API"
            purpose="FAERS public adverse-event reports."
            details="Used for total matching report counts, top reaction terms, seriousness distribution, outcomes, report trends, co-reported drugs, sample report metadata, aggregate grouping, and disproportionality signal counts."
          />
          <SourceCard
            title="openFDA Drug Label API"
            purpose="Public FDA label/SPL sections."
            details="Used to retrieve label sections such as boxed warnings, warnings, adverse reactions, contraindications, and drug interactions, then search those sections for the requested adverse-event term and simple synonym hints."
          />
          <SourceCard
            title="RxNorm API"
            purpose="Drug-name normalization."
            details="Used before openFDA searches to normalize a user-entered drug name when possible. If RxNorm fails, the app falls back to the trimmed original drug name."
          />
          <SourceCard
            title="PubMed E-utilities"
            purpose="Supporting literature context."
            details="Used to search title/abstract fields for the drug plus adverse-event term, then display PMIDs, titles, journals, years, abstracts, URLs, and citations."
          />
          <SourceCard
            title="Postgres pgvector"
            purpose="Controlled local vector search."
            details="Used by Evidence Q&A to store public evidence chunks and embeddings, filter them by the active drug-event query, and retrieve the most relevant chunks before answer generation."
          />
          <SourceCard
            title="OpenAI or Gemini"
            purpose="Optional Evidence Q&A generation."
            details="OpenAI is selected first when configured. Gemini is selected only when the OpenAI key is empty and a Gemini key exists. Provider responses are validated and internal chunk identifiers are removed from user-facing answers."
          />
        </div>
      </section>

      <section className="panel grid gap-5 p-5 md:p-6">
        <SectionTitle icon={FileSearch} title="Runtime Flow" />
        <ol className="flow-list">
          <li>
            <strong>User enters a public query.</strong>
            Drug, adverse-event term, date range, sex, age bucket, country, and seriousness filters are kept in the URL
            so links are shareable and reload-safe.
          </li>
          <li>
            <strong>The backend checks for PHI/PII.</strong>
            Obvious identifiers are rejected before external public-data calls.
          </li>
          <li>
            <strong>Drug names are normalized.</strong>
            RxNorm is consulted to improve the openFDA query term.
          </li>
          <li>
            <strong>openFDA event searches are built.</strong>
            The backend maps filters to openFDA fields such as medicinal product, MedDRA reaction term, received date,
            country, sex, age group, and seriousness.
          </li>
          <li>
            <strong>Results are aggregated and cited.</strong>
            Counts, charts, samples, signal metrics, labels, PubMed articles, limitations, and source citations are
            returned to the React workbench.
          </li>
          <li>
            <strong>The brief is rendered deterministically.</strong>
            It combines retrieved counts, label matches, PubMed article summaries, signal metrics, limitations, and
            citations without calling an LLM.
          </li>
          <li>
            <strong>Evidence Q&A is optional and citation-bound.</strong>
            If configured, it creates public evidence chunks, embeds them, stores them in pgvector, retrieves chunks
            for the active query, and asks the selected LLM provider to answer only from those chunks.
          </li>
          <li>
            <strong>Internal chunk IDs stay internal.</strong>
            The model receives chunk identifiers for grounding, but user-facing answers are sanitized so raw references
            such as bracketed chunk IDs are not shown. Citations and retrieved evidence remain visible in separate UI
            sections.
          </li>
        </ol>
      </section>

      <section className="data-grid">
        <CapabilityCard
          icon={FileText}
          title="FDA Label Handling"
          text="The label service queries generic and brand names in openFDA label records, extracts key safety sections, searches for the adverse-event term, and shows matched excerpts with source citations."
        />
        <CapabilityCard
          icon={Network}
          title="Signal Metrics"
          text="The signal tab calculates PRR and ROR from public openFDA report-count queries. These are exploratory reporting-signal metrics, not causality or incidence estimates."
        />
        <CapabilityCard
          icon={BookOpenCheck}
          title="Cited Evidence"
          text="Every major retrieval path returns citations. Evidence Q&A keeps citations and retrieved chunks separate from the generated answer so users can inspect source material without seeing internal chunk IDs in prose."
        />
      </section>

      <DisclaimerBanner />
    </div>
  );
}

function SectionTitle({ icon: Icon, title }: { icon: typeof Workflow; title: string }) {
  return (
    <h2 className="flex items-center gap-2 text-lg font-semibold">
      <Icon className="h-5 w-5 text-primary" aria-hidden="true" />
      {title}
    </h2>
  );
}

function AnswerCard({
  icon: Icon,
  title,
  answer,
  text
}: {
  icon: typeof Workflow;
  title: string;
  answer: string;
  text: string;
}) {
  return (
    <div className="panel p-5">
      <Icon className="h-5 w-5 text-primary" aria-hidden="true" />
      <p className="mt-3 field-label">{title}</p>
      <h2 className="mt-2 text-xl font-semibold">{answer}</h2>
      <p className="mt-3 text-sm leading-6 text-muted-foreground">{text}</p>
    </div>
  );
}

function SourceCard({ title, purpose, details }: { title: string; purpose: string; details: string }) {
  return (
    <div className="mini-card">
      <h3 className="font-semibold">{title}</h3>
      <p className="mt-2 text-sm font-semibold text-primary">{purpose}</p>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">{details}</p>
    </div>
  );
}

function CapabilityCard({ icon: Icon, title, text }: { icon: typeof Workflow; title: string; text: string }) {
  return (
    <div className="mini-card">
      <Icon className="h-5 w-5 text-primary" aria-hidden="true" />
      <h2 className="mt-3 font-semibold">{title}</h2>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">{text}</p>
    </div>
  );
}
