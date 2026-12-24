import { Plus } from "lucide-react";

import type { FullProfile } from "@/lib/api/client";

const JOBS = 2;
// The level is a choice of its own, so "Senior Data Engineer" looks for data engineers.
const LEVEL = /^(?:junior|jr\.?|mid(?:-level)?|senior|sr\.?|lead|principal|staff|trainee|intern)\s+/i;

const same = (a: string, b: string) => a.toLocaleLowerCase() === b.toLocaleLowerCase();

function distinct(values: (string | null | undefined)[]): string[] {
  const found = values.map((value) => value?.trim() ?? "").filter(Boolean);
  return found.filter((value, index) => found.findIndex((other) => same(other, value)) === index);
}

/** What someone was in their latest jobs, and what they call themselves when it's short. */
export function titlesFrom(profile: FullProfile): string[] {
  const jobs = profile.items
    .filter((item) => item.kind === "experience")
    .sort((a, b) => Number(b.is_current) - Number(a.is_current) || (b.start_date ?? "").localeCompare(a.start_date ?? ""));
  const headline = profile.headline?.trim() ?? "";
  const short = headline.split(/\s+/).length <= 4 && !/[|,/&]| (?:at|and|with) /i.test(headline);
  return distinct([...jobs.slice(0, JOBS).map((job) => job.title), short ? headline : null].map((title) => title?.replace(LEVEL, "")));
}

/** Where they live, and remote work. */
export function placesFrom(profile: FullProfile): string[] {
  return distinct([profile.city, profile.country, "Remote"]);
}

/** Values to add with one press, for someone who fills this in for the first time. */
export function Suggestions({
  label,
  itemLabel,
  values,
  chosen,
  onAdd,
}: {
  label: string;
  itemLabel: string;
  values: string[];
  chosen: string[];
  onAdd: (value: string) => void;
}) {
  const left = values.filter((value) => !chosen.some((other) => same(other, value)));
  if (!left.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 pt-1" role="group" aria-label={`Suggestions for ${label}`}>
      <span className="text-xs text-fg-muted">From your CV:</span>
      {left.map((value) => (
        <button
          key={value}
          type="button"
          onClick={() => onAdd(value)}
          aria-label={`Add ${itemLabel} ${value}`}
          className="inline-flex items-center gap-1 rounded-full bg-surface px-2.5 py-1 text-sm text-fg-muted ring-1 ring-inset ring-line transition-colors hover:text-fg hover:ring-field"
        >
          <Plus className="size-3.5" aria-hidden="true" />
          {value}
        </button>
      ))}
    </div>
  );
}
