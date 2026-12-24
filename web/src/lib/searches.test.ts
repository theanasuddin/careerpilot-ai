import { describe, expect, it } from "vitest";

import type { JobFilterOptions, SavedSearch } from "@/lib/api/client";
import { type JobFilters, NO_FILTERS, parseFilters } from "@/lib/jobs";

import { fromSearch, isSameSearch, newSinceLabel, searchFor, searchHref, suggestName, toSearch } from "./searches";

const filters = (some: Partial<JobFilters>): JobFilters => ({ ...NO_FILTERS, ...some });

const berlin: SavedSearch = {
  id: 7,
  name: "Berlin",
  filters: toSearch(filters({ q: " data ", country: ["DE", "AT"], sort: "new" })),
  looked_at: "2026-12-22T18:40:00Z",
  new_jobs: 2,
};

it("comes back as it was saved", () => {
  const some = filters({ q: "data", kind: ["data"], posted_within: 7, places: "all", within_reach: true });
  expect(fromSearch(toSearch(some))).toEqual(some);
});

it("has an address, and one for what's new in it", () => {
  expect(searchHref(berlin)).toBe("/jobs?q=data&country=DE&country=AT&sort=new");
  const since = parseFilters(new URL(searchHref(berlin, "new"), "https://x.fi").searchParams).new_since;
  expect(since).toBe("2026-12-22T18:40:00.000Z");
});

describe("which search someone is looking at", () => {
  it("goes by the filters, in whatever order they were picked", () => {
    const same = filters({ q: "Data", country: ["AT", "DE"], sort: null, new_since: "2026-12-22T18:40:00.000Z" });
    expect(searchFor(same, [berlin])).toBe(berlin);
    expect(searchFor(filters({ q: "data", country: ["AT"] }), [berlin])).toBeUndefined();
    expect(isSameSearch(filters({ places: "all" }), NO_FILTERS)).toBe(false);
  });
});

describe("a name for it", () => {
  const options = {
    kinds: [{ value: "data", label: "Data and AI", count: 3 }],
    companies: [{ value: "wolt", label: "Wolt", count: 3 }],
    languages: [{ value: "de", label: "German", count: 3 }],
  } as JobFilterOptions;

  it.each<[Partial<JobFilters>, string]>([
    [{ q: "python", country: ["FI"], finnish: ["not_asked"] }, "Python in Finland, no Finnish needed"],
    [{ kind: ["data"], work_mode: ["remote"] }, "Data and AI, remote"],
    [{ country: ["FI", "SE"] }, "Jobs in Finland and Sweden"],
    [{ country: ["FI", "SE", "DE"], company: ["wolt"] }, "Jobs in 3 countries at Wolt"],
    [{ fit: ["strong", "possible"], posted_within: 7 }, "Strong and possible matches, past week"],
    [{ language: ["de"], skill: ["Kotlin"] }, "Kotlin, ads in German"],
    [{ feedback: ["good"] }, "My search"],
  ])("%o", (some, name) => {
    expect(suggestName(filters(some), options)).toBe(name);
  });

  it("is cut between words when it's too long", () => {
    const name = suggestName(filters({ q: "senior platform engineer with kubernetes and terraform experience" }));
    expect(name).toBe("Senior platform engineer with kubernetes and terraform");
  });
});

it("says since when jobs are new", () => {
  const now = new Date(2026, 11, 24, 9, 30);
  expect(newSinceLabel(new Date(2026, 11, 24, 7, 5).toISOString(), now)).toBe("New since 07:05");
  expect(newSinceLabel(new Date(2026, 11, 22, 23, 5).toISOString(), now)).toBe("New since 22 Dec");
});
