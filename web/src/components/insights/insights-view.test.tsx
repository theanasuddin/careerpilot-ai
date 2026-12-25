import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { Market, Progress } from "@/lib/api/client";

import { InsightsView } from "./insights-view";

const market: Market = {
  open_jobs: 1396,
  jobs: 115,
  strong: 3,
  possible: 76,
  skills: [
    { skill: "Python", asked_by: 57, known: true, through: null },
    { skill: "Kubernetes", asked_by: 32, known: false, through: null },
    { skill: "Ubuntu", asked_by: 25, known: true, through: "Linux" },
  ],
  to_learn: [{ skill: "Kubernetes", asked_by: 32, opens: 4 }],
  languages: [{ code: "fi", jobs: 17, strong: 2 }],
  finnish: { needed: 18, plus: 8, not_asked: 107 },
  employers: [
    { name: "Wolt", slug: "wolt", strong: 1, possible: 18 },
    { name: "Acme", slug: null, strong: 0, possible: 1 },
  ],
};
const progress: Progress = {
  saved: 8,
  applied: 6,
  interviews: 2,
  offers: 1,
  answered: 3,
  usual_days: 9,
  waiting: 2,
  longest: { application_id: "a1", title: "Data Engineer", employer: "Reaktor", days: 26 },
};
const nothing: Progress = {
  saved: 0,
  applied: 0,
  interviews: 0,
  offers: 0,
  answered: 0,
  usual_days: null,
  waiting: 0,
  longest: null,
};

const get = vi.fn();
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  getApi: () => ({ GET: get }),
}));

function show(data: { market: Market | null; progress: Progress }) {
  get.mockResolvedValue({ data, response: new Response() });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <InsightsView />
    </QueryClientProvider>,
  );
}

const link = (name: RegExp) => screen.getByRole("link", { name });

beforeEach(() => get.mockReset());
afterEach(cleanup);

it("leads from each number to the jobs it counts", async () => {
  show({ market, progress });
  await screen.findByRole("heading", { name: "What they ask for" });

  expect(link(/^Within your reach\s*115\s*of 1,396 open jobs/).getAttribute("href")).toBe("/jobs?reach=1");
  expect(link(/^Strong matches/).getAttribute("href")).toBe("/jobs?fit=strong");
  expect(link(/^Python\s*57 jobs, on your profile/).getAttribute("href")).toBe("/jobs?skill=Python&reach=1");
  expect(link(/^Kubernetes\s*32 jobs, not on your profile/).getAttribute("href")).toBe("/jobs?skill=Kubernetes&reach=1");
  // The profile only says Linux, which brings Ubuntu along.
  expect(link(/^Ubuntu\s*25 jobs, you know Linux/).getAttribute("href")).toBe("/jobs?skill=Ubuntu&reach=1");
  expect(link(/4 more strong matches/).textContent).toContain("32 jobs ask for it");
  expect(link(/^Wolt$/).getAttribute("href")).toBe("/jobs?company=wolt&fit=strong&fit=possible");
  // An ad that someone added has no employer's page to go to.
  expect(screen.getByRole("rowheader", { name: "Acme" }).querySelector("a")).toBeNull();
});

it("says how long employers take", async () => {
  show({ market, progress });

  expect(await screen.findByText("Employers usually took 9 days to answer you.")).toBeTruthy();
  expect(link(/^Data Engineer at Reaktor$/).getAttribute("href")).toBe("/applications/a1");
});

it("tells someone new what to do first", async () => {
  show({ market: null, progress: nothing });

  expect(await screen.findByRole("link", { name: "Upload your CV" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Save a job you like" })).toBeTruthy();
  expect(screen.queryByText("Applications sent")).toBeNull();
});
