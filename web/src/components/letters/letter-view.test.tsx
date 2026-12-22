import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckedSentence, WrittenText } from "@/lib/api/client";

import { LetterView } from "./letter-view";

type Call = [body: unknown, options?: { onSuccess?: (letter: WrittenText) => void }];
const action = () => ({ mutate: vi.fn<(...call: Call) => void>(), reset: vi.fn(), isPending: false, error: null });
const actions = {
  edit: action(), decide: action(), sayAgain: action(), goBack: action(), approve: action(), remove: action(),
};
vi.mock("@/lib/api/texts", () => ({
  useLetter: () => actions,
  useDownloadWord: () => ({ mutate: vi.fn(), isPending: false, error: null }),
}));

beforeEach(() => Object.values(actions).forEach(({ mutate }) => mutate.mockReset()));
afterEach(cleanup);

function sentence(text: string, changes: Partial<CheckedSentence> = {}): CheckedSentence {
  return { text, doubts: [], vouched: false, habits: [], kept: false, ad: [], profile: [], ...changes };
}

const TRUE = sentence("I built pipelines.", { profile: [{ text: "Built pipelines", where: "Kuura" }] });
const LED = sentence("I led nine people.", { doubts: ["Your profile doesn't mention nine."] });
const THRILLED = sentence("I'm thrilled.", { habits: ["Say what interests you."] });

function letter(sentences: CheckedSentence[], changes: Partial<WrittenText> = {}): WrittenText {
  return {
    id: "a", kind: "letter", question: null, max_chars: null, own_words: null, short: false, status: "draft",
    body: "The letter.", lines: [{ kind: "text", gap: false, sentences }], words: 9,
    in_doubt: sentences.filter(({ doubts, vouched }) => doubts.length && !vouched).length,
    could_be_plainer: sentences.filter(({ habits, kept }) => habits.length && !kept).length,
    advice: [], steps: [], made_by: "gpt-oss-120b on Groq", problem: null, retry_at: null, has_previous: false,
    approved_at: null, updated_at: "2026-12-22T10:00:00Z", ...changes,
  };
}

const view = (shown: WrittenText) => (
  <LetterView applicationId="b" letter={shown} titleId="title" name="Cover letter" onNew={vi.fn()} />
);
const panel = () => screen.queryByRole("region", { name: "About this sentence" });
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
/** What the API answers to the last press. */
const answers = (name: keyof typeof actions, with_: WrittenText) => actions[name].mutate.mock.lastCall?.[1]?.onSuccess?.(with_);

describe("LetterView", () => {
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
    expect(screen.getByRole("link", { name: /Print or save as PDF/ }).getAttribute("href")).toBe("/print/letters/b");
  });
});
