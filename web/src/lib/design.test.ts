import { describe, expect, it } from "vitest";

import {
  callPart,
  changedLook,
  choose,
  designHref,
  designOf,
  headingOf,
  headingsOf,
  movePart,
  notesOn,
  partsOf,
  sizeOf,
  skillCounts,
  standingOf,
  suggestion,
  withoutChanges,
} from "./design";
import { DESIGN_PAGE as page, PREVIEW } from "./design.fixture";

const { styles } = page;

describe("choices", () => {
  it("stay when the style changes, and the rest comes with the style", () => {
    const choices = { ...choose(styles, page.choices, "colour", "red"), style: "shoreline" as const };
    expect(designOf(styles, choices)).toMatchObject({ style: "shoreline", colour: "red", typeface: "inter" });
    expect(designOf(styles, { ...choices, style: "classic" })).toMatchObject({ colour: "red", typeface: "latin_modern" });
  });

  it("don't count when the style has the same", () => {
    const red = choose(styles, page.choices, "colour", "red");
    expect(changedLook(styles, red)).toBe("the colour");
    expect(changedLook(styles, { ...red, style: "shoreline" })).toBe("");
    expect(choose(styles, red, "colour", "black").colour).toBeNull();
    expect(choose(styles, page.choices, "lines", true).lines).toBeNull();
    expect(choose(styles, page.choices, "lines", false).lines).toBe(false);
  });

  it("about the look can be undone without losing what's about the CV", () => {
    const choices = {
      style: "classic" as const, size: 1, typeface: "charter" as const, colour: "red" as const, pages: 1, language: "sv" as const,
    };
    expect(changedLook(styles, choices)).toBe("the typeface, the colour and the text size");
    const plain = withoutChanges(choices);
    expect(changedLook(styles, plain)).toBe("");
    expect(designOf(styles, plain)).toMatchObject({ size: 0, pages: 1, language: "sv" });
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
      "skills", "education", "project", "experience", "certificate", "publication", "volunteering", "languages", "own",
    ]);
    expect(partsOf(page, { ...classic, order })).toEqual(["skills", "education", "experience"]);
    // Back where it was, it's the usual order again.
    expect(movePart(page, { ...classic, order }, "education", 1)).toBeNull();
  });
});

describe("what the parts are called", () => {
  const classic = designOf(styles, page.choices);

  it("is up to them, in the language that the headings are in", () => {
    const called = callPart(page, classic, "experience", "  Experience ");
    expect(called).toEqual({ en: { experience: "Experience" } });
    const theirs = { ...classic, called };
    expect(headingOf(page, theirs, "experience")).toBe("Experience");
    expect(headingOf(page, theirs, "skills")).toBe("Skills");
    // In Finnish it's the usual one, and what they call that is kept beside the other.
    const finnish = { ...theirs, language: "fi" as const };
    expect(headingOf(page, finnish, "experience")).toBe("Työkokemus");
    expect(callPart(page, finnish, "skills", "Osaaminen")).toEqual({ ...called, fi: { skills: "Osaaminen" } });
  });

  it("is what it was when they take their words out again", () => {
    const theirs = { ...classic, called: { en: { experience: "Experience", skills: "Toolbox" } } };
    expect(callPart(page, theirs, "skills", " ")).toEqual({ en: { experience: "Experience" } });
    const one = { ...classic, called: { en: { skills: "Toolbox" } } };
    expect(callPart(page, one, "skills", "")).toBeUndefined();
    expect(callPart(page, one, "skills", "Skills")).toBeUndefined();
  });
});

it("lets someone with many skills name fewer of them", () => {
  const labels = (skills: number) => skillCounts(skills).map(({ label }) => label);
  expect(labels(64)).toEqual(["All", "40", "30", "20"]);
  expect(labels(30)).toEqual(["All", "20"]);
  expect(labels(20)).toEqual(["All"]);
});

describe("a suggestion", () => {
  it("says how many pages, and why", () => {
    expect(suggestion({ pages: 1, why: "uploaded" })).toBe("We suggest one page. The CV you uploaded had one, too.");
    expect(suggestion({ pages: 2, why: "long" })).toBe("We suggest two pages. The advice in Finland is two at most.");
  });

  it("has no number when only leaving something out would help", () => {
    expect(suggestion({ pages: null, why: "long" })).toMatch(/^That's long\. .* so take off what's old/);
  });
});

describe("notes on how it came out", () => {
  const classic = designOf(styles, page.choices);

  it("say nothing when all is well", () => {
    expect(notesOn(page, classic, PREVIEW, "cv")).toEqual([]);
  });

  it("say what was done to save a page", () => {
    const smaller = notesOn(page, classic, { ...PREVIEW, tighter: true, size: 10 }, "cv");
    expect(smaller).toEqual(["The text is set at 10 pt so that it fits on one page."]);
    const closer = notesOn(page, classic, { ...PREVIEW, tighter: true }, "cv");
    expect(closer).toEqual(["There's a little less space between the lines so that it fits on one page."]);
  });

  it("say when a letter is too long, where a CV has the choice of pages for that", () => {
    const tooLong = { ...PREVIEW, pages: ["AAAA", "BBBB"], tighter: true, fits: false };
    expect(notesOn(page, classic, tooLong, "cv")).toEqual([]);
    expect(notesOn(page, classic, tooLong, "letter")).toEqual([expect.stringMatching(/too long for one page/)]);
  });

  it("say which headings software may not know", () => {
    const one = notesOn(page, classic, { ...PREVIEW, odd_headings: ["What I bring"] }, "cv");
    expect(one).toEqual(["Employers' software goes by the usual headings, and may not know “What I bring”."]);
    const two = notesOn(page, classic, { ...PREVIEW, odd_headings: ["Toolbox", "What I bring"] }, "cv");
    expect(two[0]).toMatch(/may not know “Toolbox” or “What I bring”\.$/);
  });

  it("say what's left out, and when a page is wasted", () => {
    const notes = notesOn(page, classic, { ...PREVIEW, left_out: ["🚀", "✨"], nearly_empty: true }, "cv");
    expect(notes).toHaveLength(2);
    expect(notes[0]).toMatch(/^There's next to nothing on the last page\./);
    expect(notes[1]).toBe("The PDF leaves out 🚀 ✨ because LaTeX's typefaces don't have them.");
    // A suggestion says how to save that page.
    const advice = { pages: 1, why: "uploaded" as const };
    expect(notesOn(page, classic, { ...PREVIEW, nearly_empty: true, advice }, "cv")).toEqual([]);
  });
});

it("leads to the design page with a document to try it on", () => {
  expect(designHref(null)).toBe("/documents/design");
  expect(designHref("a")).toBe("/documents/design?for=a");
  expect(designHref("a", "letter")).toBe("/documents/design?for=a&show=letter");
});
