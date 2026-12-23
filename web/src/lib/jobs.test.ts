import { describe, expect, it } from "vitest";

import {
  activeFilterCount,
  allPlacesLabel,
  closesSoon,
  closingLabel,
  filtersToSearch,
  minutesAgoLabel,
  NO_FILTERS,
  parseFilters,
  placeLabel,
  listedLabel,
  openSince,
  postedLabel,
  postedPhrase,
  stillListed,
  uniqueJobs,
} from "./jobs";

describe("job filters in the address bar", () => {
  it("round-trips through the query string", () => {
    const filters = {
      ...NO_FILTERS,
      q: " data engineer ",
      country: ["FI", "SE"],
      work_mode: ["remote" as const],
      company: ["wolt"],
      posted_within: 7,
    };

    const search = filtersToSearch(filters);

    expect(search).toBe("?q=data+engineer&country=FI&country=SE&mode=remote&company=wolt&posted=7");
    expect(parseFilters(new URLSearchParams(search))).toEqual({ ...filters, q: "data engineer" });
    expect(activeFilterCount(filters)).toBe(5);
  });

  it("keeps fit, kind of work, verdicts, places and order", () => {
    const search = "?kind=data&fit=strong&fit=possible&said=good&places=all&sort=new";
    const filters = parseFilters(new URLSearchParams(search));

    expect(filters).toMatchObject({
      kind: ["data"],
      fit: ["strong", "possible"],
      feedback: ["good"],
      places: "all",
      sort: "new",
    });
    expect(filtersToSearch(filters)).toBe(search);
    // Places and order have buttons of their own, so they aren't filters to clear.
    expect(activeFilterCount(filters)).toBe(4);
  });

  it("keeps what a link from the Insights page asked for", () => {
    const filters = { ...NO_FILTERS, skill: ["CI/CD", "C++"], within_reach: true };
    const search = filtersToSearch(filters);

    expect(search).toBe("?skill=CI%2FCD&skill=C%2B%2B&reach=1");
    expect(parseFilters(new URLSearchParams(search))).toEqual(filters);
    expect(activeFilterCount(filters)).toBe(3);
  });

  it("ignores values it doesn't know", () => {
    const filters = parseFilters(
      new URLSearchParams("mode=moon&type=thesis&posted=3&country=fi&fit=great&places=mars&sort=luck"),
    );

    expect(filters.work_mode).toEqual([]);
    expect(filters.employment_type).toEqual(["thesis"]);
    expect(filters.posted_within).toBeNull();
    expect(filters.country).toEqual(["FI"]);
    expect([filters.fit, filters.places, filters.sort]).toEqual([[], null, null]);
    expect(filtersToSearch(NO_FILTERS)).toBe("");
  });
});

describe("a list after someone changed a job in it", () => {
  const good = { feedback: "good" as const };
  const bad = { feedback: "bad" as const };
  const none = { feedback: null };

  it("leaves out jobs that were turned down", () => {
    expect([good, bad, none].map((job) => stillListed(job, NO_FILTERS))).toEqual([true, false, true]);
  });

  it("holds only the verdicts it was asked for", () => {
    const filters = { ...NO_FILTERS, feedback: ["bad" as const] };
    expect([good, bad, none].map((job) => stillListed(job, filters))).toEqual([false, true, false]);
  });

  it("shows a job once when two pages have it", () => {
    expect(uniqueJobs([{ id: 1 }, { id: 2 }, { id: 2 }, { id: 3 }])).toEqual([{ id: 1 }, { id: 2 }, { id: 3 }]);
  });
});

describe("placeLabel", () => {
  const base = {
    cities: [] as string[],
    countries: [] as string[],
    location_scope: "europe" as const,
    location_text: null,
    work_mode: null,
  };

  it("names cities, with the country when there is one", () => {
    expect(placeLabel({ ...base, cities: ["Helsinki", "Espoo"], countries: ["FI"] })).toBe(
      "Helsinki, Espoo, Finland",
    );
    expect(
      placeLabel({ ...base, cities: ["Helsinki", "Tampere", "Oulu", "Turku"], countries: ["FI"] }),
    ).toBe("Helsinki, Tampere and 2 more, Finland");
    expect(placeLabel({ ...base, cities: ["Helsinki", "London"], countries: ["FI", "GB"] })).toBe(
      "Helsinki, London",
    );
  });

  it("lists every place only when the short label left some out", () => {
    expect(allPlacesLabel({ ...base, cities: ["Helsinki", "Tampere", "Oulu"], countries: ["FI"] })).toBe(
      "Helsinki, Tampere and Oulu",
    );
    expect(allPlacesLabel({ ...base, countries: ["DE", "SE", "FI", "PL"] })).toBe(
      "Germany, Sweden, Finland and Poland",
    );
    expect(allPlacesLabel({ ...base, cities: ["Helsinki"], countries: ["FI"] })).toBeNull();
  });

  it("falls back to countries, then remote areas", () => {
    expect(placeLabel({ ...base, countries: ["DE", "SE"] })).toBe("Germany, Sweden");
    expect(placeLabel({ ...base, work_mode: "remote" })).toBe("Remote in Europe");
    expect(placeLabel({ ...base, location_scope: "global", work_mode: "remote" })).toBe(
      "Remote, anywhere",
    );
    expect(placeLabel({ ...base, location_scope: "unknown", location_text: "Office" })).toBe("Office");
  });
});

describe("dates", () => {
  const now = new Date("2026-12-21T12:00:00Z");

  it("says how long ago a job was posted", () => {
    expect(postedLabel("2026-12-21T08:00:00Z", now)).toBe("Today");
    expect(postedLabel("2026-12-20T08:00:00Z", now)).toBe("Yesterday");
    expect(postedLabel("2026-12-11T12:00:00Z", now)).toBe("10 days ago");
    expect(postedLabel("2026-10-01T12:00:00Z", now)).toBe("1 Oct 2026");
    expect(postedPhrase("2026-12-11T12:00:00Z", now)).toBe("10 days ago");
    expect(postedPhrase("2026-10-01T12:00:00Z", now)).toBe("on 1 Oct 2026");
    expect(postedPhrase("2026-12-21T08:00:00Z", now)).toBe("today");
  });

  it("says how long an old ad has been open", () => {
    expect(listedLabel("2026-12-11T12:00:00Z", now)).toBe("10 days ago");
    expect(listedLabel("2026-01-04T12:00:00Z", now)).toBe("4 Jan 2026");
    expect(listedLabel("2021-06-15T12:00:00Z", now)).toBe("Open since June 2021");
    expect(openSince("2025-12-21T12:00:00Z", now)).toBe("December 2025");
    expect(openSince("2026-03-01T12:00:00Z", now)).toBeNull();
  });

  it("says until when someone can apply", () => {
    expect(closingLabel("2026-12-21", now)).toBe("Closes today");
    expect(closingLabel("2026-12-22", now)).toBe("Closes tomorrow");
    expect(closingLabel("2026-12-28", now)).toBe("Closes in 7 days");
    expect(closingLabel("2026-12-29", now)).toBe("Closes on 29 Dec");
    expect(closingLabel("2027-01-15", now)).toBe("Closes on 15 Jan 2027");
    expect(closingLabel("2026-12-20", now)).toBe("Closed yesterday");
    expect(closingLabel("2026-12-01", now)).toBe("Closed on 1 Dec");
    expect(["2026-12-20", "2026-12-24", "2026-12-25"].map((day) => closesSoon(day, now))).toEqual([true, true, false]);
  });

  it("says when the feeds were last read", () => {
    expect(minutesAgoLabel("2026-12-21T11:59:50Z", now)).toBe("just now");
    expect(minutesAgoLabel("2026-12-21T11:48:00Z", now)).toBe("12 minutes ago");
    expect(minutesAgoLabel("2026-12-21T09:00:00Z", now)).toBe("3 hours ago");
    expect(minutesAgoLabel("2026-12-18T09:00:00Z", now)).toBe("3 days ago");
  });
});
