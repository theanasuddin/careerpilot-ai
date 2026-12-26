import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckedSentence, WrittenText } from "@/lib/api/client";

import { CompareView } from "./compare-view";

const { mix, push } = vi.hoisted(() => ({ mix: vi.fn(), push: vi.fn() }));
let letter: WrittenText | null;
let other: WrittenText;
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api/texts", () => ({
  useTexts: () => ({ data: { letter } }),
  usePreviousText: () => ({ data: other }),
  useText: () => ({ mix: { mutate: mix, isPending: false, error: null } }),
}));

const sentence = (text: string, work: string[] = [], changes: Partial<CheckedSentence> = {}): CheckedSentence => ({
  text, doubts: [], vouched: false, skills: [], habits: [], typos: [], kept: false, ad: [],
  profile: work.map((line) => ({ text: line, where: null })), ...changes,
});
const version = (paragraphs: CheckedSentence[], changes: Partial<WrittenText> = {}): WrittenText => ({
  id: "a", kind: "letter", question: null, max_chars: null, only_you: null, asks: null, story: null, earlier: null,
  own_words: null, short: false, status: "draft", body: "The letter.",
  lines: [
    { kind: "greeting", gap: false, sentences: [sentence("Dear team,")] },
    ...paragraphs.map((each) => ({ kind: "text" as const, gap: true, sentences: [each] })),
    { kind: "closing", gap: true, sentences: [sentence("Kind regards,")] },
  ],
  words: 120, chars: 600, checked: true, language: "en", in_doubt: 0, could_be_plainer: 0, misspelt: 0, advice: [], steps: [],
  made_by: "qwen3.8-27b on Groq", problem: null, retry_at: null, tone: "plain", opens: "work",
  before: { tone: "plain", opens: "them", made_by: "qwen3.8-27b on Groq", was_approved: false },
  approved_at: null, updated_at: "2026-12-26T05:00:00Z", ...changes,
});

const pick = (row: number, draft: string | RegExp) =>
  fireEvent.click(within(screen.getByRole("group", { name: `Paragraph ${row}` })).getByRole("radio", { name: draft }));
const use = () => fireEvent.click(screen.getByRole("button", { name: "Use this letter" }));
const chosen = () => mix.mock.lastCall?.[0];

beforeEach(() => {
  mix.mockReset();
  push.mockReset();
  letter = version([sentence("I built the booking.", ["the booking"]), sentence("I moved it to Docker.", ["Docker"])]);
  other = version(
    [sentence("Your system has to hold.", ["Docker"]), sentence("I also taught.", ["teaching"]), sentence("I could show it.")],
    { opens: "them", words: 150, before: null },
  );
});
afterEach(cleanup);

describe("CompareView", () => {
  it("begins with the letter that's there, and takes paragraphs from both", () => {
    render(<CompareView applicationId="b" />);
    expect(screen.getByText("Begins with your closest work, 120 words")).toBeTruthy();
    expect(screen.getByText("Begins with what they do, 150 words")).toBeTruthy();
    expect(screen.getByText(/all from Draft A\./)).toBeTruthy();
    pick(2, "Draft B");
    expect(screen.getByText(/with paragraphs from both\./)).toBeTruthy();
    use();
    expect(chosen()).toEqual(["I built the booking.", "I also taught."]);
    mix.mock.lastCall?.[1].onSuccess();
    expect(push).toHaveBeenCalledWith("/applications/b#letter");
  });

  it("takes all of one with one press, and leaves out what the other doesn't have", () => {
    render(<CompareView applicationId="b" />);
    fireEvent.click(screen.getByRole("button", { name: "Take all of it (Draft B)" }));
    use();
    expect(chosen()).toEqual(["Your system has to hold.", "I also taught.", "I could show it."]);
    pick(3, "Leave it out, like Draft A");
    use();
    expect(chosen()).toEqual(["Your system has to hold.", "I also taught."]);
  });

  it("says when a mix would tell about the same work twice", () => {
    render(<CompareView applicationId="b" />);
    const twice = () => screen.queryByText(/^Paragraphs 1 and 2 rest on the same lines/);
    expect(twice()).toBeNull();
    pick(1, "Draft B");
    expect(twice()).toBeTruthy();
    pick(2, "Draft B");
    expect(twice()).toBeNull();
  });

  it("says what still needs a look, and that a mix needs approval again", () => {
    letter = version([sentence("I led nine people.", [], { doubts: ["Not on your profile."] })], {
      approved_at: "2026-12-26T06:00:00Z",
    });
    render(<CompareView applicationId="b" />);
    expect(screen.getByText("One sentence in it still needs a look.")).toBeTruthy();
    expect(screen.queryByText(/needs your approval again/)).toBeNull();
    pick(1, "Draft B");
    expect(screen.getByText(/It needs your approval again\./)).toBeTruthy();
  });

  it("has nothing to compare while there's one, or while one is being written", () => {
    letter = version([sentence("I built it.")], { before: null });
    const { rerender } = render(<CompareView applicationId="b" />);
    expect(screen.getByRole("heading", { name: "There's just one version of this letter" })).toBeTruthy();
    letter = version([sentence("I built it.")], { status: "writing" });
    rerender(<CompareView applicationId="b" />);
    expect(screen.getByRole("heading", { name: "One of them is still being written" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Go to the letter" }).getAttribute("href")).toBe("/applications/b#letter");
  });
});
