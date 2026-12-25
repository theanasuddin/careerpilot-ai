import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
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
    render(<Approval run={run} step={{ position: 4, kind: "save_jobs" }} proposal={{ jobs, changes: [], new_job: null }} />);
    expect(screen.getByText("You know what Data Engineer needs.")).toBeTruthy();
    expect(screen.getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(["/jobs/7", "/jobs/8", "/jobs/9"]);
    click("Save all 3");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: true, jobs: [7, 8, 9], comment: null });
  });

  it("saves only the ticked ones, and passes on what was said", () => {
    render(<Approval run={run} step={{ position: 4, kind: "save_jobs" }} proposal={{ jobs, changes: [], new_job: null }} />);
    fireEvent.click(screen.getByLabelText("Python Developer"));
    fireEvent.change(screen.getByLabelText(/Anything it should know/), { target: { value: " Too far " } });
    click("Save 2 of 3");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: true, jobs: [7, 9], comment: "Too far" });
  });

  it("can't save none of them, but takes a no", () => {
    render(<Approval run={run} step={{ position: 4, kind: "save_jobs" }} proposal={{ jobs, changes: [], new_job: null }} />);
    for (const box of screen.getAllByRole("checkbox")) fireEvent.click(box);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Save 0 of 3" }).disabled).toBe(true);
    click("Don't save any");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 4, approved: false, jobs: null, comment: null });
  });

  it("names a change to the preferences", () => {
    render(<Approval run={run} step={{ position: 2, kind: "change_preferences" }} proposal={{ jobs: [], changes: ["Hide jobs at Acme"], new_job: null }} />);
    expect(screen.getByText("Hide jobs at Acme")).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
    click("Make this change");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 2, approved: true, jobs: null, comment: null });
  });

  const update = { position: 3, kind: "update_application" } as const;

  it("says what would change in one application", () => {
    render(<Approval run={run} step={update} proposal={{ jobs: [noted(7, "Data Engineer", "a7")], changes: [], new_job: null }} />);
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
    render(<Approval run={run} step={update} proposal={{ jobs: two, changes: [], new_job: null }} />);
    expect(screen.getByRole("link", { name: "Look at the job: Python Developer" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Change all 2" })).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Data Engineer"));
    click("Change 1 of 2");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 3, approved: true, jobs: [8], comment: null });
    expect(screen.getByRole("button", { name: "Leave them as they are" })).toBeTruthy();
  });

  const fresh = {
    title: "Backend Developer",
    company: "Kaarnavene Labs",
    location: "Tampere, Finland",
    work_mode: "hybrid",
    employment_type: null,
    closes_on: "2099-01-17",
    salary: "€4,500 to €5,800 a month",
    url: "https://jobs.kaarnavene.example/ad/1",
    save: false,
  } as const;
  const add = { position: 2, kind: "add_job" } as const;

  it("shows the job behind a link before it's added", () => {
    render(<Approval run={run} step={add} proposal={{ jobs: [], changes: [], new_job: fresh }} />);
    expect(screen.getByText("Backend Developer")).toBeTruthy();
    const facts = within(screen.getByRole("list", { name: "From the ad" })).getAllByRole("listitem");
    expect(facts.map((fact) => fact.textContent)).toEqual([
      "Closes on 17 Jan 2099",
      "€4,500 to €5,800 a month",
      "Hybrid",
    ]);
    expect(screen.getByText("Only you will see it, and you can correct it on its page.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Look at the ad (opens in a new tab)" }).getAttribute("href")).toBe(fresh.url);
    fireEvent.change(screen.getByLabelText(/Anything it should know/), { target: { value: "I know Neea" } });
    click("Add it");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 2, approved: true, jobs: null, comment: "I know Neea" });
  });

  it("says when that job goes on the board too", () => {
    render(<Approval run={run} step={add} proposal={{ jobs: [], changes: [], new_job: { ...fresh, url: null, save: true } }} />);
    expect(screen.getByText(/^It goes on your board too\. Only you will see it/)).toBeTruthy();
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByRole("button", { name: "Add and save it" })).toBeTruthy();
    click("Don't add it");
    expect(reply).toHaveBeenCalledExactlyOnceWith({ step: 2, approved: false, jobs: null, comment: null });
  });
});
