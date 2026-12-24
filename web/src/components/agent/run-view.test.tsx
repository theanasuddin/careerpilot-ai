import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobSummary, Run, RunStep } from "@/lib/api/client";

import { RunView } from "./run-view";

const idle = { mutate: () => {}, isPending: false, error: null };
vi.mock("@/lib/api/agent", () => ({ useStopAgent: () => idle, useReplyToAgent: () => idle }));
vi.mock("@/lib/api/queries", () => ({ useFeedback: () => idle, useSaveJob: () => idle }));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const scrolled = vi.fn();
beforeEach(() => {
  scrolled.mockClear();
  // jsdom has neither.
  Element.prototype.scrollIntoView = function () {
    scrolled(this.textContent);
  };
  window.matchMedia = vi.fn(() => ({ matches: false }) as MediaQueryList);
});

const LETTER = {
  position: 1,
  kind: "draft_cover_letter",
  title: "Drafted a letter for Data Engineer at Acme",
  status: "done",
  jobs: [{ id: 7, title: "Data Engineer", company: "Acme", application_id: "a7" }],
  milliseconds: 30_000,
} as RunStep;

function job(started: boolean): JobSummary {
  return {
    id: 7,
    title: "Data Engineer",
    company: { id: 1, slug: "acme", name: "Acme", website: null },
    cities: ["Tampere"],
    countries: ["FI"],
    location_scope: "city",
    listed_at: "2026-12-20T10:00:00Z",
    skills: [],
    match: null,
    application: { id: "a7", stage: "saved", started, outcome: null },
  } as unknown as JobSummary;
}

function view(changes: Partial<Run>) {
  const run = { id: "one", chat_id: "one", goal: "Write it", status: "done", steps: [LETTER], models: [], ...changes };
  return <RunView run={run as Run} first last asking={false} onAskAgain={() => {}} />;
}

function show(changes: Partial<Run>) {
  return render(view(changes));
}

const link = (name: string | RegExp) => screen.queryByRole("link", { name })?.getAttribute("href");

describe("RunView", () => {
  it("leads to the letter that it wrote", () => {
    show({ answer: { text: "I drafted a letter.", jobs: [] } });
    expect(link(/^Cover letter for Data Engineer at Acme/)).toBe("/applications/a7#letter");
    // The steps are folded in, and the link stays.
    expect(link("Read the letter")).toBeUndefined();
  });

  it("does so when the run ended before the answer", () => {
    show({ status: "stopped", answer: null });
    expect(link(/^Cover letter for Data Engineer at Acme/)).toBe("/applications/a7#letter");
  });

  it("waits with that until the run is over", () => {
    show({ status: "working", answer: null });
    expect(link(/^Cover letter/)).toBeUndefined();
    expect(link("Read the letter")).toBe("/applications/a7#letter");
  });

  it("opens the application of a job once there's something in it", () => {
    show({ steps: [], answer: { text: "One fits.", jobs: [{ job: job(true), note: "You applied." }] } });
    expect(link("Data Engineer")).toBe("/applications/a7");
    cleanup();
    show({ steps: [], answer: { text: "One fits.", jobs: [{ job: job(false), note: "You know SQL." }] } });
    expect(link("Data Engineer")).toBe("/jobs/7");
  });
});

describe("A run that someone watches", () => {
  const SEARCH = { ...LETTER, kind: "search_jobs", title: "Looked for jobs", jobs: [] } as RunStep;
  const READING = { ...SEARCH, position: 2, title: "Reading an ad", status: "working" } as RunStep;
  const answer = { text: "Two of them fit.", jobs: [] };

  function scrollTo(y: number, end: number) {
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue({ bottom: end } as DOMRect);
    window.scrollY = y;
    fireEvent.scroll(window);
  }

  it("keeps the newest step in view, and then the answer", () => {
    const { rerender } = show({ status: "working", steps: [SEARCH] });
    rerender(view({ status: "working", steps: [SEARCH, READING] }));
    rerender(view({ status: "done", steps: [SEARCH, { ...READING, status: "done" }], answer }));
    expect(scrolled.mock.calls.map(([text]) => text)).toEqual([
      "Thinking about the next step",
      "Reading an ad",
      "Two of them fit.",
    ]);
  });

  it("leaves someone alone who scrolls up, until they come back", () => {
    const { rerender } = show({ status: "working", steps: [SEARCH] });
    scrollTo(300, 700);
    scrollTo(100, 900);
    scrolled.mockClear();
    rerender(view({ status: "working", steps: [SEARCH, READING] }));
    expect(scrolled).not.toHaveBeenCalled();
    scrollTo(300, 700);
    rerender(view({ status: "working", steps: [SEARCH, { ...READING, status: "done" }] }));
    expect(scrolled).toHaveBeenCalledWith("Thinking about the next step");
  });

  it("doesn't move when it was over before they came", () => {
    show({ status: "done", answer });
    expect(scrolled).not.toHaveBeenCalled();
  });
});
