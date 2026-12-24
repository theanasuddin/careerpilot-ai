import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, WrittenText, WrittenTexts } from "@/lib/api/client";

import { LetterCard } from "./letter-card";

const action = vi.hoisted(() => () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null }));
let texts: WrittenTexts;
vi.mock("@/lib/api/queries", () => ({ useMe: () => ({ data: { profile: { full_name: "Mira Lind" } } }) }));
vi.mock("@/lib/api/texts", () => ({
  useTexts: () => ({ data: texts }),
  useWriteLetter: action,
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
  words: 2, chars: 11, in_doubt: 0, could_be_plainer: 0, misspelt: 0, advice: [], steps: [], made_by: "gpt-oss-120b on Cloudflare",
  problem: null, retry_at: null, has_previous: false, approved_at: null, updated_at: "2026-12-22T10:00:00Z",
};

function show(changes: Partial<WrittenText> = {}) {
  texts = {
    letter: { ...LETTER, ...changes }, better_writer: true, answers: [], can_write: true,
    letters_left: 7, letters_a_day: 8, answers_left: 12, answers_a_day: 12,
  };
  const job = { language: "en", company: { name: "Tulva" } };
  render(<LetterCard application={{ id: "b", stage: "saved", job } as ApplicationDetail} />);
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
});
