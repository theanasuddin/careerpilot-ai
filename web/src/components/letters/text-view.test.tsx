import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckedSentence, WrittenText } from "@/lib/api/client";
import type { ProfileChange } from "@/lib/api/undo";

import { Exports } from "./exports";
import { TextView } from "./text-view";

type Call = [body: unknown, options?: { onSuccess?: (letter: WrittenText) => void }];
const action = () => ({ mutate: vi.fn<(...call: Call) => void>(), reset: vi.fn(), isPending: false, error: null });
const actions = {
  edit: action(), decide: action(), correct: action(), sayAgain: action(), goBack: action(), approve: action(), remove: action(),
};
vi.mock("@/lib/api/texts", () => ({
  useText: () => actions,
  useDownloadText: () => ({ mutate: vi.fn(), isPending: false, error: null }),
}));
const profile = { add: vi.fn<(names: string[], options: { onSuccess: (change: ProfileChange) => void }) => void>(), undo: vi.fn() };
vi.mock("@/lib/api/undo", () => ({
  useAddSkills: () => ({ mutate: profile.add, isPending: false, error: null }),
  useUndoOnProfile: () => ({ mutate: profile.undo, reset: vi.fn(), isPending: false, error: null }),
}));
const copied = vi.fn(() => Promise.resolve());
Object.defineProperty(navigator, "clipboard", { value: { writeText: copied }, configurable: true });

beforeEach(() => {
  Object.values(actions).forEach(({ mutate }) => mutate.mockReset());
  Object.values(profile).forEach((mutate) => mutate.mockReset());
  copied.mockClear();
});
afterEach(cleanup);

function sentence(text: string, changes: Partial<CheckedSentence> = {}): CheckedSentence {
  return { text, doubts: [], vouched: false, skills: [], habits: [], typos: [], kept: false, ad: [], profile: [], ...changes };
}

const TRUE = sentence("I built pipelines.", { profile: [{ text: "Built pipelines", where: "Kuura" }] });
const LED = sentence("I led nine people.", { doubts: ["Your profile doesn't mention nine."] });
const THRILLED = sentence("I'm thrilled.", { habits: ["Say what interests you."] });
const RECIEVED = sentence("It recieved orders.", {
  typos: [{ word: "recieved", meant: ["received"], what: "\u201crecieved\u201d looks like a typo." }],
});

function letter(sentences: CheckedSentence[], changes: Partial<WrittenText> = {}): WrittenText {
  return {
    id: "a", kind: "letter", question: null, max_chars: null, only_you: null, asks: null, story: null, earlier: null,
    own_words: null, short: false, status: "draft", body: "The letter.",
    lines: [{ kind: "text", gap: false, sentences }], words: 9, chars: 11, checked: true, language: "en",
    in_doubt: sentences.filter(({ doubts, vouched }) => doubts.length && !vouched).length,
    could_be_plainer: sentences.filter(({ habits, kept }) => habits.length && !kept).length,
    misspelt: sentences.filter(({ typos, kept }) => typos.length && !kept).length,
    advice: [], steps: [], made_by: "gpt-oss-120b on Groq", problem: null, retry_at: null, before: null, tone: null, opens: null,
    approved_at: null, updated_at: "2026-12-22T10:00:00Z", ...changes,
  };
}

const answer = (sentences: CheckedSentence[], changes: Partial<WrittenText> = {}) =>
  letter(sentences, { kind: "answer", question: "Why us?", body: "The answer.", max_chars: 500, ...changes });
const view = (shown: WrittenText) => (
  <TextView applicationId="b" text={shown} title={<h2>{shown.question ?? "Cover letter"}</h2>} onNew={vi.fn()}>
    <Exports applicationId="b" letter={shown} />
  </TextView>
);
const panel = () => screen.queryByRole("region", { name: "About this sentence" });
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
/** What the API answers to the last press. */
const answers = (name: keyof typeof actions, with_: WrittenText) => actions[name].mutate.mock.lastCall?.[1]?.onSuccess?.(with_);

describe("TextView", () => {
  it("goes through the sentences that need a look, one after the other", () => {
    const { rerender } = render(view(letter([TRUE, LED, THRILLED])));
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Approve" }).disabled).toBe(true);
    press("Go through them");
    expect(within(panel()!).getByText("Is this true?")).toBeTruthy();
    expect(within(panel()!).getByText("Your profile doesn't mention nine.")).toBeTruthy();

    press("Yes, it's true");
    expect(actions.decide.mutate.mock.lastCall?.[0]).toEqual({ sentence: LED.text, decision: "vouch" });
    const vouched = letter([TRUE, { ...LED, vouched: true }, THRILLED]);
    answers("decide", vouched);
    rerender(view(vouched));
    expect(within(panel()!).getByText("This could sound more like you")).toBeTruthy();

    // Nothing in doubt any more, so it's up to them.
    press("Approve");
    expect(actions.approve.mutate).toHaveBeenCalled();
  });

  it("offers to put a skill on their profile that they've vouched for", () => {
    const kafka = sentence("I've run Kafka for years.", { doubts: ["Your profile doesn't mention Kafka."], skills: ["Apache Kafka"] });
    const { rerender } = render(view(letter([kafka])));
    press("Look at it");
    press("Yes, it's true");
    const vouched = letter([{ ...kafka, vouched: true }]);
    answers("decide", vouched);
    rerender(view(vouched));
    expect(screen.getByText("Apache Kafka isn't on your profile yet.")).toBeTruthy();

    press("Add it");
    expect(profile.add.mock.lastCall?.[0]).toEqual(["Apache Kafka"]);
    const change = { before: {}, after: {} } as ProfileChange;
    act(() => profile.add.mock.lastCall![1].onSuccess(change));
    expect(screen.getByText("Apache Kafka is on your profile now.")).toBeTruthy();
    press("Undo");
    expect(profile.undo.mock.lastCall?.[0]).toBe(change);
    expect(screen.queryByText("Apache Kafka is on your profile now.")).toBeNull();
  });

  it("shows what a sentence rests on", () => {
    render(view(letter([TRUE])));
    expect(panel()).toBeNull();
    press(TRUE.text);
    expect(within(panel()!).getByText("What this rests on")).toBeTruthy();
    expect(within(panel()!).getByText(/Built pipelines/)).toBeTruthy();
    press(TRUE.text);
    expect(panel()).toBeNull();
  });

  it("says nothing about sources for a sentence that only has their word", () => {
    render(view(letter([{ ...LED, vouched: true }])));
    press(LED.text);
    expect(within(panel()!).getByText("You said it's true.")).toBeTruthy();
    expect(within(panel()!).queryByText(/claims nothing that needs it/)).toBeNull();
  });

  it("puts a typo right, and takes that back", () => {
    const draft = letter([TRUE, RECIEVED]);
    const { rerender } = render(view(draft));
    expect(screen.getByText("1 sentence has a typo.")).toBeTruthy();
    expect(screen.getByText("recieved").className).toContain("decoration-wavy");
    press("Look at it");
    expect(within(panel()!).getByText("Check the spelling")).toBeTruthy();
    expect(within(panel()!).getByText(/recieved\u201d looks like a typo/)).toBeTruthy();

    press("Change to \u201creceived\u201d");
    expect(actions.correct.mutate.mock.lastCall?.[0]).toEqual({ sentence: RECIEVED.text, word: "recieved", meant: "received" });
    const right = letter([TRUE, sentence("It received orders.")]);
    answers("correct", right);
    rerender(view(right));
    expect(panel()).toBeNull();
    expect(screen.getByText("\u201crecieved\u201d is now \u201creceived\u201d.")).toBeTruthy();
    press("Undo");
    expect(actions.edit.mutate.mock.lastCall?.[0]).toBe(draft.body);
  });

  it("offers one correction for a word that's there twice", () => {
    render(view(letter([{ ...RECIEVED, text: "It recieved what I recieved.", typos: [...RECIEVED.typos, ...RECIEVED.typos] }])));
    expect(screen.getAllByText("recieved")).toHaveLength(2);
    press("Look at it");
    expect(screen.getAllByRole("button", { name: /Change to/ })).toHaveLength(1);
  });

  it("asks whether it's true first, and lets someone keep a word", () => {
    const { rerender } = render(view(letter([{ ...RECIEVED, doubts: LED.doubts }])));
    press("Go through them");
    expect(within(panel()!).getByText("Is this true?")).toBeTruthy();
    expect(screen.getByRole("button", { name: /Change to/ })).toBeTruthy();
    press("Yes, it's true");
    const vouched = letter([{ ...RECIEVED, doubts: LED.doubts, vouched: true }]);
    answers("decide", vouched);
    rerender(view(vouched));
    expect(within(panel()!).getByText("Check the spelling")).toBeTruthy();

    press("Keep it like this");
    expect(actions.decide.mutate.mock.lastCall?.[0]).toEqual({ sentence: RECIEVED.text, decision: "keep" });
    const kept = letter([{ ...RECIEVED, kept: true }]);
    answers("decide", kept);
    rerender(view(kept));
    expect(panel()).toBeNull();
    expect(screen.queryByText("Wavy")).toBeNull();
    press(RECIEVED.text);
    expect(within(panel()!).getByText("You kept it as it is.")).toBeTruthy();
  });

  it("takes a removed sentence back, and an approval with it", () => {
    const draft = letter([TRUE, LED]);
    const { rerender } = render(view(draft));
    press("Look at it");
    press("Take it out");
    answers("decide", letter([TRUE]));
    rerender(view(draft));
    press("Undo");
    expect(actions.edit.mutate.mock.lastCall?.[0]).toBe(draft.body);

    const approved = letter([TRUE], { status: "approved", approved_at: "2026-12-22T10:00:00Z" });
    rerender(view(approved));
    press(TRUE.text);
    press("Take it out");
    answers("decide", letter([]));
    rerender(view(approved));
    press("Undo");
    expect(actions.goBack.mutate).toHaveBeenCalled();
  });

  it("has nothing left to undo once it's approved", () => {
    const draft = letter([TRUE, THRILLED]);
    const { rerender } = render(view(draft));
    press("Look at it");
    press("Take it out");
    answers("decide", letter([TRUE]));
    rerender(view(letter([TRUE])));
    expect(screen.getByText("That sentence is out.")).toBeTruthy();
    press("Approve");
    answers("approve", letter([TRUE]));
    rerender(view(letter([TRUE], { status: "approved", approved_at: "2026-12-22T10:00:00Z" })));
    expect(screen.queryByText("That sentence is out.")).toBeNull();
    expect(screen.getByRole("button", { name: "Download PDF" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Change the design" }).getAttribute("href")).toBe(
      "/documents/design?for=b&show=letter",
    );
  });

  it("copies an answer when they approve it, and whenever they need it after that", async () => {
    const { rerender } = render(view(answer([TRUE])));
    expect(screen.getByText("A draft, 11 of 500 characters.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Copy" })).toBeNull();
    press("Approve and copy");
    expect(actions.approve.mutate).toHaveBeenCalled();
    expect(copied).toHaveBeenLastCalledWith("The answer.");

    rerender(view(answer([TRUE], { status: "approved", approved_at: "2026-12-22T10:00:00Z", chars: 512 })));
    expect(screen.getByText(/512 characters, 12 more than the form takes/)).toBeTruthy();
    press("Copy");
    expect(copied).toHaveBeenCalledTimes(2);
    expect(await screen.findByRole("button", { name: "Copied" })).toBeTruthy();
  });

  it("has nothing to check about what only they can know", () => {
    render(view(answer([sentence("5,000 euros a month.")], {
      only_you: "Only you know what you'd like to earn.", checked: false, made_by: null, max_chars: null,
      status: "approved", approved_at: "2026-12-22T10:00:00Z",
    })));
    expect(screen.getByText("Yours, 11 characters.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "5,000 euros a month." })).toBeNull();
    expect(screen.queryByRole("button", { name: /Approve/ })).toBeNull();
  });

  it("leaves a letter in another language to them", () => {
    const said = "Rakensin saman saunavuoroille.";
    render(view(letter([sentence(said)], { language: "fi", checked: false, made_by: null })));
    expect(screen.getByText(said).lang).toBe("fi");
    expect(screen.getByText(/^The checks only know English/)).toBeTruthy();
    expect(screen.queryByText(/^Every sentence rests on/)).toBeNull();
    // There's nothing to show about a sentence.
    expect(screen.queryByRole("button", { name: said })).toBeNull();
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Approve" }).disabled).toBe(false);
  });

  it("still shows a typo in it, and leaves the writing to them", () => {
    render(view(answer([sentence("From March."), RECIEVED], {
      only_you: "Only you know when you can start.", checked: false, made_by: null, max_chars: null,
      status: "approved", approved_at: "2026-12-22T10:00:00Z",
    })));
    expect(screen.queryByRole("button", { name: "From March." })).toBeNull();
    press("Look at it");
    expect(screen.getByRole("button", { name: /Change to/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Write it again" })).toBeNull();
    expect(screen.queryByText(/claims nothing that needs it/)).toBeNull();
  });
});
