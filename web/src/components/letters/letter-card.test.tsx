import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, WrittenText, WrittenTexts } from "@/lib/api/client";
import { choicesWith, SONNET } from "@/lib/models.fixture";

import { LetterCard } from "./letter-card";

const action = vi.hoisted(() => () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null }));
const { write, variables, inDemo, choices } = vi.hoisted(() => ({
  write: vi.fn(),
  /** The models they've picked. */
  choices: vi.fn<() => object | undefined>(),
  /** What they asked for last. */
  variables: vi.fn<() => object | undefined>(),
  inDemo: vi.fn(() => false),
}));
let texts: WrittenTexts;
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: inDemo }));
vi.mock("@/lib/api/models", () => ({
  useModelChoices: () => ({ data: choices() }), useOfferedModels: () => ({}), usePickModel: () => ({}),
}));
vi.mock("@/lib/api/texts", () => ({
  useTexts: () => ({ data: texts }),
  useWriteLetter: () => ({ ...action(), mutate: write, variables: variables() }),
  useSaveOwnLetter: action,
  useText: () => ({
    edit: action(), decide: action(), correct: action(), sayAgain: action(), goBack: action(), approve: action(), remove: action(),
  }),
  useDownloadText: action,
}));
vi.mock("@/lib/api/undo", () => ({ useAddSkills: action, useUndoOnProfile: action }));

const LETTER: WrittenText = {
  id: "a", kind: "letter", question: null, max_chars: null, only_you: null, asks: null, story: null, earlier: null,
  own_words: null, short: false, status: "draft", body: "The letter.",
  lines: [{ kind: "text", gap: false, sentences: [{ text: "The letter.", doubts: [], vouched: false, skills: [], habits: [], typos: [], kept: false, ad: [], profile: [] }] }],
  words: 2, chars: 11, checked: true, language: "en", in_doubt: 0, could_be_plainer: 0, misspelt: 0, advice: [], steps: [], made_by: "gpt-oss-120b on Cloudflare",
  problem: null, retry_at: null, before: null, tone: null, opens: null, approved_at: null, updated_at: "2026-12-22T10:00:00Z",
};

/** What a press asks for when nobody has said anything. */
const LIKE_THE_AD = { own_words: null, short: false, tone: "formal", opens: "them" };

const job = { language: "en", company: { name: "Tulva" } };
const card = () => <LetterCard application={{ id: "b", stage: "saved", job } as ApplicationDetail} />;

function setTexts(changes: Partial<WrittenText> | null, more: Partial<WrittenTexts> = {}) {
  texts = {
    letter: changes && { ...LETTER, ...changes }, better_writer: true, answers: [], can_write: true,
    letters_left: 7, letters_a_day: 8, answers_left: 12, answers_a_day: 12,
    suits: { tone: "formal", why: "A public employer reads it." }, usual_tone: "formal", has_own_tone: false, ...more,
  };
}
function show(changes: Partial<WrittenText> = {}) {
  setTexts(changes);
  render(card());
}
const newDraft = () => screen.queryByRole("button", { name: "Write a new draft" });

beforeEach(() => {
  write.mockClear();
  Element.prototype.scrollIntoView = vi.fn();
  window.matchMedia = vi.fn(() => ({ matches: true }) as MediaQueryList);
});
afterEach(cleanup);

describe("LetterCard", () => {
  it("offers a new draft when a better writer has time", () => {
    show();
    expect(screen.getByText(/^The model that writes best was busy/)).toBeTruthy();
    fireEvent.click(newDraft()!);
    expect(screen.getByRole("heading", { name: "A new draft" })).toBeTruthy();
    expect(screen.getByText(/^The letter you have stays/)).toBeTruthy();
    expect(document.activeElement).toBe(screen.getByRole("textbox", { name: /^Why this job/ }));
  });

  it("names the model that they've picked since", () => {
    choices.mockReturnValue(choicesWith({ writing: SONNET }));
    show();
    expect(screen.getByText(/^Claude Sonnet 5.6 didn't write this draft\. It has time now/)).toBeTruthy();
    fireEvent.click(newDraft()!);
    expect(screen.getByRole("button", { name: "Which model? Claude Sonnet 5.6" })).toBeTruthy();
    choices.mockReset();
  });

  it("leaves a letter alone that they're happy with, or that needs something else first", () => {
    show({ status: "approved", approved_at: "2026-12-22T11:00:00Z" });
    expect(newDraft()).toBeNull();
    cleanup();
    show({ problem: "broke_off" });
    expect(newDraft()).toBeNull();
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });

  it("goes along with whoever pressed the button", () => {
    setTexts(null);
    const { rerender } = render(card());
    fireEvent.click(screen.getByRole("button", { name: "Write a draft" }));
    expect(write).toHaveBeenCalledWith({ ...LIKE_THE_AD, two: false }, expect.anything());
    setTexts({ status: "writing", body: "" });
    rerender(card());
    const heading = () => screen.getByRole("heading", { name: "Cover letter" });
    expect(document.activeElement).toBe(heading());
    expect(screen.getByText(/^Being written\./)).toBeTruthy();
    setTexts({});
    rerender(card());
    expect(document.activeElement).toBe(heading());
  });
});

describe("The tone of a letter", () => {
  const tone = (name: string) => screen.queryByRole<HTMLInputElement>("radio", { name });
  const wanted = () => write.mock.lastCall?.[0];

  it("is the usual one until they pick another, and says which one suits the ad", () => {
    setTexts(null);
    render(card());
    expect(tone("Formal")!.checked).toBe(true);
    expect(screen.getByText(/^It suits this ad\. A public employer reads it\./)).toBeTruthy();
    fireEvent.click(tone("Lively")!);
    expect(screen.getByText(/^Formal would suit this ad\./)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Write a draft" }));
    expect(wanted()).toEqual({ ...LIKE_THE_AD, tone: "lively", two: false });
  });

  it("can be their own once there are texts of theirs, also while the form is open", () => {
    setTexts(null);
    const { rerender } = render(card());
    expect(tone("Like you")).toBeNull();
    const more = screen.getByRole("link", { name: "Make it sound like you" });
    expect(more.getAttribute("href")).toBe("/documents/writing");
    // They've added one, and come back.
    setTexts(null, { has_own_tone: true, usual_tone: "own" });
    rerender(card());
    expect(tone("Like you")!.checked).toBe(true);
  });

  it("stays the same for the next draft of a letter", () => {
    setTexts({ tone: "warm", opens: "them" });
    render(card());
    fireEvent.click(newDraft()!);
    expect(tone("Warm")!.checked).toBe(true);
  });
});

describe("Two drafts to choose from", () => {
  const two = () => screen.getByRole<HTMLButtonElement>("button", { name: "Write two to choose from" });

  it("count as two letters", () => {
    setTexts(null);
    render(card());
    fireEvent.click(two());
    expect(write).toHaveBeenLastCalledWith({ ...LIKE_THE_AD, two: true }, expect.anything());
    cleanup();
    setTexts(null, { letters_left: 1 });
    render(card());
    expect(two().disabled).toBe(true);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Write a draft" }).disabled).toBe(false);
  });

  it("say what's different about them, and stand side by side", () => {
    const before = { tone: "plain" as const, opens: "them" as const, made_by: "qwen3.8-27b on Groq", was_approved: false };
    show({ tone: "plain", opens: "work", before });
    expect(screen.getByText(/^There are two drafts\. This one begins with your closest work, the other with what they do\.$/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Compare them" }).getAttribute("href")).toBe("/applications/b/compare");
  });

  it("aren't offered as a choice once one of them was approved", () => {
    show({ tone: "plain", opens: "work", before: { tone: "plain", opens: "them", made_by: "qwen", was_approved: true } });
    expect(screen.queryByText(/^There are two drafts/)).toBeNull();
  });

  it("can be made of the one that's there", async () => {
    show({ tone: "warm", opens: "them", own_words: "I pay with it." });
    const menu = screen.getByRole("button", { name: "More for this letter" });
    fireEvent.keyDown(menu, { key: "Enter" });
    fireEvent.click(await screen.findByRole("menuitem", { name: "Write one that begins differently" }));
    // They've said why this job, so that's another way to begin.
    expect(write).toHaveBeenLastCalledWith(
      { own_words: "I pay with it.", short: false, tone: "warm", opens: "reason", two: false },
      expect.anything(),
    );
  });

  it("can turn out to be one, and the other can still be written", () => {
    variables.mockReturnValue({ ...LIKE_THE_AD, two: true });
    show({ tone: "formal", opens: "them", problem: "models_busy" });
    expect(screen.getByText(/^This is one draft instead of two\. The free models are all busy\./)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Write the other one" }));
    expect(write).toHaveBeenLastCalledWith({ ...LIKE_THE_AD, opens: "work", two: false }, expect.anything());
    variables.mockReturnValue(undefined);
  });
});

describe("LetterCard in the demo", () => {
  const recorded: NonNullable<WrittenTexts["recorded"]> = {
    application_id: "b", company: "Kaarnavene Labs", takes: [{ tone: "plain", opens: "them" }],
  };
  const inTones = {
    ...recorded,
    takes: [...recorded.takes, { tone: "own" as const, opens: "them" as const }, { tone: "own" as const, opens: "work" as const }],
  };
  const watch = () => screen.queryByRole("button", { name: "Watch it being written" });
  beforeEach(() => inDemo.mockReturnValue(true));
  afterEach(() => inDemo.mockReturnValue(false));

  it("plays back how a letter was written, beside the one that's there", () => {
    setTexts({ made_by: null }, { better_writer: false, recorded });
    const { rerender } = render(card());
    fireEvent.click(watch()!);
    expect(write).toHaveBeenCalledWith({ ...LIKE_THE_AD, two: false }, expect.anything());
    expect(screen.queryByRole("button", { name: "Pick a tone" })).toBeNull();
    setTexts({ status: "writing" }, { recorded });
    rerender(card());
    expect(screen.getByText(/^A recording of a real model at work/)).toBeTruthy();
    // That one has its steps with it.
    setTexts({}, { better_writer: false, recorded });
    rerender(card());
    expect(watch()).toBeNull();
  });

  it("asks nothing that a recording couldn't mind", () => {
    setTexts(null, { recorded });
    render(card());
    expect(watch()).toBeTruthy();
    expect(screen.queryByRole("textbox")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "I have my own" }));
    expect(screen.getByRole("heading", { name: "Your own letter" })).toBeTruthy();
  });

  it("has one for each tone, and two that begin differently where it has them", () => {
    setTexts(null, { recorded: inTones, usual_tone: "own", has_own_tone: true });
    render(card());
    const names = screen.getAllByRole("radio").map((radio) => radio.closest("label")!.textContent);
    expect(names).toEqual(["Like you", "Plain"]);
    fireEvent.click(screen.getByRole("button", { name: "Watch two to choose from" }));
    const asked = { own_words: null, short: false, opens: "them" };
    expect(write).toHaveBeenLastCalledWith({ ...asked, tone: "own", two: true }, expect.anything());
    fireEvent.click(screen.getByRole("radio", { name: "Plain" }));
    expect(screen.queryByRole("button", { name: "Watch two to choose from" })).toBeNull();
    fireEvent.click(watch()!);
    expect(write).toHaveBeenLastCalledWith({ ...asked, tone: "plain", two: false }, expect.anything());
  });

  it("lets them pick a tone next to a letter that's there", () => {
    setTexts({ made_by: null }, { recorded: inTones });
    render(card());
    fireEvent.click(screen.getByRole("button", { name: "Pick a tone" }));
    expect(screen.getAllByRole("radio")).toHaveLength(2);
  });

  it("only offers another beginning that was recorded", async () => {
    setTexts({ tone: "plain", opens: "them" }, { better_writer: false, recorded: inTones });
    render(card());
    fireEvent.keyDown(screen.getByRole("button", { name: "More for this letter" }), { key: "Enter" });
    expect(await screen.findByRole("menuitem", { name: "Write a new draft" })).toBeTruthy();
    expect(screen.queryByRole("menuitem", { name: "Write one that begins differently" })).toBeNull();
  });

  it("says where to find it from another job", () => {
    setTexts(null, { recorded: { ...recorded, application_id: "c" } });
    render(card());
    expect(watch()).toBeNull();
    const link = screen.getByRole("link", { name: "watch how one wrote the letter to Kaarnavene Labs" });
    expect(link.getAttribute("href")).toBe("/applications/c#letter");
  });

  it("does without one until there is one", () => {
    setTexts(null, { recorded: null });
    render(card());
    expect(watch()).toBeNull();
    expect(screen.getByText(/^The demo asks no models\. Paste a letter/)).toBeTruthy();
  });
});
