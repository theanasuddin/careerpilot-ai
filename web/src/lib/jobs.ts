import type { JobSummary } from "@/lib/api/client";

export type WorkMode = "onsite" | "hybrid" | "remote";
export type EmploymentType = "full_time" | "part_time" | "contract" | "internship" | "thesis";

export const WORK_MODE_LABELS: Record<WorkMode, string> = {
  onsite: "On-site",
  hybrid: "Hybrid",
  remote: "Remote",
};

export const EMPLOYMENT_LABELS: Record<EmploymentType, string> = {
  full_time: "Full-time",
  part_time: "Part-time",
  contract: "Contract",
  internship: "Internship",
  thesis: "Thesis",
};

const LANGUAGE_NAMES: Record<string, string> = {
  en: "English",
  fi: "Finnish",
  sv: "Swedish",
  da: "Danish",
  no: "Norwegian",
  de: "German",
  et: "Estonian",
  fr: "French",
  nl: "Dutch",
  es: "Spanish",
  it: "Italian",
  pl: "Polish",
  pt: "Portuguese",
};

export const POSTED_OPTIONS = [
  { value: 1, label: "Past 24 hours" },
  { value: 7, label: "Past week" },
  { value: 30, label: "Past month" },
] as const;

/** What the Jobs page is showing. Kept in the address bar so it survives reloads and links. */
export type JobFilters = {
  q: string;
  country: string[];
  work_mode: WorkMode[];
  employment_type: EmploymentType[];
  company: string[];
  language: string[];
  posted_within: number | null;
};

export const NO_FILTERS: JobFilters = {
  q: "",
  country: [],
  work_mode: [],
  employment_type: [],
  company: [],
  language: [],
  posted_within: null,
};

function pick<T extends string>(values: string[], allowed: readonly T[]): T[] {
  return [...new Set(values)].filter((value): value is T => (allowed as readonly string[]).includes(value));
}

export function parseFilters(params: URLSearchParams): JobFilters {
  const posted = Number(params.get("posted"));
  return {
    q: (params.get("q") ?? "").slice(0, 200),
    country: [...new Set(params.getAll("country").map((code) => code.toUpperCase()))],
    work_mode: pick(params.getAll("mode"), Object.keys(WORK_MODE_LABELS) as WorkMode[]),
    employment_type: pick(params.getAll("type"), Object.keys(EMPLOYMENT_LABELS) as EmploymentType[]),
    company: [...new Set(params.getAll("company"))],
    language: [...new Set(params.getAll("lang"))],
    posted_within: POSTED_OPTIONS.some((option) => option.value === posted) ? posted : null,
  };
}

export function filtersToSearch(filters: JobFilters): string {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set("q", filters.q.trim());
  for (const code of filters.country) params.append("country", code);
  for (const mode of filters.work_mode) params.append("mode", mode);
  for (const type of filters.employment_type) params.append("type", type);
  for (const slug of filters.company) params.append("company", slug);
  for (const language of filters.language) params.append("lang", language);
  if (filters.posted_within) params.set("posted", String(filters.posted_within));
  const search = params.toString();
  return search ? `?${search}` : "";
}

export function activeFilterCount(filters: JobFilters): number {
  return (
    filters.country.length +
    filters.work_mode.length +
    filters.employment_type.length +
    filters.company.length +
    filters.language.length +
    (filters.posted_within ? 1 : 0)
  );
}

let regionNames: Intl.DisplayNames | undefined;

export function countryName(code: string): string {
  try {
    regionNames ??= new Intl.DisplayNames(["en"], { type: "region" });
    return regionNames.of(code) ?? code;
  } catch {
    return code;
  }
}

export function languageName(code: string): string {
  return LANGUAGE_NAMES[code] ?? code.toUpperCase();
}

type Place = Pick<JobSummary, "cities" | "countries" | "location_scope" | "location_text" | "work_mode">;

function listOf(items: string[], max: number): string {
  if (items.length <= max) return items.join(", ");
  return `${items.slice(0, max).join(", ")} and ${items.length - max} more`;
}

/** Where a job is, in a few words: "Helsinki, Espoo, Finland" or "Remote in Europe". */
export function placeLabel(job: Place): string {
  const countries = job.countries.map(countryName);
  if (job.cities.length) {
    const cities = listOf(job.cities, 2);
    return countries.length === 1 ? `${cities}, ${countries[0]}` : cities;
  }
  if (countries.length) return listOf(countries, 3);
  if (job.work_mode === "remote" && job.location_scope === "europe") return "Remote in Europe";
  if (job.work_mode === "remote" || job.location_scope === "global") return "Remote, anywhere";
  return job.location_text || "Location not given";
}

function sentenceList(items: string[]): string {
  return items.length < 2 ? (items[0] ?? "") : `${items.slice(0, -1).join(", ")} and ${items.at(-1)}`;
}

/** Every place, for when `placeLabel` had to shorten the list. Null when it didn't. */
export function allPlacesLabel(job: Place): string | null {
  if (job.cities.length > 2) return sentenceList(job.cities);
  if (!job.cities.length && job.countries.length > 3) return sentenceList(job.countries.map(countryName));
  return null;
}

const DAY = 24 * 60 * 60 * 1000;

/** "Today", "Yesterday", "5 days ago", or the date once it's over a month old. */
export function postedLabel(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const days = Math.floor((now.getTime() - date.getTime()) / DAY);
  if (days < 1) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 31) return `${days} days ago`;
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** The same, for the middle of a sentence: "today", "5 days ago", "on 4 Sept 2026". */
export function postedPhrase(iso: string, now: Date = new Date()): string {
  const label = postedLabel(iso, now);
  return /^\d/.test(label) && !label.endsWith("ago") ? `on ${label}` : label.toLowerCase();
}

/** "12 minutes ago" for the refresh note under the list. */
export function minutesAgoLabel(iso: string, now: Date = new Date()): string {
  const minutes = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return minutes === 1 ? "a minute ago" : `${minutes} minutes ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return hours === 1 ? "an hour ago" : `${hours} hours ago`;
  return postedPhrase(iso, now);
}
