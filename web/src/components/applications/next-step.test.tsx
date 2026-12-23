import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Application } from "@/lib/api/client";

import { NextStepCard } from "./next-step";

const mutate = vi.fn();
const followedUp = vi.fn();
vi.mock("@/lib/api/applications", () => ({
  useChangeApplication: () => ({ mutate, isPending: false, error: null }),
  useFollowedUp: () => ({ mutate: followedUp, isPending: false, error: null }),
}));
vi.mock("@/lib/api/queries", () => ({
  useProfile: () => ({ data: { full_name: "Mira Laine", phone: null } }),
}));

beforeEach(() => {
  mutate.mockReset();
  followedUp.mockReset();
  vi.useFakeTimers({ now: new Date(2026, 11, 22, 10, 0), toFake: ["Date"] });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const job = { title: "Data Engineer", company: { name: "Example Oy" } };
const show = (stage: Application["stage"], next: Application["next"] = null, applied_on: string | null = null) =>
  render(<NextStepCard application={{ id: "a", stage, next, applied_on, job } as unknown as Application} />);
const said = () => mutate.mock.calls.map(([change]) => change);

describe("NextStepCard", () => {
  it("saves what to do, with or without a day", () => {
    show("interview");
    const save = screen.getByRole<HTMLButtonElement>("button", { name: "Save" });
    expect(save.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("What"), { target: { value: "  Call Laura " } });
    fireEvent.click(save);
    fireEvent.change(screen.getByLabelText(/^When/), { target: { value: "2026-12-28" } });
    fireEvent.click(save);
    expect(said()).toEqual([
      { id: "a", next: { text: "Call Laura", on: null } },
      { id: "a", next: { text: "Call Laura", on: "2026-12-28" } },
    ]);
  });

  it("says when it's due, and when it's late", () => {
    show("interview", { text: "Interview", on: "2026-12-28" });
    expect(screen.getByText("Mon 28 Dec, in 6 days")).toBeTruthy();
    cleanup();
    show("interview", { text: "Interview", on: "2026-12-19" });
    expect(screen.getByText("Sat 19 Dec, 3 days ago")).toBeTruthy();
  });

  it("clears a step that's done", () => {
    show("offer", { text: "Answer the offer", on: null });
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(said()).toEqual([{ id: "a", next: null }]);
  });

  it("changes a step without losing what it said", () => {
    show("offer", { text: "Answer the offer", on: "2026-12-23" });
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(screen.getByLabelText<HTMLInputElement>("What").value).toBe("Answer the offer");
    fireEvent.change(screen.getByLabelText(/^When/), { target: { value: "2026-12-24" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(said()).toEqual([{ id: "a", next: { text: "Answer the offer", on: "2026-12-24" } }]);
  });

  it("offers to ask how it's going after ten days", () => {
    show("applied");
    fireEvent.click(screen.getByRole("button", { name: "Plan to ask how it's going on Mon 4 Jan 2027" }));
    expect(said()).toEqual([{ id: "a", next: { text: "Ask how it's going", on: "2027-01-04" } }]);
  });

  it("has a message ready once an employer has been silent for ten days", () => {
    const button = () => screen.queryByRole("button", { name: "Write a follow-up" });
    show("applied", null, "2026-12-13");
    expect(button()).toBeNull();
    cleanup();
    show("applied", null, "2026-12-10");
    expect(screen.getByText("You applied 12 days ago. No answer yet?")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Plan to ask/ })).toBeNull();

    fireEvent.click(button()!);
    expect(screen.getByRole("dialog", { name: "Ask how it's going" })).toBeTruthy();
    expect(screen.getByLabelText<HTMLInputElement>("Subject").value).toBe("My application for Data Engineer");
    const message = screen.getByLabelText<HTMLTextAreaElement>("Message");
    expect(message.value).toContain("at Example Oy on 10 December");
    fireEvent.change(message, { target: { value: "Hello Laura,\nany news & dates?" } });
    expect(screen.getByRole("link", { name: "Open in my email" }).getAttribute("href")).toBe(
      "mailto:?subject=My%20application%20for%20Data%20Engineer&body=Hello%20Laura%2C%0D%0Aany%20news%20%26%20dates%3F",
    );
    fireEvent.click(screen.getByRole("button", { name: "I've sent it" }));
    expect(followedUp.mock.calls[0][0]).toEqual({
      id: "a",
      note: "Asked them how it's going.",
      next: { text: "See if they've answered", on: "2026-12-29" },
    });
  });

  it("has it ready on the day someone planned to ask, not before", () => {
    const planned = (on: string) => show("applied", { text: "Ask how it's going", on }, "2026-12-15");
    planned("2026-12-23");
    expect(screen.queryByRole("button", { name: "Write a follow-up" })).toBeNull();
    cleanup();
    planned("2026-12-22");
    fireEvent.click(screen.getByRole("button", { name: "Write a follow-up" }));
    fireEvent.click(screen.getByRole("button", { name: "Close it as unanswered" }));
    expect(said()).toEqual([{ id: "a", stage: "closed", outcome: "no_answer" }]);
  });

  it("has nothing to say about a closed application", () => {
    const { container } = show("closed");
    expect(container.innerHTML).toBe("");
  });
});
