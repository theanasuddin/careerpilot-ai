import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Manner, WritingChoices, WritingPage } from "@/lib/api/client";

import { WritingView } from "./writing-view";

const { save, add, remove } = vi.hoisted(() => {
  const action = () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null as Error | null });
  return { save: { ...action(), variables: undefined }, add: action(), remove: action() };
});
let page: WritingPage;
vi.mock("@/lib/api/writing", () => ({
  useWriting: () => ({ data: page, error: null, refetch: vi.fn() }),
  useSaveWriting: () => save,
  useAddSample: () => add,
  useRemoveSample: () => remove,
}));

const CHOICES: WritingChoices = { tone: null, spelling: "ad", avoided: [], greeting: null, goodbye: null, says: {}, passages: null };
const FOUND: Manner = {
  words: 160, sentences: 14, usual: 11, length: "short", contracts: "always", links: true, asks: false, exclaims: false,
  dashes: false, favourites: ["quite"], spelling: "british", greeting: "Hi", goodbye: null,
};
const tone = (name: "plain" | "warm" | "confident" | "formal" | "lively", title: string) => ({
  name, title, says: `${title} words.`, suits: "Suits some jobs.", example: `An example, ${name}.`,
});
const EMPTY: WritingPage = {
  tones: [tone("plain", "Plain"), tone("formal", "Formal")], choices: CHOICES, usual: "ad", samples: [], samples_at_most: 5,
  words_missing: 120, found: null, closest: null, passages: [],
};
const sample = (id: string) => ({ id, title: `Text ${id}`, text: "The whole text.", words: 80, created_at: new Date().toISOString() });
const FULL: WritingPage = {
  ...EMPTY, usual: "own", samples: [sample("a"), sample("b")], words_missing: 0, found: FOUND, closest: "lively",
  passages: [{ text: "One.", used: true }, { text: "Two.", used: true }, { text: "Three.", used: false }],
};

const saved = () => save.mutate.mock.lastCall?.[0] as WritingChoices;
const radio = (name: string | RegExp) => screen.getByRole<HTMLInputElement>("radio", { name });
const box = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Something you wrote" });

beforeEach(() => {
  [save, add, remove].forEach(({ mutate }) => mutate.mockReset());
  add.error = null;
  Element.prototype.scrollIntoView = vi.fn();
  window.matchMedia = vi.fn(() => ({ matches: true }) as MediaQueryList);
});
afterEach(cleanup);

describe("The usual tone", () => {
  it("is whatever suits the ad until there's something of theirs to go by", () => {
    page = EMPTY;
    render(<WritingView />);
    expect(radio("Whatever suits the ad").checked).toBe(true);
    expect(radio("Like you").disabled).toBe(true);
    expect(screen.getByText("An example, formal.")).toBeTruthy();
    fireEvent.click(radio("Formal"));
    expect(saved()).toEqual({ ...CHOICES, tone: "formal" });
    // The way there leads to the place for a text.
    fireEvent.click(screen.getByRole("button", { name: "Add something you wrote" }));
    expect(document.activeElement).toBe(box());
  });

  it("is their own way as soon as we know it", () => {
    page = FULL;
    render(<WritingView />);
    expect(radio("Like you").checked).toBe(true);
    fireEvent.click(radio("Whatever suits the ad"));
    expect(saved().tone).toBe("ad");
  });

  it("goes back to the ad when their texts are gone", () => {
    page = { ...EMPTY, choices: { ...CHOICES, tone: "own" } };
    render(<WritingView />);
    expect(radio("Whatever suits the ad").checked).toBe(true);
  });
});

describe("Texts of their own", () => {
  it("can be pasted, and we say how much is missing", () => {
    page = { ...EMPTY, samples: [sample("a")], words_missing: 43 };
    render(<WritingView />);
    expect(screen.getByText(/^That's a start\. About 50 more words in whole sentences/)).toBeTruthy();
    fireEvent.change(box(), { target: { value: "I wrote this myself." } });
    expect(screen.getByText("4 words")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Add this text" }));
    expect(add.mutate.mock.lastCall?.[0]).toBe("I wrote this myself.");
  });

  it("can be a file, unless it's too big", () => {
    page = EMPTY;
    const { container } = render(<WritingView />);
    const input = container.querySelector<HTMLInputElement>("input[type=file]")!;
    const letter = new File(["Dear all,"], "old-letter.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [letter] } });
    expect(add.mutate.mock.lastCall?.[0]).toBe(letter);
    const film = new File(["x"], "film.pdf");
    Object.defineProperty(film, "size", { value: 9_000_000 });
    fireEvent.change(input, { target: { files: [film] } });
    expect(add.mutate).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("alert").textContent).toBe("This file is over 4 MB. Paste the text instead.");
  });

  it("says why one didn't work", () => {
    page = EMPTY;
    add.error = new Error("There's no text in this file.");
    render(<WritingView />);
    expect(screen.getByRole("alert")).toBeTruthy();
  });

  it("asks before one goes", async () => {
    page = FULL;
    render(<WritingView />);
    fireEvent.click(screen.getByRole("button", { name: "Delete Text b" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText(/^What we learned from it goes, too/)).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    expect(remove.mutate.mock.lastCall?.[0]).toBe("b");
    remove.mutate.mock.lastCall?.[1].onSuccess();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("has room for five", () => {
    page = { ...FULL, samples: ["a", "b", "c", "d", "e"].map(sample) };
    render(<WritingView />);
    expect(screen.queryByRole("button", { name: "Add another text" })).toBeNull();
    expect(screen.getByText(/^That's as many as we need/)).toBeTruthy();
  });
});

describe("What we noticed", () => {
  it("can be put right, and taken back to what we found", () => {
    page = FULL;
    const { rerender } = render(<WritingView />);
    expect(screen.getByText("Half of them have 11 words or fewer.")).toBeTruthy();
    expect(radio("Short").checked).toBe(true);
    expect(screen.queryByRole("button", { name: "Back to what we found" })).toBeNull();
    fireEvent.click(radio("Long"));
    expect(saved().says).toEqual({ length: "long" });
    fireEvent.click(screen.getByRole("switch", { name: "Begin a sentence with And, But or So" }));
    expect(saved().says).toEqual({ links: false });

    page = { ...FULL, choices: { ...CHOICES, says: { length: "long", links: false } } };
    rerender(<WritingView />);
    expect(radio("Long").checked).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Back to what we found" }));
    expect(saved().says).toEqual({});
  });

  it("shows what a model gets to read, two passages at most and one at least", () => {
    page = FULL;
    const { rerender } = render(<WritingView />);
    const passage = (name: string) => screen.getByRole<HTMLInputElement>("checkbox", { name });
    expect([passage("One."), passage("Two."), passage("Three.")].map(({ checked }) => checked)).toEqual([true, true, false]);
    fireEvent.click(passage("Three."));
    expect(save.mutate).not.toHaveBeenCalled();
    fireEvent.click(passage("One."));
    expect(saved().passages).toEqual(["Two."]);
    page = { ...FULL, choices: { ...CHOICES, passages: ["Two."] } };
    rerender(<WritingView />);
    fireEvent.click(passage("Two."));
    expect(save.mutate).toHaveBeenCalledTimes(1);
    fireEvent.click(passage("Three."));
    expect(saved().passages).toEqual(["Two.", "Three."]);
  });
});

describe("In every tone", () => {
  it("keeps to their spelling, their greeting and the words they never use", () => {
    page = EMPTY;
    render(<WritingView />);
    const words = screen.getByRole("textbox", { name: "Words you never use" });
    fireEvent.change(words, { target: { value: "synergy" } });
    fireEvent.keyDown(words, { key: "Enter" });
    expect(saved().avoided).toEqual(["synergy"]);
    fireEvent.click(radio("British"));
    expect(saved().spelling).toBe("british");
    fireEvent.click(radio("Hello"));
    expect(saved().greeting).toBe("Hello");
    fireEvent.change(screen.getByRole("combobox", { name: "Letters end with" }), { target: { value: "Best wishes" } });
    expect(saved().goodbye).toBe("Best wishes");
  });

  it("can go with the tone again", () => {
    page = { ...EMPTY, choices: { ...CHOICES, greeting: "Hi", goodbye: "Best" } };
    render(<WritingView />);
    fireEvent.click(radio("By tone"));
    expect(saved().greeting).toBeNull();
    fireEvent.change(screen.getByRole("combobox", { name: "Letters end with" }), { target: { value: "" } });
    expect(saved().goodbye).toBeNull();
  });
});
