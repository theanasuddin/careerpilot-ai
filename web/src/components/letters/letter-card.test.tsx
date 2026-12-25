import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, WrittenText, WrittenTexts } from "@/lib/api/client";

import { LetterCard } from "./letter-card";

const action = vi.hoisted(() => () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null }));
const { write, inDemo } = vi.hoisted(() => ({ write: vi.fn(), inDemo: vi.fn(() => false) }));
let texts: WrittenTexts;
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: inDemo }));
vi.mock("@/lib/api/texts", () => ({
  useTexts: () => ({ data: texts }),
  useWriteLetter: () => ({ ...action(), mutate: write }),
  useSaveOwnLetter: action,
  useText: () => ({
    edit: action(), decide: action(), correct: action(), sayAgain: action(), goBack: action(), approve: action(), remove: action(),
  }),
  useDownloadText: action,
  useDownloadWithCv: action,
}));

const LETTER: WrittenText = {
  id: "a", kind: "letter", question: null, max_chars: null, only_you: null, asks: null, earlier: null,
  own_words: null, short: false, status: "draft", body: "The letter.",
  lines: [{ kind: "text", gap: false, sentences: [{ text: "The letter.", doubts: [], vouched: false, habits: [], typos: [], kept: false, ad: [], profile: [] }] }],
  words: 2, chars: 11, checked: true, language: "en", in_doubt: 0, could_be_plainer: 0, misspelt: 0, advice: [], steps: [], made_by: "gpt-oss-120b on Cloudflare",
  problem: null, retry_at: null, has_previous: false, approved_at: null, updated_at: "2026-12-22T10:00:00Z",
};

const job = { language: "en", company: { name: "Tulva" } };
const card = () => <LetterCard application={{ id: "b", stage: "saved", job } as ApplicationDetail} />;

function setTexts(changes: Partial<WrittenText> | null, more: Partial<WrittenTexts> = {}) {
  texts = {
    letter: changes && { ...LETTER, ...changes }, better_writer: true, answers: [], can_write: true,
    letters_left: 7, letters_a_day: 8, answers_left: 12, answers_a_day: 12, ...more,
  };
}
function show(changes: Partial<WrittenText> = {}) {
  setTexts(changes);
  render(card());
}
const newDraft = () => screen.queryByRole("button", { name: "Write a new draft" });

beforeEach(() => {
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
    expect(write).toHaveBeenCalledWith({ own_words: null, short: false }, expect.anything());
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

describe("LetterCard in the demo", () => {
  const recorded = { application_id: "b", company: "Kaarnavene Labs" };
  const watch = () => screen.queryByRole("button", { name: "Watch it being written" });
  beforeEach(() => inDemo.mockReturnValue(true));
  afterEach(() => inDemo.mockReturnValue(false));

  it("plays back how a letter was written, beside the one that's there", () => {
    setTexts({ made_by: null }, { better_writer: false, recorded });
    const { rerender } = render(card());
    fireEvent.click(watch()!);
    expect(write).toHaveBeenCalledWith({ own_words: null, short: false }, expect.anything());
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
