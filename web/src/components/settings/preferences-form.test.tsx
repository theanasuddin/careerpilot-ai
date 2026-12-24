import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Preferences } from "@/lib/api/client";
import { profileKey } from "@/lib/api/keys";

import { PreferencesForm } from "./preferences-form";

const put = vi.fn();
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ PUT: put }) }));

const NOTHING_SAID: Preferences = {
  job_titles: [], locations: [], work_modes: [], employment_types: [], seniority: null, excluded_companies: [], updated_at: "2026-12-24T07:00:00Z",
};
const JUDE = {
  headline: "Data engineer", city: "Berlin", country: "Germany", skills: [{ name: "SQL" }],
  items: [{ kind: "experience", title: "Data Engineer", start_date: "2022-01", is_current: true }],
};

function show(preferences: Preferences) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  queryClient.setQueryData(profileKey, JUDE);
  render(
    <QueryClientProvider client={queryClient}>
      <PreferencesForm preferences={preferences} />
    </QueryClientProvider>,
  );
}

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  vi.clearAllMocks();
  put.mockImplementation((_: string, { body }: { body: Preferences }) =>
    Promise.resolve({ data: body, response: new Response() }),
  );
});
afterEach(cleanup);

describe("PreferencesForm", () => {
  it("takes titles and places from the CV with a press, and says when the first picks come", async () => {
    show(NOTHING_SAID);
    press("Add job title Data Engineer");
    press("Add place Berlin");
    expect(screen.queryByRole("button", { name: "Add place Berlin" })).toBeNull();
    press("Save changes");
    expect(await screen.findByText(/^That's all it needs/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Go to Today" }).getAttribute("href")).toBe("/today");
    expect(put.mock.calls[0][1].body).toMatchObject({ job_titles: ["Data Engineer"], locations: ["Berlin"] });
  });

  it("only says that much when nothing is missing any more", async () => {
    show(NOTHING_SAID);
    press("Add job title Data Engineer");
    press("Save changes");
    expect(await screen.findByText("Saved")).toBeTruthy();
    expect(screen.queryByText(/^That's all it needs/)).toBeNull();
  });

  it("suggests nothing to someone who has said what they want", () => {
    show({ ...NOTHING_SAID, job_titles: ["Analytics Engineer"], locations: ["Tampere"] });
    expect(screen.queryByText("From your CV:")).toBeNull();
  });
});
