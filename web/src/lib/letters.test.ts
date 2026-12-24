import { describe, expect, it } from "vitest";

import type { CheckedSentence, WrittenText } from "@/lib/api/client";

import { applicationName, charsLabel, checkedSentences, countChars, countWords, isOpen, letterName, nextOpen, openLabel, placedLines } from "./letters";

function sentence(text: string, changes: Partial<CheckedSentence> = {}): CheckedSentence {
  return { text, doubts: [], vouched: false, habits: [], typos: [], kept: false, ad: [], profile: [], ...changes };
}

const fine = sentence("I live in Tampere.");
const doubt = sentence("I led nine people.", { doubts: ["Your profile doesn't mention nine."] });
const habit = sentence("I'm thrilled.", { habits: ["Say what interests you."] });
const typo = sentence("It recieved orders.", { typos: [{ word: "recieved", meant: ["received"], what: "It looks like a typo." }] });
const LINES: WrittenText["lines"] = [
  { kind: "greeting", gap: false, sentences: [sentence("Dear Tulva team,")] },
  { kind: "text", gap: true, sentences: [fine, doubt] },
  { kind: "text", gap: true, sentences: [habit] },
  { kind: "closing", gap: true, sentences: [sentence("Kind regards,")] },
];

describe("what's left to settle", () => {
  it("is over once someone has said it's fine", () => {
    expect([fine, doubt, habit].map(isOpen)).toEqual([false, true, true]);
    expect(isOpen({ ...doubt, vouched: true })).toBe(false);
    expect(isOpen({ ...habit, kept: true })).toBe(false);
    // True, and still something about how it sounds or how it's written.
    expect(isOpen({ ...doubt, vouched: true, habits: habit.habits })).toBe(true);
    expect(isOpen({ ...doubt, vouched: true, typos: typo.typos })).toBe(true);
    expect(isOpen({ ...typo, kept: true })).toBe(false);
  });

  it("goes from one to the next, and round to the start", () => {
    const sentences = [fine, doubt, fine, habit];
    expect(nextOpen(sentences)).toBe(1);
    expect(nextOpen(sentences, 2)).toBe(3);
    expect(nextOpen(sentences.slice(0, 3), 2)).toBe(1);
    expect(nextOpen([fine])).toBeNull();
  });

  it("is said in one sentence", () => {
    const say = (in_doubt: number, could_be_plainer: number, misspelt = 0) =>
      openLabel({ in_doubt, could_be_plainer, misspelt });
    expect(say(2, 1)).toBe("2 sentences say more than your profile or the ad, and 1 sounds like a machine wrote it.");
    expect(say(1, 2)).toBe("1 sentence says more than your profile or the ad, and 2 sound like a machine wrote them.");
    expect(say(1, 0)).toBe("1 sentence says more than your profile or the ad.");
    expect(say(0, 1)).toBe("1 sentence sounds like a machine wrote it.");
    expect(say(0, 0, 2)).toBe("2 sentences have a typo.");
    expect(say(2, 1, 1)).toBe(
      "2 sentences say more than your profile or the ad, 1 sounds like a machine wrote it, and 1 has a typo.",
    );
  });
});

describe("the lines of a letter", () => {
  it("counts only the sentences that were checked", () => {
    expect(checkedSentences({ lines: LINES })).toEqual([fine, doubt, habit]);
    expect(placedLines({ lines: LINES }).map(({ first }) => first)).toEqual([0, 0, 2, 3]);
  });
});

describe("a letter as a file", () => {
  it("has a name that says whose it is and who it's for", () => {
    expect(letterName("Mira Lind", "Tulva Payments")).toBe("Mira Lind, cover letter, Tulva Payments");
    expect(letterName(null, "A/B: Labs?")).toBe("Cover letter, A B Labs");
    expect(applicationName("Mira Lind", "Tulva Payments")).toBe("Mira Lind, application, Tulva Payments");
  });
});

describe("counting words while someone types", () => {
  it("agrees with the API", () => {
    expect(countWords("I've cut it from 900 ms to 200 ms, in C++ and Node.js.")).toBe(13);
    expect(countWords("  ")).toBe(0);
  });
});

describe("charsLabel", () => {
  it("says how much of the form's box an answer fills", () => {
    expect(charsLabel(412, 500)).toBe("412 of 500 characters");
    expect(charsLabel(1512, 1500)).toBe("1,512 characters, 12 more than the form takes");
    expect(charsLabel(1, null)).toBe("1 character");
    expect(countChars(" Tyo\u0308 \ud83d\udea2\n")).toBe(6);
  });
});
