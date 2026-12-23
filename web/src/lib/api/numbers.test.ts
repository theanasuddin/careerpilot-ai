import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { readNumbers } from "./numbers";

const cacheLife = vi.hoisted(() => vi.fn());
vi.mock("next/cache", () => ({ cacheLife }));

const ask = vi.fn();
const HOUR = 3600;

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://example.supabase.co");
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test");
  vi.stubEnv("NEXT_PUBLIC_API_URL", "https://api.example.com");
  vi.stubGlobal("fetch", ask);
});
afterEach(() => {
  vi.resetAllMocks();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("readNumbers", () => {
  it("keeps them for an hour", async () => {
    ask.mockResolvedValue(Response.json({ open_jobs: 1401, employers: 38 }));
    expect(await readNumbers()).toEqual({ open_jobs: 1401, employers: 38 });
    expect(ask.mock.calls[0]?.[0]).toBe("https://api.example.com/numbers");
    expect(cacheLife).toHaveBeenCalledWith(expect.objectContaining({ revalidate: HOUR }));
  });

  it.each([
    ["the API has no such page yet", () => ask.mockResolvedValue(new Response("Not Found", { status: 404 }))],
    ["nobody answers", () => ask.mockRejectedValue(new TypeError("fetch failed"))],
  ])("does without them when %s, and asks again soon", async (_, happens) => {
    happens();
    expect(await readNumbers()).toBeNull();
    expect(cacheLife).toHaveBeenCalledWith(expect.objectContaining({ revalidate: 300 }));
  });

  it("says nothing about an empty board", async () => {
    ask.mockResolvedValue(Response.json({ open_jobs: 0, employers: 0 }));
    expect(await readNumbers()).toBeNull();
  });
});
