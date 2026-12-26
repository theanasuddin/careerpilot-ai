import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, WrittenText, WrittenTexts } from "@/lib/api/client";
import type { Story } from "@/lib/stories";

import { AnswersCard } from "./answers-card";

type Call = [body: unknown, options?: { onSuccess?: (text: WrittenText) => void }];
const action = () => ({ mutate: vi.fn<(...call: Call) => void>(), reset: vi.fn(), isPending: false, error: null });
const add = action();
const write = action();
const actions = {
  edit: action(), decide: action(), correct: action(), sayAgain: action(), goBack: action(), approve: action(), remove: action(),
};
const keep = vi.fn<(story: Story) => Promise<void>>();
let texts: WrittenTexts;
const inDemo = vi.fn(() => false);
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: () => inDemo() }));
vi.mock("@/lib/api/models", () => ({ useModelChoices: () => ({}) }));
vi.mock("@/lib/api/stories", () => ({
  useAddStory: () => ({ mutateAsync: (story: Story) => keep(story), isPending: false, error: null }),
}));
vi.mock("@/lib/api/texts", () => ({
  useTexts: () => ({ data: texts }),
  useAddQuestion: () => add,
  useWriteAnswer: () => write,
  useText: () => actions,
}));

const question = (changes: Partial<WrittenText> = {}): WrittenText => ({
  id: "a", kind: "answer", question: "Why us?", max_chars: null, only_you: null, asks: null, story: null, earlier: null,
  own_words: null, short: false, status: "draft", body: "", lines: [], words: 0, chars: 0, checked: true, language: "en", in_doubt: 0,
  could_be_plainer: 0, misspelt: 0, advice: [], steps: [], made_by: null, problem: null, retry_at: null, before: null, tone: null, opens: null,
  approved_at: null, updated_at: "2026-12-22T10:00:00Z", ...changes,
});

const show = (answers: WrittenText[] = [], changes: Partial<WrittenTexts> = {}, stage = "saved") => {
  texts = {
    letter: null, better_writer: false, answers, can_write: true, letters_left: 8, letters_a_day: 8, answers_left: 12, answers_a_day: 12,
    suits: { tone: "plain", why: "It suits most ads." }, usual_tone: "plain", has_own_tone: false,
    ...changes,
  };
  render(<AnswersCard application={{ id: "b", stage } as ApplicationDetail} />);
};
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const type = (label: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

/** What was sent last, a moment after the press. */
const sent = (mutate: typeof write.mutate) => waitFor(() => expect(mutate).toHaveBeenCalled()).then(() => mutate.mock.lastCall![0]);

beforeEach(() => {
  [add, write, ...Object.values(actions)].forEach(({ mutate }) => mutate.mockReset());
  keep.mockReset();
  keep.mockResolvedValue();
});
afterEach(cleanup);

describe("AnswersCard", () => {
  it("has a question answered as soon as it's there", () => {
    show();
    type("A question from the form", "  Why us? ");
    type(/^Room for the answer/, "300");
    press("Answer it");
    expect(add.mutate.mock.lastCall?.[0]).toEqual({ question: "Why us?", max_chars: 300 });
    add.mutate.mock.lastCall?.[1]?.onSuccess?.(question());
    expect(write.mutate.mock.lastCall?.[0]).toEqual({ id: "a", own_words: null });
  });

  it("asks no model in the demo, where they type the answer themselves", async () => {
    inDemo.mockReturnValue(true);
    show([question()]);
    type("A question from the form", "Why us?");
    press("Add it");
    add.mutate.mock.lastCall?.[1]?.onSuccess?.(question());
    expect(write.mutate).not.toHaveBeenCalled();
    type("Your answer", "I like boats.");
    press("Save");
    expect(await sent(actions.edit.mutate)).toBe("I like boats.");
    inDemo.mockReturnValue(false);
  });

  it("leaves the ones to them that only they can answer, or have answered before", () => {
    show();
    const earlier = { question: "Salary?", body: "4,800 euros.", company: "Tulva", at: "2026-12-01T10:00:00Z" };
    for (const text of [
      question({ only_you: "Only you know." }),
      question({ asks: "What was it about?" }),
      question({ earlier }),
      question({ body: "Yes." }),
    ]) {
      type("A question from the form", "Why us?");
      press("Answer it");
      add.mutate.mock.lastCall?.[1]?.onSuccess?.(text);
    }
    expect(write.mutate).not.toHaveBeenCalled();
  });

  it("takes their word for what only they can know", async () => {
    const earlier = { question: "Salary?", body: "4,800 euros.", company: "Tulva", at: "2026-12-01T10:00:00Z" };
    show([question({ only_you: "Only you know what you'd like to earn.", earlier })]);
    expect(screen.getByText("Only you know what you'd like to earn.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Write an answer" })).toBeNull();
    press("Start from this");
    press("Save");
    expect(await sent(actions.edit.mutate)).toBe("4,800 euros.");
  });

  it("asks back when the profile doesn't have it, and builds on what they say", async () => {
    show([question({ asks: "What did you disagree about?" })]);
    expect(screen.getByText("What did you disagree about?")).toBeTruthy();
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Write an answer" }).disabled).toBe(true);
    type("What would you say?", "About dbt.");
    press("Use my words as they are");
    expect(await sent(actions.edit.mutate)).toBe("About dbt.");
    press("Write an answer");
    expect(await sent(write.mutate)).toEqual({ id: "a", own_words: "About dbt." });
    // It's about nothing that other employers ask, so there's no word of keeping it.
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("keeps what they tell for the next employer who asks, when they want that", async () => {
    show([question({ asks: "What went wrong?", story: "mistake" })]);
    expect(screen.queryByRole("checkbox")).toBeNull();
    type("What would you say?", " I released on a Friday. ");
    const box = () => screen.getByRole("checkbox", { name: /^Keep it on my profile, for the next employer who asks/ });
    press("Write an answer");
    expect(await sent(write.mutate)).toEqual({ id: "a", own_words: "I released on a Friday." });
    expect(keep).not.toHaveBeenCalled();

    write.mutate.mockReset();
    fireEvent.click(box());
    press("Write an answer");
    await sent(write.mutate);
    expect(keep).toHaveBeenCalledExactlyOnceWith({ topic: "mistake", text: "I released on a Friday." });

    // When that fails, nothing else happens either.
    write.mutate.mockReset();
    keep.mockRejectedValue(new Error("offline"));
    press("Write an answer");
    await waitFor(() => expect(keep).toHaveBeenCalledTimes(2));
    expect(write.mutate).not.toHaveBeenCalled();
  });

  it("still takes their own answers when today's are used up", async () => {
    show([question()], { answers_left: 0 });
    expect(screen.getByText(/You've had today's 12 answers/)).toBeTruthy();
    type("Your answer", "Because of the ferries.");
    press("Save");
    expect(await sent(actions.edit.mutate)).toBe("Because of the ferries.");
  });

  it("doesn't ask for more questions once the application is sent", () => {
    show([], {}, "applied");
    expect(screen.queryByLabelText("A question from the form")).toBeNull();
    press("Add a question");
    expect(screen.getByLabelText("A question from the form")).toBeTruthy();
  });
});
