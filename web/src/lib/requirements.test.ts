import { describe, expect, it } from "vitest";

import type { Job } from "@/lib/api/client";

import { describeNeed, experienceLabel, finnishChip, requirementLines, skillCount } from "./requirements";

const skill = (have: boolean) => ({ slug: "x", name: "X", have });
const line = (text: string) => ({ text, skills: [], any_of: false });

describe("what a job asks for", () => {
  it("has a Finnish chip only when the ad says something", () => {
    expect(finnishChip("required")).toEqual({ label: "Finnish needed", tone: "warning" });
    expect(finnishChip("not_required")?.tone).toBe("success");
    expect(finnishChip("not_mentioned")).toBeNull();
    expect(finnishChip(null)).toBeNull();
  });

  it("puts language needs in words", () => {
    expect(describeNeed({ names: ["English"], need: "required" })).toEqual(["English", "needed"]);
    expect(describeNeed({ names: ["Danish", "Finnish", "Swedish"], need: "plus" })).toEqual([
      "Danish, Finnish or Swedish",
      "a plus",
    ]);
  });

  it("puts level and years in one line", () => {
    expect(experienceLabel({ seniority: "senior", years: 5 })).toBe("Senior, 5 years or more");
    expect(experienceLabel({ seniority: null, years: 1 })).toBe("A year or more");
    expect(experienceLabel({ seniority: null, years: null })).toBeNull();
  });

  it("counts the skills on the profile", () => {
    expect(skillCount([skill(true), skill(false), skill(true)])).toBe("You have 2 of these 3.");
    expect(skillCount([skill(true), skill(true)])).toBe("All of them are on your profile.");
    expect(skillCount([skill(false)])).toBe("It isn't on your profile.");
    expect(skillCount([])).toBeNull();
  });

  it("shows English lines next to the originals, and never mixes them up", () => {
    const job = {
      requirements: { must: [line("Vahva Python"), line("Suomi")], nice: [line("Azure")] },
      english: { must: ["Strong Python", "Finnish"], nice: [] },
    } as unknown as Job;

    expect(requirementLines(job, "must")).toEqual([
      { text: "Strong Python", original: "Vahva Python" },
      { text: "Finnish", original: "Suomi" },
    ]);
    expect(requirementLines(job, "nice")).toEqual([{ text: "Azure", original: null }]);
  });
});
