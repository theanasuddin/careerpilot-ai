import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import type { JobSummary, Picks } from "@/lib/api/client";
import { picksKey } from "@/lib/api/keys";
import { markJob } from "@/lib/api/queries";

import { DailyPicks } from "./daily-picks";

const HOUR = 60 * 60 * 1000;
const job = (id: number, title: string) =>
  ({
    id,
    title,
    company: { name: "Example Oy" },
    location_text: "Helsinki",
    countries: ["FI"],
    cities: ["Helsinki"],
    listed_at: new Date().toISOString(),
    skills: [],
  }) as unknown as JobSummary;

const PICKS: Picks = {
  chat_id: "abc",
  text: "2 new jobs fit you.",
  looked: "Looked through 1,396 open jobs",
  picked: 2,
  jobs: [
    { job: job(1, "Data Engineer"), note: "They build a booking system.", new: true },
    { job: job(2, "Backend Developer"), note: "They run a ferry line.", new: true },
  ],
  created_at: new Date().toISOString(),
};

let queryClient: QueryClient;
beforeEach(() => {
  queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
});
afterEach(cleanup);

function show(picks: Picks | null) {
  queryClient.setQueryData(picksKey, picks);
  return render(
    <QueryClientProvider client={queryClient}>
      <DailyPicks />
    </QueryClientProvider>,
  );
}

describe("DailyPicks", () => {
  it("shows the jobs with the reasons, and leads to the chat about them", () => {
    show(PICKS);
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Picked for you today");
    expect(screen.getByText("2 new jobs fit you.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Data Engineer" }).getAttribute("href")).toBe("/jobs/1");
    expect(screen.getByText("They run a ferry line.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Ask about these" }).getAttribute("href")).toBe("/agent/abc");
  });

  it("marks the new ones when others have been open for a while", () => {
    show(PICKS);
    expect(screen.queryByText("New")).toBeNull();
    cleanup();
    const [first, second] = PICKS.jobs;
    show({ ...PICKS, jobs: [first, { ...second, new: false }] });
    expect(screen.getAllByText("New")).toHaveLength(1);
    expect(screen.getAllByRole("listitem")[0].textContent).toContain("New");
  });

  it("lets someone take a no back while the page is open", async () => {
    show(PICKS);
    markJob(queryClient, 1, () => ({ feedback: "bad" }));
    expect(await screen.findByRole("button", { name: /undo/i })).toBeTruthy();
    expect(screen.queryByText("They build a booking system.")).toBeNull();
    expect(screen.getByText("They run a ferry line.")).toBeTruthy();
  });

  it("says in a line that it found nothing, on the same day", () => {
    const nothing = { ...PICKS, text: "Nothing new fits you today.", picked: 0, jobs: [] };
    show(nothing);
    expect(document.body.textContent).toMatch(
      /^Looked through 1,396 open jobs at \d\d:\d\d\. Nothing new fits you today\.$/,
    );
    cleanup();
    show({ ...nothing, created_at: new Date(Date.now() - 24 * HOUR).toISOString() });
    expect(document.body.textContent).toBe("");
  });

  it("says when they're from yesterday", () => {
    show({ ...PICKS, created_at: new Date(Date.now() - 24 * HOUR).toISOString() });
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("Picked for you yesterday");
  });

  it("shows nothing before the first round, and once every job has been settled", () => {
    for (const picks of [null, { ...PICKS, jobs: [] }]) {
      show(picks);
      expect(document.body.textContent).toBe("");
      cleanup();
    }
  });
});
