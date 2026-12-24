import { describe, expect, it } from "vitest";

import {
  changedLook,
  choose,
  designHref,
  designOf,
  headingsOf,
  movePart,
  notesOn,
  partsOf,
  sizeOf,
  standingOf,
  withoutChanges,
} from "./design";
import { DESIGN_PAGE as page, PREVIEW } from "./design.fixture";

const { styles } = page;

describe("choices", () => {
  it("stay when the style changes, and the rest comes with the style", () => {
    const choices = { ...choose(styles, page.choices, "colour", "red"), style: "pilot" as const };
    expect(designOf(styles, choices)).toMatchObject({ style: "pilot", colour: "red", typeface: "inter" });
    expect(designOf(styles, { ...choices, style: "classic" })).toMatchObject({ colour: "red", typeface: "latin_modern" });
  });

  it("don't count when the style has the same", () => {
    const red = choose(styles, page.choices, "colour", "red");
    expect(changedLook(styles, red)).toBe("the colour");
    expect(changedLook(styles, { ...red, style: "pilot" })).toBe("");
    expect(choose(styles, red, "colour", "black").colour).toBeNull();
    expect(choose(styles, page.choices, "lines", true).lines).toBeNull();
    expect(choose(styles, page.choices, "lines", false).lines).toBe(false);
  });

  it("about the look can be undone without losing what's about the CV", () => {
    const choices = { style: "classic" as const, size: 1, typeface: "charter" as const, colour: "red" as const, one_page: true };
    expect(changedLook(styles, choices)).toBe("the typeface, the colour and the text size");
    const plain = withoutChanges(choices);
    expect(changedLook(styles, plain)).toBe("");
    expect(designOf(styles, plain)).toMatchObject({ size: 0, one_page: true });
  });
});

describe("a design", () => {
  const classic = designOf(styles, page.choices);

  it("has capitals where a typeface has no small ones", () => {
    expect(headingsOf(page, classic)).toBe("small_caps");
    expect(headingsOf(page, { ...classic, typeface: "inter" })).toBe("capitals");
    expect(headingsOf(page, { ...classic, typeface: "inter", headings: "written" })).toBe("written");
  });

  it("knows the size of its text", () => {
    expect(sizeOf(page, { ...classic, size: -1 })).toBe(10);
    expect(standingOf({ pages: ["a"], size: 10.5 })).toBe("1 page, text at 10.5 pt");
    expect(standingOf({ pages: ["a", "b"], size: 9 })).toBe("2 pages, text at 9 pt");
  });

  it("puts the languages under the skills, or on their own", () => {
    expect(partsOf(page, classic)).toEqual(["skills", "experience", "education"]);
    const list = { ...classic, skills_by_kind: false };
    expect(partsOf(page, list)).toEqual(["skills", "experience", "education", "languages"]);
  });

  it("lets parts change places, past those that are empty", () => {
    const order = movePart(page, classic, "education", -1)!;
    expect(order).toEqual([
      "skills", "education", "project", "experience", "certificate", "publication", "volunteering", "languages",
    ]);
    expect(partsOf(page, { ...classic, order })).toEqual(["skills", "education", "experience"]);
    // Back where it was, it's the usual order again.
    expect(movePart(page, { ...classic, order }, "education", 1)).toBeNull();
  });
});

describe("notes on how it came out", () => {
  const classic = designOf(styles, page.choices);

  it("say nothing when all is well", () => {
    expect(notesOn(page, classic, PREVIEW)).toEqual([]);
  });

  it("say what was done to save a page", () => {
    const smaller = notesOn(page, classic, { ...PREVIEW, tighter: true, size: 10 });
    expect(smaller).toEqual(["The text is set at 10 pt so that it doesn't take another page."]);
    const closer = notesOn(page, classic, { ...PREVIEW, tighter: true });
    expect(closer).toEqual(["There's a little less space between the lines so that it doesn't take another page."]);
  });

  it("say what's left out, and when a page is wasted", () => {
    const notes = notesOn(page, classic, { ...PREVIEW, left_out: ["🚀", "✨"], nearly_empty: true });
    expect(notes).toHaveLength(2);
    expect(notes[1]).toBe("The PDF leaves out 🚀 ✨ because LaTeX's typefaces don't have them.");
  });
});

it("leads to the design page with a document to try it on", () => {
  expect(designHref(null)).toBe("/documents/design");
  expect(designHref("a")).toBe("/documents/design?for=a");
  expect(designHref("a", "letter")).toBe("/documents/design?for=a&show=letter");
});
