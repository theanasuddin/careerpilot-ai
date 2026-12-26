import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { aProfile, anItem, aSkill } from "@/lib/profile.fixture";

import type { FullProfile } from "./client";
import { profileKey } from "./keys";
import { useAddSkills, useUndoOnProfile } from "./undo";

const api = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn() }));
vi.mock("./client", () => ({ getApi: () => api }));

const says = (data: unknown) => Promise.resolve({ data, response: { ok: true, status: 200 } });
/** The profile as the API has it. */
let now: FullProfile;
/** The parts that were saved, and what with. */
const saved = () =>
  api.PUT.mock.calls.map(([path, { params, body }]) => [params?.path.kind ?? path, Object.values(body)[0]]);

function use<Hook>(hook: () => Hook) {
  const queryClient = new QueryClient();
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
  return { queryClient, ...renderHook(hook, { wrapper }) };
}

beforeEach(() => {
  vi.resetAllMocks();
  now = aProfile();
  api.GET.mockImplementation(() => says(now));
  api.PUT.mockImplementation(() => says(now));
});
afterEach(cleanup);

describe("adding skills", () => {
  it("puts them behind the others, and remembers how it was", async () => {
    const { result, queryClient } = use(useAddSkills);
    const after = aProfile({ skills: [...now.skills, aSkill("Rust")] });
    api.PUT.mockReturnValue(says(after));
    act(() => result.current.mutate(["Rust", "SQL"]));
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(saved()).toEqual([["/profile/skills", ["Python", "SQL", "Rust"]]]);
    expect(result.current.data).toEqual({ before: now, after });
    expect(queryClient.getQueryData(profileKey)).toEqual(after);
  });
});

describe("taking a change back", () => {
  const before = aProfile();

  it("puts back what changed, and nothing else", async () => {
    // Its list was saved, so every entry in it has another ID by now.
    const jobs = [anItem(8, { end_date: "2026-05", is_current: false }), { ...before.items[1], id: 9 }];
    const after = aProfile({ items: jobs, skills: [...before.skills, aSkill("Rust")] });
    now = { ...after, summary: "Written since, in another tab." };
    const { result } = use(useUndoOnProfile);
    act(() => result.current.mutate({ before, after }));
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(saved()).toEqual([
      ["experience", [before.items[0]]],
      ["/profile/skills", ["Python", "SQL"]],
    ]);
  });

  it("leaves a part alone that they've worked on since", async () => {
    const after = aProfile({ skills: [...before.skills, aSkill("Rust")] });
    now = aProfile({ skills: [...after.skills, aSkill("Go")] });
    const { result } = use(useUndoOnProfile);
    act(() => result.current.mutate({ before, after }));
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error?.message).toMatch(/^You've changed this part of your profile since/);
    expect(api.PUT).not.toHaveBeenCalled();
  });

  it("knows stories and what stands at the top", async () => {
    const after = aProfile({ stories: [{ topic: "proud", text: "I built it." }], headline: "Lead developer" });
    now = after;
    const { result } = use(useUndoOnProfile);
    act(() => result.current.mutate({ before, after }));
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(api.PUT.mock.calls.map(([path]) => path)).toEqual(["/profile/stories", "/me/profile"]);
    expect(api.PUT.mock.calls[1][1].body).toMatchObject({ headline: "Backend developer", full_name: "Aino Lumme" });
  });
});
