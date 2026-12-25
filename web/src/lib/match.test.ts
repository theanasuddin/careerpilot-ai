import { describe, expect, it } from "vitest";

import type { Job, RequirementLine } from "@/lib/api/client";

import { nextUnrated, PARTS, shares, withoutComparison } from "./match";

describe("shares", () => {
  const usual = { skills: 35, experience: 20, role: 15, languages: 15, place: 10, education: 5 };
  const sum = (found: Record<string, number>) => Object.values(found).reduce((a, b) => a + b, 0);

  it("leaves weights that add up to 100 alone", () => {
    expect(shares(usual)).toEqual(usual);
  });

  it("always adds up to 100", () => {
    const equal = shares({ skills: 10, experience: 10, role: 10, languages: 10, place: 10, education: 10 });
    expect(Object.values(equal).toSorted()).toEqual([16, 16, 17, 17, 17, 17]);
    for (let skills = 0; skills <= 50; skills += 5) {
      expect(sum(shares({ ...usual, skills, place: 35 }))).toBe(100);
    }
  });

  it("is all zeros when nothing counts", () => {
    const none = Object.fromEntries(PARTS.map((part) => [part, 0])) as typeof usual;
    expect(sum(shares(none))).toBe(0);
  });
});

describe("nextUnrated", () => {
  const jobs = (...ratings: ("strong" | "none" | null)[]) => ratings.map((rating) => ({ rating }));

  it("looks on from here, then from the start", () => {
    expect(nextUnrated(jobs("strong", null, null), -1)).toBe(1);
    expect(nextUnrated(jobs("strong", null, null), 1)).toBe(2);
    expect(nextUnrated(jobs(null, "none", null), 2)).toBe(0);
  });

  it("finds nothing when only this one is left", () => {
    expect(nextUnrated(jobs("strong", null, "none"), 1)).toBeNull();
    expect(nextUnrated(jobs("strong", "none"), -1)).toBeNull();
  });
});

describe("withoutComparison", () => {
  it("leaves nothing that gives the score away", () => {
    const skill = { slug: "amazon-s3", name: "Amazon S3", have: true, through: "AWS" };
    const line = {
      text: "Python",
      english: null,
      skills: [skill],
      any_of: false,
      met: "yes",
      facts: [{ label: "Python", met: "yes", text: "in your skills", where: null, quoted: false }],
    } as RequirementLine;
    const job = {
      title: "Data Engineer",
      match: { score: 91, strength: "strong", limited_by: null, note: "A big step up", in_my_places: true },
      breakdown: { points: 91, parts: [], limits: [] },
      explanation: null,
      skills: [skill],
      requirements: {
        must: [line],
        nice: [],
        must_skills: [skill],
        nice_skills: [],
        mentioned_skills: [],
        languages: [{ names: ["English"], need: "required", evidence: "Fluent English", your_level: "c1" }],
        conditions: [],
      },
    } as unknown as Job;

    const plain = withoutComparison(job);

    expect(plain.match).toBeNull();
    expect(plain.breakdown).toBeNull();
    expect(plain.skills[0]).toMatchObject({ have: false, through: null });
    expect(plain.requirements?.must[0]).toMatchObject({ text: "Python", met: null, facts: [] });
    expect(plain.requirements?.must_skills[0].have).toBe(false);
    expect(plain.requirements?.languages[0].your_level).toBeNull();
    // The one in the cache keeps its score.
    expect(job.match?.score).toBe(91);
  });
});
