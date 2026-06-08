import { FormEvent } from "react";
import { CalendarDays, RotateCcw, Search, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export type QueryDraft = {
  drug: string;
  event: string;
  date_from: string;
  date_to: string;
  sex: string;
  age_bucket: string;
  country: string;
  seriousness: string;
};

type SearchFormProps = {
  value: QueryDraft;
  onChange: (next: QueryDraft) => void;
  onSubmit: () => void;
  onNormalize: () => void;
  onReset: () => void;
  normalizeLoading?: boolean;
};

export const emptyQueryDraft: QueryDraft = {
  drug: "",
  event: "",
  date_from: "",
  date_to: "",
  sex: "",
  age_bucket: "",
  country: "",
  seriousness: ""
};

export function SearchForm({
  value,
  onChange,
  onSubmit,
  onNormalize,
  onReset,
  normalizeLoading = false
}: SearchFormProps) {
  function update(key: keyof QueryDraft, next: string) {
    onChange({ ...value, [key]: next });
  }

  function submit(eventObj: FormEvent<HTMLFormElement>) {
    eventObj.preventDefault();
    onSubmit();
  }

  return (
    <form className="grid gap-4" onSubmit={submit} aria-label="Public adverse-event query">
      <div className="grid gap-3 xl:grid-cols-[1fr_1fr_auto_auto]">
        <label className="grid gap-1">
          <span className="field-label">Drug name</span>
          <Input
            value={value.drug}
            onChange={(e) => update("drug", e.target.value)}
            placeholder="Example: semaglutide"
            required
          />
        </label>
        <label className="grid gap-1">
          <span className="field-label">Adverse event</span>
          <Input
            value={value.event}
            onChange={(e) => update("event", e.target.value)}
            placeholder="Example adverse event: pancreatitis"
          />
        </label>
        <div className="flex items-end gap-2">
          <Button type="button" variant="secondary" className="w-full xl:w-auto" onClick={onNormalize} disabled={!value.drug.trim() || normalizeLoading}>
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            {normalizeLoading ? "Checking" : "Normalize"}
          </Button>
        </div>
        <div className="flex items-end gap-2">
          <Button type="submit" className="w-full xl:w-auto" disabled={!value.drug.trim()}>
            <Search className="h-4 w-4" aria-hidden="true" />
            Search
          </Button>
        </div>
      </div>
      <div className="filter-grid">
        <label className="grid gap-1">
          <span className="field-label">From</span>
          <div className="relative">
            <CalendarDays className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="pl-9"
              type="date"
              value={value.date_from}
              onChange={(e) => update("date_from", e.target.value)}
            />
          </div>
        </label>
        <label className="grid gap-1">
          <span className="field-label">To</span>
          <Input type="date" value={value.date_to} onChange={(e) => update("date_to", e.target.value)} />
        </label>
        <label className="grid gap-1">
          <span className="field-label">Sex</span>
          <select className="select-control" value={value.sex} onChange={(e) => update("sex", e.target.value)}>
            <option value="">Any</option>
            <option value="female">Female</option>
            <option value="male">Male</option>
            <option value="unknown">Unknown</option>
          </select>
        </label>
        <label className="grid gap-1">
          <span className="field-label">Age bucket</span>
          <select className="select-control" value={value.age_bucket} onChange={(e) => update("age_bucket", e.target.value)}>
            <option value="">Any</option>
            <option value="child">Child</option>
            <option value="adolescent">Adolescent</option>
            <option value="adult">Adult</option>
            <option value="elderly">Elderly</option>
          </select>
        </label>
        <label className="grid gap-1">
          <span className="field-label">Country</span>
          <Input
            value={value.country}
            onChange={(e) => update("country", e.target.value.toUpperCase())}
            placeholder="US"
            maxLength={2}
          />
        </label>
        <label className="grid gap-1">
          <span className="field-label">Seriousness</span>
          <select className="select-control" value={value.seriousness} onChange={(e) => update("seriousness", e.target.value)}>
            <option value="">Any</option>
            <option value="serious">Serious</option>
            <option value="non_serious">Non-serious</option>
          </select>
        </label>
        <div className="flex items-end">
          <Button type="button" variant="secondary" className="w-full" onClick={onReset}>
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            Reset
          </Button>
        </div>
      </div>
    </form>
  );
}
