import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { FullProfile, Job, JobSkill, Requirements } from "@/lib/api/client";
import { aProfile, aSkill } from "@/lib/profile.fixture";

import { RequirementsCard } from "./requirements-card";

const api = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));

const says = (data: unknown) => Promise.resolve({ data, response: { ok: true, status: 200 } });
const skill = (name: string, have = false) =>
  ({ slug: name.toLowerCase(), name, have, near: null, worth: null }) as unknown as JobSkill;
let profile: FullProfile;

function show(compared = true, plain = false) {
  const requirements: Requirements = {
    must: [], nice: [], languages: [], conditions: [], mentioned_skills: [],
    must_skills: [skill("Python", true), skill("Kubernetes")],
    nice_skills: [skill("Helm")],
  };
  const job = { language: "en", compared, match: null, seniority: null, years: null, requirements } as unknown as Job;
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RequirementsCard job={job} plain={plain} />
    </QueryClientProvider>,
  );
}
const chips = () => screen.queryAllByRole("button").map((each) => each.getAttribute("aria-label"));

beforeEach(() => {
  vi.resetAllMocks();
  profile = aProfile();
  api.GET.mockImplementation(() => says(profile));
  api.PUT.mockImplementation((_, { body }: { body: { skills: string[] } }) => {
    profile = { ...profile, skills: body.skills.map(aSkill) };
    return says(profile);
  });
});
afterEach(cleanup);

describe("a skill that the profile lacks", () => {
  it("goes on it with one press, and comes off it with another", async () => {
    show();
    expect(chips()).toEqual(["Add Kubernetes to your profile", "Add Helm to your profile"]);
    // One that's there already is only a word.
    expect(within(screen.getByRole("list", { name: "Skills it asks for" })).getByText("Python")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Add Kubernetes to your profile" }));
    expect(await screen.findByText("Kubernetes is on your profile now.")).toBeTruthy();
    expect(profile.skills.map(({ name }) => name)).toEqual(["Python", "SQL", "Kubernetes"]);
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    await waitFor(() => expect(profile.skills.map(({ name }) => name)).toEqual(["Python", "SQL"]));
    expect(screen.queryByText("Kubernetes is on your profile now.")).toBeNull();
  });

  it("is only a word without a profile, and where the profile doesn't come into it", () => {
    show(false);
    expect(chips()).toEqual([]);
    expect(screen.getByRole("link", { name: "Upload your CV" })).toBeTruthy();
    cleanup();
    show(true, true);
    expect(chips()).toEqual([]);
    expect(screen.queryByText(/isn't on your profile/)).toBeNull();
  });
});
