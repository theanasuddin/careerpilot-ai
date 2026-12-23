import { describe, expect, it } from "vitest";

import { days, jobsAsking, jobsCount, languageSentence, moreMatches } from "./insights";

describe("numbers in words", () => {
  it("counts jobs, days and matches", () => {
    expect([0, 1, 1396].map(jobsCount)).toEqual(["0 jobs", "1 job", "1,396 jobs"]);
    expect([0, 1, 9].map(days)).toEqual(["less than a day", "a day", "9 days"]);
    expect([1, 4].map(moreMatches)).toEqual(["1 more strong match", "4 more strong matches"]);
  });

  it("says what a language would open", () => {
    const said = (jobs: number, strong: number) => languageSentence({ code: "fi", jobs, strong });

    expect(said(17, 2)).toBe("Fluent Finnish would bring 17 more jobs within your reach, 2 of them strong matches.");
    expect(said(17, 1)).toBe("Fluent Finnish would bring 17 more jobs within your reach, one of them a strong match.");
    expect(said(3, 3)).toBe("Fluent Finnish would bring 3 more jobs within your reach, all of them strong matches.");
    expect(said(1, 1)).toBe("Fluent Finnish would bring one more job within your reach, and it's a strong match.");
    expect(said(1, 0)).toBe("Fluent Finnish would bring one more job within your reach.");
  });
});

it("links a skill to the jobs its number counts", () => {
  expect(jobsAsking("CI/CD")).toBe("/jobs?skill=CI%2FCD&reach=1");
});
