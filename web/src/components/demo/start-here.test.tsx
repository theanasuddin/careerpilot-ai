import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { isoDay } from "@/lib/applications";

import { StartHere } from "./start-here";

let letter: { state: string } | null;
let interview: { on: string } | null = null;
vi.mock("@/lib/api/queries", () => ({
  usePicks: () => ({
    data: { jobs: [{ job: { id: 3, match: { score: 64 } } }, { job: { id: 7, match: { score: 81 } } }] },
  }),
  useBestMatches: () => ({ data: undefined }),
}));
vi.mock("@/lib/api/applications", () => ({
  useApplications: () => ({
    data: { items: [{ id: "a", letter, interview, job: { company: { name: "Kaarnavene Labs" } } }] },
  }),
}));

afterEach(() => {
  cleanup();
  sessionStorage.clear();
});
const links = () => screen.getAllByRole("link").map((link) => link.getAttribute("href"));

describe("StartHere", () => {
  it("leads to the places in Mira's search", () => {
    letter = { state: "draft" };
    render(<StartHere />);
    expect(links()).toEqual(["/jobs/7", "/agent", "/applications/a#letter", "/applications", "/insights"]);
    expect(screen.getByText(/^The letter to Kaarnavene Labs/)).toBeTruthy();
  });

  it("has nothing about a letter once there's none to settle", () => {
    letter = { state: "approved" };
    render(<StartHere />);
    expect(links()).toEqual(["/jobs/7", "/agent", "/applications", "/insights"]);
  });

  it("leads to the next interview", () => {
    letter = null;
    interview = { on: isoDay(new Date()) };
    render(<StartHere />);
    interview = null;
    expect(links()).toEqual(["/jobs/7", "/agent", "/applications/a/interview", "/applications", "/insights"]);
    expect(screen.getByText(/^Mira talks to Kaarnavene Labs today\. /)).toBeTruthy();
  });

  it("ticks off what they've tried, and remembers it", () => {
    letter = null;
    render(<StartHere />);
    fireEvent.click(screen.getByRole("link", { name: "Watch the agent look for jobs" }));
    expect(screen.getByText("(done)").closest("h3")?.textContent).toBe("Watch the agent look for jobs (done)");
    cleanup();
    render(<StartHere />);
    expect(screen.getAllByText("(done)")).toHaveLength(1);
  });
});
