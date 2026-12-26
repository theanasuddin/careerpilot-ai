import { describe, expect, it } from "vitest";

import type { CheckedSentence, Manner, WritingChoices, WrittenText } from "@/lib/api/client";

import {
  correct,
  describeVersions,
  hasCorrections,
  holds,
  isOneOfTwo,
  otherOpening,
  paragraphsOf,
  recordedTones,
  tellApart,
  toldTwice,
  toneHint,
  tonesFor,
} from "./writing";

type Before = NonNullable<WrittenText["before"]>;
const before = (changes: Partial<Before> = {}): Before => ({
  tone: "plain", opens: "them", made_by: "qwen3.8-27b on Groq", was_approved: false, ...changes,
});

describe("The tones to pick from", () => {
  it("has the person's own way first, once there is one", () => {
    expect(tonesFor({ has_own_tone: false }).map(({ value }) => value)).toEqual(["plain", "warm", "confident", "formal", "lively"]);
    expect(tonesFor({ has_own_tone: true })[0]).toEqual({ value: "own", label: "Like you" });
  });

  it("says why one suits the ad", () => {
    const formal = { suits: { tone: "formal" as const, why: "A public employer reads it." } };
    expect(toneHint(formal, "formal")).toBe("It suits this ad. A public employer reads it.");
    expect(toneHint(formal, "own")).toBe("Formal would suit this ad. A public employer reads it.");
    const plain = { suits: { tone: "plain" as const, why: "It suits most ads." } };
    expect(toneHint(plain, "plain")).toBe("It suits most ads.");
    expect(toneHint(plain, "lively")).toBe("");
  });

  it("has those in the demo that were recorded, each once", () => {
    const take = (tone: "own" | "plain", opens: "them" | "work") => ({ tone, opens });
    const recorded = { application_id: "a", company: "Tulva", takes: [take("plain", "them"), take("own", "them"), take("plain", "work")] };
    expect(recordedTones(recorded)).toEqual(["own", "plain"]);
    expect(recordedTones(null)).toEqual([]);
  });
});

describe("Another way to begin", () => {
  it("goes on to the next one, and comes back to the first", () => {
    expect(otherOpening({ opens: "them", own_words: null })).toBe("work");
    expect(otherOpening({ opens: "work", own_words: null })).toBe("them");
    // A letter from before there were two ways began with what they do.
    expect(otherOpening({ opens: null, own_words: null })).toBe("work");
  });

  it("can be the reason why, when they've said it", () => {
    const own_words = "I pay with it every day.";
    expect(otherOpening({ opens: "them", own_words })).toBe("reason");
    expect(otherOpening({ opens: "reason", own_words })).toBe("work");
    expect(otherOpening({ opens: "work", own_words })).toBe("them");
  });
});

describe("Two drafts", () => {
  const draft = { kind: "letter" as const, status: "draft" as const, made_by: "qwen", tone: "plain" as const, opens: "work" as const };

  it("are a choice while a model wrote both and nobody has approved one", () => {
    expect(isOneOfTwo({ ...draft, before: before() })).toBe(true);
    expect(isOneOfTwo({ ...draft, before: null })).toBe(false);
    expect(isOneOfTwo({ ...draft, before: before({ made_by: null }) })).toBe(false);
    expect(isOneOfTwo({ ...draft, before: before({ was_approved: true }) })).toBe(false);
    expect(isOneOfTwo({ ...draft, made_by: null, before: before() })).toBe(false);
    expect(isOneOfTwo({ ...draft, status: "approved", before: before() })).toBe(false);
    expect(isOneOfTwo({ ...draft, kind: "answer", before: before() })).toBe(false);
    // A mix of the two begins like the one it was made from.
    expect(isOneOfTwo({ ...draft, before: before({ opens: "work" }) })).toBe(false);
  });

  it("are told apart by what differs", () => {
    const openings = { ...draft, before: before() };
    expect(tellApart(openings)).toBe("This one begins with your closest work, the other with what they do.");
    expect(describeVersions(openings)).toEqual(["Begins with your closest work", "Begins with what they do"]);
    const tones = { ...draft, before: before({ tone: "own", opens: "work" }) };
    expect(tellApart(tones)).toBe("This one is plain, and the other sounds like you.");
    expect(describeVersions(tones)).toEqual(["Plain", "Like you"]);
    const both = { ...draft, before: before({ tone: "warm" }) };
    expect(tellApart(both)).toBe(
      "This one is plain and begins with your closest work. The other is warm and begins with what they do.",
    );
    expect(describeVersions(both)).toEqual(["Plain, begins with your closest work", "Warm, begins with what they do"]);
    expect(describeVersions({ ...draft, before: before({ opens: null, tone: null }) })).toEqual(["", ""]);
  });
});

type Lines = WrittenText["lines"];
const says = (text: string, ...work: string[]): CheckedSentence => ({
  text, doubts: [], vouched: false, skills: [], habits: [], typos: [], kept: false, ad: [],
  profile: work.map((line) => ({ text: line, where: null })),
});
const line = (gap: boolean, ...sentences: CheckedSentence[]): Lines[number] => ({ kind: "text", gap, sentences });

describe("The paragraphs of a letter", () => {
  it("leave out the greeting and the end, and stay the way the API knows them", () => {
    const lines: Lines = [
      { kind: "greeting", gap: false, sentences: [says("Hi team,")] },
      line(true, says("One."), says("Two.")),
      line(true, says("Three:")),
      line(false, says("- four")),
      { kind: "closing", gap: true, sentences: [says("Best,")] },
    ];
    expect(paragraphsOf({ lines })).toEqual(["One. Two.", "Three:\n- four"]);
  });
});

describe("Something told twice in a mix", () => {
  const about = (...work: string[]) => [line(true, says("Something.", ...work))];
  const first = [about("the index", "the bookings"), about("Docker"), about("the index")];
  const second = [about("Docker"), about("the index"), about("the index")];

  it("is work that one paragraph has from each draft", () => {
    expect(toldTwice([first, second], [0, 1, 0])).toEqual([0, 1]);
    expect(toldTwice([first, second], [0, 0, 0])).toBeNull();
  });

  it("isn't an end that comes back to the beginning in each of them", () => {
    const other = [about("the index"), about("the students"), about("the index")];
    expect(toldTwice([first, other], [0, 1, 1])).toBeNull();
  });

  it("isn't a paragraph that one of them doesn't have", () => {
    expect(toldTwice([first, second.slice(0, 1)], [1, 0, 1])).toEqual([0, 1]);
    expect(toldTwice([first, second.slice(0, 1)], [0, 1, 1])).toBeNull();
  });
});

describe("What we found about their writing", () => {
  const found = { length: "short", contracts: null, links: true, dashes: false } as Manner;
  const choices: WritingChoices = { tone: null, spelling: "ad", avoided: [], greeting: null, goodbye: null, says: {}, passages: null };

  it("holds until they put it right, and again when they take that back", () => {
    expect(holds(found, choices.says, "length")).toBe("short");
    const corrected = correct({ found, choices }, "length", "long");
    expect(corrected.says).toEqual({ length: "long" });
    expect(holds(found, corrected.says, "length")).toBe("long");
    expect(hasCorrections(corrected)).toBe(true);
    // The same as we found is no correction, so a new text of theirs can still change it.
    expect(hasCorrections(correct({ found, choices: corrected }, "length", "short"))).toBe(false);
    expect(correct({ found, choices }, "links", false).says).toEqual({ links: false });
  });
});
