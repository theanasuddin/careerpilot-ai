import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { JobSummary, Run, RunStep } from "@/lib/api/client";

import { RunView } from "./run-view";

const idle = { mutate: () => {}, isPending: false, error: null };
vi.mock("@/lib/api/agent", () => ({ useStopAgent: () => idle, useReplyToAgent: () => idle }));
vi.mock("@/lib/api/queries", () => ({ useFeedback: () => idle, useSaveJob: () => idle }));
afterEach(cleanup);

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

function show(changes: Partial<Run>) {
  const run = { id: "one", chat_id: "one", goal: "Write it", status: "done", steps: [LETTER], models: [], ...changes };
  render(<RunView run={run as Run} first last asking={false} onAskAgain={() => {}} />);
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
