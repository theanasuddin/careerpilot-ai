import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Application } from "@/lib/api/client";

import { LetterList } from "./letter-list";

const { items } = vi.hoisted(() => ({ items: [] as Application[] }));
vi.mock("@/lib/api/applications", () => ({ useApplications: () => ({ data: { items } }) }));

const anApplication = (id: string, more: Partial<Application>) =>
  ({
    id,
    job: { title: `Job ${id}`, company: { name: "Kaarnavene Labs" } },
    letter: null,
    answers: 0,
    moved_at: "2026-12-20T08:00:00Z",
    ...more,
  }) as Application;

beforeEach(() => {
  vi.useFakeTimers({ now: new Date("2026-12-24T12:00:00Z"), toFake: ["Date"] });
  items.length = 0;
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("LetterList", () => {
  it("has every letter and every answer, the newest on top, each with a link to where it is", () => {
    items.push(
      anApplication("answers", { answers: 2, moved_at: "2026-12-21T08:00:00Z" }),
      anApplication("nothing", {}),
      anApplication("draft", { letter: { state: "draft", at: "2026-12-22T08:00:00Z" } }),
      anApplication("both", { letter: { state: "approved", at: "2026-12-23T08:00:00Z" }, answers: 1 }),
    );
    render(<LetterList />);
    expect(screen.getAllByRole("link").map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["Job both", "/applications/both#letter"],
      ["Job draft", "/applications/draft#letter"],
      ["Job answers", "/applications/answers#answers"],
    ]);
    const [both, draft, answers] = screen.getAllByRole("listitem").map((each) => each.textContent);
    expect(both).toMatch(/Letter approved yesterday.*1 answer$/);
    expect(draft).toMatch(/A draft of the letter, last changed 2 days ago$/);
    // Nothing is said about a letter that isn't there.
    expect(answers).toMatch(/^Job answersKaarnavene Labs.?2 answers$/);
  });

  it("says how to get one", () => {
    items.push(anApplication("nothing", {}));
    render(<LetterList />);
    expect(screen.getByText(/^None yet\./)).toBeTruthy();
    expect(screen.getByRole("link", { name: "on your board" }).getAttribute("href")).toBe("/applications");
  });
});
