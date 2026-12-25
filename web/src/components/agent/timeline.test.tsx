import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Run, RunStep } from "@/lib/api/client";

import { Timeline } from "./timeline";

vi.mock("@/lib/api/agent", () => ({}));
afterEach(cleanup);

const JOB = { id: 7, title: "Data Engineer", company: "Acme", application_id: "a7" };

function show(kind: RunStep["kind"], changes: Partial<RunStep> = {}) {
  const step: RunStep = {
    position: 1,
    kind,
    title: "Did something",
    why: null,
    found: null,
    status: "done",
    jobs: [JOB],
    proposal: null,
    comment: null,
    link: null,
    model: null,
    tokens: 0,
    milliseconds: 0,
    ...changes,
  };
  render(<Timeline run={{ status: "done", steps: [step] } as Run} />);
}

const addresses = () => screen.getAllByRole("link").map((link) => [link.textContent, link.getAttribute("href")]);

describe("Timeline", () => {
  it("shows each part of a letter, and the way to it", () => {
    show("draft_cover_letter", { found: "Read the ad and your profile\nChecked 4 sentences: 1 says too much: a number" });
    const parts = screen.getAllByRole("listitem").map((part) => part.textContent);
    expect(parts.slice(1)).toEqual(["Read the ad and your profile", "Checked 4 sentences: 1 says too much: a number"]);
    expect(addresses()).toEqual([["Read the letter", "/applications/a7#letter"]]);
  });

  it("keeps one line as it is", () => {
    show("search_jobs", { found: "14 jobs: 7 strong" });
    expect(within(screen.getAllByRole("listitem")[0]!).getByText("14 jobs: 7 strong").tagName).toBe("P");
    expect(addresses()).toEqual([["Data Engineer", "/jobs/7"]]);
  });

  it("leads to the applications that a step was about", () => {
    show("list_applications", { jobs: [JOB, { ...JOB, id: 8, title: "Data Analyst", application_id: null }] });
    expect(addresses()).toEqual([
      ["Data Engineer", "/applications/a7"],
      // It has left the board since.
      ["Data Analyst", "/jobs/8"],
    ]);
  });

  it("leads to the application when no letter came of it", () => {
    show("draft_cover_letter", { status: "failed", found: "Every model is busy." });
    expect(screen.getByText("This didn't work.")).toBeTruthy();
    expect(addresses()).toEqual([["Data Engineer", "/applications/a7"]]);
  });

  it("has a way to do by hand what it couldn't do with a link", () => {
    const link = "https://refuses.example/ad/1?a=b";
    show("open_link", { status: "failed", jobs: [], found: "refuses.example doesn't let Landswell read this page.", link });
    expect(addresses()).toEqual([["Add it yourself", `/jobs/add?url=${encodeURIComponent(link)}`]]);
  });

  it("leads to a job that has come in", () => {
    show("add_job");
    expect(addresses()).toEqual([["Data Engineer", "/jobs/7"]]);
  });
});
