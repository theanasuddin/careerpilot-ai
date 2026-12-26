import { describe, expect, it } from "vitest";

import type { Pack } from "@/lib/api/client";

import { aPack, aPart } from "./attachments.fixture";
import { askedFor, linesOf, pickedIn, samePicks, suggestedIn, toggled } from "./packs";

const ask = (what: Pack["asked"][number]["what"], optional = false, line = `Send ${what}.`) => ({
  what, line, optional, is_there: true,
});

describe("what the ad says about documents", () => {
  it("in one or two sentences", () => {
    expect(askedFor(aPack())).toMatch(/^The ad names no documents\. A letter and a CV/);
    expect(askedFor(aPack({ asked: [ask("cv"), ask("work_sample"), ask("reference", true)] }))).toBe(
      "The ad asks for a CV and samples of your work. It says you can add references.",
    );
    expect(askedFor(aPack({ asked: [ask("cv")], written: "en", one_file: "All in one PDF, please." }))).toBe(
      "The ad asks for a CV, in English and in one file.",
    );
    expect(askedFor(aPack({ no_letter: "No cover letter needed." }))).toBe("The ad can do without a cover letter.");
    expect(askedFor(aPack({ written: "fi", written_line: "Hakemus suomeksi." }))).toBe(
      "The ad wants everything in Finnish.",
    );
  });

  it("with each line of it once", () => {
    const both = "Send us your CV and a portfolio.";
    const pack = aPack({ asked: [ask("cv", false, both), ask("work_sample", false, both)], one_file: "One PDF." });
    expect(linesOf(pack)).toEqual([both, "One PDF."]);
  });
});

describe("what goes along", () => {
  const pack = aPack({
    parts: [aPart("letter", { chosen: false }), aPart("cv"), aPart("p1", { chosen: true }), aPart("p2", { suggested: true })],
  });

  it("is what they've picked, or what we'd send", () => {
    expect(pickedIn(pack)).toEqual({ letter: false, cv: true, attachments: ["p1"] });
    expect(suggestedIn(pack)).toEqual({ letter: true, cv: true, attachments: ["p2"] });
  });

  it("changes one at a time", () => {
    const picked = pickedIn(pack);
    expect(toggled(picked, "letter", true).letter).toBe(true);
    expect(toggled(picked, "p2", true).attachments).toEqual(["p1", "p2"]);
    expect(toggled(picked, "p1", false).attachments).toEqual([]);
    // The API puts them in order, so another order isn't another choice.
    const other = { ...picked, attachments: ["p2", "p1"] };
    expect(samePicks(toggled(picked, "p2", true), other)).toBe(true);
    expect(samePicks(picked, other)).toBe(false);
  });
});
