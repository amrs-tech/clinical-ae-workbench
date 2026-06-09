import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Activity,
  BarChart3,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Download,
  ExternalLink,
  FileText,
  FlaskConical,
  Layers3,
  Loader2,
  MessageSquare,
  Network,
  Quote,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Table2
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { DisclaimerBanner } from "@/components/DisclaimerBanner";
import { NoPhiWarning } from "@/components/NoPhiWarning";
import { SearchForm, emptyQueryDraft, type QueryDraft } from "@/components/SearchForm";
import { DistributionChart } from "@/components/Charts/DistributionChart";
import { TopEventsChart } from "@/components/Charts/TopEventsChart";
import { TrendChart } from "@/components/Charts/TrendChart";
import {
  aggregateAdverseEvents,
  askEvidence,
  calculateSignal,
  downloadReport,
  generateBrief,
  normalizeDrug,
  searchAdverseEvents,
  searchLabels,
  searchPubMed
} from "@/lib/api";
import { queryString } from "@/lib/utils";
import type {
  AdverseEventSearchRequest,
  AdverseEventSearchResponse,
  AggregateGroup,
  BriefResponse,
  Citation,
  CountRow,
  DrugNormalizeResponse,
  EvidenceAskResponse,
  LabelSearchResponse,
  PubMedSearchResponse,
  ReportExportRequest,
  SignalResponse
} from "@/lib/types";

export type WorkbenchTab = "results" | "aggregates" | "signal" | "labels" | "literature" | "brief" | "evidence";

const queryKeys: (keyof QueryDraft)[] = [
  "drug",
  "event",
  "date_from",
  "date_to",
  "sex",
  "age_bucket",
  "country",
  "seriousness"
];

const tabs: { id: WorkbenchTab; label: string; icon: typeof Activity; needsEvent?: boolean }[] = [
  { id: "results", label: "Results", icon: Activity },
  { id: "aggregates", label: "Aggregates", icon: BarChart3 },
  { id: "signal", label: "Signal", icon: Network, needsEvent: true },
  { id: "labels", label: "Labels", icon: FileText },
  { id: "literature", label: "Literature", icon: BookOpen, needsEvent: true },
  { id: "brief", label: "Brief", icon: ClipboardList, needsEvent: true },
  { id: "evidence", label: "Evidence Q&A", icon: MessageSquare, needsEvent: true }
];

const aggregateGroups: { id: AggregateGroup; label: string }[] = [
  { id: "reaction", label: "Reaction" },
  { id: "seriousness", label: "Seriousness" },
  { id: "year", label: "Year" },
  { id: "country", label: "Country" },
  { id: "sex", label: "Sex" },
  { id: "co_reported_drug", label: "Co-reported drug" }
];

export function Workbench() {
  const [searchParams, setSearchParams] = useSearchParams();
  const query = useMemo(() => queryFromParams(searchParams), [searchParams]);
  const activeTab = getTab(searchParams.get("tab"));
  const [draft, setDraft] = useState<QueryDraft>(query);
  const [normalizeState, setNormalizeState] = useState<AsyncState<DrugNormalizeResponse>>({ status: "idle" });

  useEffect(() => {
    setDraft(query);
  }, [query]);

  function commit(nextTab = activeTab, nextDraft = draft) {
    const params = new URLSearchParams(queryString(cleanQuery(nextDraft)));
    params.set("tab", nextTab);
    setSearchParams(params);
  }

  function switchTab(nextTab: WorkbenchTab) {
    commit(nextTab);
  }

  function resetQuery() {
    setDraft(emptyQueryDraft);
    setNormalizeState({ status: "idle" });
    const params = new URLSearchParams();
    params.set("tab", "results");
    setSearchParams(params);
  }

  async function checkNormalization() {
    const drug = draft.drug.trim();
    if (!drug) return;
    setNormalizeState({ status: "loading" });
    try {
      const data = await normalizeDrug({ drug_name: drug });
      setNormalizeState({ status: "success", data });
    } catch (error) {
      setNormalizeState({ status: "error", error: getMessage(error) });
    }
  }

  return (
    <div className="grid gap-5">
      <section className="console-hero">
        <div className="grid gap-5 xl:grid-cols-[0.92fr_1.08fr] xl:items-start">
          <div className="grid gap-4">
            <span className="soft-badge">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              Public data only
            </span>
            <div>
              <p className="field-label">Clinical console</p>
              <h1 className="mt-2 max-w-3xl text-3xl font-semibold leading-tight text-[hsl(var(--ink))] sm:text-4xl">
                Public adverse-event intelligence with cited evidence
              </h1>
              <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground sm:text-base">
                Search openFDA reports, compare FDA labels, retrieve PubMed context, calculate signal metrics, and
                generate a deterministic safety brief without collecting patient-identifying data.
              </p>
            </div>
            <div className="metric-strip">
              <HeroMetric icon={Activity} label="FAERS" value="Reports" />
              <HeroMetric icon={FileText} label="Labels" value="Sections" />
              <HeroMetric icon={BookOpen} label="PubMed" value="Abstracts" />
            </div>
          </div>
          <div className="query-card">
            <SearchForm
              value={draft}
              onChange={setDraft}
              onSubmit={() => commit()}
              onNormalize={checkNormalization}
              onReset={resetQuery}
              normalizeLoading={normalizeState.status === "loading"}
            />
            <NormalizeStatus state={normalizeState} />
          </div>
        </div>
      </section>

      <NoPhiWarning />

      <section className="workbench-shell">
        <aside className="workbench-tabs" aria-label="Workbench tools">
          {tabs.map(({ id, label, icon: Icon, needsEvent }) => {
            const disabled = needsEvent && !query.event;
            return (
              <button
                key={id}
                type="button"
                className={`workbench-tab ${activeTab === id ? "is-active" : ""}`}
                onClick={() => switchTab(id)}
                disabled={disabled && !query.drug}
                title={disabled ? "This view needs an adverse-event term" : label}
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                <span>{label}</span>
              </button>
            );
          })}
        </aside>
        <div className="workbench-content">
          <TabHeader query={query} activeTab={activeTab} />
          {activeTab === "results" && <ResultsPanel query={query} />}
          {activeTab === "aggregates" && <AggregatePanel query={query} />}
          {activeTab === "signal" && <SignalPanel query={query} />}
          {activeTab === "labels" && <LabelsPanel query={query} />}
          {activeTab === "literature" && <LiteraturePanel query={query} />}
          {activeTab === "brief" && <BriefPanel query={query} />}
          {activeTab === "evidence" && <EvidencePanel query={query} />}
        </div>
      </section>

      <DisclaimerBanner />
    </div>
  );
}

function ResultsPanel({ query }: { query: QueryDraft }) {
  const [state, setState] = useState<AsyncState<AdverseEventSearchResponse>>({ status: "idle" });
  const request = useMemo(() => toSearchRequest(query), [query]);
  const requestKey = JSON.stringify(request);

  useEffect(() => {
    if (!query.drug) {
      setState({ status: "idle" });
      return;
    }
    const controller = new AbortController();
    let active = true;
    setState({ status: "loading" });
    searchAdverseEvents(request, controller.signal)
      .then((data) => active && setState({ status: "success", data }))
      .catch((error) => {
        if (active && getMessage(error) !== "The operation was aborted.") {
          setState({ status: "error", error: getMessage(error) });
        }
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [query.drug, requestKey]);

  if (!query.drug) return <EmptyState title="Start with a drug name" text="Enter a public drug name to retrieve openFDA report summaries." />;
  if (state.status === "loading") return <LoadingState text="Fetching openFDA report summaries..." />;
  if (state.status === "error") return <ErrorState message={state.error} />;
  if (state.status !== "success") return null;

  const data = state.data;
  return (
    <div className="grid gap-4">
      <section className="data-grid">
        <Metric label="Total matching reports" value={data.total_matching_reports.toLocaleString()} />
        <Metric label="Normalized drug" value={data.normalized_drug_name ?? data.drug_name} />
        <Metric label="Event term" value={data.event_term ?? "All reported reactions"} />
      </section>
      <section className="chart-grid">
        <ChartPanel title="Top adverse events">
          <TopEventsChart data={data.top_reaction_terms} />
        </ChartPanel>
        <ChartPanel title="Reports over time">
          <TrendChart data={data.reporting_trend} />
        </ChartPanel>
        <ChartPanel title="Seriousness distribution">
          <DistributionChart data={data.seriousness_breakdown} />
        </ChartPanel>
        <ChartPanel title="Co-reported drugs">
          <TopEventsChart data={data.top_co_reported_drugs} />
        </ChartPanel>
      </section>
      <section className="panel grid gap-3 p-5">
        <SectionTitle icon={Table2} title="Sample report metadata" />
        <div className="grid gap-3">
          {data.sample_reports.map((report, index) => (
            <div key={report.safetyreportid ?? `${report.receivedate}-${index}`} className="report-row">
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs font-semibold text-muted-foreground">
                <span>ID: {report.safetyreportid ?? "Unavailable"}</span>
                <span>Date: {report.receivedate ?? "Unavailable"}</span>
                <span>Country: {report.occurcountry ?? "Unavailable"}</span>
                <span>Serious: {report.serious ?? "Unavailable"}</span>
              </div>
              <p className="mt-2 text-sm">Reactions: {report.reactions.join(", ") || "Unavailable"}</p>
              <p className="mt-1 text-sm text-muted-foreground">Drugs: {report.drugs.join(", ") || "Unavailable"}</p>
            </div>
          ))}
        </div>
      </section>
      <Limitations items={data.limitations} />
      <CitationPanel citations={data.citations} />
    </div>
  );
}

function AggregatePanel({ query }: { query: QueryDraft }) {
  const [group, setGroup] = useState<AggregateGroup>("reaction");
  const [state, setState] = useState<AsyncState<CountRow[]>>({ status: "idle" });

  useEffect(() => {
    if (!query.drug) {
      setState({ status: "idle" });
      return;
    }
    const controller = new AbortController();
    let active = true;
    setState({ status: "loading" });
    aggregateAdverseEvents(
      { drug_name: query.drug, event_term: query.event || null, group_by: group },
      controller.signal
    )
      .then((data) => active && setState({ status: "success", data }))
      .catch((error) => {
        if (active && getMessage(error) !== "The operation was aborted.") {
          setState({ status: "error", error: getMessage(error) });
        }
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [query.drug, query.event, group]);

  if (!query.drug) return <EmptyState title="Choose a drug first" text="Aggregates group public openFDA reports by a selected dimension." />;

  return (
    <div className="grid gap-4">
      <section className="panel grid gap-4 p-5">
        <SectionTitle icon={Layers3} title="Interactive aggregate grouping" />
        <div className="segmented-control" role="tablist" aria-label="Aggregate group">
          {aggregateGroups.map((item) => (
            <button
              key={item.id}
              type="button"
              className={group === item.id ? "is-active" : ""}
              onClick={() => setGroup(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">
          Aggregate endpoint uses the drug and optional event term. Additional filters are applied in the results search endpoint.
        </p>
      </section>
      {state.status === "loading" && <LoadingState text="Calculating aggregate counts..." />}
      {state.status === "error" && <ErrorState message={state.error} />}
      {state.status === "success" && (
        <>
          <ChartPanel title={`${aggregateGroups.find((item) => item.id === group)?.label ?? "Aggregate"} counts`}>
            {group === "year" ? <TrendChart data={state.data} /> : <TopEventsChart data={state.data} />}
          </ChartPanel>
          <CountTable rows={state.data} />
        </>
      )}
    </div>
  );
}

function SignalPanel({ query }: { query: QueryDraft }) {
  const [state, setState] = useState<AsyncState<SignalResponse>>({ status: "idle" });

  useEffect(() => {
    if (!query.drug || !query.event) {
      setState({ status: "idle" });
      return;
    }
    const controller = new AbortController();
    let active = true;
    setState({ status: "loading" });
    calculateSignal({ drug_name: query.drug, event_term: query.event }, controller.signal)
      .then((data) => active && setState({ status: "success", data }))
      .catch((error) => {
        if (active && getMessage(error) !== "The operation was aborted.") {
          setState({ status: "error", error: getMessage(error) });
        }
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [query.drug, query.event]);

  if (!query.drug || !query.event) {
    return <EmptyState title="Signal metrics need a drug and event" text="Enter both fields to calculate PRR and ROR." />;
  }
  if (state.status === "loading") return <LoadingState text="Calculating signal metrics..." />;
  if (state.status === "error") return <ErrorState message={state.error} />;
  if (state.status !== "success") return null;

  const data = state.data;
  const drug = query.drug;
  const event = query.event;
  return (
    <div className="grid gap-4">
      <section className="data-grid">
        <SignalSummaryMetric
          label="PRR"
          value={formatMetric(data.prr)}
          description={`Compares how often ${event} is reported with ${drug} versus other drugs.`}
        />
        <SignalSummaryMetric
          label="ROR"
          value={formatMetric(data.ror)}
          description={`Odds-style comparison of ${event} reports for ${drug} versus other drugs.`}
        />
        <SignalSummaryMetric
          label="Drug-event reports"
          value={data.a.toLocaleString()}
          description={`Public reports that mention both ${drug} and ${event}.`}
        />
      </section>
      <section className="panel grid gap-4 p-5">
        <div className="grid gap-2">
          <SectionTitle icon={FlaskConical} title="Signal count table" />
          <p className="text-sm leading-6 text-muted-foreground">
            These four counts form the 2x2 table used to calculate PRR and ROR. They are public report counts, not
            patient counts or incidence rates.
          </p>
        </div>
        <div className="signal-count-grid">
          <SignalCountCell
            code="A"
            label="Drug + event"
            value={data.a}
            description={`Reports mentioning both ${drug} and ${event}. This is the displayed case count.`}
          />
          <SignalCountCell
            code="B"
            label="Drug + other events"
            value={data.b}
            description={`Reports mentioning ${drug} with adverse events other than ${event}.`}
          />
          <SignalCountCell
            code="C"
            label="Other drugs + event"
            value={data.c}
            description={`Reports mentioning ${event} with drugs other than ${drug}.`}
          />
          <SignalCountCell
            code="D"
            label="Other drugs + other events"
            value={data.d}
            description={`Reports mentioning other drugs with other adverse events.`}
          />
        </div>
        <div className="signal-formula-grid">
          <div>
            <span>PRR formula</span>
            <strong>A / (A + B) compared with C / (C + D)</strong>
            <p>Higher values can suggest the event is reported proportionally more often for the selected drug.</p>
          </div>
          <div>
            <span>ROR formula</span>
            <strong>(A / B) compared with (C / D)</strong>
            <p>Higher values can suggest higher reporting odds, but still cannot prove causality.</p>
          </div>
        </div>
        <p className="rounded-md border border-border bg-muted/45 p-4 text-sm leading-6">{data.interpretation}</p>
      </section>
      <Limitations items={data.limitations} />
      <CitationPanel citations={data.citations} />
    </div>
  );
}

function SignalSummaryMetric({ label, value, description }: { label: string; value: string; description: string }) {
  return (
    <div className="panel p-4">
      <p className="field-label">{label}</p>
      <p className="mt-2 break-words text-2xl font-semibold">{value}</p>
      <p className="mt-2 text-sm leading-6 text-muted-foreground">{description}</p>
    </div>
  );
}

function SignalCountCell({
  code,
  label,
  value,
  description
}: {
  code: string;
  label: string;
  value: number;
  description: string;
}) {
  return (
    <div className="signal-count-cell">
      <div className="flex items-center gap-2">
        <span>{code}</span>
        <p>{label}</p>
      </div>
      <strong>{value.toLocaleString()}</strong>
      <p>{description}</p>
    </div>
  );
}

function LabelsPanel({ query }: { query: QueryDraft }) {
  const [state, setState] = useState<AsyncState<LabelSearchResponse>>({ status: "idle" });

  useEffect(() => {
    if (!query.drug) {
      setState({ status: "idle" });
      return;
    }
    const controller = new AbortController();
    let active = true;
    setState({ status: "loading" });
    searchLabels({ drug_name: query.drug, event_term: query.event || null }, controller.signal)
      .then((data) => active && setState({ status: "success", data }))
      .catch((error) => {
        if (active && getMessage(error) !== "The operation was aborted.") {
          setState({ status: "error", error: getMessage(error) });
        }
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [query.drug, query.event]);

  if (!query.drug) return <EmptyState title="Search labels by drug" text="Enter a public drug name to retrieve FDA label sections." />;
  if (state.status === "loading") return <LoadingState text="Retrieving FDA label sections..." />;
  if (state.status === "error") return <ErrorState message={state.error} />;
  if (state.status !== "success") return null;

  const data = state.data;
  return (
    <div className="grid gap-4">
      {data.labels.length === 0 && <EmptyState title="No labels returned" text="The public label endpoint did not return matching records." />}
      {data.labels.map((label, index) => (
        <section key={label.set_id ?? index} className="panel grid gap-4 p-5">
          <div className="flex flex-wrap items-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="text-lg font-semibold">
              {label.brand_name.join(", ") || label.generic_name.join(", ") || "Retrieved label"}
            </h2>
          </div>
          <p className="text-sm text-muted-foreground">
            Matched terms: {label.matched_terms.join(", ") || "Not clearly found in retrieved sections"}
          </p>
          {label.excerpts.length > 0 && (
            <div className="grid gap-2">
              {label.excerpts.map((excerpt) => (
                <blockquote key={excerpt} className="quote-block">{excerpt}</blockquote>
              ))}
            </div>
          )}
        </section>
      ))}
      <Limitations items={data.limitations} />
      <CitationPanel citations={data.citations} />
    </div>
  );
}

function LiteraturePanel({ query }: { query: QueryDraft }) {
  const [state, setState] = useState<AsyncState<PubMedSearchResponse>>({ status: "idle" });

  useEffect(() => {
    if (!query.drug || !query.event) {
      setState({ status: "idle" });
      return;
    }
    const controller = new AbortController();
    let active = true;
    setState({ status: "loading" });
    searchPubMed({ drug_name: query.drug, event_term: query.event, limit: 10 }, controller.signal)
      .then((data) => active && setState({ status: "success", data }))
      .catch((error) => {
        if (active && getMessage(error) !== "The operation was aborted.") {
          setState({ status: "error", error: getMessage(error) });
        }
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [query.drug, query.event]);

  if (!query.drug || !query.event) {
    return <EmptyState title="Literature retrieval needs a drug and event" text="Enter both fields to search PubMed abstracts." />;
  }
  if (state.status === "loading") return <LoadingState text="Searching PubMed abstracts..." />;
  if (state.status === "error") return <ErrorState message={state.error} />;
  if (state.status !== "success") return null;

  const data = state.data;
  return (
    <div className="grid gap-4">
      {data.articles.length === 0 && <EmptyState title="No abstracts returned" text="PubMed did not return abstracts for this query." />}
      {data.articles.map((article) => (
        <article key={article.pmid} className="panel literature-card p-5">
          <div className="literature-card-header">
            <div>
              <p className="field-label">PubMed article</p>
              <h2 className="article-title">{article.title || "Untitled PubMed record"}</h2>
            </div>
            <Button asChild variant="secondary" size="sm">
              <a href={article.url} target="_blank" rel="noreferrer">
                <ExternalLink className="h-4 w-4" aria-hidden="true" />
                Read full article
              </a>
            </Button>
          </div>
          <dl className="literature-meta">
            <div>
              <dt>PMID</dt>
              <dd>{article.pmid}</dd>
            </div>
            <div>
              <dt>Journal</dt>
              <dd>{article.journal ?? "Unavailable"}</dd>
            </div>
            <div>
              <dt>Year</dt>
              <dd>{article.year ?? "Unavailable"}</dd>
            </div>
          </dl>
          <p className="line-clamp-4 text-sm leading-6 text-muted-foreground">
            {article.abstract ?? "Abstract unavailable from retrieved PubMed response."}
          </p>
        </article>
      ))}
      <Limitations items={data.limitations} />
      <CitationPanel citations={data.citations} />
    </div>
  );
}

function BriefPanel({ query }: { query: QueryDraft }) {
  const [includePubMed, setIncludePubMed] = useState(true);
  const [includeLabel, setIncludeLabel] = useState(true);
  const [includeSignal, setIncludeSignal] = useState(true);
  const [state, setState] = useState<AsyncState<BriefResponse>>({ status: "idle" });

  useEffect(() => {
    if (!query.drug || !query.event) {
      setState({ status: "idle" });
      return;
    }
    const controller = new AbortController();
    let active = true;
    setState({ status: "loading" });
    generateBrief(
      {
        drug_name: query.drug,
        event_term: query.event,
        include_pubmed: includePubMed,
        include_label: includeLabel,
        include_signal_metrics: includeSignal
      },
      controller.signal
    )
      .then((data) => active && setState({ status: "success", data }))
      .catch((error) => {
        if (active && getMessage(error) !== "The operation was aborted.") {
          setState({ status: "error", error: getMessage(error) });
        }
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [query.drug, query.event, includePubMed, includeLabel, includeSignal]);

  if (!query.drug || !query.event) {
    return <EmptyState title="Brief generation needs a drug and event" text="Enter both fields to build a cited safety brief." />;
  }

  return (
    <div className="grid gap-4">
      <section className="panel grid gap-3 p-5">
        <SectionTitle icon={Sparkles} title="Brief inputs" />
        <div className="toggle-row">
          <label><input type="checkbox" checked={includePubMed} onChange={(e) => setIncludePubMed(e.target.checked)} /> PubMed</label>
          <label><input type="checkbox" checked={includeLabel} onChange={(e) => setIncludeLabel(e.target.checked)} /> FDA labels</label>
          <label><input type="checkbox" checked={includeSignal} onChange={(e) => setIncludeSignal(e.target.checked)} /> Signal metrics</label>
        </div>
      </section>
      {state.status === "loading" && <LoadingState text="Building deterministic cited brief..." />}
      {state.status === "error" && <ErrorState message={state.error} />}
      {state.status === "success" && (
        <>
          <section className="panel grid gap-4 p-5">
            <pre className="brief-output">{state.data.brief_markdown}</pre>
          </section>
          <CitationPanel citations={state.data.citations} />
        </>
      )}
    </div>
  );
}

function EvidencePanel({ query }: { query: QueryDraft }) {
  const [question, setQuestion] = useState("");
  const [includeOpenFda, setIncludeOpenFda] = useState(true);
  const [includePubMed, setIncludePubMed] = useState(true);
  const [includeLabel, setIncludeLabel] = useState(true);
  const [includeSignal, setIncludeSignal] = useState(true);
  const [state, setState] = useState<AsyncState<EvidenceAskResponse>>({ status: "idle" });

  useEffect(() => {
    setState({ status: "idle" });
  }, [query.drug, query.event]);

  async function submitEvidenceQuestion() {
    const nextQuestion = question.trim();
    if (!query.drug || !query.event || !nextQuestion) return;
    const controller = new AbortController();
    setState({ status: "loading" });
    try {
      const data = await askEvidence(
        {
          drug_name: query.drug,
          event_term: query.event,
          question: nextQuestion,
          include_openfda: includeOpenFda,
          include_label: includeLabel,
          include_pubmed: includePubMed,
          include_signal_metrics: includeSignal
        },
        controller.signal
      );
      setState({ status: "success", data });
    } catch (error) {
      setState({ status: "error", error: getMessage(error) });
    }
  }

  if (!query.drug || !query.event) {
    return <EmptyState title="Evidence Q&A needs a drug and event" text="Enter both fields to ask a cited question over retrieved evidence." />;
  }

  return (
    <div className="grid gap-4">
      <section className="panel grid gap-4 p-5">
        <SectionTitle icon={MessageSquare} title="Evidence question" />
        <textarea
          className="textarea-control"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Ask about the retrieved public evidence for this drug-event pair"
          rows={4}
          maxLength={600}
        />
        <div className="toggle-row">
          <label><input type="checkbox" checked={includeOpenFda} onChange={(e) => setIncludeOpenFda(e.target.checked)} /> openFDA</label>
          <label><input type="checkbox" checked={includePubMed} onChange={(e) => setIncludePubMed(e.target.checked)} /> PubMed</label>
          <label><input type="checkbox" checked={includeLabel} onChange={(e) => setIncludeLabel(e.target.checked)} /> FDA labels</label>
          <label><input type="checkbox" checked={includeSignal} onChange={(e) => setIncludeSignal(e.target.checked)} /> Signal metrics</label>
        </div>
        <div>
          <Button type="button" onClick={submitEvidenceQuestion} disabled={!question.trim() || state.status === "loading"}>
            {state.status === "loading" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <MessageSquare className="h-4 w-4" aria-hidden="true" />}
            Ask
          </Button>
        </div>
      </section>

      {state.status === "loading" && <LoadingState text="Retrieving evidence and generating a cited answer..." />}
      {state.status === "error" && <ErrorState message={state.error} />}
      {state.status === "success" && (
        <>
          <section className="panel grid gap-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <SectionTitle icon={MessageSquare} title="Answer" />
              <span className="soft-badge">
                {state.data.provider.configured
                  ? `${state.data.provider.provider ?? "provider"}`
                  : "Not configured"}
              </span>
            </div>
            <pre className="brief-output">{state.data.answer_markdown}</pre>
          </section>

          {state.data.retrieved_chunks.length > 0 && (
            <section className="panel grid gap-3 p-5">
              <SectionTitle icon={Quote} title="Retrieved evidence" />
              <div className="grid gap-3">
                {state.data.retrieved_chunks.map((chunk) => (
                  <article key={chunk.id} className="evidence-chunk">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="font-semibold">{chunk.title}</h3>
                      <span>{chunk.score === null || chunk.score === undefined ? chunk.source_type : `${chunk.source_type} - ${chunk.score.toFixed(2)}`}</span>
                    </div>
                    <p className="mt-2 text-sm leading-6 text-muted-foreground">{chunk.text}</p>
                  </article>
                ))}
              </div>
            </section>
          )}

          <Limitations items={state.data.limitations} />
          <CitationPanel citations={state.data.citations} />
        </>
      )}
    </div>
  );
}

function TabHeader({ query, activeTab }: { query: QueryDraft; activeTab: WorkbenchTab }) {
  const current = tabs.find((tab) => tab.id === activeTab) ?? tabs[0];
  return (
    <section className="panel flex flex-col gap-3 p-5 lg:flex-row lg:items-center lg:justify-between">
      <div>
        <p className="field-label">Active workspace</p>
        <h2 className="mt-2 text-xl font-semibold">{current.label}</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          {query.drug ? `${query.drug}${query.event ? ` + ${query.event}` : ""}` : "No active query yet"}
        </p>
      </div>
      <div className="workspace-actions">
        <div className="query-summary">
          {queryKeys.filter((key) => query[key]).map((key) => (
            <span key={key}>{key.replace("_", " ")}: {query[key]}</span>
          ))}
        </div>
        <ReportDownloadControls query={query} />
      </div>
    </section>
  );
}

function ReportDownloadControls({ query }: { query: QueryDraft }) {
  const [state, setState] = useState<"idle" | "excel" | "pdf">("idle");
  const [error, setError] = useState<string | null>(null);
  const canDownload = Boolean(query.drug.trim() && query.event.trim());

  if (!canDownload) return null;

  async function download(format: "excel" | "pdf") {
    setState(format);
    setError(null);
    try {
      const { blob, filename } = await downloadReport(toReportRequest(query), format);
      saveBlob(blob, filename);
    } catch (nextError) {
      setError(getMessage(nextError));
    } finally {
      setState("idle");
    }
  }

  return (
    <div className="report-downloads">
      <Button type="button" variant="secondary" size="sm" disabled={state !== "idle"} onClick={() => download("excel")}>
        <Download className="h-4 w-4" aria-hidden="true" />
        {state === "excel" ? "Preparing..." : "Excel"}
      </Button>
      <Button type="button" variant="secondary" size="sm" disabled={state !== "idle"} onClick={() => download("pdf")}>
        <Download className="h-4 w-4" aria-hidden="true" />
        {state === "pdf" ? "Preparing..." : "PDF"}
      </Button>
      {error && <span className="report-download-error">{error}</span>}
    </div>
  );
}

function NormalizeStatus({ state }: { state: AsyncState<DrugNormalizeResponse> }) {
  if (state.status === "idle") return null;
  if (state.status === "loading") {
    return (
      <div className="inline-status">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        Checking RxNorm normalization...
      </div>
    );
  }
  if (state.status === "error") return <div className="inline-error">{state.error}</div>;
  const rxnorm = state.data.rxnorm;
  return (
    <div className="normalize-result">
      <div>
        <p className="field-label">RxNorm check</p>
        <p className="font-semibold">{rxnorm.name ?? state.data.input}</p>
      </div>
      <div className="text-sm text-muted-foreground">
        RxCUI: {rxnorm.rxcui ?? "Unavailable"}
        {rxnorm.synonyms.length > 0 ? ` - ${rxnorm.synonyms.slice(0, 4).join(", ")}` : ""}
      </div>
    </div>
  );
}

function HeroMetric({ icon: Icon, label, value }: { icon: typeof Activity; label: string; value: string }) {
  return (
    <div className="metric-chip">
      <Icon className="mb-3 h-5 w-5 text-primary" aria-hidden="true" />
      <p className="field-label">{label}</p>
      <p className="mt-1 text-lg font-semibold">{value}</p>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="panel p-4">
      <p className="field-label">{label}</p>
      <p className="mt-2 break-words text-2xl font-semibold">{value}</p>
    </div>
  );
}

function ChartPanel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="panel grid content-start gap-3 p-5">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function CountTable({ rows }: { rows: CountRow[] }) {
  return (
    <section className="panel overflow-hidden">
      <div className="table-header">
        <span>Label</span>
        <span>Count</span>
      </div>
      {rows.map((row) => (
        <div key={row.label} className="table-row">
          <span>{row.label}</span>
          <strong>{row.count.toLocaleString()}</strong>
        </div>
      ))}
    </section>
  );
}

function Limitations({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <section className="panel grid gap-2 p-5">
      <SectionTitle icon={RefreshCw} title="Query limitations" />
      {items.map((item) => (
        <p key={item} className="text-sm leading-6 text-muted-foreground">{item}</p>
      ))}
    </section>
  );
}

function CitationPanel({ citations }: { citations: Citation[] }) {
  if (citations.length === 0) return null;
  return (
    <section className="panel grid gap-3 p-5">
      <SectionTitle icon={Quote} title="Citations" />
      <div className="citation-grid">
        {citations.map((citation, index) => (
          <a key={`${citation.type}-${citation.url}-${index}`} href={citation.url} target="_blank" rel="noreferrer">
            <span>{citation.type}</span>
            <strong>{citation.title}</strong>
          </a>
        ))}
      </div>
    </section>
  );
}

function SectionTitle({ icon: Icon, title }: { icon: typeof Activity; title: string }) {
  return (
    <h2 className="flex items-center gap-2 text-lg font-semibold">
      <Icon className="h-5 w-5 text-primary" aria-hidden="true" />
      {title}
    </h2>
  );
}

function LoadingState({ text }: { text: string }) {
  return (
    <div className="panel flex items-center gap-3 p-5 text-muted-foreground" aria-live="polite" aria-busy="true">
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
      {text}
    </div>
  );
}

function ErrorState({ message }: { message: string }) {
  return <div className="error-box">{message}</div>;
}

function EmptyState({ title, text }: { title: string; text: string }) {
  return (
    <div className="empty-state">
      <p className="font-semibold">{title}</p>
      <p className="mt-1 text-sm text-muted-foreground">{text}</p>
    </div>
  );
}

type AsyncState<T> =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; error: string }
  | { status: "success"; data: T };

function getTab(value: string | null): WorkbenchTab {
  return tabs.some((tab) => tab.id === value) ? (value as WorkbenchTab) : "results";
}

function queryFromParams(params: URLSearchParams): QueryDraft {
  const next = { ...emptyQueryDraft };
  queryKeys.forEach((key) => {
    next[key] = params.get(key) ?? "";
  });
  return next;
}

function cleanQuery(query: QueryDraft) {
  return Object.fromEntries(
    queryKeys.map((key) => [key, query[key].trim()]).filter(([, value]) => Boolean(value))
  ) as Record<string, string>;
}

function toSearchRequest(query: QueryDraft): AdverseEventSearchRequest {
  return {
    drug_name: query.drug,
    event_term: query.event || null,
    date_from: query.date_from || null,
    date_to: query.date_to || null,
    sex: query.sex || null,
    age_bucket: query.age_bucket || null,
    country: query.country || null,
    seriousness: query.seriousness || null
  };
}

function toReportRequest(query: QueryDraft): ReportExportRequest {
  return {
    drug_name: query.drug,
    event_term: query.event,
    date_from: query.date_from || null,
    date_to: query.date_to || null,
    sex: query.sex || null,
    age_bucket: query.age_bucket || null,
    country: query.country || null,
    seriousness: query.seriousness || null
  };
}

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function formatMetric(value: number | null) {
  return value === null ? "Unavailable" : value.toFixed(2);
}

function getMessage(error: unknown) {
  if (error instanceof DOMException && error.name === "AbortError") return "The operation was aborted.";
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}
