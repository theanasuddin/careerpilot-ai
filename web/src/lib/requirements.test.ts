import { describe, expect, it } from "vitest";

import { describeNeed, experienceLabel, finnishChip, skillCount } from "./requirements";

const skill = (have: boolean) => ({ slug: "x", name: "X", have });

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
});
