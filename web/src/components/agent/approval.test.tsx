import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobSummary, NotedJob, Run } from "@/lib/api/client";

import { Approval } from "./approval";

const reply = vi.fn();
vi.mock("@/lib/api/agent", () => ({
  useReplyToAgent: () => ({ mutate: reply, isPending: false, error: null }),
}));

beforeEach(() => void reply.mockClear());
afterEach(cleanup);

const run = { id: "one", chat_id: "one" } as Run;

function noted(id: number, title: string): NotedJob {
  const job = {
    id,
    title,
    company: { id: 1, slug: "acme", name: "Acme", website: null },
    cities: ["Tampere"],
    countries: ["FI"],
    location_scope: "city",
    location_text: null,
    work_mode: "hybrid",
    match: null,
  } as unknown as JobSummary;
  return { job, note: `You know what ${title} needs.` };
}

const click = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));

describe("Approval", () => {
  const jobs = [noted(7, "Data Engineer"), noted(8, "Python Developer"), noted(9, "ML Engineer")];

  it("offers every job with the agent's note, and saves them all", () => {
    render(<Approval run={run} position={4} proposal={{ jobs, changes: [] }} />);
    expect(screen.getByText("You know what Data Engineer needs.")).toBeTruthy();
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(["/jobs/7", "/jobs/8", "/jobs/9"]);
    click("Save all 3");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: true, jobs: [7, 8, 9], comment: null });
  });

  it("saves only the ticked ones, and passes on what was said", () => {
    render(<Approval run={run} position={4} proposal={{ jobs, changes: [] }} />);
    fireEvent.click(screen.getByLabelText("Python Developer"));
    fireEvent.change(screen.getByLabelText(/Anything it should know/), { target: { value: " Too far " } });
    click("Save 2 of 3");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: true, jobs: [7, 9], comment: "Too far" });
  });

  it("can't save none of them, but takes a no", () => {
    render(<Approval run={run} position={4} proposal={{ jobs, changes: [] }} />);
    for (const box of screen.getAllByRole("checkbox")) fireEvent.click(box);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Save 0 of 3" }).disabled).toBe(true);
    click("Don't save any");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: false, jobs: null, comment: null });
  });

  it("names a change to the preferences", () => {
    render(<Approval run={run} position={2} proposal={{ jobs: [], changes: ["Hide jobs at Acme"] }} />);
    expect(screen.getByText("Hide jobs at Acme")).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
    click("Make this change");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 2, approved: true, jobs: null, comment: null });
  });
});
