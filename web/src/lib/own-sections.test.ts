import { describe, expect, it } from "vitest";

import { headingsToAdd, hintFor, toOwnItem, toOwnSection } from "./own-sections";
import { EMPTY_ITEM, schemaFor } from "./profile";

it("offers what isn't there yet, whatever it's called", () => {
  expect(headingsToAdd([])).toEqual(["Interests", "References"]);
  expect(headingsToAdd(["HOBBIES"])).toEqual(["References"]);
  expect(headingsToAdd(["Suosittelijat", "Patents"])).toEqual(["Interests"]);
  expect(headingsToAdd(["Harrastukset ja kiinnostuksen kohteet", "Referenzen"])).toEqual([]);
  // This is about something else.
  expect(headingsToAdd(["Conference talks"])).toHaveLength(2);
});

it("says what goes under a heading", () => {
  expect(hintFor("References")).toMatch(/^One line for each person: .* Ask them first\./);
  expect(hintFor("suosittelijat")).toBe(hintFor("References"));
  expect(hintFor("Hobbies & interests")).toMatch(/^One line is enough\./);
  expect(hintFor("Patents")).toBe(hintFor(""));
});

it("looks like the other entries in a list, and nowhere else", () => {
  const section = { heading: "Interests", lines: ["Old radios"], on_cv: false };
  expect(toOwnItem(section)).toMatchObject({ title: "Interests", highlights: ["Old radios"], organization: null });
  expect(toOwnSection(toOwnItem(section))).toEqual(section);
});

describe("the form for one", () => {
  const problems = (title: string, points: string) =>
    schemaFor("own")
      .safeParse({ ...EMPTY_ITEM, title, points })
      .error?.issues.map(({ path, message }) => `${path}: ${message}`);

  it("needs a heading and something below it", () => {
    expect(problems("Interests", "Old radios")).toBeUndefined();
    expect(problems(" ", " \n ")).toEqual(["title: This can't be empty.", "points: This can't be empty."]);
    expect(problems("x".repeat(61), "a")).toEqual(["title: Keep it under 60 characters."]);
    expect(problems("Patents", "a\n".repeat(16))).toEqual(["points: Up to 15 lines."]);
  });
});
