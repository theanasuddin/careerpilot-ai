import type { JobQuery, JobSummary } from "@/lib/api/client";
import { dateLabel, daysUntil, pastPhrase } from "@/lib/applications";
import type { Strength, Verdict } from "@/lib/match";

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

export type FinnishChoice = "not_asked" | "plus" | "needed";

const FINNISH_CHOICES: FinnishChoice[] = ["not_asked", "plus", "needed"];

export type JobKind = NonNullable<JobQuery["kind"]>[number];

const KINDS: JobKind[] = [
  "software",
  "data",
  "cloud",
  "security",
  "testing",
  "hardware",
  "solutions",
  "leading",
  "design",
  "business",
];

const FITS: Strength[] = ["strong", "possible", "weak"];
const VERDICTS: Verdict[] = ["good", "bad"];

export type JobSort = NonNullable<JobQuery["sort"]>;
export type Places = NonNullable<JobQuery["places"]>;

export const SORT_LABELS: Record<JobSort, string> = {
  fit: "Best fit",
  new: "Newest",
  search: "Closest to your words",
};

export const POSTED_OPTIONS = [
  { value: 1, label: "Past 24 hours" },
  { value: 7, label: "Past week" },
  { value: 30, label: "Past month" },
] as const;

/** The API takes no more words. */
export const LONGEST_SEARCH = 200;

/** What the Jobs page is showing. Kept in the address bar so it survives reloads and links. */
export type JobFilters = {
  q: string;
  country: string[];
  work_mode: WorkMode[];
  employment_type: EmploymentType[];
  company: string[];
  language: string[];
  finnish: FinnishChoice[];
  kind: JobKind[];
  fit: Strength[];
  feedback: Verdict[];
  /** By name. A job has to ask for all of them. Links on the Insights page set these two. */
  skill: string[];
  /** Only the jobs that the Insights page counts. */
  within_reach: boolean;
  posted_within: number | null;
  /** Only the jobs that came since this moment. The numbers beside saved searches link to them. */
  new_since: string | null;
  /** Null for the usual choice, which the person sets in Settings. */
  places: Places | null;
  /** Null for the usual order: closest to the words when searching, and best fit otherwise. */
  sort: JobSort | null;
};

export const NO_FILTERS: JobFilters = {
  q: "",
  country: [],
  work_mode: [],
  employment_type: [],
  company: [],
  language: [],
  finnish: [],
  kind: [],
  fit: [],
  feedback: [],
  skill: [],
  within_reach: false,
  posted_within: null,
  new_since: null,
  places: null,
  sort: null,
};

function pick<T extends string>(values: string[], allowed: readonly T[]): T[] {
  return [...new Set(values)].filter((value): value is T => (allowed as readonly string[]).includes(value));
}

export function parseFilters(params: URLSearchParams): JobFilters {
  const posted = Number(params.get("posted"));
  const since = Date.parse(params.get("since") ?? "");
  return {
    q: (params.get("q") ?? "").slice(0, LONGEST_SEARCH),
    country: [...new Set(params.getAll("country").map((code) => code.toUpperCase()))],
    work_mode: pick(params.getAll("mode"), Object.keys(WORK_MODE_LABELS) as WorkMode[]),
    employment_type: pick(params.getAll("type"), Object.keys(EMPLOYMENT_LABELS) as EmploymentType[]),
    company: [...new Set(params.getAll("company"))],
    language: [...new Set(params.getAll("lang"))],
    finnish: pick(params.getAll("finnish"), FINNISH_CHOICES),
    kind: pick(params.getAll("kind"), KINDS),
    fit: pick(params.getAll("fit"), FITS),
    feedback: pick(params.getAll("said"), VERDICTS),
    skill: [...new Set(params.getAll("skill").map((name) => name.trim()))].filter(Boolean).slice(0, 10),
    within_reach: params.get("reach") === "1",
    posted_within: POSTED_OPTIONS.some((option) => option.value === posted) ? posted : null,
    new_since: Number.isNaN(since) ? null : new Date(since).toISOString(),
    places: pick(params.getAll("places"), ["mine", "all"] as const)[0] ?? null,
    sort: pick(params.getAll("sort"), Object.keys(SORT_LABELS) as JobSort[])[0] ?? null,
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
  for (const choice of filters.finnish) params.append("finnish", choice);
  for (const kind of filters.kind) params.append("kind", kind);
  for (const fit of filters.fit) params.append("fit", fit);
  for (const verdict of filters.feedback) params.append("said", verdict);
  for (const name of filters.skill) params.append("skill", name);
  if (filters.within_reach) params.set("reach", "1");
  if (filters.posted_within) params.set("posted", String(filters.posted_within));
  if (filters.new_since) params.set("since", filters.new_since);
  if (filters.places) params.set("places", filters.places);
  if (filters.sort) params.set("sort", filters.sort);
  const search = params.toString();
  return search ? `?${search}` : "";
}

/** Places and order aren't counted: they have buttons of their own. */
export function activeFilterCount(filters: JobFilters): number {
  return (
    filters.country.length +
    filters.work_mode.length +
    filters.employment_type.length +
    filters.company.length +
    filters.language.length +
    filters.finnish.length +
    filters.kind.length +
    filters.fit.length +
    filters.feedback.length +
    filters.skill.length +
    (filters.within_reach ? 1 : 0) +
    (filters.posted_within ? 1 : 0) +
    (filters.new_since ? 1 : 0)
  );
}

/** Whether a job still belongs in a list, after what someone has just done with it. */
export function stillListed(job: Pick<JobSummary, "feedback">, filters: JobFilters): boolean {
  if (!filters.feedback.length) return job.feedback !== "bad";
  return job.feedback !== null && filters.feedback.includes(job.feedback);
}

/** A new job can push the others down a place while someone pages through the list. */
export function uniqueJobs<T extends Pick<JobSummary, "id">>(jobs: T[]): T[] {
  return [...new Map(jobs.map((job) => [job.id, job])).values()];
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

/** Some employers never take an ad down, because they always hire for it. */
const LONG_OPEN = 365;

/** "Today", "Yesterday", "5 days ago", or the date once it's over a month old. */
export function postedLabel(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const days = Math.floor((now.getTime() - date.getTime()) / DAY);
  if (days < 1) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 31) return `${days} days ago`;
  return date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** The same for an ad, which may have been open for years: "Open since June 2021". */
export function listedLabel(iso: string, now: Date = new Date()): string {
  const month = openSince(iso, now);
  return month ? `Open since ${month}` : postedLabel(iso, now);
}

/** "Closes today", "Closes in 4 days", "Closes on 15 Jan", or "Closed on 20 Dec". */
export function closingLabel(iso: string, now: Date = new Date()): string {
  const days = daysUntil(iso, now);
  if (days < 0) return `Closed ${pastPhrase(iso, now)}`;
  if (days < 2) return days ? "Closes tomorrow" : "Closes today";
  return days < 8 ? `Closes in ${days} days` : `Closes on ${dateLabel(iso, now)}`;
}

/** Whether to say so in amber: there are only a few days left, or none. */
export function closesSoon(iso: string, now: Date = new Date()): boolean {
  return daysUntil(iso, now) < 4;
}

/** "June 2021" for an ad that has been open for over a year, else null. */
export function openSince(iso: string, now: Date = new Date()): string | null {
  const date = new Date(iso);
  if (now.getTime() - date.getTime() < LONG_OPEN * DAY) return null;
  return date.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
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
