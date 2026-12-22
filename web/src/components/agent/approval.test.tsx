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

const run: Pick<Run, "id" | "chat_id"> = { id: "one", chat_id: "one" };

function noted(id: number, title: string, application: string | null = null): NotedJob {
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
    application: application && { id: application, stage: "applied" },
  } as unknown as JobSummary;
  return { job, note: `You know what ${title} needs.` };
}

const click = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));

describe("Approval", () => {
  const jobs = [noted(7, "Data Engineer"), noted(8, "Python Developer"), noted(9, "ML Engineer")];

  it("offers every job with the agent's note, and saves them all", () => {
    render(<Approval run={run} step={{ position: 4, kind: "save_jobs" }} proposal={{ jobs, changes: [] }} />);
    expect(screen.getByText("You know what Data Engineer needs.")).toBeTruthy();
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(["/jobs/7", "/jobs/8", "/jobs/9"]);
    click("Save all 3");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: true, jobs: [7, 8, 9], comment: null });
  });

  it("saves only the ticked ones, and passes on what was said", () => {
    render(<Approval run={run} step={{ position: 4, kind: "save_jobs" }} proposal={{ jobs, changes: [] }} />);
    fireEvent.click(screen.getByLabelText("Python Developer"));
    fireEvent.change(screen.getByLabelText(/Anything it should know/), { target: { value: " Too far " } });
    click("Save 2 of 3");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: true, jobs: [7, 9], comment: "Too far" });
  });

  it("can't save none of them, but takes a no", () => {
    render(<Approval run={run} step={{ position: 4, kind: "save_jobs" }} proposal={{ jobs, changes: [] }} />);
    for (const box of screen.getAllByRole("checkbox")) fireEvent.click(box);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Save 0 of 3" }).disabled).toBe(true);
    click("Don't save any");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: false, jobs: null, comment: null });
  });

  it("names a change to the preferences", () => {
    render(<Approval run={run} step={{ position: 2, kind: "change_preferences" }} proposal={{ jobs: [], changes: ["Hide jobs at Acme"] }} />);
    expect(screen.getByText("Hide jobs at Acme")).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
    click("Make this change");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 2, approved: true, jobs: null, comment: null });
  });

  const update = { position: 3, kind: "update_application" } as const;

  it("says what would change in one application", () => {
    render(<Approval run={run} step={update} proposal={{ jobs: [noted(7, "Data Engineer", "a7")], changes: [] }} />);
    expect(screen.getByRole("list", { name: "Applications to change" })).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.getByRole("link", { name: "Look at the application: Data Engineer" }).getAttribute("href")).toBe(
      "/applications/a7",
    );
    click("Make this change");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 3, approved: true, jobs: [7], comment: null });
  });

  it("changes only the ticked applications", () => {
    // The second one isn't on the board yet.
    const two = [noted(7, "Data Engineer", "a7"), noted(8, "Python Developer")];
    render(<Approval run={run} step={update} proposal={{ jobs: two, changes: [] }} />);
    expect(screen.getByRole("link", { name: "Look at the job: Python Developer" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Change all 2" })).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Data Engineer"));
    click("Change 1 of 2");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 3, approved: true, jobs: [8], comment: null });
    expect(screen.getByRole("button", { name: "Leave them as they are" })).toBeTruthy();
  });
});
