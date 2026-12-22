import { describe, expect, it } from "vitest";

import type { CvChange } from "@/lib/api/client";

import { cvName, keysOf, movedUp, pagesLabel, paragraphsOf, settledWords, suggestionWords, sureOnes } from "./cv";

function change(more: Partial<CvChange> = {}): CvChange {
  return {
    id: "a", kind: "line", state: "open", before: ["Built pipelines."], after: ["Built data pipelines."],
    diff: [], why: null, ad: [], doubts: [], by_hand: false, ...more,
  };
}

describe("a suggestion", () => {
  it("asks for a yes when only the person can tell", () => {
    expect(suggestionWords(change()).use).toBe("Use it");
    expect(suggestionWords(change({ doubts: ["Did you use Kafka here?"] })).use).toBe("Yes, use it");
    expect(suggestionWords(change({ kind: "skills" }))).toEqual({ use: "Use this order", keep: "Keep mine" });
    expect(suggestionWords(change({ kind: "left_out" }))).toEqual({ use: "Leave it out", keep: "Keep it" });
  });

  it("counts those that need no answer first", () => {
    const changes = [change(), change({ doubts: ["Really?"] }), change({ state: "accepted" })];
    expect(sureOnes({ changes })).toBe(1);
  });

  it("says what goes on top, and where it was", () => {
    expect(movedUp({ before: ["One", "Two", "Three"], after: ["Three", "One", "Two"] })).toEqual({
      first: "Three",
      from: "the third",
    });
    expect(movedUp({ before: [], after: ["New"] }).from).toBe("further down");
  });
});

describe("a decision", () => {
  it("can be taken back", () => {
    expect(settledWords(change({ state: "accepted" }))).toEqual({
      said: "Changed for this job",
      back: "Undo",
      state: "open",
    });
    expect(settledWords(change({ state: "skipped" }))).toEqual({
      said: "You kept yours",
      back: "See the suggestion",
      state: "open",
    });
    expect(settledWords(change({ kind: "points", state: "accepted" })).said).toBe("Sorted for this job");
  });

  it("goes back to the profile when it was their own idea", () => {
    expect(settledWords(change({ state: "accepted", by_hand: true }))).toEqual({
      said: "In your own words",
      back: "Undo",
      state: "skipped",
    });
    // A line that's gone, and a project.
    const gone = { said: "Left out of this CV", back: "Put it back", state: "skipped" };
    expect(settledWords(change({ state: "accepted", by_hand: true, after: [] }))).toEqual(gone);
    expect(settledWords(change({ kind: "left_out", state: "accepted", after: [] }))).toEqual(gone);
  });
});

describe("the CV", () => {
  it("has a name as a file", () => {
    expect(cvName("Mira Lind", "Tulva")).toBe("Mira Lind, CV, Tulva");
    expect(cvName(null, 'A/B: "Data"')).toBe("CV, A B Data");
    expect(cvName("Mira Lind")).toBe("Mira Lind, CV");
  });

  it("says about how long it is", () => {
    expect(pagesLabel(1)).toBe("about 1 page");
    expect(pagesLabel(1.5)).toBe("about 1.5 pages");
  });

  it("tells entries apart that look the same", () => {
    expect(keysOf(["a", "b", "a", "a"])).toEqual(["a", "b", "a-1", "a-2"]);
  });

  it("splits a summary where it has a new line", () => {
    expect(paragraphsOf("One.\n\n  Two.\n")).toEqual(["One.", "Two."]);
  });
});
