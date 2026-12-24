import type { JobFilterOptions, SavedSearch } from "@/lib/api/client";
import { dateLabel, daysUntil, isoDay } from "@/lib/applications";
import {
  countryName,
  EMPLOYMENT_LABELS,
  filtersToSearch,
  type FinnishChoice,
  type JobFilters,
  NO_FILTERS,
  POSTED_OPTIONS,
  WORK_MODE_LABELS,
} from "@/lib/jobs";

type Search = SavedSearch["filters"];

/** What to keep of the filters. The API leaves `new_since` out, which isn't part of a search. */
export function toSearch(filters: JobFilters): Search {
  return { ...filters, q: filters.q.trim() || null };
}

export function fromSearch(search: Search): JobFilters {
  return {
    ...search,
    q: search.q ?? "",
    posted_within: search.posted_within ?? null,
    places: search.places ?? null,
    sort: search.sort ?? null,
    new_since: null,
  };
}

/** Where a search is on the Jobs page, or only what's new in it. */
export function searchHref(search: SavedSearch, only?: "new"): string {
  const filters = fromSearch(search.filters);
  return `/jobs${filtersToSearch(only ? { ...filters, new_since: search.looked_at } : filters)}`;
}

// The order of the list doesn't make it another search, nor does looking at the new ones only.
const PARTS = (Object.keys(NO_FILTERS) as (keyof JobFilters)[]).filter(
  (part) => part !== "sort" && part !== "new_since",
);

function keyOf(filters: JobFilters): string {
  const values = PARTS.map((part) => {
    const value = filters[part];
    if (Array.isArray(value)) return [...value].sort();
    return typeof value === "string" ? value.trim().toLowerCase() : value;
  });
  return JSON.stringify(values);
}

export function isSameSearch(one: JobFilters, other: JobFilters): boolean {
  return keyOf(one) === keyOf(other);
}

/** The saved search that someone is looking at, if it's one. */
export function searchFor(filters: JobFilters, searches: SavedSearch[]): SavedSearch | undefined {
  return searches.find((search) => isSameSearch(filters, fromSearch(search.filters)));
}

const FINNISH: Record<FinnishChoice, string> = {
  not_asked: "no Finnish needed",
  plus: "Finnish a plus",
  needed: "Finnish needed",
};

export const MAX_NAME = 60;

/** "Finland", "Finland and Sweden" or "4 countries". */
const few = (names: string[], many: string) =>
  names.length < 3 ? names.join(" and ") : `${names.length} ${many}`;

const filled = (parts: string[], between: string) => parts.filter(Boolean).join(between);

/** A name for a search, made of its filters: "Python in Finland, no Finnish needed". */
export function suggestName(filters: JobFilters, options?: JobFilterOptions): string {
  const label = (from: "kinds" | "companies" | "languages", value: string) =>
    options?.[from].find((option) => option.value === value)?.label ?? value;
  const { country, company, language } = filters;
  const posted = POSTED_OPTIONS.find((option) => option.value === filters.posted_within);
  const what = [
    filters.q.trim(),
    ...filters.kind.map((kind) => label("kinds", kind)),
    ...filters.skill,
    ...filters.work_mode.map((mode) => WORK_MODE_LABELS[mode].toLowerCase()),
    ...filters.employment_type.map((type) => EMPLOYMENT_LABELS[type].toLowerCase()),
    filters.fit.length ? `${filters.fit.join(" and ")} matches` : "",
  ];
  const where = [
    country.length ? `in ${few(country.map(countryName), "countries")}` : "",
    company.length ? `at ${few(company.map((slug) => label("companies", slug)), "employers")}` : "",
  ];
  const place = filled(where, " ");
  const name = filled(
    [
      filled([filled(what, ", ") || (place && "jobs"), place], " "),
      ...filters.finnish.map((choice) => FINNISH[choice]),
      language.length ? `ads in ${few(language.map((code) => label("languages", code)), "languages")}` : "",
      posted?.label.toLowerCase() ?? "",
    ],
    ", ",
  );
  // Cut between words when it's too long.
  const short = name.length > MAX_NAME ? name.slice(0, MAX_NAME + 1).replace(/[\s,]+\S*$/, "") : name;
  return short ? short[0].toUpperCase() + short.slice(1) : "My search";
}

/** "New since 22 Dec", or since a time of day when that's today. */
export function newSinceLabel(iso: string, now: Date = new Date()): string {
  const moment = new Date(iso);
  const day = isoDay(moment);
  const time = moment.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return `New since ${daysUntil(day, now) === 0 ? time : dateLabel(day, now)}`;
}
