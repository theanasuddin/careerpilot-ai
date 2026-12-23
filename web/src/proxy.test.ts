import { readdirSync } from "node:fs";
import { NextRequest, NextResponse } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { updateSession } from "@/lib/supabase/proxy";

import { config, proxy } from "./proxy";

vi.mock("@/lib/supabase/proxy", () => ({
  updateSession: vi.fn(),
  redirectKeepingCookies: (url: URL) => NextResponse.redirect(url),
}));

const PAGES = readdirSync("src/app/(app)", { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => `/${entry.name}`)
  .concat("/print");

async function visit(path: string, signedIn: boolean): Promise<string | null> {
  vi.mocked(updateSession).mockResolvedValue({ response: NextResponse.next(), signedIn });
  const response = await proxy(new NextRequest(`http://localhost${path}`));
  return response.headers.get("location");
}

describe("proxy", () => {
  beforeEach(() => vi.clearAllMocks());

  it.each(PAGES)("runs on %s and sends signed-out visitors to sign-in", async (page) => {
    expect(config.matcher).toContain(`${page}/:path*`);
    expect(await visit(`${page}?a=1`, false)).toBe(
      `http://localhost/sign-in?next=${encodeURIComponent(`${page}?a=1`)}`,
    );
    expect(await visit(page, true)).toBeNull();
  });

  it("lets visitors of the demo in without an account", async () => {
    vi.mocked(updateSession).mockResolvedValue({ response: NextResponse.next(), signedIn: false });
    const open = (path: string) =>
      proxy(new NextRequest(`http://localhost${path}`, { headers: { cookie: "cp-demo=demo_abc" } }));
    for (const page of PAGES) expect((await open(`${page}/1`)).headers.get("location")).toBeNull();
    expect(updateSession).not.toHaveBeenCalled();
    // The front page still looks for an account, because someone can have both.
    await open("/");
    expect(updateSession).toHaveBeenCalledOnce();
  });

  it("sends signed-in visitors past the front page and sign-in", async () => {
    expect(await visit("/", true)).toBe("http://localhost/today");
    expect(await visit("/sign-in?next=%2Fprofile", true)).toBe("http://localhost/profile");
    expect(await visit("/", false)).toBeNull();
  });
});
