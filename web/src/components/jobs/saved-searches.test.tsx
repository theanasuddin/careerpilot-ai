import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useRef } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { SavedSearch } from "@/lib/api/client";
import { useSearches } from "@/lib/api/searches";
import { type JobFilters, NO_FILTERS } from "@/lib/jobs";
import { toSearch } from "@/lib/searches";

import { KeepSearch, SearchTabs } from "./saved-searches";

const api = { GET: vi.fn(), POST: vi.fn(), DELETE: vi.fn() };
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));

const BERLIN: JobFilters = { ...NO_FILTERS, country: ["DE"] };
const kept = (id: number, name: string, filters: JobFilters, new_jobs = 0): SavedSearch => ({
  id,
  name,
  filters: toSearch(filters),
  looked_at: "2026-12-22T18:40:00Z",
  new_jobs,
});
const answer = (data?: unknown) => ({ data, response: new Response(null, { status: data ? 200 : 204 }) });

function Page({ filters }: { filters: JobFilters }) {
  const tabs = useRef<HTMLElement>(null);
  const searches = useSearches().data?.items ?? [];
  return (
    <>
      <SearchTabs searches={searches} filters={filters} tabs={tabs} />
      <KeepSearch filters={filters} suggestion="Jobs in Germany" searches={searches} tabs={tabs} />
    </>
  );
}

async function show(filters: JobFilters) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Page filters={filters} />
    </QueryClientProvider>,
  );
  await screen.findByRole("link", { name: "Remote" });
}
const links = () => screen.getAllByRole("link").map((link) => link.textContent);

beforeEach(() => {
  vi.clearAllMocks();
  const remote = kept(1, "Remote", { ...NO_FILTERS, work_mode: ["remote"] }, 3);
  api.GET.mockResolvedValue(answer({ items: [remote], most: 10 }));
});
afterEach(cleanup);

it("saves what someone is looking at, and takes them to it", async () => {
  await show(BERLIN);
  api.POST.mockResolvedValue(answer(kept(2, "Berlin", BERLIN)));

  fireEvent.click(screen.getByRole("button", { name: "Save this search" }));
  fireEvent.change(screen.getByDisplayValue("Jobs in Germany"), { target: { value: " Berlin " } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));

  await waitFor(() => expect(document.activeElement?.textContent).toBe("Berlin"));
  expect(api.POST).toHaveBeenCalledExactlyOnceWith("/searches", {
    body: { name: "Berlin", filters: expect.objectContaining({ country: ["DE"], q: null }) },
  });
  expect(screen.getByRole("link", { current: "page" }).textContent).toBe("Berlin");
});

it("says when the name is taken", async () => {
  await show(BERLIN);
  fireEvent.click(screen.getByRole("button", { name: "Save this search" }));
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "remote" } });
  expect(screen.getByText(/You have a search with this name/)).toBeTruthy();
});

it("deletes the one someone is at", async () => {
  await show({ ...NO_FILTERS, work_mode: ["remote"] });
  api.DELETE.mockResolvedValue(answer());
  fireEvent.click(screen.getByRole("button", { name: "Delete this search" }));
  await screen.findByRole("button", { name: "Save this search" });
  expect(links()).toEqual(["All jobs"]);
});

it("counts the new jobs until someone opens them", async () => {
  await show(NO_FILTERS);
  expect(links()).toEqual(["All jobs", "Remote", "3 new in Remote"]);
  api.POST.mockReturnValue(new Promise(() => {}));

  const fresh = screen.getByRole("link", { name: /^3 new/ });
  expect(fresh.getAttribute("href")).toBe("/jobs?mode=remote&since=2026-12-22T18%3A40%3A00Z");
  fireEvent.click(fresh);

  await waitFor(() => expect(links()).toEqual(["All jobs", "Remote"]));
  expect(api.POST).toHaveBeenCalledExactlyOnceWith("/searches/{search_id}/looked", {
    params: { path: { search_id: 1 } },
  });
});
